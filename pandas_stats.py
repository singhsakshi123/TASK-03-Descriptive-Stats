"""
pandas_stats.py  (Milestone B -- generalized)

Same generalization strategy as pure_python_stats.py, using Pandas.
Works on any of the 3 datasets (or similar CSVs) unmodified.

Usage:
    python3 pandas_stats.py path/to/dataset.csv
"""

import ast
import os
import re
import sys
import pandas as pd

TOP_N_GROUPS = 10
PRIMARY_MAX_RATIO = 0.5
UNIQUE_ID_MIN_RATIO = 0.95
ID_COL_RE = re.compile(r"(^|_)id(_|$)", re.IGNORECASE)


def parse_range_midpoint(value):
    if pd.isna(value):
        return None
    if not isinstance(value, str) or not value.strip().startswith("{"):
        return None
    try:
        d = ast.literal_eval(value)
        if "lower_bound" not in d:
            return None
        lo = float(d["lower_bound"])
        if "upper_bound" in d:
            hi = float(d["upper_bound"])
            return (lo + hi) / 2
        return lo
    except (ValueError, SyntaxError, TypeError, KeyError):
        return None


def detect_range_columns(df, sample_size=2000):
    range_cols = []
    sample = df.head(sample_size)
    for col in df.select_dtypes(include="object").columns:
        parsed = sample[col].apply(parse_range_midpoint)
        hit_rate = parsed.notna().sum() / max(sample[col].notna().sum(), 1)
        if hit_rate > 0.8:
            range_cols.append(col)
    return range_cols


def detect_date_columns(df, sample_size=2000):
    date_cols = []
    sample = df.head(sample_size)
    for col in df.select_dtypes(include="object").columns:
        try:
            parsed = pd.to_datetime(sample[col], errors="coerce", format="mixed", utc=True)
        except Exception:
            # Some datasets embed timezone abbreviations (e.g. "2023-09-04
            # 19:31:16 EDT") that trip up pandas' parser with an internal
            # error rather than a clean per-value failure. Treat this
            # column as "not a clean date column" and move on rather than
            # crashing the whole run.
            continue
        hit_rate = parsed.notna().sum() / max(sample[col].notna().sum(), 1)
        if hit_rate > 0.8:
            date_cols.append(col)
    return date_cols

def detect_grouping_columns(df):
    id_like = [c for c in df.columns if ID_COL_RE.search(c)]
    n = len(df)
    cardinalities = {c: df[c].nunique(dropna=True) for c in id_like}

    primary_candidates = [c for c in id_like if 1 < cardinalities[c] <= PRIMARY_MAX_RATIO * n]
    unique_candidates = [c for c in id_like if cardinalities[c] >= UNIQUE_ID_MIN_RATIO * n]

    primary, secondary = None, None
    if primary_candidates:
        primary = min(primary_candidates, key=lambda c: cardinalities[c])
        remaining = [c for c in unique_candidates if c != primary]
        if remaining:
            secondary = remaining[0]

    if primary is None:
        cards2 = {}
        for c in df.select_dtypes(include="object").columns:
            if c in id_like:
                continue
            cards2[c] = df[c].nunique(dropna=True)
        non_binary = {c: card for c, card in cards2.items() if 2 < card <= PRIMARY_MAX_RATIO * n}
        binary = {c: card for c, card in cards2.items() if card == 2}
        if non_binary:
            primary = min(non_binary, key=non_binary.get)
        elif binary:
            primary = min(binary, key=binary.get)

    return primary, secondary


def load_data(path):
    df = pd.read_csv(path)

    range_cols = detect_range_columns(df)
    for col in range_cols:
        df[col + "_mid"] = df[col].apply(parse_range_midpoint)

    date_cols = detect_date_columns(df)
    for col in date_cols:
        df[col] = pd.to_datetime(df[col], errors="coerce", format="mixed")

    date_cols = detect_date_columns(df)
    for col in list(date_cols):
        try:
            df[col] = pd.to_datetime(df[col], errors="coerce", format="mixed", utc=True)
        except Exception:
            date_cols.remove(col)

    return df, range_cols, date_cols


