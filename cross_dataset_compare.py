"""
cross_dataset_compare.py  (Milestone B)

Compares shared columns across the Facebook Ads, Facebook Posts, and
Twitter/X Posts datasets. The three files do NOT use identical column
names for the same signal -- Ads uses "illuminating_X" (prefix), Posts/
Tweets use "X_illuminating" (suffix). A naive exact-name join finds ZERO
shared columns across all three; this script normalizes names to find
the real semantic matches.

Usage:
    python3 cross_dataset_compare.py ads.csv fb_posts.csv tw_posts.csv
"""

import sys
import re
import pandas as pd

TOKEN_RE = re.compile(r"[a-z0-9]+")


def normalize(col_name):
    tokens = TOKEN_RE.findall(col_name.lower())
    tokens = [t for t in tokens if t != "illuminating"]
    return tuple(sorted(tokens))


def find_exact_shared(column_sets):
    return set.intersection(*column_sets)


def find_semantic_matches(dataset_columns):
    norm_maps = {}
    for name, cols in dataset_columns.items():
        m = {}
        for c in cols:
            key = normalize(c)
            if key:
                m.setdefault(key, c)
        norm_maps[name] = m

    all_keys = set.intersection(*[set(m.keys()) for m in norm_maps.values()])
    return {key: {name: norm_maps[name][key] for name in norm_maps} for key in all_keys}


def flag_rate(series):
    numeric = pd.to_numeric(series, errors="coerce")
    return numeric.mean()


def main():
    if len(sys.argv) != 4:
        print("Usage: python3 cross_dataset_compare.py ads.csv fb_posts.csv tw_posts.csv")
        sys.exit(1)

    paths = {
        "Facebook Ads": sys.argv[1],
        "Facebook Posts": sys.argv[2],
        "Twitter/X Posts": sys.argv[3],
    }

    dfs = {name: pd.read_csv(path, low_memory=False) for name, path in paths.items()}
    column_lists = {name: list(df.columns) for name, df in dfs.items()}

    print("=" * 80)
    print("EXACT COLUMN NAME MATCHES ACROSS ALL 3 DATASETS")
    print("=" * 80)
    exact = find_exact_shared([set(cols) for cols in column_lists.values()])
    print(f"Count: {len(exact)}")
    if exact:
        print(sorted(exact))
    else:
        print("(none -- different naming conventions; see semantic matches below)")
    print()

    print("=" * 80)
    print("SEMANTIC MATCHES (normalized column names) ACROSS ALL 3 DATASETS")
    print("=" * 80)
    matches = find_semantic_matches(column_lists)
    print(f"Count: {len(matches)}\n")

    rows = []
    for key, per_dataset_col in sorted(matches.items()):
        row = {"signal": " ".join(key)}
        for dataset_name, col in per_dataset_col.items():
            series = dfs[dataset_name][col]
            row[f"{dataset_name}: column"] = col
            row[f"{dataset_name}: rate"] = round(flag_rate(series), 4)
        rows.append(row)

    comparison_df = pd.DataFrame(rows)
    print(comparison_df.to_string(index=False))
    comparison_df.to_csv("cross_dataset_comparison.csv", index=False)
    print("\n(Full comparison table written to cross_dataset_comparison.csv)")

    print("\n" + "=" * 80)
    print("DATA QUALITY NOTES")
    print("=" * 80)
    for name, df in dfs.items():
        empty_cols = [c for c in df.columns if df[c].isna().all() or (df[c].astype(str).str.strip() == "").all()]
        if empty_cols:
            print(f"{name}: fully-empty column(s) found: {empty_cols}")
    print()

    print("=" * 80)
    print("PLATFORM-SPECIFIC COLUMNS (present in only one dataset)")
    print("=" * 80)
    matched_original_names = set()
    for per_dataset_col in matches.values():
        matched_original_names.update(per_dataset_col.values())
    matched_original_names |= exact

    for name, cols in column_lists.items():
        unique_to_this = [c for c in cols if c not in matched_original_names]
        print(f"\n{name}: {len(unique_to_this)} columns not matched to another dataset")
        print(unique_to_this[:15], "..." if len(unique_to_this) > 15 else "")


if __name__ == "__main__":
    main()