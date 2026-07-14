# Cross-Dataset Comparison — Milestone B

## Method

`cross_dataset_compare.py` compares the three datasets on their "illuminating"
scored columns (message type, topic, CTA subtype flags). In this run, all
three files use the same naming convention (see README's note on the Ads
file version), so the comparison found column matches directly by exact
name — **27 shared signals** across Ads, Facebook Posts, and Twitter/X Posts.
(The script also normalizes names as a fallback, for robustness against
files that mix prefix/suffix conventions, as Milestone A's Ads file did.)

## Row counts

| Dataset | Rows |
|---|---|
| Facebook Ads | 246,745 |
| Facebook Posts | 19,009 |
| Twitter/X Posts | 27,304 |

## Headline comparisons (rate = fraction of rows flagged 1)

| Signal | Ads | FB Posts | Twitter | Pattern |
|---|---|---|---|---|
| Fundraising CTA | 22.85% | 1.84% | 0.79% | Paid ads solicit donations far more than organic content on either platform |
| CTA (any) | 57.28% | 13.28% | 10.97% | Ads are overwhelmingly action-oriented; organic posts much less so |
| Issue-framed messaging | 38.16% | 46.03% | 50.77% | Organic content leans more issue-based than paid ads |
| COVID topic | 2.49% | 5.24% | 0.76% | FB Posts discuss COVID far more than either Ads or Twitter |
| Attack messaging | 27.19% | 21.67% | 30.76% | Twitter has the highest rate of attack-framed content |
| Scam flag | 7.16% | 2.02% | 1.24% | Ads have notably higher scam-flagged content than organic posts |
| Health topic | 10.92% | 4.87% | 5.57% | Ads discuss health topics roughly 2x as often as organic content |

## Interpretation

The pattern that jumps out: **paid advertising (Ads) is disproportionately
transactional** — CTAs, fundraising asks, and scam-flagged content all
appear at multiplied rates compared to organic Facebook Posts or Twitter.
Organic content, by contrast, skews toward **issue-framed and attack-framed
messaging** — the kind of commentary and political sparring that doesn't
require a "donate now" button. This is a sensible story: ads are bought to
drive an action, organic posts are written to make a point.

The COVID-topic divergence (FB Posts at 5.24% vs. Twitter at 0.76%, nearly
7x apart) is less obviously explained and worth flagging as a genuine open
question rather than force-fitting a narrative — it may reflect who's
posting (curated campaign/political pages vs. arbitrary tweet authors),
timing coverage differences between the two datasets, or something in how
each platform's data was collected/filtered.

## Platform-specific columns (not shared)

- **Facebook Ads only**: `page_id`, `ad_id`, `ad_creation_time`, `bylines`,
  `currency`, `delivery_by_region`, `demographic_distribution`,
  `estimated_audience_size`, `estimated_impressions`, `estimated_spend`,
  `publisher_platforms` — all paid-media targeting/spend fields with no
  organic-post equivalent.
- **Facebook Posts only**: `Facebook_Id`, `post_id`, `Page Category`,
  `Total Interactions`, `Likes`, `Comments`, `Shares`, `Love`, `Wow`, `Haha`,
  `Sad`, `Angry`, `Care`, `Post Views` — native Facebook engagement metrics.
- **Twitter/X Posts only**: `id`, `url`, `source`, `retweetCount`,
  `replyCount`, `likeCount`, `quoteCount`, `viewCount`, `bookmarkCount`,
  `isReply`, `isRetweet`, `isQuote`, `lang` — native Twitter engagement and
  post-type metadata.

This is expected and appropriate: paid ads are measured by spend/audience/
targeting, organic posts by platform-native engagement reactions. There is
no artificial forcing of these into a common schema — the comparison
correctly restricts itself to the columns that are genuinely comparable
(the "illuminating" scored signals) and reports the rest as platform-specific.

## Data quality issues found

- **Facebook Posts has 4 fully-empty columns** (100% null/blank across all
  19,009 rows): `Sponsor Id`, `Sponsor Name`, `Sponsor Category`, and a
  garbled column named
  `illuminating_scored_messageelection_integrity_Truth_illuminating` — this
  last one appears to be two separate column names
  (`illuminating_scored_message` + `election_integrity_Truth_illuminating`,
  both of which exist as clean separate columns in the Ads and Twitter
  files) merged together without a separator during export, and the
  resulting column carries no data at all. This is a genuine upstream data
  quality issue in the Facebook Posts file, not a bug in the analysis
  scripts, and is worth flagging to whoever maintains that dataset.