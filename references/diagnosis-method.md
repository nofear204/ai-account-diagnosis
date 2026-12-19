# Diagnosis method

`scripts/diagnose.py` is deterministic. AI writing does not change the numbers or weights.

## Dimensions

Each dimension receives a score from 0 to 100 and a weight. The weighted sum is rounded for display.

| Dimension | Weight | Inputs |
|---|---:|---|
| 内容表现 `content` | 25 | completion, engagement, publishing consistency |
| 增长效率 `growth` | 20 | follower growth, profile-to-follow conversion, active-fan share |
| 流量结构 `traffic` | 15 | search share, returning-viewer share, recommendation share |
| 受众匹配 `audience` | 15 | core-interest share, intent fit, age-core match |
| 定位清晰 `positioning` | 10 | core-topic share, bio clarity, offer-path clarity |
| 转化效率 `conversion` | 15 | lead conversion, lead target attainment |

## Normalization

For a rate with a comparison cohort, the benchmark maps to 80 points and the top-quartile value maps to 100. A value below the benchmark scales down proportionally. Counts with an explicit target use the same principle.

When an official dashboard directly reports a peer percentile, use that `0..100` value as the component score and retain the platform’s original wording in `peer_note`. Do not convert a percentile into an invented raw benchmark.

## Heuristic fallback

When a real, owner-authorized value exists but no peer percentile or benchmark was supplied, the deterministic scorer may use a clearly labelled 观势台 heuristic. A heuristic never replaces an available official percentile or reference benchmark. Each heuristic component stores `score_method` and an explicit rubric in `reference`; dimensions describe whether they are official/reference, heuristic, hybrid, or proxy.

Current heuristic targets:

- Search traffic: 15% = 100; returning/fan-playback proxy: 25% = 100; recommendation traffic: 45%–72% healthy, with a penalty above 72% for channel dependence.
- Audience: highest interest share 40% = 100, largest age share 45% = 100, and interest-to-positioning keyword overlap 50% = 100.
- Positioning: title focus 50% = 100; bio clarity and offer-path rubrics 80% = 100.
- Conversion proxy: when actual consultation/lead data is absent, score `60% offer-path + 40% bio-clarity` as “转化承接准备度（代理）”. The dimension is labelled 代理, the report says it is not a real conversion rate, and real-conversion action templates stay disabled.

Heuristic scores make no claim to be Douyin percentiles or industry benchmarks. Any report or total containing them sets `includes_heuristic`, retains a visible scoring note, and uses wording that distinguishes heuristic dimensions from official/reference scoring.

Status bands:

- 80–100: 领先
- 70–79: 健康
- 60–69: 待优化
- 0–59: 风险

When a dimension lacks a required input or comparison, do not assign a numeric score and keep the missing dimension visible. A partial total is shown only when scored dimensions cover at least 50% of the total weight. Below that threshold, subdimensions may still have scores and issues, but the headline score is withheld instead of presenting a misleading number.

## Issues and evidence

Rank scored dimensions from lowest to highest. The lowest score becomes the primary bottleneck. A dimension below 60 is `P0`; below 70 is `P1`; below 80 is `P2`. Each issue must cite at least one input metric and show the benchmark only when its source exists.

The narrative may explain causality and prioritize action. It may not introduce a new number, customer claim, benchmark, or certainty unsupported by the evidence.

When the total score is withheld because comparable weight is below 50%, scored dimensions and ranked issues still drive the default title, summary, bottleneck explanation, and watchouts. The report must describe how many dimensions are scored and must not replace available evidence with a generic “insufficient data” headline.

Automatic AI narrative generation is an optional evidence-constrained layer. It sends a minimized diagnosis pack to an explicitly configured OpenAI-compatible endpoint, validates JSON structure and every numeric token against the deterministic report, retries with the validation errors when needed, and never changes scores or actions. A failed provider call falls back to the deterministic narrative without aborting report generation.

## Action plan

Actions are generated in the same order as the ranked bottlenecks. Each move has:

- an imperative title;
- the evidence that triggered it;
- what to change;
- a measurable check for the next reporting period.

The seven-day plan is a sequence of small edits, publishing and review tasks. It is a recommendation, not proof of guaranteed growth.

The consultation-entry template is enabled only when the conversion dimension has a score and a positive lead target is supplied. When conversion is missing or the target is empty, the seven-day plan becomes an evidence-based experiment: define a baseline, change one variable, preserve controls, record available metrics, name data gaps, run a second small test, and compare the same reporting period. Missing conversion data must not silently turn “consultation” into the default goal. If a scored conversion dimension has no target, its action is explicitly labeled as a hypothesis.

Growth recommendations must not invent a service or offer. If a high-growth account has no supplied offer, the action asks the owner to confirm the real service before aligning the profile and pinned content, and checks follower/profile metrics rather than unmeasured consultations.

