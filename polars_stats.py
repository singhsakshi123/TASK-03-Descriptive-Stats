"""
polars_stats.py  (Milestone B -- generalized)

NOTE ON TESTING: written against Polars' documented expression API but
could not be executed in the authoring environment. Run against your
actual Ads/Posts/Tweets files and report any errors.
Tested with: polars>=1.0 (per your confirmed local install, 1.42.1).

Usage:
    python3 polars_stats.py path/to/dataset.csv
"""

import ast
import os
import re
import sys
import polars as pl

TOP_N_GROUPS = 10
PRIMARY_MAX_RATIO = 0.5
UNIQUE_ID_MIN_RATIO = 0.95
ID_COL_RE = re.compile(r"(^|_)id(_|$)", re.IGNORECASE)


def parse_range_midpoint(value):
    if value is None:
        return None
    if not value.strip().startswith("{"):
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
    for col in sample.columns:
        if sample.schema[col] != pl.Utf8:
            continue
        parsed = sample[col].map_elements(parse_range_midpoint, return_dtype=pl.Float64)
        non_null = sample[col].drop_nulls().len()
        hit_rate = parsed.drop_nulls().len() / max(non_null, 1)
        if hit_rate > 0.8:
            range_cols.append(col)
    return range_cols


def detect_date_columns(df, sample_size=2000):
    date_cols = []
    sample = df.head(sample_size)
    for col in sample.columns:
        if sample.schema[col] != pl.Utf8:
            continue
        try:
            parsed = sample[col].str.slice(0, 10).str.strptime(pl.Date, "%Y-%m-%d", strict=False)
            non_null = sample[col].drop_nulls().len()
            hit_rate = parsed.drop_nulls().len() / max(non_null, 1)
            if hit_rate > 0.8:
                date_cols.append(col)
        except Exception:
            continue
    return date_cols


def detect_grouping_columns(df):
    id_like = [c for c in df.columns if ID_COL_RE.search(c)]
    n = df.height
    cardinalities = {c: df[c].n_unique() for c in id_like}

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
        for c in df.columns:
            if c in id_like or df.schema[c] != pl.Utf8:
                continue
            cards2[c] = df[c].n_unique()
        non_binary = {c: card for c, card in cards2.items() if 2 < card <= PRIMARY_MAX_RATIO * n}
        binary = {c: card for c, card in cards2.items() if card == 2}
        if non_binary:
            primary = min(non_binary, key=non_binary.get)
        elif binary:
            primary = min(binary, key=binary.get)

    return primary, secondary


def load_data(path):
    df = pl.read_csv(path, infer_schema_length=0)

    range_cols = detect_range_columns(df)
    for col in range_cols:
        df = df.with_columns(
            pl.col(col).map_elements(parse_range_midpoint, return_dtype=pl.Float64).alias(col + "_mid")
        )

    date_cols = detect_date_columns(df)
    for col in date_cols:
        df = df.with_columns(
            pl.col(col).str.slice(0, 10).str.strptime(pl.Date, "%Y-%m-%d", strict=False).alias(col)
        )

    for col in df.columns:
        if col in range_cols or col in date_cols:
            continue
        if df.schema[col] == pl.Utf8:
            casted = df[col].cast(pl.Float64, strict=False)
            non_null = df[col].drop_nulls().len()
            hit_rate = casted.drop_nulls().len() / max(non_null, 1)
            if hit_rate > 0.8:
                df = df.with_columns(casted.alias(col))

    return df, range_cols, date_cols


