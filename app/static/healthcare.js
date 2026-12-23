(() => {
  const $ = (id) => document.getElementById(id);
  if (!$("demand-chart")) return;

  const palette = {
    ink: "#19232d",
    ink2: "#344250",
    muted: "#687584",
    grid: "rgba(52, 66, 80, .10)",
    actual: "#2f6f68",
    projected: "#b8691f",
    bandFill: "rgba(13, 122, 112, .15)",
    bandLine: "rgba(13, 122, 112, .32)",
    capacity: "#b3bfcc",
    capacityBorder: "#93a1b1",
    rag: { good: "#1b7f53", attention: "#c27a05", watch: "#b02a1e", neutral: "#8793a1" },
  };

  const riskMeta = {
    within_reference: {
      label: "ALL GOOD",
      short: "Good",
      tone: "good",
      title: "Within reference",
      detail: "Forecast chair-hours fit inside planned capacity. No action needed.",
    },
    high_utilization: {
      label: "ATTENTION",
      short: "Attention",
      tone: "attention",
      title: "High utilization",
      detail: "Review staffing cover and cancellation buffers before locking the day.",
    },
    capacity_watch: {
      label: "ACTION WATCH",
      short: "Watch",
      tone: "watch",
      title: "Capacity watch",
      detail: "Forecast demand exceeds planned chair-hours. Reduce, reschedule or add capacity.",
    },
  };

  const toneLabel = {
    good: "ALL GOOD · READY",
    attention: "ATTENTION",
    neutral: "PLANNED",
    watch: "ACTION WATCH",
  };

  const barTone = {
    within_reference: { bg: "rgba(27, 127, 83, .76)", border: "#156540" },
    high_utilization: { bg: "rgba(194, 122, 5, .78)", border: "#9a5a00" },
    capacity_watch: { bg: "rgba(176, 42, 30, .78)", border: "#8c1f16" },
  };

  const PAGE_SIZE = 20;
  const state = {
    payload: null,
    selectedDays: 14,
    charts: { demand: null, capacity: null },
    raw: null,
    rawRequestId: 0,
    rawLoading: false,
    rawError: null,
    catalog: null,
    connectorsError: null,
    drill: { tab: "history", focusDate: null, selectedDate: null, search: "", page: 1, sourceLabel: "Dashboard" },
    connectorId: null,
  };

  const DRILL_COLUMNS = {
    history: [
      { key: "date", label: "DATE" },
      { key: "attended_visits", label: "ATTENDED" },
      { key: "scheduled_appointments", label: "SCHEDULED" },
      { key: "cancellations", label: "CANCELLED" },
      { key: "cancellation_rate_percent", label: "CANCEL %" },
      { key: "utilization_percent", label: "UTIL %" },
      { key: "chair_hours_used", label: "CHAIR HRS" },
      { key: "available_chair_hours", label: "PLANNED HRS" },
      { key: "staffed_chairs", label: "CHAIRS" },
      { key: "avg_duration_hours", label: "AVG DUR (H)" },
      { key: "oncology_share", label: "ONCOLOGY SHARE" },
      { key: "risk_level", label: "RAG STATUS" },
    ],
    forecast: [
      { key: "date", label: "DATE" },
      { key: "forecast_step", label: "STEP" },
      { key: "attended_visits", label: "ATTENDED" },
      { key: "attended_visits_lower_80", label: "ATTENDED LOW 80%" },
      { key: "attended_visits_upper_80", label: "ATTENDED HIGH 80%" },
      { key: "scheduled_appointments", label: "SCHEDULED" },
      { key: "cancellations", label: "CANCELLED" },
      { key: "chair_hours_used", label: "CHAIR HRS" },
      { key: "chair_hours_used_lower_80", label: "CHAIR LOW 80%" },
      { key: "chair_hours_used_upper_80", label: "CHAIR HIGH 80%" },
      { key: "capacity_reference_hours", label: "PLANNED HRS" },
      { key: "capacity_gap_hours", label: "GAP HRS" },
      { key: "utilization_percent", label: "UTIL %" },
      { key: "risk_level", label: "RAG STATUS" },
    ],
    holdout: [
      { key: "date", label: "DATE" },
      { key: "attended_visits", label: "ATTENDED ACTUAL" },
      { key: "attended_visits_prediction", label: "ATTENDED PRED" },
      { key: "attended_visits_error", label: "ATTENDED ERROR" },
      { key: "chair_hours_used", label: "CHAIR HRS ACTUAL" },
      { key: "chair_hours_used_prediction", label: "CHAIR HRS PRED" },
      { key: "chair_hours_used_error", label: "CHAIR HRS ERROR" },
      { key: "scheduled_appointments", label: "SCHEDULED ACTUAL" },
      { key: "scheduled_appointments_prediction", label: "SCHEDULED PRED" },
      { key: "cancellations", label: "CANCELLED ACTUAL" },
      { key: "cancellations_prediction", label: "CANCELLED PRED" },
    ],
  };

  const HOLD_OUT_KEYS = [
    "date",
    "attended_visits",
    "attended_visits_prediction",
    "attended_visits_error",
    "chair_hours_used",
    "chair_hours_used_prediction",
    "chair_hours_used_error",
    "scheduled_appointments",
    "scheduled_appointments_prediction",
    "scheduled_appointments_error",
    "cancellations",
    "cancellations_prediction",
    "cancellations_error",
  ];

  function esc(value) {
    return String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  function num(value, digits = 0) {
    if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
    return Number(value).toLocaleString("en-US", { minimumFractionDigits: 0, maximumFractionDigits: digits });
  }

  function signed(value, digits = 2) {
    if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
    const n = Number(value);
    return `${n > 0 ? "+" : ""}${n.toFixed(digits)}`;
  }

  function parseIso(iso) {
    const parts = String(iso || "").split("-").map(Number);
    if (parts.length !== 3 || parts.some(Number.isNaN)) return null;
    return new Date(parts[0], parts[1] - 1, parts[2]);
  }

  function dateLong(iso) {
    const d = parseIso(iso);
    if (!d) return String(iso || "—");
    return d.toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric", year: "numeric" });
  }

  function dateShort(iso) {
    const d = parseIso(iso);
    if (!d) return String(iso || "—");
    return d.toLocaleDateString("en-US", { weekday: "short", day: "numeric" });
  }

  function dateMonthDay(iso) {
    const d = parseIso(iso);
    if (!d) return String(iso || "—");
    return d.toLocaleDateString("en-US", { month: "short", day: "numeric" });
  }

  function riskOf(level) {
    return riskMeta[level] || riskMeta.within_reference;
  }

  function riskClass(level) {
    return riskOf(level).tone;
  }

  function statusPill(levelOrTone, text) {
    const tone = riskMeta[levelOrTone] ? riskMeta[levelOrTone].tone : levelOrTone;
    const label = text || (riskMeta[levelOrTone] ? riskMeta[levelOrTone].label : String(levelOrTone || ""));
    const dot = tone === "good" || tone === "attention" || tone === "watch" ? `<i class="rag-dot ${tone}"></i>` : "";
    return `<span class="status-pill ${tone === "neutral" ? "neutral" : tone}">${dot}${esc(label)}</span>`;
  }

  function showToast(text) {
    const toast = $("toast");
    if (!toast) return;
    toast.textContent = text;
    toast.classList.add("show");
    clearTimeout(showToast.timer);
    showToast.timer = setTimeout(() => toast.classList.remove("show"), 2400);
  }

  function baseTooltip() {
    return {
      backgroundColor: "rgba(248, 249, 251, .97)",
      titleColor: palette.ink,
      bodyColor: palette.ink2,
      footerColor: palette.muted,
      borderColor: "#c8d1db",
      borderWidth: 1,
      cornerRadius: 9,
      padding: 10,
      boxPadding: 4,
      titleFont: { family: "Manrope, sans-serif", size: 11, weight: "700" },
      bodyFont: { family: "Manrope, sans-serif", size: 11 },
      footerFont: { family: "Manrope, sans-serif", size: 10 },
      displayColors: true,
      boxWidth: 8,
      boxHeight: 8,
    };
  }

  function forecastForRange() {
    if (!state.payload) return [];
    return state.payload.forecast.slice(0, state.selectedDays);
  }

  function peakRow() {
    const rows = forecastForRange();
    if (!rows.length) return null;
    return rows.reduce((best, row) => (Number(row.utilization_percent) > Number(best.utilization_percent) ? row : best), rows[0]);
  }

  function renderSparkline(values) {
    const host = $("spark-visits");
    if (!host) return;
    const clean = values.map(Number).filter((v) => !Number.isNaN(v));
    if (clean.length < 2) { host.innerHTML = ""; return; }
    const min = Math.min(...clean);
    const max = Math.max(...clean);
    const span = max - min || 1;
    const w = 220;
    const h = 30;
    const pts = clean.map((v, i) => {
      const x = (i / (clean.length - 1)) * w;
      const y = h - 3 - ((v - min) / span) * (h - 8);
      return [x, y];
    });
    const line = pts.map((p, i) => `${i ? "L" : "M"}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(" ");
    const area = `${line} L${w},${h} L0,${h} Z`;
    host.innerHTML = `<svg viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" aria-hidden="true">
      <path d="${area}" fill="rgba(13, 122, 112, .12)"></path>
      <path d="${line}" fill="none" stroke="#0d7a70" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path>
      <circle cx="${pts[pts.length - 1][0].toFixed(1)}" cy="${pts[pts.length - 1][1].toFixed(1)}" r="2.4" fill="#0d7a70" stroke="#f8f9fb" stroke-width="1.4"></circle>
    </svg>`;
  }

  function renderKpis() {
    const p = state.payload;
    if (!p) return;
    const fc = forecastForRange();
    const history = p.history || [];
    const totalVisits = fc.reduce((sum, r) => sum + Number(r.attended_visits || 0), 0);
    const totalChair = fc.reduce((sum, r) => sum + Number(r.chair_hours_used || 0), 0);
    const totalCap = fc.reduce((sum, r) => sum + Number(r.capacity_reference_hours || 0), 0);
    const weightedUtil = totalCap > 0 ? (totalChair / totalCap) * 100 : 0;
    const utilTone = weightedUtil >= 100 ? "watch" : weightedUtil >= 90 ? "attention" : "good";
    const peak = peakRow();
    const peakUtil = peak ? Number(peak.utilization_percent || 0) : 0;
    const peakTone = peak ? riskClass(peak.risk_level) : "good";
    const metrics = p.metrics?.attended_visits || {};
    const wape = Number(metrics.WAPE_percent || 0);

    $("as-of").textContent = dateLong(p.as_of);
    $("kpi-visits").textContent = num(Math.round(totalVisits));
    $("visits-subtle").textContent = `${num(totalVisits / Math.max(1, fc.length), 1)} attended / day average · ${state.selectedDays}-day horizon`;
    renderSparkline(fc.map((r) => r.attended_visits));

    $("kpi-util").innerHTML = `${num(Math.round(weightedUtil))}<small>%</small>`;
    const utilStatus = $("util-status");
    utilStatus.textContent = utilTone === "good" ? "ALL GOOD" : utilTone === "attention" ? "ATTENTION" : "ACTION WATCH";
    utilStatus.className = utilTone === "good" ? "trend-up" : utilTone === "watch" ? "trend-warn is-watch" : "trend-warn";
    const meter = $("util-meter");
    meter.style.width = `${Math.min(100, Math.max(0, weightedUtil))}%`;
    meter.style.background = palette.rag[utilTone];

    if (peak) {
      $("kpi-peak").textContent = dateShort(peak.date);
      const peakBadge = $("peak-util");
      peakBadge.textContent = `${num(peakUtil, 0)}% UTILIZATION`;
      peakBadge.className = peakTone === "good" ? "trend-warn is-good" : peakTone === "watch" ? "trend-warn is-watch" : "trend-warn";
      const gap = Number(peak.capacity_gap_hours || 0);
      $("peak-date").textContent = `${dateMonthDay(peak.date)} · ${signed(gap, 1)} h vs planned capacity`;
    }

    $("kpi-wape").innerHTML = `${num(wape, 1)}<small>%</small>`;

    const banner = $("insight-banner");
    banner.classList.remove("is-attention", "is-watch");
    const counts = { good: 0, attention: 0, watch: 0 };
    fc.forEach((r) => { counts[riskClass(r.risk_level)] += 1; });
    const title = $("insight-title");
    const copy = $("insight-copy");
    if (peak && counts.watch > 0) {
      banner.classList.add("is-watch");
      title.textContent = `Capacity pressure is forecast on ${counts.watch} ${counts.watch === 1 ? "day" : "days"}.`;
      copy.textContent = `Peak utilization reaches ${num(peakUtil, 0)}% on ${dateLong(peak.date)} (${signed(Number(peak.capacity_gap_hours || 0), 1)} h vs planned capacity). Open a chart or risk row to inspect the raw synthetic records.`;
    } else if (peak && counts.attention > 0) {
      banner.classList.add("is-attention");
      title.textContent = `High utilization needs attention on ${counts.attention} ${counts.attention === 1 ? "day" : "days"}.`;
      copy.textContent = `Peak utilization is ${num(peakUtil, 0)}% on ${dateLong(peak.date)}, still inside planned capacity but close to the limit. Review staffing cover and cancellation buffers.`;
    } else if (peak) {
      title.textContent = `Capacity is within reference for the next ${fc.length} days.`;
      copy.textContent = `Peak utilization is ${num(peakUtil, 0)}% on ${dateLong(peak.date)}, with planned chair-hours covering forecast demand. Click any date to drill into the raw data.`;
    }
    $("outlook-window").innerHTML = `${fc.length} <span>days</span>`;
  }

  function renderDemandChart() {
    const p = state.payload;
    if (!p || !window.Chart) return;
    const hist = (p.history || []).slice(-28);
    const fc = forecastForRange();
    const labels = [...hist.map((r) => r.date), ...fc.map((r) => r.date)];
    const observed = [...hist.map((r) => Number(r.attended_visits)), ...fc.map(() => null)];
    const forecast = [...hist.map(() => null), ...fc.map((r) => Number(r.attended_visits))];
    const lower = [...hist.map(() => null), ...fc.map((r) => Number(r.attended_visits_lower_80))];
    const upper = [...hist.map(() => null), ...fc.map((r) => Number(r.attended_visits_upper_80))];
    const anchor = hist.length - 1;
    if (anchor >= 0 && fc.length) {
      forecast[anchor] = Number(hist[anchor].attended_visits);
      lower[anchor] = Number(hist[anchor].attended_visits);
      upper[anchor] = Number(hist[anchor].attended_visits);
    }
    const forecastDateSet = new Set(fc.map((r) => r.date));

    if (state.charts.demand) state.charts.demand.destroy();
    const canvas = $("demand-chart");
    const chart = new Chart(canvas, {
      type: "line",
      data: {
        labels,
        datasets: [
          {
            label: "Observed",
            data: observed,
            borderColor: palette.actual,
            backgroundColor: "rgba(47, 111, 104, .08)",
            borderWidth: 2.2,
            tension: 0.35,
            pointRadius: 2,
            pointHoverRadius: 5,
            pointBackgroundColor: "#f8f9fb",
            pointBorderColor: palette.actual,
            pointBorderWidth: 2,
            spanGaps: false,
            order: 1,
          },
          {
            label: "Forecast",
            data: forecast,
            borderColor: palette.projected,
            backgroundColor: "rgba(184, 105, 31, .08)",
            borderWidth: 2.2,
            borderDash: [5, 4],
            tension: 0.35,
            pointRadius: 2.4,
            pointHoverRadius: 5,
            pointBackgroundColor: palette.projected,
            pointBorderColor: "#f8f9fb",
            pointBorderWidth: 1.5,
            spanGaps: false,
            order: 2,
          },
          {
            label: "Lower 80%",
            data: lower,
            borderColor: "transparent",
            backgroundColor: palette.bandFill,
            fill: "+1",
            tension: 0.3,
            pointRadius: 0,
            pointHoverRadius: 0,
            spanGaps: false,
            order: 4,
          },
          {
            label: "Upper 80%",
            data: upper,
            borderColor: palette.bandLine,
            backgroundColor: "transparent",
            borderWidth: 1,
            fill: false,
            tension: 0.3,
            pointRadius: 0,
            pointHoverRadius: 0,
            spanGaps: false,
            order: 3,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: "index", intersect: false },
        layout: { padding: { top: 4, right: 6, left: 2, bottom: 0 } },
        onClick: (_event, elements, chartInstance) => {
          let idx = elements && elements.length ? elements[0].index : null;
          if (idx === null) {
            const x = chartInstance.scales.x.getValueForPixel(_event.x);
            if (typeof x === "number" && Number.isFinite(x)) idx = Math.round(x);
          }
          if (idx === null || idx < 0 || idx >= labels.length) return;
          const date = labels[idx];
          openDrilldown({ tab: forecastDateSet.has(date) ? "forecast" : "history", focusDate: date, sourceLabel: "Demand forecast" });
        },
        onHover: (event, elements) => {
          event.native.target.style.cursor = elements.length ? "pointer" : "default";
        },
        plugins: {
          legend: { display: false },
          tooltip: {
            ...baseTooltip(),
            filter: (item) => item.datasetIndex < 2 && item.parsed.y !== null && item.parsed.y !== undefined,
            callbacks: {
              title: (items) => (items.length ? dateLong(items[0].label) : ""),
              label: (ctx) => ` ${ctx.dataset.label}: ${num(ctx.parsed.y, 1)} visits`,
              afterBody: (items) => {
                if (!items.length) return "";
                const i = items[0].dataIndex;
                const lo = lower[i];
                const hi = upper[i];
                if (lo === null || lo === undefined || hi === null || hi === undefined) return "";
                return [`80% interval: ${num(lo, 0)} – ${num(hi, 0)} visits`, "Click to drill into raw data"];
              },
            },
          },
        },
        scales: {
          x: {
            grid: { display: false },
            border: { display: false },
            ticks: {
              color: palette.muted,
              maxTicksLimit: 10,
              maxRotation: 0,
              autoSkip: true,
              font: { family: "Manrope, sans-serif", size: 10 },
              callback(_value, index) {
                const d = parseIso(labels[index]);
                return d ? d.toLocaleDateString("en-US", { month: "short", day: "numeric" }) : labels[index];
              },
            },
          },
          y: {
            beginAtZero: true,
            grid: { color: palette.grid },
            border: { display: false, dash: [3, 3] },
            ticks: { color: palette.muted, precision: 0, font: { family: "Manrope, sans-serif", size: 10 } },
            title: { display: true, text: "Attended visits", color: palette.muted, font: { family: "Manrope, sans-serif", size: 10, weight: "600" } },
          },
        },
      },
    });
    chart.$dates = labels;
    state.charts.demand = chart;
  }

  function renderCapacityChart() {
    const p = state.payload;
    if (!p || !window.Chart) return;
    const fc = forecastForRange();
    const labels = fc.map((r) => r.date);
    const chairHours = fc.map((r) => Number(r.chair_hours_used));
    const capacity = fc.map((r) => Number(r.capacity_reference_hours));
    const barColors = fc.map((r) => (barTone[r.risk_level] || barTone.within_reference).bg);
    const barBorders = fc.map((r) => (barTone[r.risk_level] || barTone.within_reference).border);

    if (state.charts.capacity) state.charts.capacity.destroy();
    const chart = new Chart($("capacity-chart"), {
      type: "bar",
      data: {
        labels,
        datasets: [
          {
            label: "Forecast chair-hours",
            data: chairHours,
            backgroundColor: barColors,
            borderColor: barBorders,
            borderWidth: 1,
            borderRadius: 5,
            borderSkipped: false,
            barPercentage: 0.66,
            categoryPercentage: 0.72,
          },
          {
            label: "Planned capacity",
            data: capacity,
            backgroundColor: palette.capacity,
            borderColor: palette.capacityBorder,
            borderWidth: 1,
            borderRadius: 5,
            borderSkipped: false,
            barPercentage: 0.66,
            categoryPercentage: 0.72,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: "index", intersect: false },
        onClick: (_event, elements, chartInstance) => {
          let idx = elements && elements.length ? elements[0].index : null;
          if (idx === null) {
            const x = chartInstance.scales.x.getValueForPixel(_event.x);
            if (typeof x === "number" && Number.isFinite(x)) idx = Math.round(x);
          }
          if (idx === null || idx < 0 || idx >= labels.length) return;
          openDrilldown({ tab: "forecast", focusDate: labels[idx], sourceLabel: "Chair capacity outlook" });
        },
        onHover: (event, elements) => {
          event.native.target.style.cursor = elements.length ? "pointer" : "default";
        },
        plugins: {
          legend: { display: false },
          tooltip: {
            ...baseTooltip(),
            filter: () => true,
            callbacks: {
              title: (items) => (items.length ? dateLong(items[0].label) : ""),
              label: (ctx) => ` ${ctx.dataset.label}: ${num(ctx.parsed.y, 1)} h`,
              afterBody: (items) => {
                if (!items.length) return "";
                const row = fc[items[0].dataIndex];
                if (!row) return "";
                const meta = riskOf(row.risk_level);
                return [
                  `Utilization: ${num(row.utilization_percent, 1)}% · ${meta.label}`,
                  `Gap vs planned: ${signed(Number(row.capacity_gap_hours || 0), 1)} h`,
                  "Click to drill into the raw forecast row",
                ];
              },
            },
          },
        },
        scales: {
          x: {
            grid: { display: false },
            border: { display: false },
            ticks: {
              color: palette.muted,
              maxRotation: 0,
              autoSkip: false,
              font: { family: "Manrope, sans-serif", size: 9.5 },
              callback(_value, index) {
                const d = parseIso(labels[index]);
                return d ? d.toLocaleDateString("en-US", { weekday: "short", day: "numeric" }) : labels[index];
              },
            },
          },
          y: {
            beginAtZero: true,
            grid: { color: palette.grid },
            border: { display: false },
            ticks: { color: palette.muted, font: { family: "Manrope, sans-serif", size: 10 } },
            title: { display: true, text: "Chair-hours", color: palette.muted, font: { family: "Manrope, sans-serif", size: 10, weight: "600" } },
          },
        },
      },
    });
    chart.$forecast = fc;
    state.charts.capacity = chart;

    const worst = peakRow();
    const summary = $("capacity-summary");
    if (worst) {
      const tone = riskClass(worst.risk_level);
      const gap = Number(worst.capacity_gap_hours || 0);
      const cls = tone === "watch" ? "summary-watch" : tone === "attention" ? "summary-attention" : "summary-good";
      summary.innerHTML = `<b>Peak forecast:</b> ${esc(dateLong(worst.date))} reaches <span class="${cls}">${num(worst.utilization_percent, 0)}% utilization</span> (${num(worst.chair_hours_used, 1)} chair-hours against ${num(worst.capacity_reference_hours, 1)} planned). Gap: <b>${signed(gap, 1)} h</b>.`;
    }
  }

  function renderSignals() {
    const fc = forecastForRange();
    const summary = $("risk-summary");
    const list = $("signals-list");
    const counts = { watch: 0, attention: 0, good: 0 };
    fc.forEach((r) => { counts[riskClass(r.risk_level)] += 1; });
    summary.innerHTML = `
      <span class="risk-chip good"><i class="rag-dot good"></i>All good <b>${counts.good}</b></span>
      <span class="risk-chip attention"><i class="rag-dot attention"></i>Attention <b>${counts.attention}</b></span>
      <span class="risk-chip watch"><i class="rag-dot watch"></i>Action watch <b>${counts.watch}</b></span>
    `;
    const flagged = fc.filter((r) => riskClass(r.risk_level) !== "good")
      .sort((a, b) => (riskClass(a.risk_level) === "watch" ? -1 : 1) - (riskClass(b.risk_level) === "watch" ? -1 : 1) || String(a.date).localeCompare(String(b.date)));
    let rows;
    if (flagged.length) {
      rows = flagged.slice(0, 8);
    } else {
      rows = [...fc].sort((a, b) => Number(b.utilization_percent) - Number(a.utilization_percent)).slice(0, Math.min(4, fc.length));
    }
    if (!rows.length) { list.innerHTML = `<div class="loading-row">No forecast rows available.</div>`; return; }
    list.innerHTML = rows.map((row) => {
      const meta = riskOf(row.risk_level);
      const util = Number(row.utilization_percent || 0);
      const used = Number(row.chair_hours_used || 0);
      const cap = Number(row.capacity_reference_hours || 0);
      const width = Math.max(2, Math.min(100, util));
      return `<button class="signal-row ${meta.tone}" type="button" data-date="${esc(row.date)}">
        <span class="signal-date">${esc(dateMonthDay(row.date))}<span>${esc(parseIso(row.date) ? parseIso(row.date).toLocaleDateString("en-US", { weekday: "long" }) : "")}</span></span>
        <span class="signal-action"><b><i class="rag-dot ${meta.tone}"></i>${esc(meta.title)}</b><small>${esc(meta.detail)}</small></span>
        <span class="signal-meter"><span class="meter-track"><i class="${meta.tone}" style="width:${width}%"></i></span><small><span>${num(used, 1)} h used</span><span>${num(cap, 1)} h planned</span></small></span>
        <span class="signal-util">${num(util, 0)}%<small>UTILIZATION</small></span>
        <span class="signal-flag ${meta.tone}">${esc(meta.label)}</span>
      </button>`;
    }).join("");
  }

  function renderModel() {
    const p = state.payload;
    if (!p) return;
    const m = p.metrics?.attended_visits || {};
    const chair = p.metrics?.chair_hours_used || {};
    const wape = Number(m.WAPE_percent || 0);
    $("model-wape").textContent = `${num(wape, 2)}%`;
    $("model-mae").textContent = num(m.MAE, 2);
    $("model-rmse").textContent = num(m.RMSE, 2);
    const cov = p.interval_evaluation?.coverage_percent || {};
    $("coverage-attended").textContent = cov.attended_visits !== undefined ? `${num(cov.attended_visits, 1)}%` : "—";
    $("coverage-chair").textContent = cov.chair_hours_used !== undefined ? `${num(cov.chair_hours_used, 1)}%` : "—";

    const score = Math.max(0, Math.min(100, 100 - wape));
    const ringColor = score >= 75 ? palette.rag.good : score >= 50 ? palette.rag.attention : palette.rag.watch;
    const ring = $("score-ring");
    ring.style.background = `conic-gradient(${ringColor} ${score}%, #e3e8ee 0)`;
    $("score-label").textContent = score.toFixed(1);

    const hist = p.model_comparison?.hist_gradient_boosting?.metrics?.attended_visits || {};
    const naive = p.model_comparison?.weekday_seasonal_naive?.metrics?.attended_visits || {};
    const histWape = Number(hist.WAPE_percent || 0);
    const naiveWape = Number(naive.WAPE_percent || 0);
    const histBest = histWape <= naiveWape;
    const rows = [
      {
        name: "HistGradientBoosting",
        badge: histBest ? "BEST" : "",
        wape: histWape,
        mae: Number(hist.MAE || 0),
        rmse: Number(hist.RMSE || 0),
        delta: histBest ? `${num(Math.max(0, naiveWape - histWape), 2)} pts lower vs baseline` : `${num(Math.max(0, histWape - naiveWape), 2)} pts higher`,
        deltaClass: histBest ? "good" : "bad",
        best: histBest,
      },
      {
        name: "Weekday seasonal naive",
        badge: "",
        wape: naiveWape,
        mae: Number(naive.MAE || 0),
        rmse: Number(naive.RMSE || 0),
        delta: histBest ? "Lag-7 baseline" : "Current baseline",
        deltaClass: histBest ? "" : "good",
        best: !histBest,
      },
    ];
    $("comparison-table").innerHTML = rows.map((r) => `
      <div class="compare-row ${r.best ? "best" : ""}">
        <span class="compare-name">${esc(r.name)} ${r.badge ? `<em>${esc(r.badge)}</em>` : ""}</span>
        <span class="compare-val">${num(r.wape, 2)}% WAPE<small>MAE ${num(r.mae, 2)} · RMSE ${num(r.rmse, 2)}</small></span>
        <span class="compare-delta ${r.deltaClass}">${esc(r.delta)}</span>
      </div>`).join("");

    $("method-protocol").textContent = `Protocol: ${p.backtest_protocol || "Chronological holdout."}`;
    $("method-rows").textContent = `Rows: ${num(p.rows_total)} synthetic daily rows · ${num(p.rows_train)} training rows · ${num(p.rows_test)} chronological holdout rows. Forecast method: ${p.forecast_method || "recursive HistGradientBoosting"}.`;
    $("method-interval").textContent = `Intervals: ${p.interval_evaluation?.method || "Empirical holdout residual bands."}`;
    $("method-leakage").innerHTML = (p.leakage_controls || []).map((item) => `<li>${esc(item)}</li>`).join("");
    $("model-note-copy").textContent = p.data_warning || "Metrics are computed on generated synthetic data and are not evidence of real-world healthcare performance.";
  }

  function renderAll() {
    renderKpis();
    renderDemandChart();
    renderCapacityChart();
    renderSignals();
    renderModel();
  }

  /* ----------------------- Drill-down / raw data modal ----------------------- */
  function rawDataset(tab) {
    if (!state.raw) return [];
    if (tab === "forecast") return state.raw.forecast || [];
    if (tab === "holdout") return state.raw.holdout_predictions || [];
    return state.raw.raw_history || [];
  }

  function rowSearchText(row) {
    const parts = Object.values(row || {}).map((v) => String(v ?? ""));
    if (row && row.risk_level) {
      const meta = riskOf(row.risk_level);
      parts.push(meta.label, meta.short, meta.title, meta.tone, meta.detail);
    }
    return parts.join(" ").toLowerCase();
  }

  function filteredRows(tab) {
    const rows = rawDataset(tab);
    const query = state.drill.search.trim().toLowerCase();
    if (!query) return rows;
    return rows.filter((row) => rowSearchText(row).includes(query));
  }

  function resolveFocusForTab(tab) {
    const rows = rawDataset(tab);
    if (!rows.length) return;
    let target = null;
    if (state.drill.focusDate === "peak") {
      const peak = peakRow();
      target = peak ? peak.date : null;
    } else if (state.drill.focusDate === "last") {
      target = rows[rows.length - 1].date;
    } else if (state.drill.focusDate) {
      target = state.drill.focusDate;
    }
    let idx = target ? rows.findIndex((r) => r.date === target) : -1;
    if (idx < 0 && tab === "forecast" && !state.drill.focusDate) {
      const peak = peakRow();
      idx = peak ? rows.findIndex((r) => r.date === peak.date) : -1;
    }
    if (idx < 0 && tab === "holdout" && (state.drill.focusDate === "last" || !state.drill.focusDate)) {
      idx = rows.length - 1;
    }
    if (idx < 0) idx = rows.length - 1;
    if (idx >= 0 && idx < rows.length) {
      state.drill.selectedDate = rows[idx].date;
      state.drill.page = Math.max(1, Math.floor(idx / PAGE_SIZE) + 1);
    }
  }

  function formatCell(key, value) {
    if (value === null || value === undefined || value === "") return "—";
    if (key === "risk_level") return statusPill(value);
    if (key === "date") return esc(value);
    if (key.endsWith("_error")) return esc(signed(value, 2));
    if (key === "utilization_percent" || key === "cancellation_rate_percent") return `${num(value, 1)}%`;
    if (key === "oncology_share") return num(value, 2);
    if (typeof value === "number") {
      if (Number.isInteger(value)) return String(value);
      return num(value, 2);
    }
    return esc(value);
  }

  function renderDrillFocus(tab, row) {
    const host = $("drilldown-focus");
    if (!row) {
      host.className = "drilldown-focus";
      host.innerHTML = `<div class="focus-head"><b>No row selected</b><small>Adjust the filter or select another tab.</small></div>`;
      return;
    }
    if (tab === "history") {
      const meta = riskOf(row.risk_level);
      host.className = `drilldown-focus is-${meta.tone}`;
      host.innerHTML = `
        <div class="focus-head"><b>${esc(dateLong(row.date))}</b>${statusPill(row.risk_level)}</div>
        <div class="focus-grid">
          <span class="focus-pill">Attended <b>${num(row.attended_visits, 0)}</b></span>
          <span class="focus-pill">Scheduled <b>${num(row.scheduled_appointments, 0)}</b></span>
          <span class="focus-pill">Cancelled <b>${num(row.cancellations, 0)}</b> (${num(row.cancellation_rate_percent, 1)}%)</span>
          <span class="focus-pill">Utilization <b>${num(row.utilization_percent, 1)}%</b></span>
          <span class="focus-pill">Chair-hours <b>${num(row.chair_hours_used, 1)} / ${num(row.available_chair_hours, 1)}</b></span>
          <span class="focus-pill">Staffed chairs <b>${num(row.staffed_chairs, 0)}</b></span>
          <span class="focus-pill">Avg duration <b>${num(row.avg_duration_hours, 2)} h</b></span>
          <span class="focus-pill">Oncology share <b>${num(row.oncology_share, 2)}</b></span>
        </div>
        <div style="margin-top:6px;font-size:10px;color:var(--muted)">Observed synthetic daily raw row · generated input behind the charts, not a real clinical record.</div>`;
    } else if (tab === "forecast") {
      const meta = riskOf(row.risk_level);
      host.className = `drilldown-focus is-${meta.tone}`;
      host.innerHTML = `
        <div class="focus-head"><b>${esc(dateLong(row.date))} · forecast step ${esc(row.forecast_step ?? "—")}</b>${statusPill(row.risk_level)}</div>
        <div class="focus-grid">
          <span class="focus-pill">Attended <b>${num(row.attended_visits, 1)}</b> · 80%: ${num(row.attended_visits_lower_80, 0)}–${num(row.attended_visits_upper_80, 0)}</span>
          <span class="focus-pill">Scheduled <b>${num(row.scheduled_appointments, 1)}</b> · 80%: ${num(row.scheduled_appointments_lower_80, 0)}–${num(row.scheduled_appointments_upper_80, 0)}</span>
          <span class="focus-pill">Cancellations <b>${num(row.cancellations, 1)}</b> · 80%: ${num(row.cancellations_lower_80, 0)}–${num(row.cancellations_upper_80, 0)}</span>
          <span class="focus-pill">Chair-hours <b>${num(row.chair_hours_used, 1)}</b> · 80%: ${num(row.chair_hours_used_lower_80, 1)}–${num(row.chair_hours_used_upper_80, 1)}</span>
          <span class="focus-pill">Planned capacity <b>${num(row.capacity_reference_hours, 1)} h</b></span>
          <span class="focus-pill">Gap <b>${signed(Number(row.capacity_gap_hours || 0), 1)} h</b></span>
          <span class="focus-pill">Utilization <b>${num(row.utilization_percent, 1)}%</b></span>
        </div>
        <div style="margin-top:6px;font-size:10px;color:var(--muted)">${esc(meta.detail)} Forecast method: ${esc(row.forecast_method || "recursive_hist_gradient_boosting")}.</div>`;
    } else {
      host.className = "drilldown-focus";
      host.innerHTML = `
        <div class="focus-head"><b>${esc(dateLong(row.date))}</b><span class="status-pill neutral">HOLDOUT ROW · OUT-OF-TIME</span></div>
        <div class="focus-grid">
          <span class="focus-pill">Attended actual <b>${num(row.attended_visits, 1)}</b></span>
          <span class="focus-pill">Attended predicted <b>${num(row.attended_visits_prediction, 1)}</b></span>
          <span class="focus-pill">Error <b>${signed(row.attended_visits_error, 2)}</b></span>
          <span class="focus-pill">Chair-hours actual <b>${num(row.chair_hours_used, 1)}</b></span>
          <span class="focus-pill">Chair-hours predicted <b>${num(row.chair_hours_used_prediction, 1)}</b></span>
          <span class="focus-pill">Error <b>${signed(row.chair_hours_used_error, 2)}</b></span>
          <span class="focus-pill">Scheduled actual <b>${num(row.scheduled_appointments, 0)}</b> · pred ${num(row.scheduled_appointments_prediction, 1)}</span>
          <span class="focus-pill">Cancelled actual <b>${num(row.cancellations, 0)}</b> · pred ${num(row.cancellations_prediction, 1)}</span>
        </div>
        <div style="margin-top:6px;font-size:10px;color:var(--muted)">Out-of-time holdout prediction trained only on earlier rows. Error = prediction − actual.</div>`;
    }
  }

  function renderDrilldown() {
    const tab = state.drill.tab;
    const config = {
      history: {
        title: "Observed daily raw data",
        kicker: `RAW DATA · ${state.drill.sourceLabel.toUpperCase()}`,
        subtitle: "Every generated synthetic day behind the observed trend — click a row to inspect all raw fields.",
      },
      forecast: {
        title: "Forecast detail · raw rows",
        kicker: `RAW DATA · ${state.drill.sourceLabel.toUpperCase()}`,
        subtitle: "14-day model output with point forecasts, 80% prediction intervals, capacity gap and RAG status.",
      },
      holdout: {
        title: "Model holdout predictions",
        kicker: "MODEL EVALUATION · RAW ROWS",
        subtitle: "Chronological out-of-time holdout rows with actuals and model predictions. Error = prediction − actual.",
      },
    }[tab];

    $("drilldown-title").textContent = config.title;
    $("drilldown-subtitle").textContent = config.subtitle;
    $("drilldown-kicker").textContent = config.kicker;
    document.querySelectorAll(".drilldown-tab").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.drillTab === tab);
      btn.setAttribute("aria-selected", btn.dataset.drillTab === tab ? "true" : "false");
    });

    const live = $("drilldown-live");
    if (state.rawLoading && !state.raw) {
      live.innerHTML = "<i></i> FETCHING RAW API…";
      $("drilldown-focus").className = "drilldown-focus";
      $("drilldown-focus").innerHTML = `<div class="loading-row">Fetching live raw data from /api/healthcare-demo/raw…</div>`;
      $("drilldown-table").innerHTML = "";
      $("drilldown-count").textContent = "Loading…";
      $("drilldown-page").textContent = "—";
      $("drilldown-prev").disabled = true;
      $("drilldown-next").disabled = true;
      $("drilldown-download").disabled = true;
      return;
    }
    if (state.rawError && !state.raw) {
      live.innerHTML = "<i></i> API ERROR";
      $("drilldown-focus").className = "drilldown-focus is-watch";
      $("drilldown-focus").innerHTML = `<div class="focus-head"><b>Could not load raw data</b></div><div>${esc(state.rawError)}</div>`;
      $("drilldown-count").textContent = "0 rows";
      return;
    }
    if (!state.raw) return;

    if (state.raw.loadedAt) {
      live.innerHTML = `<i></i> LIVE API · ${esc(state.raw.loadedAt.toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit", second: "2-digit" }))}`;
    }

    const rows = rawDataset(tab);
    const filtered = filteredRows(tab);
    const selectedRow = rows.find((r) => r.date === state.drill.selectedDate) || filtered[0] || rows[rows.length - 1] || null;
    renderDrillFocus(tab, selectedRow);

    const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
    state.drill.page = Math.max(1, Math.min(totalPages, state.drill.page));
    const start = (state.drill.page - 1) * PAGE_SIZE;
    const pageRows = filtered.slice(start, start + PAGE_SIZE);
    const columns = DRILL_COLUMNS[tab];
    const table = $("drilldown-table");
    table.innerHTML = `<thead><tr>${columns.map((c) => `<th>${esc(c.label)}</th>`).join("")}</tr></thead>
      <tbody>${pageRows.map((row) => {
        const toneClass = tab === "holdout" ? "" : ` row-${riskClass(row.risk_level)}`;
        return `<tr class="${row.date === state.drill.selectedDate ? "selected" : ""}${toneClass}" data-date="${esc(row.date)}">${columns.map((c) => `<td>${formatCell(c.key, row[c.key])}</td>`).join("")}</tr>`;
      }).join("")}</tbody>`;
    if (!pageRows.length) {
      table.innerHTML = `<tbody><tr><td colspan="${columns.length}" style="text-align:center;padding:22px;color:var(--muted)">No rows match "${esc(state.drill.search)}".</td></tr></tbody>`;
    }
    const totalLabel = tab === "holdout" ? ` · ${num(state.raw.total_holdout_rows)} holdout rows` : ` · ${num(state.raw.total_raw_rows)} history + ${num((state.raw.forecast || []).length)} forecast rows`;
    $("drilldown-count").textContent = filtered.length
      ? `Showing ${start + 1}–${Math.min(start + PAGE_SIZE, filtered.length)} of ${num(filtered.length)} filtered rows${totalLabel}`
      : `0 rows match filter${totalLabel}`;
    $("drilldown-prev").disabled = state.drill.page <= 1;
    $("drilldown-next").disabled = state.drill.page >= totalPages;
    $("drilldown-page").textContent = `Page ${state.drill.page} of ${totalPages}`;
    $("drilldown-download").disabled = filtered.length === 0;
  }

  async function openDrilldown(opts = {}) {
    const dialog = $("drilldown-dialog");
    if (!dialog) return;
    state.drill.tab = opts.tab || "history";
    state.drill.focusDate = opts.focusDate || null;
    state.drill.selectedDate = null;
    state.drill.search = "";
    state.drill.page = 1;
    state.drill.sourceLabel = opts.sourceLabel || "Dashboard";
    $("drilldown-search").value = "";
    if (!dialog.open) dialog.showModal();
    const requestId = ++state.rawRequestId;
    state.rawLoading = true;
    state.rawError = null;
    if (state.raw) resolveFocusForTab(state.drill.tab);
    renderDrilldown();
    try {
      const res = await fetch("/api/healthcare-demo/raw", { cache: "no-store", credentials: "same-origin" });
      if (!res.ok) throw new Error(`Raw data endpoint returned HTTP ${res.status}`);
      const data = await res.json();
      if (requestId !== state.rawRequestId) return;
      data.holdout_predictions = (data.holdout_predictions || []).map((row) => ({
        ...row,
        attended_visits_error: Number(row.attended_visits_prediction) - Number(row.attended_visits),
        chair_hours_used_error: Number(row.chair_hours_used_prediction) - Number(row.chair_hours_used),
        scheduled_appointments_error: Number(row.scheduled_appointments_prediction) - Number(row.scheduled_appointments),
        cancellations_error: Number(row.cancellations_prediction) - Number(row.cancellations),
      }));
      data.loadedAt = new Date();
      state.raw = data;
      state.rawLoading = false;
      resolveFocusForTab(state.drill.tab);
      renderDrilldown();
    } catch (err) {
      if (requestId !== state.rawRequestId) return;
      state.rawLoading = false;
      state.rawError = err && err.message ? err.message : "Unable to load raw rows.";
      renderDrilldown();
      showToast("Could not load raw rows");
    }
  }

  function closeDrilldown() {
    const dialog = $("drilldown-dialog");
    if (dialog && dialog.open) dialog.close();
  }

  function setDrillTab(tab) {
    state.drill.tab = tab;
    state.drill.focusDate = null;
    state.drill.selectedDate = null;
    state.drill.search = "";
    state.drill.page = 1;
    $("drilldown-search").value = "";
    if (state.raw) resolveFocusForTab(tab);
    renderDrilldown();
  }

  function downloadDrillCsv() {
    if (!state.raw) return;
    const tab = state.drill.tab;
    const rows = filteredRows(tab);
    if (!rows.length) return;
    const keys = tab === "holdout" ? HOLD_OUT_KEYS : DRILL_COLUMNS[tab].map((c) => c.key);
    const csvCell = (value) => {
      const text = value === null || value === undefined ? "" : String(value);
      return /[",\r\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
    };
    const lines = [keys.join(","), ...rows.map((row) => keys.map((key) => csvCell(row[key])).join(","))];
    const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `healthcare-demo-${tab}-raw-rows.csv`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1500);
    showToast(`Downloaded ${rows.length} ${tab} raw rows as CSV`);
  }

  /* ----------------------- Connector catalogue ----------------------- */
  function renderConnectors() {
    const grid = $("connector-grid");
    const disclosure = $("connector-disclosure");
    if (state.connectorsError) {
      grid.innerHTML = `<div class="loading-row">Could not load connector catalogue: ${esc(state.connectorsError)}</div>`;
      return;
    }
    if (!state.catalog) return;
    const catalog = state.catalog;
    disclosure.textContent = catalog.disclosure || "Sandbox demonstration only. No live external endpoint is connected.";
    grid.innerHTML = (catalog.connectors || []).map((c) => {
      const tone = c.tone || "attention";
      const dotTone = tone === "good" || tone === "attention" ? tone : "attention";
      return `<button class="connector-card tone-${esc(tone)}" type="button" data-connector-id="${esc(c.id)}">
        <span class="connector-card-top">
          <span><span class="connector-id">${esc(c.category).toUpperCase()}</span><h4>${esc(c.name)}</h4></span>
          <span class="connector-rag tone-${esc(tone)}"><i class="rag-dot ${dotTone}"></i>${esc(toneLabel[tone] || "PLANNED")}</span>
        </span>
        <p class="connector-desc">${esc(c.description)}</p>
        <span class="connector-meta"><span>${esc(c.direction)}</span><span>${esc(c.refresh)}</span><span>${esc(c.status)}</span></span>
        <span class="connector-open">Open ${c.output_mode === "sandbox" ? "sandbox mapper" : "connector contract"} <span>↗</span></span>
      </button>`;
    }).join("");

    const priorityTable = $("priority-matrix");
    const priorityRows = catalog.source_matrix || [];
    priorityTable.innerHTML = `<thead><tr><th>#</th><th>SYSTEM</th><th>WHY IT MATTERS</th><th>INTERFACE / PROTOCOL</th><th>CANONICAL FIELDS</th><th>REFRESH</th><th>EFFORT</th><th>STATUS</th></tr></thead>
      <tbody>${priorityRows.map((row) => `<tr>
        <td><span class="matrix-priority">${esc(row.priority)}</span></td>
        <td><b>${esc(row.system)}</b></td>
        <td>${esc(row.why)}</td>
        <td>${esc(row.interface)}<small>${esc(row.protocol)}</small></td>
        <td>${esc((row.fields || []).join(", "))}</td>
        <td>${esc(row.refresh)}</td>
        <td>${esc(row.effort)}</td>
        <td>${statusPill(row.tone || "neutral", row.status)}</td>
      </tr>`).join("")}</tbody>`;

    const matrix = $("source-matrix");
    matrix.innerHTML = `<thead><tr><th>PRIORITY</th><th>SYSTEM</th><th>API / INTERFACE</th><th>PROTOCOL</th><th>FIELDS</th><th>AUTHENTICATION</th><th>REFRESH</th><th>EFFORT</th><th>STATUS</th></tr></thead>
      <tbody>${priorityRows.map((row) => `<tr>
        <td><span class="matrix-priority">${esc(row.priority)}</span></td>
        <td><b>${esc(row.system)}</b></td>
        <td>${esc(row.interface)}</td>
        <td>${esc(row.protocol)}</td>
        <td>${esc((row.fields || []).join(", "))}</td>
        <td>${esc(row.auth)}</td>
        <td>${esc(row.refresh)}</td>
        <td>${esc(row.effort)}</td>
        <td>${statusPill(row.tone || "neutral", row.status)}</td>
      </tr>`).join("")}</tbody>`;

    $("connector-principles").innerHTML = (catalog.principles || []).map((text, i) => {
      const idx = String(i + 1).padStart(2, "0");
      return `<div class="principle-card"><span class="principle-num">${idx} / DATA PRINCIPLE</span>${esc(text)}</div>`;
    }).join("");
  }

  function openConnector(id) {
    if (!state.catalog) return;
    const c = (state.catalog.connectors || []).find((item) => item.id === id);
    if (!c) return;
    state.connectorId = id;
    const dialog = $("connector-dialog");
    const tone = c.tone || "attention";
    $("connector-kicker").textContent = `CONNECTOR · ${String(c.id || "").replace(/_/g, " ").toUpperCase()}`;
    $("connector-title").textContent = c.name || "Connector";
    $("connector-summary").textContent = `${c.category || ""} · ${c.role || ""}`;
    const statusText = tone === "good"
      ? "Reference mapper runs locally on the synthetic sample below. No live hospital, EHR or vendor endpoint is connected."
      : "Contract or specification only. A live connection needs facility approval, credentials and confirmed system details before any read.";
    const sampleInput = typeof c.sample_input === "string" ? c.sample_input : JSON.stringify(c.sample_input, null, 2);
    const sampleOutput = typeof c.sample_output === "string" ? c.sample_output : JSON.stringify(c.sample_output, null, 2);
    $("connector-detail-body").innerHTML = `
      <div class="cd-meta-grid">
        <div class="cd-meta"><small>STATUS</small>${statusPill(tone, c.status)}</div>
        <div class="cd-meta"><small>CATEGORY</small><b>${esc(c.category)}</b></div>
        <div class="cd-meta"><small>DIRECTION</small><b>${esc(c.direction)}</b></div>
        <div class="cd-meta"><small>AUTHENTICATION</small><b>${esc(c.auth)}</b></div>
        <div class="cd-meta"><small>REFRESH</small><b>${esc(c.refresh)}</b></div>
        <div class="cd-meta"><small>RESOURCES / FIELDS</small><b>${esc((c.fields || []).join(", "))}</b></div>
        <div class="cd-meta"><small>OUTPUT MODE</small><b>${esc(c.output_label)}</b></div>
        <div class="cd-meta"><small>CONNECTION</small><b>${c.output_mode === "sandbox" ? "Local reference mapper" : "Contract only · not connected"}</b></div>
      </div>
      <div class="cd-status-note tone-${esc(tone)}">${esc(statusText)}</div>
      <div class="cd-section"><h4>Description</h4><p>${esc(c.description)}</p></div>
      <div class="cd-section"><h4>Mapping notes</h4><ul>${(c.mapping_notes || []).map((note) => `<li>${esc(note)}</li>`).join("")}</ul></div>
      <div class="cd-code-grid">
        <div class="cd-code"><header>INPUT SAMPLE <span>${esc(String(c.input_language || "text").toUpperCase())} · SANDBOX</span></header><pre>${esc(sampleInput)}</pre></div>
        <div class="cd-code"><header>CANONICAL OUTPUT <span>NO PATIENT IDS COPIED</span></header><pre>${esc(sampleOutput)}</pre></div>
      </div>
      <div class="cd-section"><h4>Canonical target fields</h4><p>${esc((state.catalog.canonical_fields || []).join(", "))}</p></div>
      <div class="cd-section"><h4>Privacy &amp; access note</h4><p>Request read-only access and approved, de-identified aggregate fields first. Patient-level data is only accessed where necessary under the facility's authorisation and security controls. No credentials are stored in this demo.</p></div>`;
    if (!dialog.open) dialog.showModal();
  }

  function closeConnector() {
    const dialog = $("connector-dialog");
    if (dialog && dialog.open) dialog.close();
  }

  async function loadCatalog() {
    try {
      const res = await fetch("/api/healthcare-demo/connectors", { cache: "no-store", credentials: "same-origin" });
      if (!res.ok) throw new Error(`Connector endpoint returned HTTP ${res.status}`);
      state.catalog = await res.json();
      state.connectorsError = null;
      renderConnectors();
    } catch (err) {
      state.connectorsError = err && err.message ? err.message : "Unable to load connector catalogue.";
      renderConnectors();
    }
  }

  /* ----------------------- Events ----------------------- */
  document.querySelectorAll(".range-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.selectedDays = Number(btn.dataset.days) === 7 ? 7 : 14;
      document.querySelectorAll(".range-btn").forEach((b) => b.classList.toggle("active", b === btn));
      renderAll();
    });
  });

  document.querySelectorAll(".inspect-btn").forEach((btn) => {
    btn.addEventListener("click", () => openDrilldown({
      tab: btn.dataset.drillTab || "history",
      focusDate: btn.dataset.drillFocus || null,
      sourceLabel: btn.closest("section")?.querySelector("h3")?.textContent || "Dashboard",
    }));
  });

  document.querySelectorAll(".kpi-card.clickable").forEach((card) => {
    const open = () => openDrilldown({
      tab: card.dataset.drillTab || "forecast",
      focusDate: card.dataset.drillFocus || null,
      sourceLabel: "KPI card",
    });
    card.addEventListener("click", open);
    card.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") { event.preventDefault(); open(); }
    });
  });

  $("open-data-explorer").addEventListener("click", () => openDrilldown({ tab: "history", sourceLabel: "Data explorer" }));

  $("signals-list").addEventListener("click", (event) => {
    const row = event.target.closest(".signal-row");
    if (!row) return;
    openDrilldown({ tab: "forecast", focusDate: row.dataset.date, sourceLabel: "Operational risk" });
  });

  $("connector-grid").addEventListener("click", (event) => {
    const card = event.target.closest(".connector-card");
    if (!card) return;
    openConnector(card.dataset.connectorId);
  });

  // Drill-down dialog wiring
  $("drilldown-close").addEventListener("click", closeDrilldown);
  $("drilldown-dialog").addEventListener("click", (event) => { if (event.target === $("drilldown-dialog")) closeDrilldown(); });
  $("connector-close").addEventListener("click", closeConnector);
  $("connector-dialog").addEventListener("click", (event) => { if (event.target === $("connector-dialog")) closeConnector(); });

  document.querySelectorAll(".drilldown-tab").forEach((btn) => {
    btn.addEventListener("click", () => setDrillTab(btn.dataset.drillTab));
  });

  $("drilldown-search").addEventListener("input", (event) => {
    state.drill.search = event.target.value || "";
    state.drill.page = 1;
    if (!state.raw) return;
    const filtered = filteredRows(state.drill.tab);
    if (filtered.length && !filtered.some((r) => r.date === state.drill.selectedDate)) {
      state.drill.selectedDate = filtered[0].date;
    }
    renderDrilldown();
  });

  $("drilldown-table").addEventListener("click", (event) => {
    const tr = event.target.closest("tbody tr[data-date]");
    if (!tr || !state.raw) return;
    state.drill.selectedDate = tr.dataset.date;
    const row = rawDataset(state.drill.tab).find((r) => r.date === state.drill.selectedDate);
    renderDrillFocus(state.drill.tab, row);
    document.querySelectorAll("#drilldown-table tbody tr").forEach((el) => el.classList.toggle("selected", el.dataset.date === state.drill.selectedDate));
  });

  $("drilldown-prev").addEventListener("click", () => {
    state.drill.page = Math.max(1, state.drill.page - 1);
    renderDrilldown();
  });
  $("drilldown-next").addEventListener("click", () => {
    state.drill.page += 1;
    renderDrilldown();
  });
  $("drilldown-download").addEventListener("click", downloadDrillCsv);

  async function init() {
    loadCatalog();
    try {
      const res = await fetch("/api/healthcare-demo", { cache: "no-store", credentials: "same-origin" });
      if (!res.ok) throw new Error(`Healthcare API returned HTTP ${res.status}`);
      state.payload = await res.json();
      renderAll();
    } catch (err) {
      const message = err && err.message ? err.message : "Unable to load healthcare demonstration data.";
      $("insight-copy").textContent = message;
      $("capacity-summary").textContent = message;
      $("signals-list").innerHTML = `<div class="loading-row">${esc(message)}</div>`;
      showToast("Could not load dashboard data");
    }
  }

  init();
})();
