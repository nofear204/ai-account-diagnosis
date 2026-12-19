---
name: ai-account-diagnosis
description: Diagnose one social-media account from a labelled demonstration dataset, public metrics supplied by the user, official report exports, or data visible after the owner personally signs in to an official creator dashboard. Use for classroom-ready account diagnosis and action planning; do not use for bulk scraping or bypassing platform access controls.
---

# 观势台

The user-facing product name is **观势台**; the technical Skill id remains `ai-account-diagnosis` so existing installations and `$ai-account-diagnosis` calls keep working.

Turn one account’s permitted data into a concise diagnosis and a projected dashboard. The numbers, evidence, scores, and action plan must stay traceable to their inputs.

## Boundaries

- Work on one account at a time. Never expand a request into bulk collection, competitor scraping, or audience harvesting.
- For dashboard data, the account owner signs in personally. Never request a password or verification code, export cookies, or bypass a login wall, CAPTCHA, rate limit, or access control.
- Collect only data the signed-in user can normally view and is authorized to use. Prefer the platform’s own export. Stop and switch to an export or demonstration dataset when access is blocked.
- Keep public data, authorized dashboard data, benchmark data, estimates, and synthetic demonstration data distinct. Never call a synthetic value “real,” “live,” or “industry data.”
- A benchmark is usable only with its source and date. If no reliable benchmark is supplied, omit the comparison instead of inventing one.
- The current DrissionPage setup is for personal, legal, non-commercial testing. Review its license and obtain the author’s authorization before commercial use; do not treat this Skill as a license grant.

## Choose the Data Mode

Read [references/data-contract.md](references/data-contract.md) before normalizing or editing a dataset.

1. **Synthetic demo** — use `assets/demo/account.json`. This is the default when preparing or rehearsing the classroom reveal.
2. **Public preliminary diagnosis** — use only information the user supplies or pages visible without bypassing a wall. Mark unavailable backend dimensions as unavailable.
3. **Owner-authorized dashboard** — use [references/platform-guide.md](references/platform-guide.md), run `scripts/browser_collect.py`, and stay with the single chosen official dashboard.
4. **Owner-provided export** — read the file locally, map fields into the data contract, and preserve the original file and its date. Ask the user to identify an ambiguous metric rather than guessing.

## Run the Workflow

For a personal-test Douyin account, prefer the automatic owner-authorized entrypoint:

`scripts/run_douyin_flow.py --profile PROFILE --output-dir OUT --timeout 300 --port 8765`

The owner scans and completes platform verification. The entrypoint starts a local-only page server, detects the logged-in creator area by itself, saves the creator home, opens and waits for the fully loaded data overview, switches the works card to “近30天”, clicks its official “导出数据”, waits for the downloaded `数据表现_短视频全量指标.xlsx`, validates the workbook, and imports the daily rows. It then expands every visible official account module it can reach without changing permissions: yesterday / 7-day / 30-day summaries, available live data, and the “更多作品” list. For up to `--max-work-details` recent works (default 30, so all currently visible works are captured; `0` disables), it opens the official work-detail page and captures “总览”, “流量分析”, “观众分析”, and “评论热词”, including traffic-source rows, search keywords, second-level playback metrics, gender, age, region and interest distributions rendered by the dashboard charts. It never calls internal APIs; chart data is read from the chart component already rendered in the authorized page. It runs the deterministic diagnosis, validates it, and renders the report. Never ask the owner to confirm “login is done” or press Enter. Official exports often use `-`, `--`, `—`, `/`, or `N/A` for unavailable cells; all such markers normalize to `null` without changing valid zeroes or units. The account-level fan portrait remains gated at the platform’s stated threshold (300 followers on the tested UI); work-level audience analysis is collected when visible and is labelled as a play-weighted aggregation, not as the account fan portrait. If the export control changes or automatic export truly fails, the live page pauses at “还差一份30天数据”: the owner selects the official `.xlsx` in that page or chooses the basic report without daily data. `--browser` accepts an executable path or the aliases `edge` and `chrome`. The page server stays available for 45 seconds after completion by default, which covers the full scan-result reveal and guided scroll; use `--serve-after-complete 0` to keep it open until Ctrl+C. Monitor process output; after completion, inspect the diagnosis and optionally improve an evidence-bounded narrative and rerender.