def dataset_level_report(df, dataset_name, range_cols, date_cols):
    print("=" * 80)
    print(f"PANDAS DESCRIPTIVE STATISTICS REPORT -- dataset: {dataset_name}")
    print("=" * 80)
    print("Shape:", df.shape)
    if range_cols:
        print(f"Detected range-dict columns (parsed to midpoint): {range_cols}")
    if date_cols:
        print(f"Detected date columns: {date_cols}")
    print()
    df.info()
    print()

    print("=" * 80)
    print("MISSING VALUES")
    print("=" * 80)
    missing = df.isna().sum()
    missing_pct = (missing / len(df) * 100).round(2)
    print(pd.DataFrame({"missing_count": missing, "missing_pct": missing_pct}))
    print()

    numeric_cols = df.select_dtypes(include="number").columns.tolist()
    categorical_cols = [c for c in df.select_dtypes(include="object").columns if c not in range_cols]

    print("=" * 80)
    print("NUMERIC SUMMARY (describe)")
    print("=" * 80)
    print(df[numeric_cols].describe())
    print()

    print("=" * 80)
    print("CATEGORICAL SUMMARY (top 5 per column)")
    print("=" * 80)
    for col in categorical_cols:
        print(f"\n--- {col} ---")
        print(f"nunique: {df[col].nunique()}")
        print(df[col].value_counts().head(5))


def grouped_report(df, primary_key, secondary_key, numeric_group_cols):
    if not primary_key or not numeric_group_cols:
        print("\n(No suitable grouping key or numeric columns found -- skipping grouped analysis.)")
        return

    agg_map = {c: ["count", "mean", "min", "max", "std", "median"] for c in numeric_group_cols}
    non_binary = [c for c in numeric_group_cols if df[c].nunique(dropna=True) > 5]
    rank_col = non_binary[0] if non_binary else numeric_group_cols[0]

    print("\n" + "=" * 80)
    print(f"GROUPED ANALYSIS: by {primary_key}")
    print("=" * 80)
    by_primary = df.groupby(primary_key).agg(agg_map)
    by_primary.columns = ["_".join(c) for c in by_primary.columns]
    print(f"Groups: {len(by_primary)}")
    sum_col = f"{rank_col}_mean"
    count_col = f"{rank_col}_count"
    by_primary[f"{rank_col}_sum"] = by_primary[sum_col] * by_primary[count_col]
    top = by_primary.sort_values(f"{rank_col}_sum", ascending=False).head(TOP_N_GROUPS)
    print(f"\nTop {TOP_N_GROUPS} groups by total {rank_col}:\n")
    print(top)
    out_name = f"grouped_by_{primary_key}.csv"
    by_primary.to_csv(out_name)
    print(f"\n(Full results for all {len(by_primary)} groups written to {out_name})\n")

    if secondary_key:
        print("=" * 80)
        print(f"GROUPED ANALYSIS: by {primary_key} + {secondary_key}")
        print("=" * 80)
        by_pair = df.groupby([primary_key, secondary_key]).agg(agg_map)
        by_pair.columns = ["_".join(c) for c in by_pair.columns]
        print(f"Groups: {len(by_pair)}")
        top_pair = by_pair.sort_values(f"{rank_col}_mean", ascending=False).head(TOP_N_GROUPS)
        print(f"\nTop {TOP_N_GROUPS} pairs by {rank_col}:\n")
        print(top_pair)
        out_name2 = f"grouped_by_{primary_key}_{secondary_key}.csv"
        by_pair.to_csv(out_name2)
        print(f"\n(Full results for all {len(by_pair)} groups written to {out_name2})\n")


def main():
    if len(sys.argv) != 2:
        print("Usage: python3 pandas_stats.py path/to/dataset.csv")
        sys.exit(1)

    path = sys.argv[1]
    dataset_name = os.path.basename(path)
    df, range_cols, date_cols = load_data(path)

    dataset_level_report(df, dataset_name, range_cols, date_cols)

    primary_key, secondary_key = detect_grouping_columns(df)
    print(f"\nDetected primary grouping key: {primary_key!r}")
    print(f"Detected secondary grouping key: {secondary_key!r}")

    numeric_group_cols = [
        c for c in df.select_dtypes(include="number").columns
        if c not in (primary_key, secondary_key)
    ]
    grouped_report(df, primary_key, secondary_key, numeric_group_cols)


if __name__ == "__main__":
    main()