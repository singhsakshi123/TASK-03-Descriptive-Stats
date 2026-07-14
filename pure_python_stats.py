"""
pure_python_stats.py  (Milestone B -- generalized)

Descriptive statistics + grouped analysis for ANY well-formed CSV,
using only the Python standard library. No hardcoded column names --
works on the Facebook Ads, Facebook Posts, or Twitter/X Posts datasets
(or any similar file) unmodified.

Usage:
    python3 pure_python_stats.py path/to/dataset.csv

Generalization strategy:
- Column types (numeric / range-dict / date / categorical) are inferred
  from a sample of rows -- nothing is hardcoded.
- Grouping columns are chosen dynamically:
    * Any column whose name contains "id" as a whole segment (e.g.
      "page_id", "ad_id", "id") is a candidate grouping key -- matched
      with a word-boundary regex so it does NOT match "covid" or similar.
    * A candidate where nunique is small relative to row count (e.g.
      page_id, Facebook_Id) is treated as a PRIMARY group.
    * A candidate where nunique is close to row count (e.g. ad_id,
      post_id) is a per-row unique identifier -- useful only as a
      SECONDARY key paired with the primary one.
  If no "id"-like column exists at all (true for the Twitter dataset --
  it has no account-level column), falls back to the lowest-cardinality
  non-binary categorical column as the primary group.
"""

import csv
import math
import ast
import re
import sys
import os
from collections import Counter, defaultdict

SAMPLE_SIZE = 2000
MISSING_TOKENS = {"", "na", "n/a", "null", "none", "nan"}
MISSING_KEY = "(missing)"
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}")
TOP_N_GROUPS = 10

PRIMARY_MAX_RATIO = 0.5
UNIQUE_ID_MIN_RATIO = 0.95
ID_COL_RE = re.compile(r"(^|_)id(_|$)", re.IGNORECASE)


def is_missing(value):
    return value is None or value.strip().lower() in MISSING_TOKENS


def try_parse_range_dict(value):
    v = value.strip()
    if v.startswith("{") and "lower_bound" in v:
        try:
            d = ast.literal_eval(v)
            lo = float(d.get("lower_bound"))
            if "upper_bound" in d:
                hi = float(d.get("upper_bound"))
                return (lo + hi) / 2
            return lo
        except (ValueError, SyntaxError, TypeError):
            return None
    return None


def try_parse_number(value):
    v = value.strip().replace("$", "").replace(",", "").replace("%", "")
    try:
        return float(v)
    except ValueError:
        return None


def looks_like_date(value):
    return bool(DATE_RE.match(value.strip()))


def infer_column_types(path, columns):
    counts = {c: {"numeric": 0, "range": 0, "date": 0, "total": 0} for c in columns}
    with open(path, newline="", encoding="utf-8", errors="replace") as f:
        reader = csv.DictReader(f)
        for i, row in enumerate(reader):
            if i >= SAMPLE_SIZE:
                break
            for c in columns:
                val = row.get(c)
                if val is None or is_missing(val):
                    continue
                counts[c]["total"] += 1
                if try_parse_range_dict(val) is not None:
                    counts[c]["range"] += 1
                elif try_parse_number(val) is not None:
                    counts[c]["numeric"] += 1
                elif looks_like_date(val):
                    counts[c]["date"] += 1

    types = {}
    for c, info in counts.items():
        total = info["total"] or 1
        if info["range"] / total > 0.8:
            types[c] = "range"
        elif info["numeric"] / total > 0.8:
            types[c] = "numeric"
        elif info["date"] / total > 0.8:
            types[c] = "date"
        else:
            types[c] = "categorical"
    return types


