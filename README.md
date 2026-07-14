# Task_03_Descriptive_Stats — Milestone B

Generalized descriptive statistics for the 2024 U.S. Presidential election
social media dataset family: Facebook Ads, Facebook Posts, and Twitter/X
Posts. Same three scripts as Milestone A, but rewritten to work on **any**
of these files (or a similar CSV) via a command-line argument, with no
hardcoded column names.

## A note on the Ads file version

The Ads file used in this milestone (`2024_fb_ads_president_scored_anon.csv`)
is a **different/updated version** of the dataset than the one used in
Milestone A. It has additional columns not present in the Milestone A copy
(`delivery_by_region`, `demographic_distribution`, `estimated_impressions`,
`estimated_spend` in place of `impressions`/`spend`), and its "illuminating"
scored columns use the **suffix** convention (`fraud_illuminating`) instead
of Milestone A's **prefix** convention (`illuminating_scam`) — i.e. it
already matches the naming style used in Facebook Posts and Twitter/X Posts.
This is why the cross-dataset comparison below finds column matches directly
by exact name; the normalization logic in `cross_dataset_compare.py` still
runs regardless, so the system is robust to either convention.

## Project description

Each script (`pure_python_stats.py`, `pandas_stats.py`, `polars_stats.py`)
accepts a CSV path as a command-line argument and, without any dataset-specific
code:

1. Infers each column's type (numeric / date / categorical / range-encoded)
   from a sample of the data
2. Computes the same dataset-level statistics as Milestone A (count, mean,
   min, max, std, median for numeric; count, unique, mode, top-5 for
   categorical; missing values per column)
3. **Detects sensible grouping columns automatically**: any `_id`-style
   column is a candidate; a low-cardinality candidate becomes the primary
   group, a near-unique one becomes a secondary key. If no `_id`-style
   column exists (true for Twitter/X Posts — see below), falls back to the
   lowest-cardinality non-binary categorical column.
4. Runs grouped analysis using whichever keys were detected

A fourth script, `cross_dataset_compare.py`, compares the three datasets'
shared columns and reports data-quality findings. See `CROSS_DATASET.md`.

## Setup

```bash
pip install -r requirements.txt
```

## Getting the data

Download from: **[2024 Facebook Political Ads — Google Drive]** *(https://drive.google.com/file/d/1Jq0fPb-tq76Ee_RtM58fT0_M3o-JDBwe/view)*