For a visible stage demo, use `--demo-delay 2` or `4`. The flow writes `index.html`, `status.json`, and local fonts into the output directory, starts the local page server, and prints its `http://127.0.0.1:.../` address before collection begins. Open that printed address in the Codex browser and let the automation run. The page shows the real progress state, including automatic 30-day export or the in-page upload fallback, and automatically replaces itself with `report/particle-stage.html` when complete — a cinematic 3D-particle overview (rotating golden helix, glass summary cards, the account score) that auto-advances to `report/galaxy-demo.html` after about 8 seconds or on click. The third page is the planet overview: six dimension planets, their scores and guided diagnosis. Its “完整报告” link opens `report/index.html?reveal=1`, which skips a second scan overlay and builds the detailed cockpit in sequence: score first, then verdict, evidence, ranked issues and availability rows. Do not open the final report early when demonstrating the scan.

For the three-act demo with no platform access, run `scripts/demo_full_flow.py --output-dir OUT --port 8773 --scan-seconds 14` (add `--no-browser` when the page is opened by hand). It diagnoses the labelled synthetic dataset, serves the live scan page from a scripted `status.json`, hands over to `report/particle-stage.html?next=galaxy-demo.html&demo=1`, and then to `report/galaxy-demo.html`, the planet overview whose guided tour ends in the verdict card. 重播演示 on that final screen posts to the local server's `/api/demo-restart` route and replays the whole sequence from the scan. The particle stage only changes its destination when `next` is given, so the owner-authorized flow still ends in `report/index.html`.

1. Record the platform, account, date range, intended goal, data mode, and source list. Ask only for details that materially change the diagnosis.
2. Create or validate one normalized account JSON file. For the supported Douyin creator-home and data-overview pair, run `scripts/normalize_douyin.py --home-snapshot HOME --overview-snapshot OVERVIEW --output account.json`. For other pages or exports, map fields into the data contract and preserve the raw evidence separately. Leave missing values `null`; do not replace missing values with zero.
   The default Douyin flow now attempts the official short-video daily export automatically and imports it before diagnosis. `scripts/import_douyin_daily.py --account account.json --export OFFICIAL.xlsx --output account-with-daily.json` remains the direct fallback/debug command. The importer merges the export as `owner_export` provenance and never invents daily followers or leads that the file does not contain.
3. Run `scripts/diagnose.py INPUT --output diagnosis.json`. The script owns all arithmetic, dimension scores, evidence citations, and default recommendations. Official peer percentiles and supplied reference benchmarks always win; only when a real value has no reference does the scorer use a transparent 观势台 heuristic with an explicit `score_method`, rubric, status suffix, and report-level scoring note. Conversion without real lead data may receive a clearly labelled readiness-proxy score, but it does not claim to be a real conversion rate and does not activate real-conversion action templates. Never present heuristic scores as Douyin official or industry data.
4. AI interpretation and per-user setup: DeepSeek is the fixed default. On first use, `run_douyin_flow.py` starts a localhost-only setup page and opens the default browser automatically. The page shows only the fixed `deepseek-chat` model, one DeepSeek API key field, “测试并保存”, and “稍后再说”; it never asks for a provider, base URL, or model name. Running `scripts/configure_llm.py` with no arguments opens the same page. Entering a key sends it only to `https://api.deepseek.com/v1` for a synthetic-demo connection test; after success it is saved under `~/.ai-account-diagnosis/config.json` with current-user Windows DPAPI protection and the page switches to a success state. Skipping or timing out continues with rules-based wording. Never copy this per-user config into the distributable Skill. `--no-setup-page` skips the page for unattended tests, and `--no-setup-browser` prints its URL instead of opening a browser. CLI model flags override environment variables, which override saved configuration; advanced users can still pass `--provider`, `--base-url`, or `--model` to the configuration script. After deterministic scoring, the flow sends a minimized evidence pack (no account handle, cookies, or raw snapshots), validates the returned JSON, retries with validation errors when a number is unsupported, and falls back to deterministic wording if the model remains unavailable or invalid. Sending authorized account evidence to an external provider still requires the owner’s permission. A manual `--narrative narrative.json` takes precedence; otherwise partial reports use scored dimensions and ranked issues instead of claiming that all data is insufficient.
5. Run `scripts/render_report.py diagnosis.json --output out/report`. Open `out/report/index.html` locally and inspect it at the classroom screen size. Do not require a network connection during the presentation.
6. State the data mode beside the verdict. For synthetic or public-only inputs, keep the limitation visible in the report and in the final answer.