def detect_grouping_columns(path, columns, n_rows):
    """Returns (primary_key, secondary_key_or_None)."""
    # Match "id", "page_id", "ad_id" etc. as a whole word/segment -- NOT a
    # bare substring, which would wrongly catch "illuminating_topic_covid"
    # (contains "id" inside "covid").
    id_like = [c for c in columns if ID_COL_RE.search(c)]
    cardinalities = {}
    with open(path, newline="", encoding="utf-8", errors="replace") as f:
        reader = csv.DictReader(f)
        seen = {c: set() for c in id_like}
        for row in reader:
            for c in id_like:
                v = row.get(c)
                if v is not None and not is_missing(v):
                    seen[c].add(v.strip())
        cardinalities = {c: len(s) for c, s in seen.items()}

    primary_candidates = [
        c for c in id_like
        if 1 < cardinalities.get(c, 0) <= PRIMARY_MAX_RATIO * n_rows
    ]
    unique_candidates = [
        c for c in id_like
        if cardinalities.get(c, 0) >= UNIQUE_ID_MIN_RATIO * n_rows
    ]

    primary = None
    secondary = None
    if primary_candidates:
        primary = min(primary_candidates, key=lambda c: cardinalities[c])
        remaining = [c for c in unique_candidates if c != primary]
        if remaining:
            secondary = remaining[0]

    if primary is None:
        # fallback: lowest-cardinality non-id categorical column, preferring
        # non-binary columns over a True/False-style flag (2 groups is
        # rarely the most useful grouping when a richer option exists)
        with open(path, newline="", encoding="utf-8", errors="replace") as f:
            reader = csv.DictReader(f)
            seen2 = {c: set() for c in columns if c not in id_like}
            for row in reader:
                for c in seen2:
                    v = row.get(c)
                    if v is not None and not is_missing(v):
                        seen2[c].add(v.strip())
        cards2 = {c: len(s) for c, s in seen2.items()}
        non_binary = {c: card for c, card in cards2.items() if 2 < card <= PRIMARY_MAX_RATIO * n_rows}
        binary = {c: card for c, card in cards2.items() if card == 2}
        if non_binary:
            primary = min(non_binary, key=non_binary.get)
        elif binary:
            primary = min(binary, key=binary.get)

    return primary, secondary


class NumericAccumulator:
    def __init__(self):
        self.values = []
        self.count = 0
        self.total = 0.0
        self.min = None
        self.max = None

    def add(self, x):
        self.values.append(x)
        self.count += 1
        self.total += x
        if self.min is None or x < self.min:
            self.min = x
        if self.max is None or x > self.max:
            self.max = x

    def mean(self):
        return self.total / self.count if self.count else None

    def stdev(self):
        if self.count < 2:
            return 0.0
        m = self.mean()
        var = sum((x - m) ** 2 for x in self.values) / (self.count - 1)
        return math.sqrt(var)

    def median(self):
        if not self.count:
            return None
        s = sorted(self.values)
        mid = self.count // 2
        if self.count % 2 == 1:
            return s[mid]
        return (s[mid - 1] + s[mid]) / 2


class CategoricalAccumulator:
    def __init__(self):
        self.counter = Counter()
        self.count = 0

    def add(self, x):
        self.counter[x] += 1
        self.count += 1

    def nunique(self):
        return len(self.counter)

    def mode(self):
        if not self.counter:
            return None, 0
        return self.counter.most_common(1)[0]

    def top5(self):
        return self.counter.most_common(5)


def parse_value(val, t):
    if t == "range":
        return try_parse_range_dict(val)
    elif t == "numeric":
        return try_parse_number(val)
    return val.strip()


def analyze(path):
    dataset_name = os.path.basename(path)

    with open(path, newline="", encoding="utf-8", errors="replace") as f:
        columns = csv.DictReader(f).fieldnames

    with open(path, newline="", encoding="utf-8", errors="replace") as f:
        n_rows = sum(1 for _ in csv.DictReader(f))

    types = infer_column_types(path, columns)
    primary_key, secondary_key = detect_grouping_columns(path, columns, n_rows)

    numeric_group_cols = [c for c in columns if types[c] in ("numeric", "range") and c not in (primary_key, secondary_key)]

    accumulators = {c: (NumericAccumulator() if types[c] in ("numeric", "range") else CategoricalAccumulator()) for c in columns}
    missing_counts = {c: 0 for c in columns}

    groups_primary = defaultdict(lambda: {c: NumericAccumulator() for c in numeric_group_cols})
    groups_secondary = defaultdict(lambda: {c: NumericAccumulator() for c in numeric_group_cols}) if secondary_key else None
    primary_secondary_count = defaultdict(set) if secondary_key else None

    total_rows = 0
    with open(path, newline="", encoding="utf-8", errors="replace") as f:
        reader = csv.DictReader(f)
        for row in reader:
            total_rows += 1
            for c in columns:
                val = row.get(c)
                if val is None or is_missing(val):
                    missing_counts[c] += 1
                    continue
                parsed = parse_value(val, types[c])
                if parsed is None:
                    missing_counts[c] += 1
                else:
                    accumulators[c].add(parsed)

            if primary_key:
                pk = row.get(primary_key)
                pk = pk.strip() if pk and not is_missing(pk) else MISSING_KEY
                for gc in numeric_group_cols:
                    v = row.get(gc)
                    parsed = parse_value(v, types[gc]) if v and not is_missing(v) else None
                    if parsed is not None:
                        groups_primary[pk][gc].add(parsed)

                if secondary_key:
                    sk = row.get(secondary_key)
                    sk = sk.strip() if sk and not is_missing(sk) else MISSING_KEY
                    primary_secondary_count[pk].add(sk)
                    for gc in numeric_group_cols:
                        v = row.get(gc)
                        parsed = parse_value(v, types[gc]) if v and not is_missing(v) else None
                        if parsed is not None:
                            groups_secondary[(pk, sk)][gc].add(parsed)

    print_report(dataset_name, columns, types, accumulators, missing_counts, total_rows, primary_key, secondary_key)
    if primary_key:
        print_grouped_report(primary_key, secondary_key, groups_primary, groups_secondary, primary_secondary_count, numeric_group_cols)


