(() => {
  const $ = (id) => document.getElementById(id);
  const fmt = (value, digits = 1) => {
    const number = Number(value);
    if (!Number.isFinite(number)) return "—";
    return number.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });
  };
  const dateLabel = (value) => new Date(value + "T00:00:00").toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" });
  const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]));
  const palette = {
    p50: "#0d7a70",
    p80: "#565ab8",
    p95: "#a86100",
    cap: "#687584",
    grid: "rgba(104,117,132,.14)",
    tick: "#687584"
  };
  const STATUS_CLASS = { within_reference: "good", high_utilization: "attention", capacity_watch: "watch" };
  const STATUS_LABEL = { within_reference: "All good", high_utilization: "Attention", capacity_watch: "Action watch", good: "All good", attention: "Attention", watch: "Action watch" };
  const CONSTRAINT_LABEL = { good: "All good", attention: "Attention", watch: "Action watch" };

  let payload = null;
  let chart = null;
  let optimizeTimer = null;
  let optimizeController = null;
  let optimizeSeq = 0;

  function readApiConfig() {
    return {
      chairs: Number($("chairs").value),
      extra_hours: Number($("hours").value),
      demand_uplift_percent: Number($("uplift").value),
      avg_duration_hours: Number($("duration").value)
    };
  }

  function baselineConfig() {
    return {
      chairs: payload.default_chairs,
      extra_hours: 0,
      demand_uplift_percent: 0,
      avg_duration_hours: payload.default_duration_hours
    };
  }

  const round1 = (value) => Math.round(value * 10) / 10;

  function calculate(config) {
    const uplift = config.demand_uplift_percent / 100;
    const rows = payload.forecast.map((day) => {
      const availableRaw = config.chairs * (day.operating_hours + config.extra_hours);
      const p50Raw = day.p50 * (1 + uplift) * config.avg_duration_hours;
      const p80Raw = day.p80 * (1 + uplift) * config.avg_duration_hours;
      const p95Raw = day.p95 * (1 + uplift) * config.avg_duration_hours;
      const p50Util = round1(availableRaw ? p50Raw / availableRaw * 100 : 0);
      const p80Util = round1(availableRaw ? p80Raw / availableRaw * 100 : 0);
      const p95Util = round1(availableRaw ? p95Raw / availableRaw * 100 : 0);
      const gapP80 = round1(Math.max(0, p80Raw - availableRaw));
      const risk = p80Raw > availableRaw + 0.05 ? "capacity_watch" : p95Util > 90 ? "high_utilization" : "within_reference";
      return {
        ...day,
        available: round1(availableRaw),
        p50Hours: round1(p50Raw),
        p80Hours: round1(p80Raw),
        p95Hours: round1(p95Raw),
        p50Util,
        p80Util,
        p95Util,
        gapP80,
        risk
      };
    });
    const avg = (key) => rows.length ? rows.reduce((sum, row) => sum + row[key], 0) / rows.length : 0;
    const totalP80 = round1(rows.reduce((sum, row) => sum + row.p80Hours, 0));
    const totalAvailable = round1(rows.reduce((sum, row) => sum + row.available, 0));
    const gapP80 = round1(rows.reduce((sum, row) => sum + row.gapP80, 0));
    const pressureP95 = rows.filter((row) => row.p95Util > 90).length;
    const maxP95 = round1(rows.reduce((max, row) => Math.max(max, row.p95Util), 0));
    const avgP50 = round1(avg("p50Util"));
    const avgP80 = round1(avg("p80Util"));
    let ragStatus = "within_reference";
    if (gapP80 > 0.05 || maxP95 >= 100) ragStatus = "capacity_watch";
    else if (pressureP95 > 0 || avgP50 >= 90) ragStatus = "high_utilization";
    return {
      rows,
      avgP50,
      avgP80,
      gapP80,
      pressureP95,
      maxP95,
      totalP80,
      totalAvailable,
      bindingDays: rows.filter((row) => row.gapP80 > 0.05).length,
      peak: rows.reduce((best, row) => (!best || row.p95Util > best.p95Util ? row : best), null),
      ragStatus
    };
  }

  function statusClass(status) {
    return STATUS_CLASS[status] || status || "attention";
  }

  function statusLabel(status) {
    return STATUS_LABEL[status] || status || "Attention";
  }

  function applyBanner(status, title, copy) {
    const cls = statusClass(status);
    const banner = $("sim-banner");
    banner.classList.remove("is-attention", "is-watch");
    if (cls === "attention") banner.classList.add("is-attention");
    if (cls === "watch") banner.classList.add("is-watch");
    const label = $("sim-rag-label");
    label.className = "rag-text " + cls;
    label.textContent = statusLabel(status);
    $("sim-orb").textContent = cls === "good" ? "✓" : cls === "attention" ? "!" : "↯";
    $("sim-insight-title").textContent = title;
    $("sim-insight-copy").textContent = copy;
  }

  function updateLocalBanner(scenario) {
    const days = scenario.rows.length;
    let title;
    let copy;
    if (scenario.gapP80 > 0.05) {
      title = "P80 demand exceeds planned chair-hours.";
      copy = `${fmt(scenario.gapP80)} h P80 shortfall across ${scenario.bindingDays} of ${days} days. Open the optimiser plan for targeted chairs and extra hours.`;
    } else if (scenario.pressureP95 > 0) {
      title = "P80 demand fits; the P95 tail is the watch item.";
      copy = `P95 utilisation exceeds 90% on ${scenario.pressureP95} of ${days} days, peaking at ${fmt(scenario.maxP95)}% on ${dateLabel(scenario.peak.date)}.`;
    } else {
      title = "Capacity fits the modelled P80 horizon.";
      copy = `P80 utilisation averages ${fmt(scenario.avgP80)}% with ${fmt(scenario.totalAvailable - scenario.totalP80)} chair-hours of P80 headroom.`;
    }
    if (scenario.avgP50 >= 90) copy += " Average P50 utilisation is above 90%.";
    applyBanner(scenario.ragStatus, title, copy);
  }

  function renderChart(result) {
    if (typeof Chart === "undefined") return;
    if (chart) chart.destroy();
    const canvas = $("scenario-chart");
    if (!canvas) return;
    chart = new Chart(canvas.getContext("2d"), {
      type: "line",
      data: {
        labels: result.rows.map((row) => dateLabel(row.date)),
        datasets: [
          { label: "P50 demand", data: result.rows.map((row) => row.p50Hours), borderColor: palette.p50, backgroundColor: "rgba(13,122,112,.07)", borderWidth: 2, pointRadius: 2, pointHoverRadius: 4, tension: .25, fill: false },
          { label: "P80 demand", data: result.rows.map((row) => row.p80Hours), borderColor: palette.p80, borderWidth: 2, borderDash: [5, 4], pointRadius: 2, pointHoverRadius: 4, tension: .25, fill: false },
          { label: "P95 demand", data: result.rows.map((row) => row.p95Hours), borderColor: palette.p95, borderWidth: 1.7, borderDash: [2, 4], pointRadius: 2, pointHoverRadius: 4, tension: .25, fill: false },
          { label: "Available chair-hours", data: result.rows.map((row) => row.available), borderColor: palette.cap, borderWidth: 2, borderDash: [7, 4], pointRadius: 0, pointHoverRadius: 3, tension: 0, fill: false }
        ]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: "index", intersect: false },
        plugins: {
          legend: { display: false },
          tooltip: {
            backgroundColor: "#19232d",
            borderColor: "rgba(255,255,255,.14)",
            borderWidth: 1,
            titleColor: "#f4f7fa",
            bodyColor: "#d5dde5",
            padding: 11,
            callbacks: { label: (context) => context.dataset.label + ": " + fmt(context.parsed.y) + " h" }
          }
        },
        scales: {
          x: { grid: { display: false }, ticks: { color: palette.tick, font: { family: "DM Mono", size: 9 }, maxRotation: 0, autoSkip: true, maxTicksLimit: 8 } },
          y: { beginAtZero: true, grid: { color: palette.grid }, ticks: { color: palette.tick, font: { family: "DM Mono", size: 9 } }, title: { display: true, text: "Chair-hours / day", color: palette.tick, font: { size: 9 } } }
        }
      }
    });
  }

  function deltaCell(delta, suffix, inverse, digits) {
    const sign = delta > 0 ? "+" : delta < 0 ? "−" : "";
    const good = inverse ? delta < 0 : delta > 0;
    const bad = inverse ? delta > 0 : delta < 0;
    const cls = Math.abs(delta) < 1e-9 ? "" : good ? "delta-positive" : bad ? "delta-negative" : "";
    return '<td class="' + cls + '">' + sign + fmt(Math.abs(delta), digits) + suffix + "</td>";
  }

  function renderComparison(baseline, scenario) {
    const rows = [
      ["Average P50 utilisation", baseline.avgP50, scenario.avgP50, "%", true, 1],
      ["P80 capacity gap", baseline.gapP80, scenario.gapP80, " h", true, 1],
      ["P95 pressure days", baseline.pressureP95, scenario.pressureP95, " days", true, 0],
      ["Total available chair-hours", baseline.totalAvailable, scenario.totalAvailable, " h", false, 0]
    ];
    $("comparison-body").innerHTML = rows.map(([label, before, after, suffix, inverse, digits]) => {
      return "<tr><td>" + esc(label) + "</td><td>" + fmt(before, digits) + suffix + "</td><td>" + fmt(after, digits) + suffix + "</td>" + deltaCell(after - before, suffix, inverse, digits) + "</tr>";
    }).join("");
    const improvement = baseline.gapP80 - scenario.gapP80;
    let message;
    if (improvement > 0.5) {
      message = scenario.gapP80 <= 0.05
        ? "Your scenario closes the modelled P80 capacity gap, reducing it by " + fmt(improvement) + " chair-hours over the 14-day horizon. The largest remaining P95 pressure point is " + dateLabel(scenario.peak.date) + "."
        : "Your scenario reduces the modelled P80 capacity gap by " + fmt(improvement) + " chair-hours over the 14-day horizon. The largest remaining pressure point is " + dateLabel(scenario.peak.date) + ".";
    } else if (improvement < -0.5) {
      message = "Your scenario increases the modelled P80 capacity gap by " + fmt(Math.abs(improvement)) + " chair-hours. Review the demand and duration assumptions before using this scenario.";
    } else {
      message = "Your scenario does not materially change the modelled P80 capacity gap. Try changing available chair-hours, operating hours or occupancy duration.";
    }
    $("scenario-insight").querySelector("p").textContent = message;
  }

  function optionText(reduction) {
    if (reduction > 0.2) return { text: "−" + fmt(reduction) + " chair-hours gap", cls: "good" };
    if (reduction < -0.2) return { text: "+" + fmt(Math.abs(reduction)) + " chair-hours gap", cls: "watch" };
    return { text: "No material gap change", cls: "" };
  }

  function renderOptions(scenario) {
    const current = readApiConfig();
    const options = [
      { name: "Add two chairs", detail: "Increase available chair count by two across the horizon.", config: { ...current, chairs: Math.min(24, current.chairs + 2) } },
      { name: "Extend by one hour", detail: "Add one operating hour to each forecast day.", config: { ...current, extra_hours: Math.min(4, current.extra_hours + 1) } },
      { name: "Reduce occupancy duration", detail: "Model a 0.2-hour reduction in average chair occupancy. Requires workflow evidence.", config: { ...current, avg_duration_hours: Math.max(1.5, Math.round((current.avg_duration_hours - 0.2) * 100) / 100) } }
    ];
    $("options-grid").innerHTML = options.map((option) => {
      const result = calculate(option.config);
      const effect = optionText(scenario.gapP80 - result.gapP80);
      return '<article class="option-card"><span class="option-label">SCENARIO LEVER</span><b>' + esc(option.name) + "</b><p>" + esc(option.detail) + '</p><small class="' + effect.cls + '">' + esc(effect.text) + "</small></article>";
    }).join("");
  }

  function renderKpis(scenario) {
    const days = scenario.rows.length;
    $("avg-util").innerHTML = fmt(scenario.avgP50) + "<small>%</small>";
    const utilNote = $("avg-util-note");
    if (scenario.avgP50 >= 90) {
      utilNote.textContent = "HIGH UTILISATION";
      utilNote.className = "trend-warn";
    } else {
      utilNote.textContent = "EXPECTED DEMAND";
      utilNote.className = "trend-neutral";
    }
    $("gap-p80").textContent = fmt(scenario.gapP80) + " h";
    const gapStatus = $("gap-p80-status");
    gapStatus.textContent = scenario.gapP80 > 0.05 ? "P80 SHORTFALL" : "P80 COVERED";
    gapStatus.className = scenario.gapP80 > 0.05 ? "trend-warn" : "trend-up";
    $("gap-p80-days").textContent = scenario.gapP80 > 0.05
      ? scenario.bindingDays + " of " + days + " days above available capacity"
      : "All " + days + " days within available chair-hours";
    $("pressure-days").innerHTML = scenario.pressureP95 + "<small>days</small>";
    $("pressure-note").textContent = scenario.peak
      ? "Peak " + fmt(scenario.peak.p95Util) + "% on " + dateLabel(scenario.peak.date)
      : "—";
  }

  function render() {
    if (!payload) return;
    const config = readApiConfig();
    const baseline = calculate(baselineConfig());
    const scenario = calculate(config);
    $("chairs-out").textContent = config.chairs + " chairs";
    $("hours-out").textContent = "+" + fmt(config.extra_hours, 1) + " h";
    $("uplift-out").textContent = (config.demand_uplift_percent > 0 ? "+" : "") + Math.round(config.demand_uplift_percent) + "%";
    $("duration-out").textContent = fmt(config.avg_duration_hours, 2) + " h";
    renderKpis(scenario);
    renderChart(scenario);
    renderComparison(baseline, scenario);
    renderOptions(scenario);
    updateLocalBanner(scenario);
    document.dispatchEvent(new CustomEvent("simulator:update", {
      detail: { config: { ...config }, defaultDurationHours: payload.default_duration_hours }
    }));
    scheduleOptimize(260);
  }

  function setBusy(busy) {
    const optimizeBtn = $("optimize-btn");
    const refreshBtn = $("opt-refresh-btn");
    if (optimizeBtn) optimizeBtn.disabled = busy;
    if (refreshBtn) refreshBtn.disabled = busy;
    if (busy) {
      $("opt-solver-chip").textContent = "SOLVING";
      $("kpi-plan-note").textContent = "P80 TARGET";
      $("kpi-plan-sub").textContent = "Running OR-Tools CP-SAT for the current scenario…";
    }
  }

  function scheduleOptimize(delay) {
    if (!payload) return;
    clearTimeout(optimizeTimer);
    const config = readApiConfig();
    const seq = ++optimizeSeq;
    if (optimizeController) {
      optimizeController.abort();
      optimizeController = null;
    }
    setBusy(true);
    optimizeTimer = setTimeout(() => runOptimize(config, seq), delay);
  }

  function triggerOptimize() {
    if (!payload) return;
    clearTimeout(optimizeTimer);
    const config = readApiConfig();
    const seq = ++optimizeSeq;
    if (optimizeController) {
      optimizeController.abort();
      optimizeController = null;
    }
    runOptimize(config, seq);
  }

  async function runOptimize(config, seq) {
    const controller = new AbortController();
    optimizeController = controller;
    setBusy(true);
    try {
      const response = await fetch("/api/healthcare-simulator/optimize", {
        method: "POST",
        headers: { "Content-Type": "application/json", "Accept": "application/json" },
        body: JSON.stringify(config),
        signal: controller.signal
      });
      if (!response.ok) throw new Error("Optimiser service returned " + response.status);
      const data = await response.json();
      if (seq !== optimizeSeq) return;
      renderOptimization(data.optimization, data.scenario);
      renderBottleneck(data.bottleneck, data.scenario);
    } catch (error) {
      if (error && error.name === "AbortError") return;
      if (seq !== optimizeSeq) return;
      renderOptimizationError(error && error.message ? error.message : "Optimiser request failed.");
      renderBottleneckError(error && error.message ? error.message : "Bottleneck analysis failed.");
    } finally {
      if (optimizeController === controller) optimizeController = null;
      if (seq === optimizeSeq) setBusy(false);
    }
  }

  function riskInfo(risk) {
    const cls = statusClass(risk);
    return { cls, label: STATUS_LABEL[cls] || CONSTRAINT_LABEL[cls] || "Attention" };
  }

  function renderOptimizationError(message) {
    $("opt-unavailable").hidden = false;
    $("opt-unavailable").textContent = "Optimiser unavailable: " + message;
    $("opt-content").hidden = true;
    $("opt-solver-chip").textContent = "UNAVAILABLE";
    $("kpi-plan").textContent = "—";
    $("kpi-plan-note").textContent = "OPTIMISER OFFLINE";
    $("kpi-plan-sub").textContent = message;
  }

  function renderOptimization(opt, scenario) {
    if (!opt || !opt.available) {
      $("opt-unavailable").hidden = false;
      $("opt-unavailable").textContent = (opt && opt.message) || "OR-Tools is not available in this deployment.";
      $("opt-content").hidden = true;
      $("opt-solver-chip").textContent = "UNAVAILABLE";
      $("kpi-plan").textContent = "—";
      $("kpi-plan-note").textContent = "OPTIMISER OFFLINE";
      $("kpi-plan-sub").textContent = "Install ortools>=9.11 to enable the CP-SAT capacity plan.";
      return;
    }
    $("opt-unavailable").hidden = true;
    $("opt-content").hidden = false;
    const plan = opt.plan;
    const baseline = opt.baseline;
    const days = plan.daily_plan.length;
    $("opt-solver-chip").textContent = "CP-SAT · " + opt.solver_status;
    $("opt-chairs").textContent = plan.recommended_chairs;
    $("opt-chairs-note").textContent = plan.added_chairs > 0
      ? "+" + plan.added_chairs + " vs baseline " + baseline.chairs
      : "No added chairs vs baseline " + baseline.chairs;
    $("opt-extra").textContent = fmt(plan.total_extra_hours) + " h";
    $("opt-extra-note").textContent = plan.days_with_extra_hours + " of " + days + " days extended";
    $("opt-residual").textContent = fmt(plan.residual_gap_p80_hours) + " h";
    $("opt-coverage").textContent = fmt(plan.p80_coverage_percent) + "%";
    $("opt-cost").textContent = fmt(plan.objective_cost_units, 0);
    $("opt-baseline").innerHTML = "Baseline: <b>" + baseline.chairs + " chairs</b>, no extra hours → <b>" + fmt(baseline.gap_p80_hours) + " h</b> P80 gap and <b>" + baseline.pressure_p95_days + "</b> P95 pressure days. Plan reduces the gap by <b>" + fmt(plan.gap_reduction_vs_baseline_hours) + " h</b>.";
    if (opt.cost_assumptions && opt.cost_assumptions.cost_note) {
      $("opt-cost-note").textContent = opt.cost_assumptions.cost_note;
    }
    if (plan.extra_hours_by_day.length) {
      $("opt-extra-days").innerHTML = plan.extra_hours_by_day.map((day) => {
        return '<span class="extra-chip">' + esc(dateLabel(day.date)) + " · " + esc(day.weekday) + " <b>+" + fmt(day.extra_hours) + " h</b></span>";
      }).join("");
    } else {
      $("opt-extra-days").innerHTML = '<div class="loading-row">No extra operating hours required at the recommended chair count.</div>';
    }
    $("opt-schedule-body").innerHTML = plan.daily_plan.map((row) => {
      const risk = riskInfo(row.risk_level);
      const extraCls = row.extra_hours > 0 ? " is-positive" : "";
      return "<tr><td><b>" + esc(dateLabel(row.date)) + "</b><br><small style=\"color:var(--muted);font-size:9px\">" + esc(row.weekday) + "</small></td>"
        + '<td class="opt-extra-cell' + extraCls + '">' + (row.extra_hours > 0 ? "+" : "") + fmt(row.extra_hours) + " h</td>"
        + "<td>" + fmt(row.available_hours) + " h</td>"
        + "<td>" + fmt(row.p80_hours) + " h</td>"
        + "<td>" + fmt(row.p80_utilization) + "%</td>"
        + "<td>" + fmt(row.p95_utilization) + "%</td>"
        + "<td>" + fmt(row.remaining_gap_hours) + " h</td>"
        + '<td><span class="risk-pill ' + risk.cls + '">' + esc(risk.label) + "</span></td></tr>";
    }).join("");
    const assumptions = (opt.cost_assumptions) || (payload && payload.planning_assumptions) || {};
    $("opt-foot").textContent = opt.solver + " · " + opt.solver_status + " · " + fmt(opt.solver_wall_time_ms) + " ms · " + opt.candidates_evaluated + " chair-count candidates · target " + opt.target_quantile + " · chair-day " + fmt(assumptions.chair_day_cost_units, 0) + " units, extra hour " + fmt(assumptions.extra_hour_cost_units, 0) + " units, shortage " + fmt(assumptions.shortage_penalty_units_per_chair_hour, 0) + " units/chair-hour.";
    $("kpi-plan").textContent = plan.recommended_chairs + " chairs";
    $("kpi-plan-note").textContent = plan.added_chairs > 0 ? "+" + plan.added_chairs + " VS BASELINE" : "BASELINE CHAIRS";
    $("kpi-plan-sub").textContent = fmt(plan.total_extra_hours) + " extra h across " + plan.days_with_extra_hours + " day" + (plan.days_with_extra_hours === 1 ? "" : "s") + " · residual " + fmt(plan.residual_gap_p80_hours) + " h";
  }

  function renderBottleneckError(message) {
    $("bottleneck-status-chip").textContent = "UNAVAILABLE";
    $("bottleneck-status-chip").className = "panel-chip chip-attention";
    $("bottleneck-headline").textContent = "Bottleneck analysis unavailable";
    $("bottleneck-copy").textContent = message;
    $("primary-bottleneck").className = "bottleneck-primary attention";
    $("primary-bottleneck").innerHTML = "<p>Unable to load bottleneck diagnosis. Local scenario calculations remain available.</p>";
    $("constraints-grid").innerHTML = '<div class="loading-row">Constraint diagnosis unavailable.</div>';
    $("sensitivity-list").innerHTML = '<div class="loading-row">Sensitivities unavailable.</div>';
    $("peak-days-list").innerHTML = '<div class="loading-row">Peak days unavailable.</div>';
    $("data-gaps-grid").innerHTML = '<div class="loading-row">Data gaps unavailable.</div>';
  }

  function renderBottleneck(bottleneck, scenario) {
    if (!bottleneck) return;
    const cls = statusClass(bottleneck.status);
    const chip = $("bottleneck-status-chip");
    chip.textContent = bottleneck.status_label;
    chip.className = "panel-chip chip-" + cls;
    $("bottleneck-headline").textContent = bottleneck.headline;
    $("bottleneck-copy").textContent = bottleneck.summary;
    applyBanner(bottleneck.status, bottleneck.headline, bottleneck.summary);

    const primary = bottleneck.primary_bottleneck;
    const primaryCls = primary.status === "good" || primary.status === "attention" || primary.status === "watch" ? primary.status : statusClass(primary.status);
    const primaryNode = $("primary-bottleneck");
    primaryNode.className = "bottleneck-primary " + primaryCls;
    let primaryHtml = '<div class="bp-head"><span class="bp-name">' + esc(primary.name) + '</span><span class="status-pill ' + primaryCls + '">' + esc(CONSTRAINT_LABEL[primaryCls] || statusLabel(primary.status)) + "</span></div>"
      + "<p>" + esc(primary.evidence) + "</p>"
      + "<p><b>Recommendation:</b> " + esc(primary.recommendation) + "</p>";
    if (bottleneck.optimizer_plan) {
      const op = bottleneck.optimizer_plan;
      primaryHtml += "<p><b>OR-Tools plan:</b> " + op.recommended_chairs + " chairs, " + fmt(op.total_extra_hours) + " extra h, residual P80 gap " + fmt(op.residual_gap_p80_hours) + " h.</p>";
    }
    primaryNode.innerHTML = primaryHtml;

    $("constraints-grid").innerHTML = bottleneck.constraints.map((constraint) => {
      const ccls = constraint.status === "good" || constraint.status === "attention" || constraint.status === "watch" ? constraint.status : statusClass(constraint.status);
      return '<article class="constraint-card ' + ccls + '"><div class="constraint-head"><b>' + esc(constraint.name) + '</b><span class="status-pill ' + ccls + '">' + esc(CONSTRAINT_LABEL[ccls] || constraint.status) + "</span></div>"
        + '<div class="constraint-metric">' + esc(constraint.metric) + "</div>"
        + "<p>" + esc(constraint.evidence) + "</p>"
        + '<p class="constraint-rec">' + esc(constraint.recommendation) + "</p></article>";
    }).join("");

    $("sensitivity-list").innerHTML = bottleneck.sensitivity.length
      ? bottleneck.sensitivity.map((lever) => {
        const hasEffect = lever.gap_reduction_hours > 0.05 || lever.pressure_day_reduction > 0;
        const chips = [];
        if (lever.gap_reduction_hours > 0.05) chips.push('<span class="panel-chip chip-good">−' + fmt(lever.gap_reduction_hours) + " h gap</span>");
        if (lever.pressure_day_reduction > 0) chips.push('<span class="panel-chip chip-good">−' + lever.pressure_day_reduction + " pressure day" + (lever.pressure_day_reduction === 1 ? "" : "s") + "</span>");
        if (!chips.length) chips.push('<span class="panel-chip">No material gap relief</span>');
        return '<div class="lever-row"><b>' + esc(lever.name) + '</b><div class="lever-effect">' + chips.join("") + "</div></div>";
      }).join("")
      : '<div class="loading-row">No single-step levers available within configured bounds.</div>';

    $("peak-days-list").innerHTML = bottleneck.peak_days.map((day) => {
      const risk = day.p95_utilization >= 100 ? "watch" : day.p95_utilization > 90 ? "attention" : "good";
      return '<div class="peak-row"><div><b>' + esc(dateLabel(day.date)) + "</b><small>" + esc(day.weekday) + " · P80 " + fmt(day.p80_hours) + " h / available " + fmt(day.available_hours) + " h</small></div>"
        + '<div class="lever-effect"><span class="risk-pill ' + risk + '">P95 ' + fmt(day.p95_utilization) + "%</span>" + (day.gap_p80_hours > 0.05 ? '<span class="panel-chip chip-watch">Gap ' + fmt(day.gap_p80_hours) + " h</span>" : "") + "</div></div>";
    }).join("");

    $("data-gaps-grid").innerHTML = bottleneck.data_gaps.map((gap) => {
      return '<article class="data-gap-card"><b>' + esc(gap.name) + "</b><p>" + esc(gap.detail) + "</p></article>";
    }).join("");
  }

  function resetScenario() {
    $("chairs").value = payload.default_chairs;
    $("hours").value = 0;
    $("uplift").value = 0;
    $("duration").value = payload.default_duration_hours;
    render();
  }

  function init() {
    fetch("/api/healthcare-simulator", { headers: { Accept: "application/json" } })
      .then((response) => {
        if (!response.ok) throw new Error("Forecast service returned " + response.status);
        return response.json();
      })
      .then((data) => {
        payload = data;
        $("as-of").textContent = data.as_of;
        $("chairs").value = data.default_chairs;
        $("duration").value = data.default_duration_hours;
        ["chairs", "hours", "uplift", "duration"].forEach((id) => $(id).addEventListener("input", render));
        $("reset-btn").addEventListener("click", resetScenario);
        $("optimize-btn").addEventListener("click", triggerOptimize);
        $("opt-refresh-btn").addEventListener("click", triggerOptimize);
        render();
      })
      .catch((error) => {
        $("as-of").textContent = "Unavailable";
        $("sim-insight-title").textContent = "Unable to load the synthetic forecast.";
        $("sim-insight-copy").textContent = error.message || "Check the application logs.";
        $("comparison-body").innerHTML = '<tr><td colspan="4">Forecast unavailable. Check the application logs.</td></tr>';
        $("options-grid").innerHTML = '<div class="loading-row">Scenario options unavailable.</div>';
        renderOptimizationError(error.message || "Forecast unavailable.");
        renderBottleneckError(error.message || "Forecast unavailable.");
        document.dispatchEvent(new CustomEvent("simulator:error", {
          detail: { message: error.message || "Forecast unavailable." }
        }));
      });
  }

  init();
})();