Read [references/diagnosis-method.md](references/diagnosis-method.md) when changing scores, weights, issue ranking, or action logic.

## Browser Collection

Install Python 3.11 or newer and a pinned stable DrissionPage release before using the collector. The local source checkout under `DrissionPage/` is for inspection; it is not required at runtime when the package is installed.

`scripts/collect_douyin_pair.py` opens Edge with a dedicated local profile and waits without terminal input for the owner to finish QR login. It then checks visible page markers, opens the official creator home and data overview itself, waits until all core data markers are present, saves both raw snapshots, and invokes `scripts/douyin_export.py` on the same authorized overview page. The exporter selects the visible “近30天” works range and clicks the official export control. After export, the collector safely expands visible time-range controls and opens recent work cards through the dashboard UI, saving each visible tab under `raw/sections/` with its controls, tables, visible text, and rendered chart data. It never exports cookies, calls discovered internal APIs, changes permissions, publishes, deletes, or sends messages. A saved snapshot is raw evidence, not a normalized diagnosis. `scripts/browser_collect.py` remains the manual single-page fallback for other authorized pages.

If the platform shows a challenge, blocks the page, changes layout, or hides the metric, stop. Ask the owner to use the platform’s official export or use the labelled demonstration dataset. Do not add retries intended to evade controls.

## Presentation

Use the dashboard in `assets/dashboard/`. `live-scan.html` is the self-contained live stage screen shown during automation. It also owns the export fallback gate: when `status.json` has `state: needs_export`, the scan pauses against an amber frame and offers the official Excel picker plus a basic-report skip action. `scripts/local_flow_server.py` serves the page, validates uploads locally against the same daily-export schema, and wakes the waiting flow without putting any credentials or data on an external service. On completion the page redirects to `report/particle-stage.html`, the data-driven 3D particle overview (score, top bottleneck, key evidence, next action) that auto-advances to `report/galaxy-demo.html`, the six-planet overview. From that planet page, “完整报告” opens `report/index.html?reveal=1`: the scan overlay stays skipped, the detailed cockpit is revealed through a slower 5-second staged entrance, and a guided tour then scrolls with the content through diagnosis detail, the 30-day evidence ocean, representative-content disclosure, and the ranked actions, settling in about 21 seconds. Each lower section stays hidden while the viewport moves; its heading and panels begin only after that section reaches the top reading area, one after another. Wheel, touch, navigation keys, or any interactive control immediately cancels the guided scroll and leaves the report under user control, while pending lower sections remain scroll-triggered and appear only when the user manually reaches them. The final report's built-in scan remains available from “重播扫描” and restarts the scan, reveal, and guided tour. `?instant=1` is only for screenshots or quick inspection and shows the settled result immediately; `motion=1` disables the guided tour for capture, and `prefers-reduced-motion` bypasses entrance and guided movement. Printing uses the same report content.

When `daily_trend` contains at least seven supplied or synthetic rows, the trend filter becomes a 30-day liquid-ocean replay powered by the locally bundled ECharts and echarts-liquidfill files under `assets/dashboard/vendor/`: the review runs for about 4.2 seconds. Daily plays are blended 55% by their rank across the supplied days and 45% by square-root-expanded log magnitude, mapped to a 16%–100% relative water scale. Every distinct day among the 30 gets a distinct height, so low-play days such as 157, 127, and 99 remain separated while adjacent mid-range totals do not flatten into the same plateau. A lime front wave and mint back wave undulate on 5.2–7.6 second periods, date and exact daily values update together, and a replay button restarts the sequence. The subtitle states that this is a relative water scale with expanded differences rather than a linear value axis. If the vendor scripts are unavailable, fall back to the self-contained SVG line replay with the same slower pacing. If only period summaries exist, keep the static summary chart; never fabricate daily points for a real account.

