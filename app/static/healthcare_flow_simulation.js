(() => {
  const $ = (id) => document.getElementById(id);
  const fmt = (value, digits = 1) => {
    const number = Number(value);
    if (!Number.isFinite(number)) return "—";
    return number.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });
  };
  const dateLabel = (value) => new Date(value + "T00:00:00").toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" });
  const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]));
  const profileBadge = (value) => {
    const key = String(value ?? "").toLowerCase();
    if (!key) return "—";
    if (key === "short" || key === "standard" || key === "extended") {
      return '<span class="flow-profile-badge profile-' + key + '">' + key.charAt(0).toUpperCase() + key.slice(1) + "</span>";
    }
    return esc(value);
  };
  const palette = {
    mean: "#0d7a70",
    p90: "#565ab8",
    grid: "rgba(104,117,132,.14)",
    tick: "#687584"
  };
  const RAG_LABEL = { good: "All good", attention: "Attention", watch: "Action watch" };
  const RAG_RANK = { good: 0, attention: 1, watch: 2 };

  let chart = null;
  let flowTimer = null;
  let flowController = null;
  let flowSeq = 0;
  let scenarioDetail = null;

  function guardrail(value, attentionThreshold, watchThreshold) {
    const number = Number(value);
    if (!Number.isFinite(number)) return "good";
    if (number > watchThreshold) return "watch";
    if (number > attentionThreshold) return "attention";
    return "good";
  }

  function setPill(id, status) {
    const pill = $(id);
    pill.className = "status-pill " + status;
    pill.textContent = RAG_LABEL[status];
  }

  function setKpiStatus(cardId, pillId, status) {
    $(cardId).className = "flow-kpi " + status;
    setPill(pillId, status);
  }

  function readFlowControls() {
    return {
      nurses: Number($("flow-nurses").value),
      pharmacists: Number($("flow-pharmacists").value),
      replications: Number($("flow-replications").value),
      seed: 42
    };
  }

  function updateFlowOutputs() {
    const controls = readFlowControls();
    $("flow-nurses-out").textContent = controls.nurses + " nurse" + (controls.nurses === 1 ? "" : "s");
    $("flow-pharmacists-out").textContent = controls.pharmacists + " station" + (controls.pharmacists === 1 ? "" : "s");
    $("flow-replications-out").textContent = controls.replications + " runs";
  }

  function updateScenarioChip(detail) {
    const config = detail.config;
    const uplift = Number(config.demand_uplift_percent);
    const signedUplift = (uplift > 0 ? "+" : "") + Math.round(uplift) + "%";
    $("flow-scenario-chip").textContent = config.chairs + " chairs · +" + fmt(config.extra_hours, 1)
      + " h · demand " + signedUplift + " · " + fmt(config.avg_duration_hours, 2) + " h occupancy";
  }

  function buildQuery() {
    const config = scenarioDetail.config;
    const controls = readFlowControls();
    const baselineDuration = Number(scenarioDetail.defaultDurationHours) || Number(config.avg_duration_hours) || 1;
    const clamp = (value, low, high) => Math.min(high, Math.max(low, value));
    const params = new URLSearchParams({
      chairs: String(config.chairs),
      nurses: String(controls.nurses),
      pharmacists: String(controls.pharmacists),
      demand_multiplier: String(clamp(1 + Number(config.demand_uplift_percent) / 100, 0.5, 2.0)),
      duration_multiplier: String(clamp(Number(config.avg_duration_hours) / baselineDuration, 0.5, 2.0)),
      extra_operating_hours: String(config.extra_hours),
      replications: String(controls.replications),
      seed: String(controls.seed)
    });
    return params.toString();
  }

  function setBusy(busy) {
    const button = $("flow-run-btn");
    if (button) button.disabled = busy;
    const chip = $("flow-status-chip");
    if (busy) {
      chip.className = "panel-chip";
      chip.textContent = "RUNNING";
    }
  }

  function scheduleFlow(delay) {
    if (!scenarioDetail) return;
    clearTimeout(flowTimer);
    if (flowController) {
      flowController.abort();
      flowController = null;
    }
    const seq = ++flowSeq;
    setBusy(true);
    $("flow-status").classList.remove("is-error");
    $("flow-status").textContent = "Updating flow scenario · queued seeded simulation…";
    flowTimer = setTimeout(() => runFlow(seq), delay);
  }

  function triggerFlow() {
    if (!scenarioDetail) return;
    clearTimeout(flowTimer);
    if (flowController) {
      flowController.abort();
      flowController = null;
    }
    runFlow(++flowSeq);
  }

  async function runFlow(seq) {
    const controller = new AbortController();
    flowController = controller;
    const controls = readFlowControls();
    setBusy(true);
    $("flow-status").classList.remove("is-error");
    $("flow-status").textContent = "Running " + controls.replications + " seeded replications across 14 synthetic days…";
    try {
      const response = await fetch("/api/healthcare-flow-simulation?" + buildQuery(), {
        headers: { Accept: "application/json" },
        signal: controller.signal
      });
      if (!response.ok) throw new Error("Flow simulation service returned " + response.status);
      const data = await response.json();
      if (seq !== flowSeq) return;
      renderFlow(data);
      window.__infusionFlowData = data;
      document.dispatchEvent(new CustomEvent("infusioniq:flow-updated", {
        detail: { payload: data, config: scenarioDetail ? scenarioDetail.config : null }
      }));
    } catch (error) {
      if (error && error.name === "AbortError") return;
      if (seq !== flowSeq) return;
      renderFlowError(error && error.message ? error.message : "Flow simulation request failed.");
    } finally {
      if (flowController === controller) flowController = null;
      if (seq === flowSeq) {
        const button = $("flow-run-btn");
        if (button) button.disabled = false;
      }
    }
  }

  function renderFlowChart(daily) {
    if (typeof Chart === "undefined") return;
    if (chart) chart.destroy();
    const canvas = $("flow-chart");
    if (!canvas) return;
    chart = new Chart(canvas.getContext("2d"), {
      type: "line",
      data: {
        labels: daily.map((row) => dateLabel(row.date)),
        datasets: [
          {
            label: "Mean wait",
            data: daily.map((row) => row.mean_wait_minutes),
            borderColor: palette.mean,
            backgroundColor: "rgba(13,122,112,.08)",
            borderWidth: 2,
            pointRadius: 2,
            pointHoverRadius: 4,
            tension: .25,
            fill: true
          },
          {
            label: "P90 daily wait",
            data: daily.map((row) => row.p90_wait_minutes),
            borderColor: palette.p90,
            borderWidth: 2,
            borderDash: [5, 4],
            pointRadius: 2,
            pointHoverRadius: 4,
            tension: .25,
            fill: false
          }
        ]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: { duration: 220 },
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
            callbacks: { label: (context) => context.dataset.label + ": " + fmt(context.parsed.y) + " min" }
          }
        },
        scales: {
          x: { grid: { display: false }, ticks: { color: palette.tick, font: { family: "DM Mono", size: 9 }, maxRotation: 0, autoSkip: true, maxTicksLimit: 8 } },
          y: { beginAtZero: true, grid: { color: palette.grid }, ticks: { color: palette.tick, font: { family: "DM Mono", size: 9 } }, title: { display: true, text: "Minutes", color: palette.tick, font: { size: 9 } } }
        }
      }
    });
  }

  function renderFlow(data) {
    const summary = data.summary;
    const assumptions = data.assumptions;
    const waitStatus = guardrail(summary.mean_wait_minutes, 30, 60);
    const p90Status = guardrail(summary.p90_wait_minutes, 45, 90);
    const overtimeStatus = guardrail(summary.mean_overtime_hours_per_day, 0.5, 1.5);
    const utilStatus = guardrail(summary.mean_chair_utilisation_percent, 85, 95);
    const overallRank = Math.max(RAG_RANK[waitStatus], RAG_RANK[p90Status], RAG_RANK[overtimeStatus], RAG_RANK[utilStatus]);
    const overall = overallRank === 2 ? "watch" : overallRank === 1 ? "attention" : "good";

    $("flow-scenario-chip").textContent = assumptions.chairs + " chairs · +" + fmt(assumptions.extra_operating_hours, 1)
      + " h · demand ×" + fmt(assumptions.demand_multiplier, 2) + " · duration ×" + fmt(assumptions.duration_multiplier, 2);
    $("flow-repro-chip").textContent = "Seed " + assumptions.seed + " · " + assumptions.replications
      + " replications · " + assumptions.nurses + " nurses · " + assumptions.pharmacists + " pharmacy";
    const statusChip = $("flow-status-chip");
    statusChip.className = "panel-chip chip-" + overall;
    statusChip.textContent = RAG_LABEL[overall].toUpperCase();
    $("flow-status").classList.remove("is-error");
    $("flow-status").textContent = "Completed " + assumptions.replications + " seeded replications across "
      + data.daily.length + " synthetic days · " + data.model + " · " + data.validation_status;

    $("flow-mean-wait").innerHTML = fmt(summary.mean_wait_minutes) + "<small>min</small>";
    $("flow-p90-wait").innerHTML = fmt(summary.p90_wait_minutes) + "<small>min</small>";
    $("flow-throughput").innerHTML = fmt(summary.mean_daily_throughput) + "<small>/day</small>";
    $("flow-overtime").innerHTML = fmt(summary.mean_overtime_hours_per_day, 2) + "<small>h/day</small>";
    $("flow-util").innerHTML = fmt(summary.mean_chair_utilisation_percent) + "<small>%</small>";
    const cancellations = Number(summary.mean_daily_cancellations);
    const noShows = Number(summary.mean_daily_no_shows);
    if (Number.isFinite(cancellations) && Number.isFinite(noShows)) {
      $("flow-cancellations").innerHTML = fmt(cancellations + noShows) + "<small>/day</small>";
      $("flow-cancellations-note").textContent = "Cancel " + fmt(cancellations) + " · no-show " + fmt(noShows) + " per day (synthetic)";
    } else {
      $("flow-cancellations").innerHTML = "—";
      $("flow-cancellations-note").textContent = "Cancellations / no-shows not returned by the service";
    }
    $("flow-centre-time").innerHTML = fmt(summary.mean_time_in_centre_minutes) + "<small>min</small>";
    $("flow-centre-note").textContent = "Arrival to discharge per patient · synthetic run";
    setKpiStatus("flow-kpi-wait", "flow-wait-pill", waitStatus);
    setKpiStatus("flow-kpi-p90", "flow-p90-pill", p90Status);
    setKpiStatus("flow-kpi-overtime", "flow-overtime-pill", overtimeStatus);
    setKpiStatus("flow-kpi-util", "flow-util-pill", utilStatus);
    $("flow-overtime-note").textContent = summary.days_with_overtime + " of " + data.daily.length + " days beyond opening window";
    $("flow-util-note").textContent = assumptions.chairs + " chairs · " + assumptions.nurses + " nurses · +" + fmt(assumptions.extra_operating_hours, 1) + " h window";
    $("flow-daily-chip").textContent = data.daily.length + " DAYS · " + assumptions.replications + " REPS";

    renderFlowChart(data.daily);

    $("flow-daily-body").innerHTML = data.daily.length ? data.daily.map((row) => {
      const overtimeClass = row.overtime_hours > 0 ? "flow-overtime-cell" : "";
      const utilisation = row.chair_utilisation_percent != null ? row.chair_utilisation_percent : row.utilisation_percent;
      return "<tr><td><b>" + esc(dateLabel(row.date)) + "</b></td>"
        + "<td>" + esc(row.scheduled ?? "—") + "</td>"
        + "<td>" + esc(row.arrivals ?? "—") + "</td>"
        + "<td>" + esc(row.cancellations ?? "—") + "</td>"
        + "<td>" + esc(row.no_shows ?? "—") + "</td>"
        + "<td>" + esc(row.completed ?? "—") + "</td>"
        + "<td>" + fmt(row.mean_wait_minutes) + " min</td>"
        + "<td>" + fmt(row.p90_wait_minutes) + " min</td>"
        + "<td>" + fmt(utilisation) + "%</td>"
        + '<td class="' + overtimeClass + '">' + fmt(row.overtime_hours, 2) + " h</td></tr>";
    }).join("") : '<tr><td colspan="10">No simulated days returned for this scenario.</td></tr>';

    const timeline = data.sample_timeline || [];
    $("flow-timeline-note").textContent = "First simulated day · " + timeline.length + " visit" + (timeline.length === 1 ? "" : "s") + " · replication 1";
    $("flow-timeline-body").innerHTML = timeline.length
      ? timeline.map((row) => {
        return "<tr><td><b>" + esc(row.patient) + "</b></td>"
          + "<td>" + profileBadge(row.complexity) + "</td>"
          + "<td>" + fmt(row.arrival_hour, 2) + " h</td>"
          + "<td>" + fmt(row.assessment_complete_hour, 2) + " h</td>"
          + "<td>" + fmt(row.pharmacy_ready_hour, 2) + " h</td>"
          + "<td>" + fmt(row.treatment_start_hour, 2) + " h</td>"
          + "<td>Chair " + esc(row.chair ?? "—") + "</td>"
          + "<td>" + fmt(row.discharge_hour, 2) + " h</td>"
          + "<td>" + fmt(row.wait_minutes) + " min</td></tr>";
      }).join("")
      : '<tr><td colspan="9">No sample visits returned for this scenario.</td></tr>';
  }

  function renderFlowError(message) {
    if (chart) {
      chart.destroy();
      chart = null;
    }
    const statusChip = $("flow-status-chip");
    statusChip.className = "panel-chip chip-watch";
    statusChip.textContent = "UNAVAILABLE";
    const status = $("flow-status");
    status.classList.add("is-error");
    status.textContent = "Patient-flow simulation unavailable: " + message;
    ["flow-kpi-wait", "flow-kpi-p90", "flow-kpi-throughput", "flow-kpi-overtime", "flow-kpi-util", "flow-kpi-cancellations", "flow-kpi-centre"].forEach((id) => {
      $(id).className = "flow-kpi";
    });
    ["flow-mean-wait", "flow-p90-wait", "flow-throughput", "flow-overtime", "flow-util", "flow-cancellations", "flow-centre-time"].forEach((id) => {
      $(id).textContent = "—";
    });
    $("flow-cancellations-note").textContent = "Appointment attrition unavailable";
    $("flow-centre-note").textContent = "Time in centre unavailable";
    ["flow-wait-pill", "flow-p90-pill", "flow-overtime-pill", "flow-util-pill"].forEach((id) => {
      $(id).className = "status-pill";
      $(id).textContent = "—";
    });
    $("flow-daily-body").innerHTML = '<tr><td colspan="10">Flow simulation unavailable. Check the application logs.</td></tr>';
    $("flow-timeline-body").innerHTML = '<tr><td colspan="9">Flow simulation unavailable.</td></tr>';
    $("flow-timeline-note").textContent = "Unavailable";
  }

  function init() {
    updateFlowOutputs();
    $("flow-status").textContent = "Waiting for scenario inputs from section 01…";
    ["flow-nurses", "flow-pharmacists", "flow-replications"].forEach((id) => {
      $(id).addEventListener("input", () => {
        updateFlowOutputs();
        scheduleFlow(220);
      });
    });
    $("flow-run-btn").addEventListener("click", triggerFlow);
    document.addEventListener("simulator:update", (event) => {
      const detail = event.detail || {};
      if (!detail.config) return;
      scenarioDetail = detail;
      const baseDuration = Number(detail.defaultDurationHours);
      if (Number.isFinite(baseDuration) && baseDuration > 0) {
        window.__infusionFlowBaseDuration = baseDuration;
      }
      updateScenarioChip(detail);
      scheduleFlow(280);
    });
    document.addEventListener("simulator:error", (event) => {
      const message = (event.detail && event.detail.message) || "Forecast unavailable.";
      renderFlowError(message);
    });
  }

  init();
})();