def dataset_level_report(df, dataset_name, range_cols, date_cols):
    print("=" * 80)
    print(f"POLARS DESCRIPTIVE STATISTICS REPORT -- dataset: {dataset_name}")
    print("=" * 80)
    print("Shape:", df.shape)
    if range_cols:
        print(f"Detected range-dict columns (parsed to *_mid): {range_cols}")
    if date_cols:
        print(f"Detected date columns: {date_cols}")
    print(df.schema)
    print()

    print("=" * 80)
    print("MISSING / NULL VALUES")
    print("=" * 80)
    null_counts = df.null_count()
    n = df.height
    for col in df.columns:
        cnt = null_counts[col][0]
        print(f"  {col}: {cnt} ({cnt / n:.2%})")
    print()

    numeric_cols = [c for c, t in df.schema.items() if t in (pl.Float64, pl.Int64, pl.Int32, pl.Float32)]
    categorical_cols = [c for c in df.columns if c not in numeric_cols and c not in range_cols and df.schema[c] == pl.Utf8]

    print("=" * 80)
    print("NUMERIC SUMMARY (describe)")
    print("=" * 80)
    print(df.select(numeric_cols).describe())
    print()

    print("=" * 80)
    print("CATEGORICAL SUMMARY (top 5 per column)")
    print("=" * 80)
    for col in categorical_cols:
        print(f"\n--- {col} ---")
        print(f"n_unique: {df[col].n_unique()}")
        print(df[col].value_counts(sort=True).head(5))


def grouped_report(df, primary_key, secondary_key, numeric_group_cols):
    if not primary_key or not numeric_group_cols:
        print("\n(No suitable grouping key or numeric columns found -- skipping grouped analysis.)")
        return

    non_binary = [c for c in numeric_group_cols if df[c].n_unique() > 5]
    rank_col = non_binary[0] if non_binary else numeric_group_cols[0]

    agg_exprs = []
    for c in numeric_group_cols:
        agg_exprs += [
            pl.col(c).count().alias(f"{c}_count"),
            pl.col(c).mean().alias(f"{c}_mean"),
            pl.col(c).min().alias(f"{c}_min"),
            pl.col(c).max().alias(f"{c}_max"),
            pl.col(c).std().alias(f"{c}_std"),
            pl.col(c).median().alias(f"{c}_median"),
            pl.col(c).sum().alias(f"{c}_sum"),
        ]

    print("\n" + "=" * 80)
    print(f"GROUPED ANALYSIS: by {primary_key}")
    print("=" * 80)
    by_primary = df.group_by(primary_key).agg(agg_exprs)
    print(f"Groups: {by_primary.height}")
    top = by_primary.sort(f"{rank_col}_sum", descending=True).head(TOP_N_GROUPS)
    print(f"\nTop {TOP_N_GROUPS} groups by total {rank_col}:\n")
    print(top)
    out_name = f"grouped_by_{primary_key}_polars.csv"
    by_primary.write_csv(out_name)
    print(f"\n(Full results for all {by_primary.height} groups written to {out_name})\n")

    if secondary_key:
        print("=" * 80)
        print(f"GROUPED ANALYSIS: by {primary_key} + {secondary_key}")
        print("=" * 80)
        by_pair = df.group_by([primary_key, secondary_key]).agg(agg_exprs)
        print(f"Groups: {by_pair.height}")
        top_pair = by_pair.sort(f"{rank_col}_mean", descending=True).head(TOP_N_GROUPS)
        print(f"\nTop {TOP_N_GROUPS} pairs by {rank_col}:\n")
        print(top_pair)
        out_name2 = f"grouped_by_{primary_key}_{secondary_key}_polars.csv"
        by_pair.write_csv(out_name2)
        print(f"\n(Full results for all {by_pair.height} groups written to {out_name2})\n")


def main():
    if len(sys.argv) != 2:
        print("Usage: python3 polars_stats.py path/to/dataset.csv")
        sys.exit(1)

    path = sys.argv[1]
    dataset_name = os.path.basename(path)
    df, range_cols, date_cols = load_data(path)

    dataset_level_report(df, dataset_name, range_cols, date_cols)

    primary_key, secondary_key = detect_grouping_columns(df)
    print(f"\nDetected primary grouping key: {primary_key!r}")
    print(f"Detected secondary grouping key: {secondary_key!r}")

    numeric_group_cols = [
        c for c, t in df.schema.items()
        if t in (pl.Float64, pl.Int64, pl.Int32, pl.Float32) and c not in (primary_key, secondary_key)
    ]
    grouped_report(df, primary_key, secondary_key, numeric_group_cols)


if __name__ == "__main__":
    main()