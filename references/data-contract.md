# Account diagnosis data contract

The canonical input is one UTF-8 JSON object. Never put browser cookies, passwords, verification codes, or unrelated personal identifiers in it.

## Top-level shape

```json
{
  "schema_version": 1,
  "account": {},
  "data_quality": {},
  "metrics": {},
  "positioning": {},
  "traffic": {},
  "audience": {},
  "trend": [],
  "daily_trend": [],
  "content_highlights": [],
  "actions": {}
}
```

`assets/demo/account.json` is the executable reference for exact field names.

## Provenance

Every input declares `data_quality.mode` and a visible `data_quality.label`.

| Mode | Meaning | Permitted claim |
|---|---|---|
| `synthetic_demo` | Authored for interface and workflow testing | “合成演示数据” only |
| `public` | Visible to an unauthenticated visitor or supplied by the user | “公开数据初诊” |
| `owner_dashboard` | Visible to the owner in an official creator dashboard | Authorized dashboard data, with collection time |
| `owner_export` | Imported from an official account report | Source file and reporting period |

Each source row records `name`, `type`, `captured_at`, and, when available, `url`. Benchmark rows also record `period` and `method`. An estimate must be marked `estimated: true`.

## Metric shape

Store a measured or supplied value as an object so its provenance can travel with it:

```json
{
  "value": 0.326,
  "unit": "ratio",
  "benchmark": 0.378,
  "top_quartile": 0.445,
  "source": "账号后台周期概览"
}
```

When an official dashboard reports a peer rank instead of a raw benchmark, preserve that rank as `peer_percentile` from `0..100` and state what the platform compared:

```json
{
  "value": 0.032,
  "unit": "ratio",
  "peer_percentile": 3,
  "peer_note": "后台显示：低于 97% 同类作者",
  "source": "抖音创作者中心·数据总览",
  "period": "2026-12-10/2026-12-16"
}
```

Use `peer_percentile` only when the dashboard states the comparison. A phrase such as “低于 97% 同类作者” means a percentile of about 3; do not infer missing raw benchmark values from it.

Rates use `0..1`, not percentages. Counts use integers. Missing data is `null` or an omitted optional block; never use `0` to mean unavailable.

Official Douyin exports can encode unavailable cells as `-`, `--`, `—`, `–`, `/`, `N/A`, or `#N/A`. Importers must normalize these markers to `null`; valid numeric zeroes and unit suffixes such as `万` and `亿` remain unchanged.

`daily_trend` is optional and contains one row per actual reporting day. Required row fields are `date` and `views`. Optional fields include `followers`, `leads`, `posts`, `likes`, `shares`, `comments`, `five_second_completion_rate`, `two_second_bounce_rate`, `cover_click_rate`, and `average_watch_seconds`. The dashboard runs its day-by-day wave replay only when at least seven daily rows are supplied. Its readout shows the daily play count plus followers/leads when present; an official short-video export without those fields falls back to daily likes and comments. Weekly or period summaries must not be expanded into invented daily points. Synthetic demonstration rows must remain under the synthetic data mode.

Owner-dashboard accounts may also contain:

- `account.bio` and `account.period_metrics` for captured yesterday / 7-day / 30-day / live summaries.
- `work_analyses`: one object per captured recent work, with official per-work metrics, traffic sources, search keywords, and work-level audience distributions.
- `audience.aggregated_from_works` and `traffic.aggregated_from_works`: explicit markers showing that an account-level view was computed from recent work pages and weighted by plays; these never claim to be the account-level fan portrait.
- `capture_summary`: counts of captured account sections and work details plus gate/availability flags.

Traffic shares and audience distributions are stored as `0..1`. A work-level aggregation must preserve its method and sampled-work count. Never fill the account fan portrait from work-level charts without keeping the `aggregated_from_works` label and the platform’s stated threshold note.

Required core metrics for a complete diagnosis:

- `views`
- `followers.current` and `followers.start`
- `posts.published` and `posts.target`
- `avg_completion_rate`
- `engagement_rate`
- `profile_visits`
- `homepage_follow_rate`
- `qualified_leads`
- `lead_conversion_rate`

Required evidence for positioning: `core_topic_share`, `bio_clarity_score`, `offer_path_score`, each from `0..1`.

## Comparison rules

A benchmark belongs to a named cohort and date range. Use a peer cohort comparable in platform, industry, account scale, and reporting period. If the cohort is unknown, keep the absolute metric and skip the benchmark score.

## Public-only inputs

Public data can populate `account`, public counts, follower growth where the platform exposes it, posting cadence, and public content engagement. It usually cannot populate impressions, completion, profile visits, qualified leads, sales conversion, traffic-source share, or detailed audience demographics. Keep those fields unavailable.

