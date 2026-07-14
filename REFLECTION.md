# Reflection — Milestone B

## How much of your Milestone A code could you reuse without modification?

The core statistical logic (accumulator classes, `describe()`/`groupby()`
calls, the range-dict midpoint parsing) carried over almost entirely intact.
What had to change was everything *around* it: a hardcoded `CSV_PATH`
constant became a `sys.argv` argument; a hardcoded `GROUP_NUMERIC_COLS =
["estimated_audience_size", "impressions", "spend"]` had to become a dynamic
detection step, since Facebook Posts and Twitter don't have those columns
at all. The lesson: the *math* generalizes easily, but every assumption
about *which columns exist* has to be re-derived from the data itself.

## What strategies did you use to make your code dataset-agnostic?

Three heuristics did the real work:
1. **Type inference by sampling**, not by column name — same as Milestone A,
   just applied to whatever columns are present.
2. **Grouping-key detection by column-name pattern + cardinality**, not by
   hardcoded names like `page_id`. A regex matches `_id`-style columns
   (carefully bounded so it doesn't false-match "covid" as containing
   "id" — an actual bug caught during testing), then cardinality separates
   "this is a good grouping key" (page_id: 4,475 groups) from "this is a
   per-row unique identifier" (ad_id: 246,745 groups, one per row).
3. **A fallback for when no id-like column exists at all** — Twitter/X
   Posts has no account-level identifier whatsoever, so the system falls
   back to the lowest-cardinality non-binary categorical column (`lang`,
   12 groups). This was a deliberate two-step fallback: first try
   non-binary columns, then binary ones — an earlier version fell back
   straight to `isReply` (a 2-group True/False flag), which is a valid
   grouping but far less informative than `source` or `lang`.

## For the shared columns across datasets, did the three platforms tell the same story or different ones?

Different stories, and fairly clearly so. Paid ads (Facebook Ads) are
disproportionately CTA-heavy and fundraising-heavy (22.85% fundraising CTA
rate vs. under 2% on either organic platform) — makes sense, since ads are
bought specifically to drive an action. Organic content (Facebook Posts,
Twitter) skews more issue-framed (46–51% vs. 38% for ads) and, on Twitter
specifically, more attack-framed (30.76%, the highest of the three). See
`CROSS_DATASET.md` for the full breakdown, including one genuinely
unexplained divergence (COVID-topic rate 7x higher on Facebook Posts than
Twitter) that I'm not confident enough to attribute to a specific cause.

## If you were handing this system to a colleague analyzing a completely different dataset, what would they need to change? What would just work?

What would just work: the type inference, the missing-value handling, the
range-dict parsing (though that's specific to this dataset family and would
simply never trigger on data without that convention), and the grouping-key
detection heuristic — as long as the new dataset has *some* `_id`-style
column or *some* reasonably-sized categorical column, the system finds it
without help. What they'd need to change: nothing in the code, but they
should sanity-check the auto-detected grouping key before trusting it blindly
— on a truly featureless dataset (all-unique IDs, no categorical columns at
all), the fallback would find nothing meaningful, and the script would
correctly report "no suitable grouping key" rather than silently producing
a poor grouping — but a human should still look at what it did pick and ask
whether it's the right lens for their specific question.

## How has your opinion of pure Python vs. Pandas vs. Polars evolved across three tasks?

By Milestone B the real difference isn't syntax anymore, it's *how much
scaffolding generalization requires in each*. Pandas' `select_dtypes()`,
`.apply()`, and `groupby().agg()` made building the dynamic type/grouping
detection genuinely pleasant. Polars required being more explicit about
schema (`infer_schema_length=0`, then re-casting columns by hand) — more
verbose, but that verbosity is also what caught a real bug during testing
(a `Video Length` duration column like `01:08:20` getting misdetected as a
date, since Polars' stricter schema forced me to look at exactly what type
each column ended up as). Pure Python's accumulator-class approach scaled
to the generalized version without much friction, but the sheer line count
for what `pandas.DataFrame.groupby().agg()` does in one call is the clearest
argument for "use a library" I've encountered across all three milestones.

## Can coding AI tools produce useful code for the generalization problem, or do they tend to produce dataset-specific solutions?

Based on this exercise: the generalization heuristics (id-column regex,
cardinality-based primary/secondary key detection, non-binary-preferring
fallback) needed multiple rounds of testing against real data to get right
— the first version wrongly matched "covid" as an id-column via substring
search, and the first fallback picked a binary `isReply` flag over the much
more informative `source`/`lang` columns. Neither bug would have been
visible without running the code against the actual Twitter dataset and
noticing the output didn't make sense. This reinforces the Milestone A
finding: AI-assisted code needs verification against real data, not just
a syntax check — a "reasonable-looking" heuristic can still misfire in
ways that only show up empirically.