def print_report(dataset_name, columns, types, accumulators, missing_counts, total_rows, primary_key, secondary_key):
    print("=" * 80)
    print(f"PURE PYTHON DESCRIPTIVE STATISTICS REPORT -- dataset: {dataset_name}")
    print("=" * 80)
    print(f"Total rows: {total_rows}")
    print(f"Total columns: {len(columns)}")
    print(f"Detected primary grouping key: {primary_key!r}")
    print(f"Detected secondary grouping key: {secondary_key!r}\n")

    for c in columns:
        acc = accumulators[c]
        t = types[c]
        print("-" * 80)
        print(f"Column: {c}  (inferred type: {t})")
        print(f"  Missing values: {missing_counts[c]} ({missing_counts[c] / total_rows:.1%})")
        if t in ("numeric", "range"):
            print(f"  Count:    {acc.count}")
            print(f"  Mean:     {acc.mean():.4f}" if acc.count else "  Mean: N/A")
            print(f"  Min:      {acc.min}")
            print(f"  Max:      {acc.max}")
            print(f"  Std Dev:  {acc.stdev():.4f}" if acc.count else "  Std Dev: N/A")
            print(f"  Median:   {acc.median()}")
        else:
            print(f"  Count:    {acc.count}")
            print(f"  Unique:   {acc.nunique()}")
            mode_val, mode_freq = acc.mode()
            print(f"  Mode:     {mode_val!r} (freq={mode_freq})")
            print("  Top 5:")
            for val, freq in acc.top5():
                print(f"    {val!r}: {freq}")
        print()


def print_grouped_report(primary_key, secondary_key, groups_primary, groups_secondary, primary_secondary_count, numeric_group_cols):
    if not numeric_group_cols:
        print("(No numeric columns available for grouped analysis.)")
        return

    rank_col = numeric_group_cols[0]

    print("=" * 80)
    print(f"GROUPED ANALYSIS: by {primary_key}  ({len(groups_primary)} groups)")
    print("=" * 80)
    ranked = sorted(groups_primary.items(), key=lambda kv: kv[1][rank_col].total, reverse=True)
    print(f"Top {TOP_N_GROUPS} groups by total {rank_col}:\n")
    for key, cols in ranked[:TOP_N_GROUPS]:
        acc = cols[rank_col]
        n_sub = len(primary_secondary_count[key]) if secondary_key else acc.count
        print(f"  {primary_key}={key}  n_sub={n_sub}  n_rows={acc.count}")
        for gc in numeric_group_cols:
            a = cols[gc]
            if a.count:
                print(f"    {gc}: total={a.total:,.2f}  mean={a.mean():.2f}  min={a.min}  max={a.max}  std={a.stdev():.2f}")
    print()

    if secondary_key:
        print("=" * 80)
        print(f"GROUPED ANALYSIS: by {primary_key} + {secondary_key}  ({len(groups_secondary)} groups)")
        print("=" * 80)
        ranked2 = sorted(groups_secondary.items(), key=lambda kv: kv[1][rank_col].total, reverse=True)
        print(f"Top {TOP_N_GROUPS} pairs by total {rank_col}:\n")
        for (pk, sk), cols in ranked2[:TOP_N_GROUPS]:
            acc = cols[rank_col]
            print(f"  {primary_key}={pk}  {secondary_key}={sk}  n_rows={acc.count}  {rank_col}_total={acc.total:,.2f}")
        print()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python3 pure_python_stats.py path/to/dataset.csv")
        sys.exit(1)
    analyze(sys.argv[1])