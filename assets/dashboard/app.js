(() => {
  "use strict";

  const report = window.REPORT_DATA;
  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));
  const SVG_NS = "http://www.w3.org/2000/svg";

  const state = {
    selectedDimension: null,
    contentSort: { key: "qualified_leads", direction: "desc" },
    scanFrame: 0,
    scanTimers: [],
    revealPending: false,
    guidedToken: 0,
    guidedTimers: [],
    guidedWaiters: [],
    guidedScrollFrame: 0,
    guidedScrollResolve: null,
    guidedActive: false,
    guidedInterruptHandler: null,
    guidedObserver: null,
    guidedRevealed: new Set()
  };

  function h(tag, className = "", text) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (text !== undefined && text !== null) element.textContent = String(text);
    return element;
  }

  function s(tag, attributes = {}, text) {
    const element = document.createElementNS(SVG_NS, tag);
    Object.entries(attributes).forEach(([key, value]) => {
      if (value !== undefined && value !== null) element.setAttribute(key, String(value));
    });
    if (text !== undefined && text !== null) element.textContent = String(text);
    return element;
  }

  function clear(element) {
    while (element.firstChild) element.removeChild(element.firstChild);
  }

  function setText(id, value) {
    const element = document.getElementById(id);
    if (element) element.textContent = value === undefined || value === null ? "—" : String(value);
  }

  function numberValue(value) {
    return typeof value === "number" && Number.isFinite(value) ? value : null;
  }

  function formatInteger(value) {
    return numberValue(value) === null ? "未提供" : new Intl.NumberFormat("zh-CN").format(value);
  }

  function formatCompact(value) {
    if (numberValue(value) === null) return "未提供";
    if (Math.abs(value) >= 100000000) return `${(value / 100000000).toFixed(2).replace(/\.?0+$/, "")}亿`;
    if (Math.abs(value) >= 10000) return `${(value / 10000).toFixed(2).replace(/\.?0+$/, "")}万`;
    return formatInteger(value);
  }

  function formatPercent(value) {
    return numberValue(value) === null ? "未提供" : `${(value * 100).toFixed(1)}%`;
  }

  function formatDate(value, withTime = false) {
    if (!value) return "日期未提供";
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return String(value);
    const base = new Intl.DateTimeFormat("zh-CN", {
      year: "numeric",
      month: "2-digit",
      day: "2-digit"
    }).format(date);
    if (!withTime) return base.replace(/\//g, ".");
    const time = new Intl.DateTimeFormat("zh-CN", {
      hour: "2-digit",
      minute: "2-digit",
      hour12: false
    }).format(date);
    return `${base.replace(/\//g, ".")} · ${time}`;
  }

  function toneColor(tone) {
    return {
      risk: "#ff7867",
      watch: "#ffd166",
      near: "#ffd166",
      good: "#ccff4d",
      leader: "#ccff4d",
      healthy: "#77e6d4",
      critical: "#ff7867"
    }[tone] || "#77e6d4";
  }

  function addChildren(parent, children) {
    children.filter(Boolean).forEach((child) => parent.appendChild(child));
  }

  function renderHeadline(value) {
    const element = $("#headline");
    clear(element);
    const text = String(value || "诊断结论");
    const highlights = [
      ["完整观看", "opportunity"],
      ["更新和留存", "risk"],
      ["没有被接住", "risk"],
      ["稳定交付", "risk"],
      ["下一步承接", "opportunity"],
      ["咨询转化", "risk"],
      ["新增关注", "opportunity"]
    ];
    const match = highlights.find(([phrase]) => text.includes(phrase));
    if (!match) {
      element.textContent = text;
      return;
    }
    const [phrase, tone] = match;
    const index = text.indexOf(phrase);
    element.appendChild(document.createTextNode(text.slice(0, index)));
    const emphasis = h("span", "verdict-keyword", phrase);
    emphasis.dataset.tone = tone;
    element.appendChild(emphasis);
    element.appendChild(document.createTextNode(text.slice(index + phrase.length)));
  }

  function renderMetadata() {
    const { meta, account, score, evidence, headline, executive_summary } = report;
    const samplePrefix = meta.data_mode === "synthetic_demo" ? "SAMPLE · " : "";
    const banner = $("#dataBanner");
    banner.dataset.mode = meta.data_mode || "unspecified";
    setText("dataLabel", meta.data_label);
    setText("dataDetail", meta.data_detail);
    setText("platformChip", meta.platform);
    setText("avatarMark", account.avatar_mark || "账");
    setText("accountName", account.name || "未命名账号");
    setText("accountHandle", account.handle ? `@ ${account.handle}` : "未提供账号标识");
    setText("periodChip", `${formatDate(meta.period_start)} — ${formatDate(meta.period_end)}`);
    setText("reportId", meta.report_id || "REPORT");
    setText("generatedAt", formatDate(meta.generated_at, true));
    const scoreLabel = $(".section-folio span:first-child");
    if (scoreLabel) scoreLabel.textContent = meta.data_mode === "synthetic_demo" ? "综合信号 · SAMPLE" : "综合信号";
    renderHeadline(headline);
    if (report.meta.partial) setText("evidence-heading", "目前能确认的信号");
    setText("executiveSummary", `${samplePrefix}${executive_summary || ""}`);
    setText("narrativeAuthor", `解读来源 · ${report.narrative_author || "规则引擎"}`);
    const sampleStamp = $("#sampleStamp");
    const isSample = meta.data_mode === "synthetic_demo";
    sampleStamp.hidden = !isSample;
    sampleStamp.textContent = isSample ? meta.data_label : "";
    const scoredCount = report.dimensions.filter((dimension) => dimension.score !== null).length;
    if (score.total === null && scoredCount > 0) {
      setText("scoreLabel", "可评分维度");
      setText("scoreTotal", `${scoredCount}/6`);
      setText("scoreOutOf", "基于现有数据");
      setText("scoreGrade", "现有数据诊断");
      setText("scoreDelta", "未计算综合总分");
      setText("partialNote", `当前优先展示 ${scoredCount} 个已取得数据的维度；暂缺维度不参与评分，也不会用零代替。`);
    } else {
      setText("scoreLabel", "账号健康分");
      setText("scoreTotal", score.total === null ? "--" : Math.round(score.total));
      setText("scoreOutOf", "/ 100");
      setText("scoreGrade", score.grade);
      setText(
        "scoreDelta",
        score.delta === null
          ? "没有上期分数"
          : `较上期 ${score.delta >= 0 ? "+" : ""}${score.delta}`
      );
      setText("partialNote", meta.partial_note);
    }
    setText("bottleneckExplanation", report.bottleneck_explanation);
    document.title = `${meta.product_name} · ${account.name}`;

    const strip = $("#evidenceStrip");
    clear(strip);
    const visibleEvidence = evidence.filter((item) => item.tone !== "missing" && item.value !== "未提供");
    strip.style.setProperty("--evidence-count", Math.max(visibleEvidence.length, 1));
    if (!visibleEvidence.length) {
      strip.appendChild(h("div", "evidence-item evidence-item--empty", "当前没有可展示的核心数值"));
    }
    visibleEvidence.forEach((item) => {
      const block = h("div", "evidence-item");
      block.dataset.tone = item.tone || "near";
      addChildren(block, [
        h("strong", "", item.value),
        h("span", "", item.label),
        h("small", "", `${samplePrefix}${item.detail}`)
      ]);
      strip.appendChild(block);
    });
  }

  function renderScoreOrbit() {
    const labels = $("#orbitLabels");
    const ticks = $("#orbitTicks");
    clear(labels);
    clear(ticks);
    const dimensions = report.dimensions.filter((dimension) => dimension.score !== null);
    if (!dimensions.length) return;
    dimensions.forEach((dimension, index) => {
      const angle = -Math.PI / 2 + (index * Math.PI * 2) / dimensions.length;
      const tickX = 180 + Math.cos(angle) * 154;
      const tickY = 180 + Math.sin(angle) * 154;
      ticks.appendChild(s("circle", { cx: tickX, cy: tickY, r: 4, class: "orbit-tick" }));

      const radiusPercent = 48.5;
      const label = h("span", "orbit-label");
      label.style.left = `${50 + Math.cos(angle) * radiusPercent}%`;
      label.style.top = `${50 + Math.sin(angle) * radiusPercent}%`;
      label.appendChild(document.createTextNode(dimension.name.replace("效率", "").replace("结构", "").replace("清晰", "").replace("表现", "").replace("匹配", "")));
      const score = h("b", "", dimension.score === null ? "—" : dimension.score);
      label.appendChild(score);
      labels.appendChild(label);
    });
  }

  function polarPoint(centerX, centerY, radius, angle) {
    return [centerX + Math.cos(angle) * radius, centerY + Math.sin(angle) * radius];
  }

  function polygonPoints(values, centerX, centerY, radius) {
    return values.map((value, index) => {
      const angle = -Math.PI / 2 + (index * Math.PI * 2) / values.length;
      const safe = Math.max(0, Math.min(100, value));
      return polarPoint(centerX, centerY, radius * (safe / 100), angle).join(",");
    }).join(" ");
  }

  function renderRadar() {
    const root = $("#radarChart");
    const dimensions = report.dimensions;
    const scoredDimensions = dimensions.filter((item) => item.score !== null);
    const hasCompleteRadar = scoredDimensions.length === dimensions.length;
    const title = $("#radarTitle");
    const legend = $("#radarLegend");
    const partial = $("#radarPartial");
    clear(root);

    if (!hasCompleteRadar) {
      root.className = "radar-wrap radar-wrap--bars";
      title.textContent = "当前可评分维度";
      legend.hidden = true;
      partial.hidden = true;
      partial.textContent = "";
      const list = h("div", "available-bars");
      if (!scoredDimensions.length) {
        list.appendChild(h("div", "chart-empty", "当前没有足够数据形成维度分数。"));
      }
      scoredDimensions.forEach((dimension) => {
        const row = h("article", "available-dimension");
        row.style.setProperty("--score", dimension.score);
        row.dataset.status = dimension.status;
        const head = h("div", "available-dimension__head");
        addChildren(head, [
          h("strong", "", dimension.name),
          h("span", "", dimension.status_label),
          h("b", "", dimension.score)
        ]);
        const track = h("div", "available-dimension__track");
        track.appendChild(h("span"));
        row.appendChild(head);
        row.appendChild(track);
        row.appendChild(h("p", "", dimension.summary));
        list.appendChild(row);
      });
      root.appendChild(list);
      return;
    }

    root.className = "radar-wrap";
    title.textContent = "账号能力轮廓";
    legend.hidden = false;
    partial.hidden = true;
    const width = 460;
    const height = 370;
    const cx = width / 2;
    const cy = 183;
    const radius = 122;
    const svg = s("svg", { viewBox: `0 0 ${width} ${height}`, role: "presentation" });

    [20, 40, 60, 80, 100].forEach((ring) => {
      svg.appendChild(s("polygon", {
        points: polygonPoints(dimensions.map(() => ring), cx, cy, radius),
        class: "radar-grid"
      }));
    });

    dimensions.forEach((dimension, index) => {
      const angle = -Math.PI / 2 + (index * Math.PI * 2) / dimensions.length;
      const [x, y] = polarPoint(cx, cy, radius, angle);
      svg.appendChild(s("line", { x1: cx, y1: cy, x2: x, y2: y, class: "radar-axis" }));
    });

    svg.appendChild(s("polygon", {
      points: polygonPoints(dimensions.map(() => 80), cx, cy, radius),
      class: "radar-reference"
    }));

    svg.appendChild(s("polygon", {
      points: polygonPoints(dimensions.map((item) => item.score), cx, cy, radius),
      class: "radar-area"
    }));

    dimensions.forEach((dimension, index) => {
      const angle = -Math.PI / 2 + (index * Math.PI * 2) / dimensions.length;
      if (dimension.score !== null) {
        const [px, py] = polarPoint(cx, cy, radius * ((dimension.score || 0) / 100), angle);
        svg.appendChild(s("circle", { cx: px, cy: py, r: 5, class: "radar-point" }));
      }

      const [lx, ly] = polarPoint(cx, cy, radius + 42, angle);
      const cos = Math.cos(angle);
      const sin = Math.sin(angle);
      const anchor = cos > 0.25 ? "start" : cos < -0.25 ? "end" : "middle";
      const labelDy = sin > 0.55 ? -28 : sin < -0.55 ? -10 : 0;
      svg.appendChild(s("text", {
        x: lx,
        y: ly + labelDy,
        "text-anchor": anchor,
        class: "radar-label"
      }, dimension.name));
      svg.appendChild(s("text", {
        x: lx,
        y: ly + labelDy + 17,
        "text-anchor": anchor,
        class: "radar-value"
      }, dimension.score === null ? "—" : String(dimension.score)));
    });
    root.appendChild(svg);
  }

  function renderDimensionStrip() {
    const strip = $("#dimensionStrip");
    clear(strip);
    const dimensions = report.dimensions.filter((dimension) => dimension.score !== null);
    strip.style.setProperty("--dimension-count", Math.max(dimensions.length, 1));
    strip.style.setProperty("--dimension-tablet-count", Math.max(Math.min(dimensions.length, 3), 1));
    strip.style.setProperty("--dimension-mobile-count", Math.max(Math.min(dimensions.length, 2), 1));
    dimensions.forEach((dimension) => {
      const button = h("button", "dimension-button");
      button.type = "button";
      button.dataset.dimension = dimension.id;
      button.dataset.status = dimension.status;
      button.setAttribute("aria-pressed", String(state.selectedDimension === dimension.id));
      addChildren(button, [
        h("span", "dimension-button__name", dimension.name),
        h("span", "dimension-button__score", dimension.score === null ? "—" : dimension.score),
        h("span", "dimension-button__status", dimension.status_label)
      ]);
      button.addEventListener("click", () => selectDimension(dimension.id));
      strip.appendChild(button);
    });
  }

  function selectDimension(id) {
    state.selectedDimension = id;
    $$(".dimension-button").forEach((button) => {
      const active = button.dataset.dimension === id;
      button.classList.toggle("is-active", active);
      button.setAttribute("aria-pressed", String(active));
    });
    renderDimensionDetail();
  }

  function renderDimensionDetail() {
    const dimension = report.dimensions.find((item) => item.id === state.selectedDimension) || report.dimensions[0];
    if (!dimension) return;
    setText("detailStatus", dimension.status_label);
    setText("detailName", dimension.name);
    setText("detailScore", dimension.score === null ? "—" : dimension.score);
    setText("detailSummary", dimension.summary);
    const list = $("#componentList");
    clear(list);
    dimension.components.forEach((component) => {
      const row = h("div", "component-row");
      row.dataset.tone = component.tone;
      row.style.setProperty("--score", component.score === null ? 0 : component.score);
      const name = h("div", "component-row__name");
      addChildren(name, [
        h("strong", "", component.name),
        h("small", "", component.source || "")
      ]);
      const track = h("div", "component-track");
      const fill = h("span");
      fill.setAttribute("aria-hidden", "true");
      track.appendChild(fill);
      const value = h("div", "component-row__value");
      addChildren(value, [
        h("strong", "", component.display),
        h("small", "", component.reference || "")
      ]);
      addChildren(row, [name, track, value]);
      list.appendChild(row);
    });
  }

  function renderIssues() {
    const list = $("#issueList");
    clear(list);
    const samplePrefix = report.meta.data_mode === "synthetic_demo" ? "SAMPLE · " : "";
    const issueHeading = $("#issue-heading");
    if (!(report.issues || []).length) {
      if (issueHeading) issueHeading.textContent = "目前先补齐数据";
      const empty = h("li", "issue-empty");
      empty.appendChild(h("strong", "", "暂时排不出优先级"));
      empty.appendChild(h("p", "", "先补齐统计周期、内容指标和经营目标，再生成可执行的瓶颈排序。"));
      list.appendChild(empty);
      return;
    }
    const countLabel = report.issues.length >= 3 ? "三" : report.issues.length === 2 ? "两" : "一";
    if (issueHeading) issueHeading.textContent = `当前先动这${countLabel}处`;
    (report.issues || []).forEach((issue, index) => {
      const item = h("li", "issue-item");
      const rank = h("span", "issue-rank", String(index + 1).padStart(2, "0"));
      const body = h("div");
      const top = h("div", "issue-topline");
      const priority = h("span", "priority-chip", issue.priority);
      priority.dataset.priority = issue.priority;
      const score = h("span", "issue-score", issue.score === null ? "数据缺失" : `${issue.score} 分`);
      addChildren(top, [priority, score]);
      addChildren(body, [
        top,
        h("h3", "", issue.title),
        h("p", "", issue.because),
        h("strong", "", `${samplePrefix}${issue.evidence}`)
      ]);
      addChildren(item, [rank, body]);
      list.appendChild(item);
    });
  }

  function smoothPath(points) {
    if (!points.length) return "";
    if (points.length === 1) return `M ${points[0][0]} ${points[0][1]}`;
    let path = `M ${points[0][0]} ${points[0][1]}`;
    for (let index = 0; index < points.length - 1; index += 1) {
      const current = points[index];
      const next = points[index + 1];
      const previous = points[index - 1] || current;
      const after = points[index + 2] || next;
      const cp1x = current[0] + (next[0] - previous[0]) / 6;
      const cp1y = current[1] + (next[1] - previous[1]) / 6;
      const cp2x = next[0] - (after[0] - current[0]) / 6;
      const cp2y = next[1] - (after[1] - current[1]) / 6;
      path += ` C ${cp1x} ${cp1y}, ${cp2x} ${cp2y}, ${next[0]} ${next[1]}`;
    }
    return path;
  }

  function renderDailyBars(rows) {
    const root = $("#trendChart");
    const secondary = $("#trendSecondary");
    clear(root);
    clear(secondary);
    root.classList.remove("is-daily-wave", "is-liquid-wave");
    root.classList.add("is-daily-bars");
    secondary.className = "trend-secondary daily-bars-meta";

    const stage = h("div", "daily-bars-stage");
    stage.setAttribute("role", "img");
    stage.setAttribute("aria-label", "30天逐日播放量矩形柱图");
    root.appendChild(stage);

    const values = rows.map((row) => Math.max(0, row.views));
    const uniqueValues = [...new Set(values)].sort((left, right) => left - right);
    const minValue = uniqueValues[0];
    const maxValue = uniqueValues.at(-1);
    const logMin = Math.log1p(minValue);
    const logMax = Math.log1p(maxValue);
    const logRange = logMax - logMin;
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const motionAudit = document.body.classList.contains("motion-audit");
    const instantMode = new URLSearchParams(window.location.search).get("instant") === "1";
    const settled = reducedMotion || motionAudit || instantMode;
    // Blend day rank with log magnitude so all 30 days remain visually distinct.
    const levelFor = (row) => {
      if (uniqueValues.length <= 1) return 0.58;
      const rankRelative = uniqueValues.indexOf(row.views) / (uniqueValues.length - 1);
      const logRelative = logRange > 0.000001
        ? (Math.log1p(Math.max(0, row.views)) - logMin) / logRange
        : 0.5;
      const relative = 0.55 * rankRelative + 0.45 * Math.sqrt(Math.max(0, logRelative));
      return Math.max(0.16, Math.min(1, 0.16 + 0.84 * relative));
    };
    const barData = (visibleThrough) => rows.map((row, index) => ({
      value: index <= visibleThrough ? levelFor(row) : 0,
      itemStyle: {
        color: index === visibleThrough ? "#ccff4d" : "rgba(119, 230, 212, 0.58)",
        borderRadius: 0
      }
    }));
    const dateLabels = rows.map((row) => formatDate(row.date).slice(5));
    const chart = window.echarts.init(stage, null, { renderer: "canvas" });
    chart.setOption({
      backgroundColor: "transparent",
      animationDuration: 0,
      animationDurationUpdate: settled ? 0 : 140,
      animationEasingUpdate: "cubicOut",
      grid: { left: 18, right: 18, top: 14, bottom: 34, containLabel: false },
      xAxis: {
        type: "category",
        data: dateLabels,
        axisLine: { lineStyle: { color: "rgba(245, 245, 245, 0.16)" } },
        axisTick: { show: false },
        axisLabel: {
          color: "#858585",
          fontFamily: "Barlow Condensed",
          fontSize: 11,
          interval: (index) => index === 0 || index === rows.length - 1 || index === Math.floor(rows.length / 2)
        },
        splitLine: { show: false }
      },
      yAxis: { type: "value", min: 0, max: 1, show: false },
      series: [{
        id: "dailyBars",
        type: "bar",
        barWidth: "62%",
        barCategoryGap: "18%",
        data: barData(settled ? rows.length - 1 : 0),
        itemStyle: { borderRadius: 0 },
        animationDuration: 0,
        animationDurationUpdate: settled ? 0 : 140,
        animationEasingUpdate: "cubicOut",
        label: { show: false },
        emphasis: { disabled: true }
      }]
    });

    setText("trendTitle", "30天矩形柱");
    setText("trendSubtitle", "按30天相对柱高放大差异 · 逐日生长");
    setText("trendCalloutLabel", "最近一天播放");
    setText("trendLastViews", formatInteger(rows.at(-1).views));

    const readout = h("div", "daily-bars-readout");
    const dateBlock = h("div", "daily-bars-date");
    const dateValue = h("strong", "", formatDate(rows[0].date));
    const dayCounter = h("small", "", `DAY 01 / ${rows.length}`);
    addChildren(dateBlock, [h("span", "", "回放日期"), dateValue, dayCounter]);
    const hasDailyFollowers = rows.some((row) => numberValue(row.followers) !== null);
    const hasDailyLeads = rows.some((row) => numberValue(row.leads) !== null);
    const secondaryKey = hasDailyFollowers ? "followers" : "likes";
    const secondaryLabel = hasDailyFollowers ? "新增关注" : "点赞";
    const secondaryPrefix = hasDailyFollowers ? "+" : "";
    const tertiaryKey = hasDailyLeads ? "leads" : "comments";
    const tertiaryLabel = hasDailyLeads ? "有效咨询" : "评论";
    const dailyValue = (value, prefix = "") => (
      numberValue(value) === null ? "未提供" : `${prefix}${formatInteger(value)}`
    );
    const statBlocks = [
      ["当日播放", h("strong", "", dailyValue(rows[0].views))],
      [secondaryLabel, h("strong", "", dailyValue(rows[0][secondaryKey], secondaryPrefix))],
      [tertiaryLabel, h("strong", "", dailyValue(rows[0][tertiaryKey]))]
    ];
    readout.appendChild(dateBlock);
    statBlocks.forEach(([label, value]) => {
      const block = h("div", "daily-bars-stat");
      block.appendChild(h("span", "", label));
      block.appendChild(value);
      readout.appendChild(block);
    });

    const controls = h("div", "daily-bars-controls");
    const progressTrack = h("div", "daily-bars-progress");
    const progressFill = h("span");
    progressTrack.appendChild(progressFill);
    const replay = h("button", "button button--outline daily-bars-replay", "重播 30 天");
    replay.type = "button";
    addChildren(controls, [progressTrack, replay]);
    addChildren(secondary, [readout, controls]);

    let currentDay = -1;
    let animationFrame = 0;
    function updateReadout(index) {
      if (index === currentDay) return;
      currentDay = index;
      const row = rows[index];
      dateValue.textContent = formatDate(row.date);
      dayCounter.textContent = `DAY ${String(index + 1).padStart(2, "0")} / ${rows.length}`;
      statBlocks[0][1].textContent = dailyValue(row.views);
      statBlocks[1][1].textContent = dailyValue(row[secondaryKey], secondaryPrefix);
      statBlocks[2][1].textContent = dailyValue(row[tertiaryKey]);
      chart.setOption({ series: [{ id: "dailyBars", data: barData(index) }] });
    }

    function finish() {
      window.cancelAnimationFrame(animationFrame);
      currentDay = -1;
      updateReadout(rows.length - 1);
      progressFill.style.transform = "scaleX(1)";
      replay.disabled = false;
    }

    function start() {
      window.cancelAnimationFrame(animationFrame);
      try {
        chart.getZr().animation.start();
      } catch (error) {
        // Resize and rendering remain functional if the renderer pauses animations.
      }
      if (reducedMotion) {
        finish();
        return;
      }
      replay.disabled = true;
      currentDay = -1;
      updateReadout(0);
      progressFill.style.transform = "scaleX(0)";
      const startedAt = performance.now();
      const duration = 4200;
      const tick = (now) => {
        const progress = Math.min(1, (now - startedAt) / duration);
        const index = Math.min(rows.length - 1, Math.floor(progress * rows.length));
        updateReadout(index);
        progressFill.style.transform = `scaleX(${progress})`;
        if (progress < 1) {
          animationFrame = window.requestAnimationFrame(tick);
        } else {
          finish();
        }
      };
      animationFrame = window.requestAnimationFrame(tick);
    }

    replay.addEventListener("click", start);
    if ("ResizeObserver" in window) {
      const resizeObserver = new ResizeObserver(() => chart.resize());
      resizeObserver.observe(stage);
    } else {
      window.addEventListener("resize", () => chart.resize());
    }

    if (settled) {
      finish();
      return;
    }

    let played = false;
    if ("IntersectionObserver" in window) {
      const observer = new IntersectionObserver((entries) => {
        const visible = entries.some((entry) => entry.isIntersecting);
        try {
          if (visible) chart.getZr().animation.start();
          else chart.getZr().animation.stop();
        } catch (error) {
          // The chart remains usable with its current frame.
        }
        if (visible && !played) {
          played = true;
          start();
        }
      }, { threshold: 0.3 });
      observer.observe(stage);
    } else {
      start();
    }
  }

  function renderDailyWave(rows) {
    const root = $("#trendChart");
    const secondary = $("#trendSecondary");
    clear(root);
    clear(secondary);
    root.classList.add("is-daily-wave");
    secondary.className = "trend-secondary daily-wave-meta";

    const width = 760;
    const height = 290;
    const margins = { left: 48, right: 20, top: 28, bottom: 38 };
    const plotWidth = width - margins.left - margins.right;
    const plotHeight = height - margins.top - margins.bottom;
    const maxValue = Math.max(...rows.map((row) => row.views));
    const yMax = Math.ceil((maxValue * 1.08) / 10000) * 10000;
    const xFor = (index) => margins.left + (index * plotWidth) / (rows.length - 1);
    const yFor = (value) => margins.top + plotHeight - (value / yMax) * plotHeight;
    const points = rows.map((row, index) => [xFor(index), yFor(row.views)]);
    const linePath = smoothPath(points);
    const baseline = margins.top + plotHeight;
    const areaPath = `${linePath} L ${points.at(-1)[0]} ${baseline} L ${points[0][0]} ${baseline} Z`;
    const clipId = "dailyWaveClip";
    const fillId = "dailyWaveFill";
    const svg = s("svg", {
      viewBox: `0 0 ${width} ${height}`,
      role: "img",
      "aria-label": "30天逐日播放量波浪趋势"
    });
    const defs = s("defs");
    const clipPath = s("clipPath", { id: clipId });
    const clipRect = s("rect", { x: margins.left - 8, y: 0, width: 0, height });
    clipPath.appendChild(clipRect);
    const gradient = s("linearGradient", { id: fillId, x1: "0", y1: "0", x2: "0", y2: "1" });
    gradient.appendChild(s("stop", { offset: "0%", "stop-color": "#ccff4d", "stop-opacity": "0.24" }));
    gradient.appendChild(s("stop", { offset: "100%", "stop-color": "#ccff4d", "stop-opacity": "0" }));
    defs.appendChild(clipPath);
    defs.appendChild(gradient);
    svg.appendChild(defs);

    [0, 0.5, 1].forEach((ratio) => {
      const y = baseline - plotHeight * ratio;
      svg.appendChild(s("line", {
        x1: margins.left,
        y1: y,
        x2: width - margins.right,
        y2: y,
        class: "chart-grid-line"
      }));
      svg.appendChild(s("text", {
        x: margins.left - 9,
        y: y + 4,
        "text-anchor": "end",
        class: "chart-axis-label"
      }, ratio === 0 ? "0" : formatCompact(yMax * ratio)));
    });

    [0, 14, 29].forEach((index) => {
      svg.appendChild(s("text", {
        x: xFor(index),
        y: height - 8,
        "text-anchor": index === 0 ? "start" : index === rows.length - 1 ? "end" : "middle",
        class: "chart-axis-label"
      }, formatDate(rows[index].date).slice(5)));
    });

    svg.appendChild(s("path", {
      d: areaPath,
      class: "daily-wave-area",
      "clip-path": `url(#${clipId})`
    }));
    const line = s("path", { d: linePath, class: "daily-wave-line" });
    svg.appendChild(line);

    const pointGroup = s("g", { class: "daily-wave-points" });
    const pointNodes = points.map(([x, y]) => {
      const point = s("circle", { cx: x, cy: y, r: 4.5, class: "daily-wave-point" });
      pointGroup.appendChild(point);
      return point;
    });
    svg.appendChild(pointGroup);

    const cursor = s("line", {
      x1: points[0][0],
      y1: margins.top - 8,
      x2: points[0][0],
      y2: baseline,
      class: "daily-wave-cursor"
    });
    const cursorDot = s("circle", {
      cx: points[0][0],
      cy: points[0][1],
      r: 6,
      class: "daily-wave-cursor-dot"
    });
    svg.appendChild(cursor);
    svg.appendChild(cursorDot);
    root.appendChild(svg);

    setText("trendTitle", "30天增长波形");
    setText("trendSubtitle", "逐日回放 · 每天一个真实数据点");
    setText("trendCalloutLabel", "最近一天播放");
    setText("trendLastViews", formatInteger(rows.at(-1).views));

    const readout = h("div", "daily-wave-readout");
    const dateBlock = h("div", "daily-wave-date");
    const dateValue = h("strong", "", formatDate(rows[0].date));
    const dayCounter = h("small", "", `DAY 01 / ${rows.length}`);
    addChildren(dateBlock, [h("span", "", "回放日期"), dateValue, dayCounter]);
    const hasDailyFollowers = rows.some((row) => numberValue(row.followers) !== null);
    const hasDailyLeads = rows.some((row) => numberValue(row.leads) !== null);
    const secondaryKey = hasDailyFollowers ? "followers" : "likes";
    const secondaryLabel = hasDailyFollowers ? "新增关注" : "点赞";
    const secondaryPrefix = hasDailyFollowers ? "+" : "";
    const tertiaryKey = hasDailyLeads ? "leads" : "comments";
    const tertiaryLabel = hasDailyLeads ? "有效咨询" : "评论";
    const dailyValue = (value, prefix = "") => (
      numberValue(value) === null ? "未提供" : `${prefix}${formatInteger(value)}`
    );
    const statBlocks = [
      ["当日播放", h("strong", "", dailyValue(rows[0].views))],
      [secondaryLabel, h("strong", "", dailyValue(rows[0][secondaryKey], secondaryPrefix))],
      [tertiaryLabel, h("strong", "", dailyValue(rows[0][tertiaryKey]))]
    ];
    readout.appendChild(dateBlock);
    statBlocks.forEach(([label, value]) => {
      const block = h("div", "daily-wave-stat");
      block.appendChild(h("span", "", label));
      block.appendChild(value);
      readout.appendChild(block);
    });

    const controls = h("div", "daily-wave-controls");
    const progressTrack = h("div", "daily-wave-progress");
    const progressFill = h("span");
    progressTrack.appendChild(progressFill);
    const replay = h("button", "button button--outline daily-wave-replay", "重播 30 天");
    replay.type = "button";
    addChildren(controls, [progressTrack, replay]);
    addChildren(secondary, [readout, controls]);

    let animationFrame = 0;
    let currentDay = -1;
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    function updateReadout(index) {
      if (index === currentDay) return;
      currentDay = index;
      const row = rows[index];
      dateValue.textContent = formatDate(row.date);
      dayCounter.textContent = `DAY ${String(index + 1).padStart(2, "0")} / ${rows.length}`;
      statBlocks[0][1].textContent = dailyValue(row.views);
      statBlocks[1][1].textContent = dailyValue(row[secondaryKey], secondaryPrefix);
      statBlocks[2][1].textContent = dailyValue(row[tertiaryKey]);
    }

    function setFrame(progress) {
      const clamped = Math.max(0, Math.min(1, progress));
      const index = Math.min(rows.length - 1, Math.floor(clamped * rows.length));
      const position = clamped * (rows.length - 1);
      const leftIndex = Math.min(rows.length - 2, Math.floor(position));
      const fraction = position - leftIndex;
      const x = points[leftIndex][0] + (points[leftIndex + 1][0] - points[leftIndex][0]) * fraction;
      const y = points[leftIndex][1] + (points[leftIndex + 1][1] - points[leftIndex][1]) * fraction;
      line.style.strokeDashoffset = String(lineLength * (1 - clamped));
      clipRect.setAttribute("width", String(Math.max(0, x - (margins.left - 8))));
      pointNodes.forEach((point, pointIndex) => point.classList.toggle("is-visible", pointIndex <= index));
      cursor.setAttribute("x1", x);
      cursor.setAttribute("x2", x);
      cursorDot.setAttribute("cx", x);
      cursorDot.setAttribute("cy", y);
      progressFill.style.transform = `scaleX(${clamped})`;
      cursor.classList.toggle("is-complete", clamped >= 1);
      cursorDot.classList.toggle("is-complete", clamped >= 1);
      updateReadout(index);
    }

    const lineLength = line.getTotalLength();
    line.style.strokeDasharray = `${lineLength} ${lineLength}`;
    line.style.strokeDashoffset = String(lineLength);
    setFrame(0);

    function start() {
      window.cancelAnimationFrame(animationFrame);
      if (reducedMotion) {
        setFrame(1);
        replay.disabled = false;
        return;
      }
      replay.disabled = true;
      currentDay = -1;
      setFrame(0);
      const startedAt = performance.now();
      const duration = 4200;
      const tick = (now) => {
        const progress = Math.min(1, (now - startedAt) / duration);
        setFrame(progress);
        if (progress < 1) {
          animationFrame = window.requestAnimationFrame(tick);
        } else {
          replay.disabled = false;
        }
      };
      animationFrame = window.requestAnimationFrame(tick);
    }

    replay.addEventListener("click", start);
    if (document.body.classList.contains("motion-audit")) {
      setFrame(0);
      replay.disabled = false;
      return;
    }
    if (reducedMotion || !("IntersectionObserver" in window)) {
      setFrame(reducedMotion ? 1 : 0);
      if (!reducedMotion) start();
      return;
    }
    let played = false;
    const observer = new IntersectionObserver((entries) => {
      if (!played && entries.some((entry) => entry.isIntersecting)) {
        played = true;
        observer.disconnect();
        start();
      }
    }, { threshold: 0.35 });
    observer.observe(root);
  }

  function renderTrend() {
    const root = $("#trendChart");
    clear(root);
    const dailyRows = (report.daily_trend || []).filter(
      (row) => numberValue(row.views) !== null && row.date
    );
    if (dailyRows.length >= 7) {
      if (window.echarts) {
        try {
          renderDailyBars(dailyRows);
          return;
        } catch (error) {
          root.classList.remove("is-daily-bars");
        }
      }
      root.appendChild(h("p", "panel-note", "图表组件未加载，暂时无法显示30天矩形柱。"));
      return;
    }
    root.classList.remove("is-daily-wave", "is-liquid-wave", "is-daily-bars");
    $("#trendSecondary").className = "trend-secondary";
    const rows = (report.trend || []).filter((row) => numberValue(row.views) !== null);
    if (!rows.length) {
      root.appendChild(h("p", "panel-note", "趋势数据未提供，当前不绘制走势。"));
      return;
    }
    const width = 720;
    const height = 260;
    const margins = { left: 50, right: 20, top: 25, bottom: 35 };
    const plotWidth = width - margins.left - margins.right;
    const plotHeight = height - margins.top - margins.bottom;
    const maxValue = Math.max(...rows.map((row) => row.views));
    const yMax = Math.ceil((maxValue * 1.12) / 50000) * 50000;
    const xFor = (index) => margins.left + (rows.length === 1 ? plotWidth / 2 : (index * plotWidth) / (rows.length - 1));
    const yFor = (value) => margins.top + plotHeight - (value / yMax) * plotHeight;
    const points = rows.map((row, index) => [xFor(index), yFor(row.views)]);
    const linePath = smoothPath(points);
    const areaPath = `${linePath} L ${points[points.length - 1][0]} ${margins.top + plotHeight} L ${points[0][0]} ${margins.top + plotHeight} Z`;
    const svg = s("svg", { viewBox: `0 0 ${width} ${height}`, role: "presentation" });
    const countNames = { 2: "两", 3: "三", 4: "四", 5: "五", 6: "六" };
    setText("trendTitle", rows.length === 6 ? "六周信号走势" : `${countNames[rows.length] || rows.length}期信号走势`);
    setText("trendSubtitle", rows.length === 6 ? "六周播放量" : "周期播放量");

    [0, 0.5, 1].forEach((ratio) => {
      const y = margins.top + plotHeight - plotHeight * ratio;
      svg.appendChild(s("line", {
        x1: margins.left,
        y1: y,
        x2: width - margins.right,
        y2: y,
        class: "chart-grid-line"
      }));
      svg.appendChild(s("text", {
        x: margins.left - 9,
        y: y + 4,
        "text-anchor": "end",
        class: "chart-axis-label"
      }, ratio === 0 ? "0" : formatCompact(yMax * ratio)));
    });

    svg.appendChild(s("path", { d: areaPath, class: "chart-area" }));
    svg.appendChild(s("path", { d: linePath, class: "chart-line" }));
    rows.forEach((row, index) => {
      const [x, y] = points[index];
      svg.appendChild(s("circle", { cx: x, cy: y, r: 5, class: "chart-point" }));
      svg.appendChild(s("text", {
        x,
        y: y - 13,
        "text-anchor": index === 0 ? "start" : index === rows.length - 1 ? "end" : "middle",
        class: "chart-value"
      }, formatCompact(row.views)));
      svg.appendChild(s("text", {
        x,
        y: height - 8,
        "text-anchor": "middle",
        class: "chart-axis-label"
      }, row.week || `W${index + 1}`));
    });
    root.appendChild(svg);
    setText("trendLastViews", formatCompact(rows[rows.length - 1].views));
    setText("trendCalloutLabel", "最近一周播放");

    const secondary = $("#trendSecondary");
    clear(secondary);
    rows.forEach((row) => {
      const week = h("div", "trend-week");
      addChildren(week, [
        h("strong", "", numberValue(row.followers) === null ? "—" : `+${formatInteger(row.followers)}`),
        h("span", "", "新增关注"),
        h("small", "", `${numberValue(row.leads) === null ? "—" : formatInteger(row.leads)} 条咨询`)
      ]);
      secondary.appendChild(week);
    });
  }

  function renderFunnel() {
    const root = $("#funnelChart");
    clear(root);
    const widths = [100, 84, 68, 52];
    (report.funnel || []).forEach((step, index) => {
      const block = h("div", "funnel-step");
      block.style.setProperty("--width", `${widths[index] || 48}%`);
      const main = h("div", "funnel-step__main");
      addChildren(main, [h("strong", "", step.label), h("span", "", step.display)]);
      const rate = h("span", "funnel-step__rate");
      if (index === 0) {
        rate.textContent = "统计起点 · 100%";
      } else {
        rate.append("从上一环节 ");
        rate.appendChild(h("b", "", step.step_rate || "—"));
      }
      addChildren(block, [main, rate]);
      root.appendChild(block);
    });
    setText("funnelNote", report.funnel_note);
  }

  function createDonut(root, items, options) {
    clear(root);
    const values = items.filter((item) => numberValue(item.share) !== null);
    const total = values.reduce((sum, item) => sum + item.share, 0) || 1;
    const size = options.size || 160;
    const radius = size * 0.36;
    const stroke = size * 0.1;
    const center = size / 2;
    const circumference = 2 * Math.PI * radius;
    const svg = s("svg", { viewBox: `0 0 ${size} ${size}`, role: "presentation" });
    svg.appendChild(s("circle", {
      cx: center,
      cy: center,
      r: radius,
      class: "donut-track",
      "stroke-width": stroke
    }));
    let offset = 0;
    values.forEach((item, index) => {
      const fraction = item.share / total;
      const segment = s("circle", {
        cx: center,
        cy: center,
        r: radius,
        class: "donut-segment",
        stroke: options.colors[index % options.colors.length],
        "stroke-width": stroke,
        "stroke-dasharray": `${fraction * circumference} ${circumference}`,
        "stroke-dashoffset": -offset,
        transform: `rotate(-90 ${center} ${center})`
      });
      svg.appendChild(segment);
      offset += fraction * circumference;
    });
    if (options.centerValue) {
      svg.appendChild(s("text", {
        x: center,
        y: center + 2,
        "text-anchor": "middle",
        class: "donut-center-value"
      }, options.centerValue));
      svg.appendChild(s("text", {
        x: center,
        y: center + 18,
        "text-anchor": "middle",
        class: "donut-center-label"
      }, options.centerLabel || ""));
    }
    root.appendChild(svg);
  }

  function renderTraffic() {
    const traffic = report.traffic || {};
    const items = (traffic.sources || []).filter((item) => numberValue(item.share) !== null);
    const layout = $(".traffic-layout");
    if (!items.length) {
      layout.classList.add("is-empty");
      const donut = $("#trafficDonut");
      clear(donut);
      donut.appendChild(h("div", "chart-empty", "当前页面没有提供流量来源结构。"));
      clear($("#trafficSources"));
      setText("trafficNote", traffic.note || "流量来源数据未提供。");
      return;
    }
    layout.classList.remove("is-empty");
    const colors = ["#ccff4d", "#77e6d4", "#ffd166", "#ff7867", "#777777"];
    const strongest = items.slice().sort((a, b) => b.share - a.share)[0];
    createDonut($("#trafficDonut"), items, {
      colors,
      centerValue: strongest ? formatPercent(strongest.share) : "—",
      centerLabel: strongest ? strongest.label : "来源未提供"
    });
    const list = $("#trafficSources");
    clear(list);
    items.forEach((item, index) => {
      const row = h("div", "source-item");
      row.style.setProperty("--color", colors[index % colors.length]);
      const dot = h("i");
      dot.setAttribute("aria-hidden", "true");
      addChildren(row, [dot, h("span", "", item.label), h("strong", "", formatPercent(item.share))]);
      list.appendChild(row);
    });
    setText("trafficNote", traffic.note || "流量来源数据未提供完整说明。");
  }

  function renderAudience() {
    const audience = report.audience || {};
    const ages = (audience.ages || []).filter((item) => numberValue(item.share) !== null);
    const interests = audience.interests || [];
    const declaredIntents = audience.intents || [];
    const regions = (audience.regions || []).filter((item) => numberValue(item.share) !== null);
    const genders = (audience.genders || []).filter((item) => numberValue(item.share) !== null);
    const intents = declaredIntents.length
      ? declaredIntents
      : [
          ...regions.slice(0, 6),
          ...genders.map((item) => ({ label: `性别 · ${item.label}`, share: item.share }))
        ];
    const contextHeading = $("#audienceContextHeading");
    if (contextHeading) {
      contextHeading.textContent = declaredIntents.length
        ? "观众意向"
        : (regions.length || genders.length ? "地域与性别" : "观众意向");
    }
    if (!ages.length && !interests.length && !intents.length) {
      const layout = $(".audience-layout");
      clear(layout);
      layout.appendChild(h("div", "audience-empty", audience.note || "当前数据不足以生成受众画像。"));
      return;
    }
    const ageRoot = $("#ageChart");
    clear(ageRoot);
    const colors = ["#ccff4d", "#77e6d4", "#ffd166", "#777777"];
    const donutHost = h("div");
    createDonut(donutHost, ages, { size: 112, colors });
    const legend = h("div", "age-legend");
    ages.forEach((item, index) => {
      const row = h("div", "age-row");
      row.style.setProperty("--share", item.share);
      const track = h("div", "mini-track");
      const fill = h("i");
      fill.style.background = colors[index % colors.length];
      track.appendChild(fill);
      addChildren(row, [h("span", "", item.label), track, h("strong", "", formatPercent(item.share))]);
      legend.appendChild(row);
    });
    addChildren(ageRoot, [donutHost, legend]);

    const interestRoot = $("#interestList");
    clear(interestRoot);
    interests.forEach((item) => {
      const row = h("div", `interest-row${item.aligned ? " is-aligned" : ""}`);
      row.style.setProperty("--share", item.share || 0);
      const track = h("div", "mini-track");
      track.appendChild(h("i"));
      addChildren(row, [h("span", "", item.label), track, h("strong", "", formatPercent(item.share))]);
      interestRoot.appendChild(row);
    });

    const intentRoot = $("#intentList");
    clear(intentRoot);
    intents.forEach((item) => {
      const row = h("div", "intent-item");
      addChildren(row, [h("span", "", item.label), h("strong", "", formatPercent(item.share))]);
      intentRoot.appendChild(row);
    });
  }

  function renderBenchmarks() {
    const preferred = [
      "平均完播率",
      "互动率",
      "主页关注转化",
      "搜索流量占比",
      "核心兴趣占比",
      "咨询转化率"
    ];
    const all = report.benchmarks || [];
    const picked = preferred.map((name) => all.find((item) => item.label === name)).filter(Boolean);
    all.forEach((item) => {
      if (picked.length < 6 && !picked.includes(item)) picked.push(item);
    });
    const root = $("#benchmarkList");
    clear(root);
    if (!picked.length) {
      root.appendChild(h("div", "chart-empty", report.benchmark_empty_note || "当前页面没有提供可还原的原始基准值，因此不生成数值对标。"));
      return;
    }
    picked.slice(0, 6).forEach((item) => {
      const row = h("div", "benchmark-row");
      row.dataset.tone = item.tone || "near";
      row.style.setProperty("--score", item.score || 0);
      const name = h("div", "benchmark-row__name");
      addChildren(name, [h("strong", "", item.label), h("small", "", item.dimension)]);
      const track = h("div", "benchmark-track");
      track.appendChild(h("span"));
      const numbers = h("div", "benchmark-row__numbers");
      addChildren(numbers, [h("strong", "", item.value), h("small", "", item.reference)]);
      addChildren(row, [name, track, numbers]);
      root.appendChild(row);
    });
    setText("benchmarkLabel", report.benchmark_label || "参考对照");
  }

  function renderContentTable() {
    const body = $("#contentTableBody");
    clear(body);
    const { key, direction } = state.contentSort;
    const rows = (report.content_highlights || []).slice().sort((a, b) => {
      const left = a[key];
      const right = b[key];
      if (left === right) return 0;
      const comparison = left > right ? 1 : -1;
      return direction === "asc" ? comparison : -comparison;
    });
    rows.forEach((row) => {
      const tr = h("tr");
      const titleCell = h("td");
      const title = h("div", "content-title");
      addChildren(title, [
        h("strong", "", row.title),
        h("span", "", `${row.format || "内容"} · ${row.topic || "未标注"} · ${formatDate(row.published_at)}`)
      ]);
      titleCell.appendChild(title);

      const dateCell = h("td", "", formatDate(row.published_at));
      const viewsCell = h("td", "table-number", formatCompact(row.views));
      const completionCell = h("td", "table-number", formatPercent(row.completion_rate));
      const followCell = h("td", "table-number", formatInteger(row.new_followers));
      const leadsCell = h("td", "table-number table-number--signal", formatInteger(row.qualified_leads));
      const signalCell = h("td");
      const signal = h("span", "content-signal", row.signal || "待判断");
      signal.dataset.signal = row.signal || "";
      signalCell.appendChild(signal);
      addChildren(tr, [titleCell, dateCell, viewsCell, completionCell, followCell, leadsCell, signalCell]);
      body.appendChild(tr);
    });

    $$(".content-table th button").forEach((button) => {
      const active = button.dataset.sort === key;
      button.classList.toggle("is-active", active);
      button.setAttribute("aria-pressed", String(active));
      const header = button.closest("th");
      if (header) {
        header.setAttribute("aria-sort", active ? (direction === "asc" ? "ascending" : "descending") : "none");
      }
    });
  }

  function bindContentSorting() {
    $$(".content-table th button").forEach((button) => {
      button.addEventListener("click", () => {
        const key = button.dataset.sort;
        if (state.contentSort.key === key) {
          state.contentSort.direction = state.contentSort.direction === "desc" ? "asc" : "desc";
        } else {
          state.contentSort = { key, direction: "desc" };
        }
        renderContentTable();
      });
    });
  }

  function setupEvidenceTabs() {
    const tabs = $$(".evidence-tab");
    const grid = $("#analyticsGrid");
    const panels = $$("[data-evidence-panel]", grid);
    if (!tabs.length || !grid) return;
    grid.classList.toggle("is-complete", !report.meta.partial);

    const trendRows = (report.trend || []).filter((row) => numberValue(row.views) !== null);
    const dailyTrendRows = (report.daily_trend || []).filter((row) => numberValue(row.views) !== null);
    const usesDailyTrend = dailyTrendRows.length >= 7;
    const trafficItems = ((report.traffic || {}).sources || []).filter((item) => numberValue(item.share) !== null);
    const funnelHasValue = (report.funnel || []).some((item) => numberValue(item.value) !== null);
    const audience = report.audience || {};
    const audienceCount = ["ages", "interests", "intents"].reduce(
      (sum, key) => sum + (Array.isArray(audience[key]) ? audience[key].length : 0),
      0
    );
    const benchmarkCount = (report.benchmarks || []).length;
    const availability = {
      trend: usesDailyTrend || trendRows.length > 0,
      flow: funnelHasValue || trafficItems.length > 0,
      audience: audienceCount > 0,
      benchmark: benchmarkCount > 0
    };
    grid.classList.toggle("flow-single", availability.flow && trafficItems.length === 0);
    const labels = {
      trend: usesDailyTrend ? `${dailyTrendRows.length}天` : trendRows.length ? `${trendRows.length}期` : "缺数据",
      flow: trafficItems.length ? `${trafficItems.length}类` : funnelHasValue ? "转化" : "缺数据",
      audience: audienceCount ? `${audienceCount}项` : "缺数据",
      benchmark: benchmarkCount ? `${benchmarkCount}项` : "缺数据"
    };

    tabs.forEach((tab) => {
      const name = tab.dataset.evidenceTab;
      const label = $("span", tab);
      const count = $("small", tab);
      if (count) count.textContent = labels[name] || "—";
      tab.disabled = !availability[name];
      tab.hidden = !availability[name];
      if (name === "flow" && !trafficItems.length && funnelHasValue) {
        if (label) label.textContent = "转化漏斗";
        if (count) count.hidden = true;
      }
      const panelGroup = panels.filter((panel) => panel.dataset.evidencePanel === name);
      panelGroup.forEach((panel) => {
        panel.setAttribute("role", "tabpanel");
      });
    });

    function activate(name, moveFocus = false) {
      if (!availability[name]) return;
      grid.dataset.active = name;
      tabs.forEach((tab) => {
        const active = tab.dataset.evidenceTab === name;
        tab.classList.toggle("is-active", active);
        tab.setAttribute("aria-selected", String(active));
        tab.tabIndex = active ? 0 : -1;
        if (moveFocus && active) tab.focus();
      });
      panels.forEach((panel) => {
        panel.setAttribute("aria-hidden", String(panel.dataset.evidencePanel !== name));
      });
    }

    tabs.forEach((tab, index) => {
      tab.addEventListener("click", () => activate(tab.dataset.evidenceTab));
      tab.addEventListener("keydown", (event) => {
        if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
        event.preventDefault();
        const ordered = tabs.filter((item) => !item.disabled && !item.hidden);
        if (!ordered.length) return;
        let next = ordered.findIndex((item) => item === tab);
        if (event.key === "Home") next = 0;
        else if (event.key === "End") next = ordered.length - 1;
        else next = (next + (event.key === "ArrowRight" ? 1 : -1) + ordered.length) % ordered.length;
        activate(ordered[next].dataset.evidenceTab, true);
      });
    });

    const firstAvailable = tabs.find((tab) => availability[tab.dataset.evidenceTab]);
    if (firstAvailable) activate(firstAvailable.dataset.evidenceTab);
  }

  function renderActions() {
    const actions = report.actions || {};
    const root = $("#priorityMoves");
    clear(root);
    const moves = actions.priority_moves || [];
    root.classList.toggle("is-partial", moves.length > 0 && moves.length < 3);
    const firstDimension = moves[0] ? moves[0].dimension : "";
    setText(
      "weekPlanHeading",
      firstDimension === "conversion"
        ? "先改入口，再看转化"
        : firstDimension === "growth" || firstDimension === "content"
          ? "先恢复更新，再看留存"
          : "按优先级完成七天动作"
    );
    if (!(actions.priority_moves || []).length) {
      const empty = h("article", "priority-move priority-move--empty");
      empty.appendChild(h("h3", "", "先补齐数据，再决定改哪里"));
      empty.appendChild(h("p", "", "没有可评分维度时，不生成看似具体的优先动作。可以先按下面的七天节奏整理数据，再重新诊断。"));
      root.appendChild(empty);
    }
    (actions.priority_moves || []).forEach((move) => {
      const block = h("article", "priority-move");
      const top = h("div", "priority-move__top");
      addChildren(top, [
        h("span", "priority-move__rank", String(move.rank).padStart(2, "0")),
        h("span", "priority-move__impact", move.impact)
      ]);
      const change = h("div", "priority-move__block");
      addChildren(change, [h("span", "", "具体动作"), h("p", "", move.change)]);
      const check = h("div", "priority-move__block");
      addChildren(check, [h("span", "", "7 天检查"), h("p", "", move.check)]);
      addChildren(block, [
        top,
        h("h3", "", move.title),
        h("p", "priority-move__evidence", move.evidence),
        change,
        check
      ]);
      root.appendChild(block);
    });
    setText("actions-heading", actions.headline || "下一步怎么做");
    renderWeekPlan();
  }

  function renderBentoInsights() {
    const root = $("#bentoInsights");
    clear(root);
    if (report.meta.partial) return;
    const scored = (report.dimensions || []).filter((dimension) => dimension.score !== null);
    const strongest = scored.slice().sort((a, b) => b.score - a.score)[0];
    const issue = (report.issues || [])[0];
    const move = (report.actions || {}).priority_moves?.[0];
    if (!issue || !strongest || !move) return;

    const lead = h("article", "bento-tile bento-tile--wide");
    lead.dataset.tone = "risk";
    addChildren(lead, [
      h("span", "bento-tile__label", "最大短板"),
      h("strong", "bento-tile__value", issue.score === null ? "—" : issue.score),
      h("h3", "", issue.title),
      h("p", "", issue.evidence)
    ]);

    const strength = h("article", "bento-tile");
    addChildren(strength, [
      h("span", "bento-tile__label", "最强信号"),
      h("strong", "bento-tile__value", strongest.score),
      h("h3", "", strongest.name),
      h("p", "", strongest.summary)
    ]);

    const action = h("article", "bento-tile bento-tile--action");
    addChildren(action, [
      h("span", "bento-tile__label", "先做这件事"),
      h("h3", "", move.title),
      h("p", "", move.evidence)
    ]);
    addChildren(root, [lead, strength, action]);
  }

  function progressKey() {
    return `ai-account-diagnosis:${report.meta.report_id || "report"}`;
  }

  function loadProgress() {
    try {
      const raw = window.localStorage.getItem(progressKey());
      const parsed = raw ? JSON.parse(raw) : [];
      return new Set(Array.isArray(parsed) ? parsed : []);
    } catch (error) {
      return new Set();
    }
  }

  function saveProgress(progress) {
    try {
      window.localStorage.setItem(progressKey(), JSON.stringify(Array.from(progress)));
    } catch (error) {
      // The report still works without local persistence.
    }
  }

  function updateCompletion(progress) {
    const total = (report.actions.days || []).length || 7;
    const count = progress.size;
    setText("completionCount", count);
    const bar = $("#completionBar");
    bar.style.width = `${total ? (count / total) * 100 : 0}%`;
  }

  function renderWeekPlan() {
    const root = $("#weekPlan");
    clear(root);
    const progress = loadProgress();
    (report.actions.days || []).forEach((item) => {
      const day = h("article", `week-day${progress.has(item.day) ? " is-done" : ""}`);
      const top = h("div", "week-day__top");
      const check = h("button", "day-check");
      check.type = "button";
      check.setAttribute("aria-label", `${progress.has(item.day) ? "取消完成" : "标记完成"} ${item.day}：${item.title}`);
      check.setAttribute("aria-pressed", String(progress.has(item.day)));
      const checkSvg = s("svg", { viewBox: "0 0 24 24", "aria-hidden": "true" });
      checkSvg.appendChild(s("path", { d: "m5 12.5 4.2 4.2L19 7" }));
      check.appendChild(checkSvg);
      check.addEventListener("click", () => {
        if (progress.has(item.day)) progress.delete(item.day);
        else progress.add(item.day);
        saveProgress(progress);
        renderWeekPlan();
      });
      addChildren(top, [h("span", "week-day__day", item.day), check]);
      addChildren(day, [top, h("h4", "", item.title), h("p", "", item.task)]);
      root.appendChild(day);
    });
    updateCompletion(progress);
  }

  function renderWatchouts() {
    const list = $("#watchouts");
    clear(list);
    (report.watchouts || []).forEach((item) => list.appendChild(h("li", "", item)));
  }

  function renderSources() {
    const root = $("#sourceList");
    clear(root);
    const typeLabels = {
      synthetic: "合成演示数据",
      synthetic_benchmark: "合成参考基准",
      owner_dashboard: "号主授权后台",
      owner_export: "官方导出文件",
      public: "前台公开数据",
      estimate: "估算值"
    };
    (report.sources || []).forEach((source) => {
      const card = h("div", "source-card");
      addChildren(card, [
        h("strong", "", source.name || "未命名来源"),
        h("span", "", `${typeLabels[source.type] || source.type || "来源类型未标注"} · ${formatDate(source.captured_at, true)}`)
      ]);
      root.appendChild(card);
    });
    setText("footerDisclaimer", report.meta.data_detail);
  }

  function renderReport() {
    state.selectedDimension = (report.issues && report.issues[0] && report.issues[0].id) || report.dimensions[0].id;
    renderMetadata();
    renderScoreOrbit();
    renderIssues();
    renderDimensionStrip();
    renderDimensionDetail();
    renderRadar();
    renderTrend();
    renderFunnel();
    renderTraffic();
    renderAudience();
    renderBenchmarks();
    renderBentoInsights();
    renderContentTable();
    renderActions();
    renderWatchouts();
    renderSources();
  }

  function stopScanTimers() {
    state.scanTimers.forEach((timer) => window.clearTimeout(timer));
    state.scanTimers = [];
    if (state.scanFrame) window.cancelAnimationFrame(state.scanFrame);
    state.scanFrame = 0;
  }

  function animateNumberText(element, delay, duration) {
    if (!element) return;
    const original = element.textContent || "";
    const match = original.match(/^(\D*?)([\d,]+(?:\.\d+)?)(.*)$/);
    if (!match) return;
    const prefix = match[1];
    const rawNumber = match[2];
    const suffix = match[3];
    const target = Number(rawNumber.replace(/,/g, ""));
    const decimals = rawNumber.includes(".") ? rawNumber.split(".")[1].length : 0;
    const grouped = rawNumber.includes(",");
    const startedAt = performance.now() + delay;
    const tick = (now) => {
      const progress = Math.max(0, Math.min(1, (now - startedAt) / duration));
      const eased = 1 - Math.pow(1 - progress, 3);
      const value = target * eased;
      const text = decimals
        ? value.toFixed(decimals)
        : grouped
          ? Math.round(value).toLocaleString("en-US")
          : String(Math.round(value));
      element.textContent = `${prefix}${text}${suffix}`;
      if (progress < 1) window.requestAnimationFrame(tick);
      else element.textContent = original;
    };
    window.requestAnimationFrame(tick);
  }

  function runRevealSequence() {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    animateNumberText($("#scoreTotal"), 650, 1550);
    $$("#evidenceStrip .evidence-item strong").forEach((element, index) => {
      animateNumberText(element, 2250 + index * 150, 1000);
    });
    if (document.body.classList.contains("is-guided-tour")) runGuidedTour();
  }

  const GUIDED_GROUPS = [
    {
      key: "diagnosis",
      anchor: "#diagnosis",
      selectors: ["#diagnosis .section-heading", "#diagnosis .diagnosis-lab__grid > .panel"]
    },
    {
      key: "evidence",
      anchor: "#evidence",
      selectors: ["#evidence .section-heading", "#evidenceTabs", "#analyticsGrid"]
    },
    {
      key: "content",
      anchor: "#content",
      selectors: ["#content .section-heading", "#content .content-disclosure"]
    },
    {
      key: "actions",
      anchor: "#actions",
      selectors: [
        "#actions .action-heading",
        "#priorityMoves .priority-move",
        "#weekPlanDetails",
        "#actions .watchout-rail"
      ]
    }
  ];

  function prepareGuidedTour() {
    GUIDED_GROUPS.flatMap((group) => group.selectors).forEach((selector) => {
      $$(selector).forEach((element) => element.classList.add("guided-reveal"));
    });
  }

  function guideWait(duration, token) {
    return new Promise((resolve) => {
      if (token !== state.guidedToken) {
        resolve(false);
        return;
      }
      const waiter = { timer: 0, resolve };
      waiter.timer = window.setTimeout(() => {
        state.guidedWaiters = state.guidedWaiters.filter((item) => item !== waiter);
        resolve(token === state.guidedToken);
      }, duration);
      state.guidedWaiters.push(waiter);
    });
  }

  function guideScrollTo(selector, token, duration = 1100) {
    return new Promise((resolve) => {
      const target = $(selector);
      if (!target || token !== state.guidedToken) {
        resolve(false);
        return;
      }
      if (state.guidedScrollFrame) window.cancelAnimationFrame(state.guidedScrollFrame);
      const header = $(".topbar");
      const stickyOffset = Math.min(176, Math.max(112, (header ? header.getBoundingClientRect().height : 118) + 22));
      const maximum = Math.max(0, document.documentElement.scrollHeight - window.innerHeight);
      const destination = Math.max(0, Math.min(maximum, window.scrollY + target.getBoundingClientRect().top - stickyOffset));
      const origin = window.scrollY;
      const delta = destination - origin;
      const startedAt = performance.now();
      state.guidedScrollResolve = resolve;
      const step = (now) => {
        if (token !== state.guidedToken) {
          state.guidedScrollFrame = 0;
          state.guidedScrollResolve = null;
          resolve(false);
          return;
        }
        const progress = Math.max(0, Math.min(1, (now - startedAt) / duration));
        const eased = progress < 0.5
          ? 4 * progress * progress * progress
          : 1 - Math.pow(-2 * progress + 2, 3) / 2;
        window.scrollTo(0, origin + delta * eased);
        if (progress < 1) {
          state.guidedScrollFrame = window.requestAnimationFrame(step);
        } else {
          state.guidedScrollFrame = 0;
          state.guidedScrollResolve = null;
          resolve(true);
        }
      };
      state.guidedScrollFrame = window.requestAnimationFrame(step);
    });
  }

  function revealGuidedGroup(groupKey, token, initialDelay = 120, stagger = 170) {
    if (token !== state.guidedToken || state.guidedRevealed.has(groupKey)) return;
    const group = GUIDED_GROUPS.find((item) => item.key === groupKey);
    if (!group) return;
    state.guidedRevealed.add(groupKey);
    const elements = group.selectors.flatMap((selector) => $$(selector));
    elements.forEach((element, index) => {
      element.style.animationDelay = `${initialDelay + index * stagger}ms`;
      element.classList.add("is-guided-visible");
    });
  }

  function revealVisibleGuidedGroups(token = state.guidedToken) {
    const viewportLimit = window.innerHeight * 0.82;
    GUIDED_GROUPS.forEach((group) => {
      const anchor = $(group.anchor);
      if (!anchor || state.guidedRevealed.has(group.key)) return;
      const rect = anchor.getBoundingClientRect();
      if (rect.top < viewportLimit && rect.bottom > 0) revealGuidedGroup(group.key, token);
    });
  }

  function startGuidedScrollObserver() {
    if (!("IntersectionObserver" in window)) {
      revealVisibleGuidedGroups();
      return;
    }
    if (state.guidedObserver) state.guidedObserver.disconnect();
    const token = state.guidedToken;
    state.guidedObserver = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (!entry.isIntersecting || token !== state.guidedToken) return;
          const group = GUIDED_GROUPS.find((item) => item.anchor === `#${entry.target.id}`);
          if (!group) return;
          revealGuidedGroup(group.key, token);
          state.guidedObserver.unobserve(entry.target);
        });
      },
      { threshold: 0.1, rootMargin: "0px 0px -18% 0px" }
    );
    GUIDED_GROUPS.forEach((group) => {
      const anchor = $(group.anchor);
      if (anchor) state.guidedObserver.observe(anchor);
    });
    window.requestAnimationFrame(() => revealVisibleGuidedGroups(token));
  }

  function stopGuidedTour(revealAll = true, observePending = false) {
    state.guidedToken += 1;
    state.guidedTimers.forEach((timer) => window.clearTimeout(timer));
    state.guidedTimers = [];
    state.guidedWaiters.forEach((waiter) => {
      window.clearTimeout(waiter.timer);
      waiter.resolve(false);
    });
    state.guidedWaiters = [];
    if (state.guidedScrollFrame) window.cancelAnimationFrame(state.guidedScrollFrame);
    state.guidedScrollFrame = 0;
    if (state.guidedScrollResolve) {
      state.guidedScrollResolve(false);
      state.guidedScrollResolve = null;
    }
    if (state.guidedInterruptHandler) {
      window.removeEventListener("wheel", state.guidedInterruptHandler);
      window.removeEventListener("touchstart", state.guidedInterruptHandler);
      window.removeEventListener("keydown", state.guidedInterruptHandler);
      window.removeEventListener("pointerdown", state.guidedInterruptHandler);
      state.guidedInterruptHandler = null;
    }
    if (state.guidedObserver) {
      state.guidedObserver.disconnect();
      state.guidedObserver = null;
    }
    state.guidedActive = false;
    if (revealAll) document.body.classList.remove("is-guided-tour");
    if (observePending) startGuidedScrollObserver();
  }

  function attachGuidedInterrupts() {
    if (state.guidedInterruptHandler) return;
    const handler = (event) => {
      if (event.type === "keydown") {
        const allowed = new Set(["ArrowDown", "ArrowUp", "PageDown", "PageUp", "Home", "End", " "]);
        if (!allowed.has(event.key)) return;
      }
      if (event.type === "pointerdown" && !event.target.closest("button, a, summary, input, select, textarea")) {
        return;
      }
      stopGuidedTour(true, true);
    };
    state.guidedInterruptHandler = handler;
    window.addEventListener("wheel", handler, { passive: true });
    window.addEventListener("touchstart", handler, { passive: true });
    window.addEventListener("keydown", handler);
    window.addEventListener("pointerdown", handler);
  }

  async function runGuidedTour() {
    stopGuidedTour(false);
    const token = ++state.guidedToken;
    state.guidedRevealed = new Set();
    state.guidedActive = true;
    attachGuidedInterrupts();
    if (!(await guideWait(5200, token))) return;

    if (!(await guideScrollTo("#diagnosis", token, 1100))) return;
    revealGuidedGroup("diagnosis", token);
    if (!(await guideWait(2600, token))) return;

    if (!(await guideScrollTo("#evidence", token, 1200))) return;
    revealGuidedGroup("evidence", token);
    if (!(await guideWait(4400, token))) return;

    if (!(await guideScrollTo("#content", token, 1050))) return;
    revealGuidedGroup("content", token);
    if (!(await guideWait(1800, token))) return;

    if (!(await guideScrollTo("#actions", token, 1150))) return;
    revealGuidedGroup("actions", token);
    if (!(await guideWait(2500, token))) return;
    stopGuidedTour(true);
  }

  function finishScan() {
    stopOverlayHalo();
    stopScanTimers();
    const overlay = $("#scanOverlay");
    overlay.classList.add("is-hidden");
    overlay.setAttribute("aria-hidden", "true");
    document.body.classList.remove("is-scanning");
    document.body.classList.add("is-ready");
    if (state.revealPending) {
      state.revealPending = false;
      runRevealSequence();
    }
    document.documentElement.classList.remove("pre-reveal");
  }


  // === overlay halo: the same glowing ring used by the live scan page ===
  const overlayHalo = document.querySelector("#overlayHalo");
  let haloRaf = 0;
  let haloRunning = false;

  function startOverlayHalo() {
    if (!overlayHalo || haloRunning) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const ctx = overlayHalo.getContext("2d");
    if (!ctx) return;
    haloRunning = true;
    const TAU = Math.PI * 2;
    const glow = document.createElement("canvas");
    const glowCtx = glow.getContext("2d");
    let W = 0;
    let H = 0;
    let dpr = 1;
    let stars = [];

    const STOPS = [
      [0, [255, 116, 64]],
      [48, [255, 66, 54]],
      [92, [64, 214, 255]],
      [140, [92, 148, 255]],
      [182, [214, 92, 255]],
      [228, [255, 82, 190]],
      [272, [255, 70, 58]],
      [318, [255, 158, 74]],
      [360, [255, 116, 64]]
    ];

    function ringColor(deg) {
      const d = ((deg % 360) + 360) % 360;
      for (let i = 1; i < STOPS.length; i += 1) {
        if (d <= STOPS[i][0]) {
          const a0 = STOPS[i - 1][0];
          const c0 = STOPS[i - 1][1];
          const a1 = STOPS[i][0];
          const c1 = STOPS[i][1];
          const t = (d - a0) / (a1 - a0 || 1);
          return [
            c0[0] + (c1[0] - c0[0]) * t,
            c0[1] + (c1[1] - c0[1]) * t,
            c0[2] + (c1[2] - c0[2]) * t
          ];
        }
      }
      return STOPS[0][1];
    }

    function resize() {
      const rect = overlayHalo.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      dpr = Math.min(2, window.devicePixelRatio || 1);
      W = rect.width;
      H = rect.height;
      overlayHalo.width = Math.round(W * dpr);
      overlayHalo.height = Math.round(H * dpr);
      glow.width = overlayHalo.width;
      glow.height = overlayHalo.height;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      glowCtx.setTransform(dpr, 0, 0, dpr, 0, 0);
      stars = Array.from({ length: 90 }, () => ({
        x: Math.random() * W,
        y: Math.random() * H,
        r: Math.random() * 1.2 + 0.2,
        a: Math.random() * 0.4 + 0.08,
        s: Math.random() * 1.4 + 0.35,
        p: Math.random() * TAU
      }));
    }

    function drawStrands(time) {
      const cx = W / 2;
      const cy = H / 2;
      const size = Math.min(W, H);
      const baseR = size * 0.355;
      const breath = 1 + Math.sin(time * 0.55) * 0.012;
      const strands = 12;
      const points = 160;
      glowCtx.clearRect(0, 0, W, H);
      glowCtx.save();
      glowCtx.translate(cx, cy);
      glowCtx.rotate(time * 0.07);
      glowCtx.globalCompositeOperation = "lighter";
      glowCtx.lineCap = "round";
      for (let s = 0; s < strands; s += 1) {
        const layer = s / (strands - 1);
        const offset = (layer - 0.5) * size * 0.1;
        const amp = baseR * (0.06 + 0.032 * Math.sin(s * 2.3 + 1));
        const waves = 3 + (s % 4);
        const drift = time * (0.55 + 0.14 * s) + s * 1.7;
        for (let pass = 0; pass < 3; pass += 1) {
          const halo = pass === 0;
          const wide = pass === 1;
          glowCtx.lineWidth = halo ? 20 : wide ? 9 : 2.6;
          glowCtx.globalAlpha = halo ? 0.022 : wide ? 0.055 : 0.7;
          const buckets = new Map();
          const step = halo ? 6 : wide ? 3 : 1;
          for (let i = 0; i < points; i += step) {
            const t0 = (i / points) * TAU;
            const t1 = ((i + step) / points) * TAU;
            const wobble0 = Math.sin(waves * t0 + drift) * amp + Math.sin(7 * t0 - time * 0.7 + s) * amp * 0.35;
            const wobble1 = Math.sin(waves * t1 + drift) * amp + Math.sin(7 * t1 - time * 0.7 + s) * amp * 0.35;
            const r0 = baseR * breath + offset + wobble0;
            const r1 = baseR * breath + offset + wobble1;
            const c = ringColor((t0 * 180) / Math.PI);
            const key = (c[0] | 0) + "," + (c[1] | 0) + "," + (c[2] | 0);
            let bucket = buckets.get(key);
            if (!bucket) {
              bucket = { color: c, segs: [] };
              buckets.set(key, bucket);
            }
            bucket.segs.push(Math.cos(t0) * r0, Math.sin(t0) * r0, Math.cos(t1) * r1, Math.sin(t1) * r1);
          }
          for (const bucket of buckets.values()) {
            const c = bucket.color;
            glowCtx.strokeStyle = "rgb(" + (c[0] | 0) + ", " + (c[1] | 0) + ", " + (c[2] | 0) + ")";
            glowCtx.beginPath();
            const segs = bucket.segs;
            for (let k = 0; k < segs.length; k += 4) {
              glowCtx.moveTo(segs[k], segs[k + 1]);
              glowCtx.lineTo(segs[k + 2], segs[k + 3]);
            }
            glowCtx.stroke();
          }
        }
      }
      for (let g = 0; g < 3; g += 1) {
        const angle = time * (0.5 + g * 0.17) + g * 2.2;
        const c = ringColor((angle * 180) / Math.PI);
        glowCtx.globalAlpha = 0.5;
        glowCtx.strokeStyle = "rgb(" + (c[0] | 0) + ", " + (c[1] | 0) + ", " + (c[2] | 0) + ")";
        glowCtx.lineWidth = 5;
        glowCtx.beginPath();
        glowCtx.arc(0, 0, baseR * breath, angle, angle + 0.4);
        glowCtx.stroke();
        glowCtx.globalAlpha = 0.85;
        glowCtx.strokeStyle = "rgba(255, 255, 255, 0.9)";
        glowCtx.lineWidth = 1.6;
        glowCtx.beginPath();
        glowCtx.arc(0, 0, baseR * breath, angle + 0.08, angle + 0.3);
        glowCtx.stroke();
      }
      glowCtx.restore();
    }

    function drawStars(time) {
      for (const star of stars) {
        const twinkle = 0.55 + 0.45 * Math.sin(time * star.s + star.p);
        ctx.globalAlpha = star.a * twinkle;
        ctx.fillStyle = "#ffffff";
        ctx.beginPath();
        ctx.arc(star.x, star.y, star.r, 0, TAU);
        ctx.fill();
      }
      ctx.globalAlpha = 1;
    }

    function render(time) {
      if (!W || !H) return;
      drawStrands(time);
      ctx.clearRect(0, 0, W, H);
      drawStars(time);
      ctx.save();
      ctx.globalCompositeOperation = "lighter";
      if ("filter" in ctx) {
        ctx.filter = "blur(18px)";
        ctx.globalAlpha = 1;
        ctx.drawImage(glow, 0, 0, W, H);
        ctx.filter = "none";
      }
      ctx.globalAlpha = 1;
      ctx.drawImage(glow, 0, 0, W, H);
      ctx.restore();
    }

    function loop(now) {
      if (!haloRunning) return;
      render(now / 1000);
      haloRaf = window.requestAnimationFrame(loop);
    }

    resize();
    haloRaf = window.requestAnimationFrame(loop);
  }

  function stopOverlayHalo() {
    haloRunning = false;
    if (haloRaf) {
      window.cancelAnimationFrame(haloRaf);
      haloRaf = 0;
    }
  }

  function playScan() {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      finishScan();
      return;
    }
    stopScanTimers();
    stopGuidedTour(false);
    state.guidedRevealed = new Set();
    $$(".guided-reveal").forEach((element) => {
      element.classList.remove("is-guided-visible");
      element.style.removeProperty("animation-delay");
    });
    const overlay = $("#scanOverlay");
    overlay.classList.remove("is-hidden");
    overlay.removeAttribute("aria-hidden");
    document.body.classList.add("is-scanning");
    document.body.classList.remove("is-ready");
    startOverlayHalo();
    if (document.body.classList.contains("is-reveal")) state.revealPending = true;
    const phases = [
      ["正在建立账号信号图谱", "读取公开口径、校准统计周期与数据来源"],
      ["正在对照参考区间", "把六维分数与来源、周期逐项对齐"],
      ["正在定位主要漏损", "比较趋势、流量、受众和行动路径"],
      ["正在编排行动优先级", "生成三步优先动作与七天执行节奏"]
    ];
    const steps = $$(".scan-steps span");
    const duration = 2700;
    const started = performance.now();
    const update = (now) => {
      const ratio = Math.min(1, (now - started) / duration);
      const eased = 1 - Math.pow(1 - ratio, 3);
      setText("scanPercent", String(Math.round(eased * 100)).padStart(2, "0"));
      if (ratio < 1) state.scanFrame = window.requestAnimationFrame(update);
      else finishScan();
    };
    state.scanFrame = window.requestAnimationFrame(update);
    phases.forEach((phase, index) => {
      const timer = window.setTimeout(() => {
        setText("scanPhase", phase[0]);
        setText("scanDetail", phase[1]);
        steps.forEach((step, stepIndex) => step.classList.toggle("is-active", stepIndex === index));
      }, index * 650);
      state.scanTimers.push(timer);
    });
  }

  function bindControls() {
    $("#skipScan").addEventListener("click", finishScan);
    $("#replayButton").addEventListener("click", () => {
      stopGuidedTour(true);
      if (
        document.body.classList.contains("is-reveal") &&
        !document.body.classList.contains("is-instant") &&
        !document.body.classList.contains("motion-audit")
      ) {
        document.body.classList.add("is-guided-tour");
      }
      window.scrollTo({ top: 0, behavior: "instant" });
      window.setTimeout(playScan, 80);
    });
    $("#printButton").addEventListener("click", () => window.print());
    $("#resetProgress").addEventListener("click", () => {
      saveProgress(new Set());
      renderWeekPlan();
    });
  }

  function showEmpty() {
    finishScan();
    $("#reportContent").hidden = true;
    $("#emptyState").hidden = false;
  }

  function init() {
    bindControls();
    if (!report || !report.meta || !report.score || !Array.isArray(report.dimensions)) {
      showEmpty();
      return;
    }
    renderReport();
    bindContentSorting();
    setupEvidenceTabs();
    const query = new URLSearchParams(window.location.search);
    const instant = query.get("instant") === "1";
    const motionAudit = query.get("motion") === "1";
    const reveal = query.get("reveal") === "1" || motionAudit;
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const useReveal = !instant && !reducedMotion;
    document.body.classList.toggle("motion-audit", motionAudit);
    document.body.classList.toggle("is-instant", instant);
    document.body.classList.toggle("is-reveal", useReveal);
    document.body.classList.toggle("is-guided-tour", useReveal && !motionAudit);
    if (useReveal && !motionAudit) prepareGuidedTour();
    state.revealPending = useReveal;
    if (motionAudit && window.location.hash) {
      const target = document.querySelector(window.location.hash);
      if (target) target.scrollIntoView({ block: "start", behavior: "instant" });
    }
    if (instant || reducedMotion) finishScan();
    else if (reveal) finishScan();
    else playScan();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init, { once: true });
  } else {
    init();
  }
})();