The required first-view result is: data mode, total score, one headline, three evidence figures, ranked bottlenecks, and the next action. Detailed charts and content evidence follow below.

## Distribution

Distribute only the Skill source and installed assets, never `~/.ai-account-diagnosis/config.json` or API keys. Each recipient runs the Skill once, enters their own DeepSeek API key in the automatically opened local page, and reuses that saved configuration afterward. Without setup, the Skill remains fully usable with deterministic wording, scoring, source tracking, and the visual report. For recipients who do not use Codex, `launcher/build_windows.ps1` builds a self-contained Windows package with `观势台.exe`, an embedded Python runtime, and the app files; the folder or zip contains no user configuration, browser profile, raw snapshots, or generated reports.

## Files

- `scripts/browser_collect.py` — human-assisted, single-account visible-page collection.
- `scripts/collect_douyin_pair.py` — automatic login detection plus home and data-overview capture without a second confirmation step.
- `scripts/douyin_export.py` — switches the authorized overview to the 30-day works range, clicks the official export, validates the downloaded workbook, and records export metadata.
- `scripts/local_flow_server.py` — localhost-only static page server, upload validator, and skip/upload bridge for the live-scan fallback.
- `scripts/demo_full_flow.py` — scripted synthetic scan, particle stage, and planet overview in one replayable classroom demo.
- `scripts/run_douyin_flow.py` — default Douyin entrypoint from QR login through normalized data, diagnosis validation, and rendered report.
- `scripts/normalize_douyin.py` — deterministic field extraction for the supported Douyin home, data-overview, account-period and work-detail snapshots; it merges visible traffic and audience sections, keeps per-work provenance, and fails when required overview labels disappear.
- `scripts/import_douyin_daily.py` — import an official Douyin short-video daily Excel export into `daily_trend`, preserving daily plays, posts, likes, shares, comments and second-level metrics.
- `scripts/diagnose.py` — deterministic scoring, evidence, and action generation.
- `scripts/render_report.py` — build a self-contained local report directory.
- `scripts/validate_report.py` — verify provenance and narrative-number constraints.
- `scripts/generate_narrative.py` — call a configured OpenAI-compatible model for evidence-bounded interpretation, validate numbers/length, and retry once or twice before fallback.
- `scripts/config_store.py` — resolve CLI/environment/saved settings and protect the per-user API key with Windows DPAPI or a mode-0600 fallback.
- `scripts/configure_llm.py` — one-key DeepSeek first-run setup, with advanced non-interactive provider flags, connection test, status display, and config clearing.
- `scripts/setup_web_server.py` — localhost-only setup page server with one-time token protection, DeepSeek test, DPAPI save, skip handling, and timeout.
- `assets/demo/account.json` — complete synthetic demonstration account.
- `assets/demo/narrative.json` — example evidence-bounded classroom narrative.
- `assets/dashboard/` — dependency-free report interface.
- `assets/dashboard/live-scan.html` — live stage display driven by `status.json`, ending in an automatic report redirect.
- `assets/dashboard/particle-stage.html` — the helix diagnosis overview between the scan and the report; `next` names the page it hands over to.
- `assets/dashboard/galaxy-demo.html` — planet-overview report read from `report.json`, with an embedded labelled sample when opened standalone.
- `assets/dashboard/setup.html` — first-run browser page with the fixed DeepSeek model, one API key field, privacy copy, loading/error/success/skip states, and reduced-motion support.
- `assets/dashboard/vendor/` — offline ECharts 5.6.0 and echarts-liquidfill 3.1.0 builds with their Apache-2.0 and MIT license files.
