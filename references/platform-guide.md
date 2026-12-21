# Platform guide

This guide sets the permission boundary for this Skill. Platform interfaces and rules change; verify the official creator entry and current terms before a new collection campaign.

## Douyin — first personal-test platform

- Use the owner’s official creator dashboard in Edge after the owner personally signs in.
- The owner interaction stops after QR/device verification. Poll visible route and data markers to detect login automatically, then open the known home and data-overview routes without a terminal prompt.
- A data overview is ready only after the core metric sections are present, including total plays, total followers, average watch time, and either recent work rows or the no-work message. Placeholder zero cards shown during loading must never be captured.
- The collector accepts only `douyin.com` and its subdomains for the first test. It reads the page the owner leaves open; it does not discover or replay private APIs.
- Prefer the dashboard’s official report export. A saved page is evidence for a human or model to normalize, not a guaranteed metric parser.
- The official “数据表现_短视频全量指标” export contains one row per reporting day. The collector switches the visible works card to “近30天” and clicks its official “导出数据”; the downloaded workbook is validated and imported automatically. If that control is unavailable or the download fails, the live page offers a local upload of the same official `.xlsx`; never guess a replacement or retry around a challenge. Daily fields are official, while daily followers and leads remain unavailable unless supplied by another export.
- After export, the collector expands the account overview’s visible time scopes and, through “更多作品”, opens official work-detail pages. Each work page exposes “总览”, “流量分析”, “观众分析” and “评论热词”; the collector reads those visible tabs only, including chart data already rendered by the page. The default is the six highest-play works (`--max-work-details 6 --work-selection top`); `--work-selection recent` selects the newest six instead. Every captured section is labelled with its work ID and source URL.
- Traffic-source and audience distributions read from recent work pages are aggregated by plays and labelled as work-level aggregates. They are not renamed into the account-level fan portrait. The account fan portrait remains unavailable below the platform-stated follower threshold (300 in the tested 2026-12 UI).
- The current deterministic parser supports the creator-home snapshot and the data-overview page with the visible labels used on 2026-12-17. It preserves official peer-percentile wording and raises an error when a required field disappears; never silently fill a changed layout from assumed values.
- If a challenge, device verification, access warning, or changing layout appears, stop the collection run.

## Xiaohongshu — deferred

The public `robots.txt` checked on 2026-12-17 disallowed the generic `*` crawler from the site. Do not build an automated public-page collector for this platform. An owner may still provide an official export or an owner-authorized dashboard page for later evaluation, but that integration needs its own permission review and live test.

## WeChat Channels — deferred

The public `robots.txt` checked on 2026-12-17 allowed only a small set of official paths and disallowed the rest. Do not automate the consumer app or WeChat desktop client. A later integration should start from an owner-supplied official export and a separately approved web entry.

## Permit-list rule

The browser collector takes an explicit platform and URL. It validates the host against that platform’s short allow-list before navigating. Adding a domain is a code change and review point. Never broaden the allow-list to make around a login wall.

