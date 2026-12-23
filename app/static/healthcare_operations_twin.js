(() => {
  const $ = (id) => document.getElementById(id);
  if (!$("replay-journeys") || !$("compare-policies") || !$("policy-chart")) return;

  const fmt = (value, digits = 1) => {
    const number = Number(value);
    if (!Number.isFinite(number)) return "—";
    return number.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });
  };
  const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]));
  const num = (value, fallback = 0) => {
    const number = Number(value);
    return Number.isFinite(number) ? number : fallback;
  };
  const clamp = (value, low, high) => Math.min(high, Math.max(low, value));
  const palette = {
    baseline: "#565ab8",
    alternative: "#0d7a70",
    grid: "rgba(104,117,132,.14)",
    tick: "#687584"
  };
  const BUSY_STATUSES = { occupied: true, assigned: true, preparing: true };
  const POLICY_REPLICATIONS = 30;

  let replayTimer = null;
  let policyChart = null;
  let policyBusy = false;

  function setPolicyStatus(message, error = false) {
    const status = $("policy-status");
    status.textContent = message;
    status.classList.toggle("is-error", error);
  }

  function stopReplay() {
    if (replayTimer) {
      clearInterval(replayTimer);
      replayTimer = null;
    }
    const button = $("replay-journeys");
    if (button) button.textContent = "▶ Replay journey";
  }

  function countStage(rows, field) {
    return rows.filter((row) => row && Number.isFinite(Number(row[field]))).length;
  }

  function renderResources(items, gridId, countId) {
    const grid = $(gridId);
    const count = $(countId);
    if (!grid || !count) return;
    const list = Array.isArray(items) ? items : [];
    const busyCount = list.filter((item) => item && BUSY_STATUSES[String(item.status || "").toLowerCase()]).length;
    count.textContent = list.length ? busyCount + " busy / " + list.length + " total" : "—";
    if (!list.length) {
      grid.innerHTML = '<div class="journey-empty">No resource snapshot returned.</div>';
      return;
    }
    grid.innerHTML = list.map((item) => {
      const statusRaw = String(item && item.status != null ? item.status : "unknown");
      const busy = Boolean(BUSY_STATUSES[statusRaw.toLowerCase()]);
      const detail = [statusRaw, item && item.patient ? "· " + item.patient : "", item && item.skill ? "· " + item.skill : ""]
        .filter(Boolean)
        .join(" ");
      return '<div class="resource-unit ' + (busy ? "busy" : "free") + '"><i></i><b>'
        + esc(item && item.id != null ? item.id : "—") + "</b><small>" + esc(detail) + "</small></div>";
    }).join("");
  }

  function renderTwin(data) {
    stopReplay();
    const timeline = Array.isArray(data && data.sample_timeline) ? data.sample_timeline : [];
    const summary = (data && data.summary) || {};

    $("stage-arrival").textContent = String(countStage(timeline, "arrival_hour"));
    $("stage-assessment").textContent = String(countStage(timeline, "assessment_complete_hour"));
    $("stage-pharmacy").textContent = String(countStage(timeline, "pharmacy_ready_hour"));
    $("stage-infusion").textContent = String(countStage(timeline, "treatment_start_hour"));
    $("stage-discharge").textContent = String(countStage(timeline, "discharge_hour"));

    $("replay-caption").textContent = timeline.length
      ? timeline.length + " sample patient journey" + (timeline.length === 1 ? "" : "s") + " · first simulated day · synthetic, not live"
      : "No sample journeys returned for this scenario.";
    $("replay-journeys").disabled = !timeline.length;

    $("journey-lanes").innerHTML = timeline.slice(0, 12).map((row, index) => (
      '<div class="journey-lane" data-journey-index="' + index + '">'
      + '<span class="journey-id">' + esc(row && row.patient != null ? row.patient : "SYN") + "</span>"
      + '<div class="journey-track"><i class="journey-token" style="--journey-progress:0%"></i></div>'
      + '<span class="journey-stage">Queued</span></div>'
    )).join("") || '<div class="journey-empty">No arrivals in the sample day.</div>';

    $("queue-assessment").textContent = fmt(summary.assessment_queue_minutes) + " min";
    $("queue-pharmacy").textContent = fmt(summary.pharmacy_queue_minutes) + " min";
    $("queue-chair").textContent = fmt(summary.chair_queue_minutes) + " min";

    const snapshot = (data && data.resource_snapshot) || {};
    renderResources(snapshot.chairs, "chair-resource-grid", "chair-resource-count");
    renderResources(snapshot.nurses, "nurse-resource-grid", "nurse-resource-count");
    renderResources(snapshot.pharmacy_stations, "pharmacy-resource-grid", "pharmacy-resource-count");
  }

  function replay() {
    const data = window.__infusionFlowData;
    const timeline = Array.isArray(data && data.sample_timeline) ? data.sample_timeline : [];
    if (!timeline.length) return;
    stopReplay();
    const lanes = Array.from($("journey-lanes").querySelectorAll(".journey-lane"));
    if (!lanes.length) return;
    const rows = timeline.slice(0, lanes.length);
    const first = Math.min(...rows.map((row) => num(row.arrival_hour, 0)));
    const last = Math.max(...rows.map((row) => num(row.discharge_hour, first)));
    const span = Math.max(0.1, last - first);
    let elapsed = 0;
    $("replay-journeys").textContent = "↻ Replay running";
    replayTimer = setInterval(() => {
      const simHour = first + elapsed;
      lanes.forEach((lane, index) => {
        const row = rows[index];
        if (!row) return;
        const arrival = num(row.arrival_hour, first);
        const assessment = num(row.assessment_complete_hour, arrival);
        const pharmacy = num(row.pharmacy_ready_hour, arrival);
        const treatmentStart = num(row.treatment_start_hour, Math.max(assessment, pharmacy));
        const discharge = num(row.discharge_hour, treatmentStart);
        let progress = 0;
        let stage = "Queued";
        if (simHour >= arrival) { stage = "Arrived"; progress = 8; }
        if (simHour >= assessment) { stage = "Assessment complete"; progress = 35; }
        if (simHour >= pharmacy) { stage = "Drug ready"; progress = 58; }
        if (simHour >= treatmentStart) { stage = "Infusion"; progress = 72; }
        if (simHour >= discharge) {
          stage = "Discharged";
          progress = 100;
        } else if (simHour >= treatmentStart) {
          const fraction = clamp((simHour - treatmentStart) / Math.max(0.01, discharge - treatmentStart), 0, 1);
          progress = 72 + fraction * 28;
          stage = "Infusion";
        }
        const token = lane.querySelector(".journey-token");
        const stageNode = lane.querySelector(".journey-stage");
        if (token) token.style.setProperty("--journey-progress", progress.toFixed(1) + "%");
        if (stageNode) stageNode.textContent = stage;
      });
      elapsed += span / 65;
      if (elapsed > span + 0.1) {
        stopReplay();
      }
    }, 120);
  }

  function updatePolicyLabels() {
    $("policy-chairs-out").textContent = "+" + $("policy-chairs").value;
    $("policy-nurses-out").textContent = "+" + $("policy-nurses").value;
    $("policy-pharmacy-out").textContent = "+" + $("policy-pharmacy").value;
  }

  function basePolicyParams() {
    const duration = num($("duration").value, 1);
    const baseDuration = num(window.__infusionFlowBaseDuration, duration) || duration || 1;
    return new URLSearchParams({
      chairs: String(num($("chairs").value, 10)),
      nurses: String(num($("flow-nurses").value, 8)),
      pharmacists: String(num($("flow-pharmacists").value, 2)),
      demand_multiplier: String(clamp(1 + num($("uplift").value, 0) / 100, 0.5, 2.0)),
      duration_multiplier: String(clamp(duration / baseDuration, 0.5, 2.0)),
      extra_operating_hours: String(num($("hours").value, 0)),
      replications: String(POLICY_REPLICATIONS),
      seed: "42"
    });
  }

  async function readErrorDetail(response) {
    try {
      const body = await response.text();
      if (!body) return "";
      try {
        const parsed = JSON.parse(body);
        return parsed.detail || parsed.error || parsed.message || "";
      } catch (parseError) {
        return body.slice(0, 160);
      }
    } catch (readError) {
      return "";
    }
  }

  function renderPolicyChart(baseWait, altWait) {
    if (typeof Chart === "undefined") return;
    const canvas = $("policy-chart");
    if (!canvas) return;
    if (policyChart) {
      policyChart.destroy();
      policyChart = null;
    }
    policyChart = new Chart(canvas.getContext("2d"), {
      type: "bar",
      data: {
        labels: ["Baseline policy", "Alternative policy"],
        datasets: [{
          label: "Mean wait (min)",
          data: [baseWait, altWait],
          backgroundColor: ["rgba(86,90,184,.72)", "rgba(13,122,112,.78)"],
          borderColor: [palette.baseline, palette.alternative],
          borderWidth: 1,
          borderRadius: 6,
          maxBarThickness: 96
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: { duration: 220 },
        plugins: {
          legend: { display: false },
          tooltip: {
            backgroundColor: "#19232d",
            borderColor: "rgba(255,255,255,.14)",
            borderWidth: 1,
            titleColor: "#f4f7fa",
            bodyColor: "#d5dde5",
            padding: 11,
            callbacks: { label: (context) => "Mean wait: " + fmt(context.parsed.y) + " min" }
          }
        },
        scales: {
          x: { grid: { display: false }, ticks: { color: palette.tick, font: { family: "DM Mono", size: 9 } } },
          y: {
            beginAtZero: true,
            grid: { color: palette.grid },
            ticks: { color: palette.tick, font: { family: "DM Mono", size: 9 } },
            title: { display: true, text: "Mean wait · minutes", color: palette.tick, font: { size: 9 } }
          }
        }
      }
    });
  }

  async function comparePolicies() {
    if (policyBusy) return;
    policyBusy = true;
    const button = $("compare-policies");
    button.disabled = true;
    button.textContent = "Comparing…";
    setPolicyStatus("Running paired baseline and alternative policy simulations · " + POLICY_REPLICATIONS + " seeded replications each…");
    try {
      const base = basePolicyParams();
      const alternative = new URLSearchParams(base);
      alternative.set("chairs", String(clamp(num(base.get("chairs"), 10) + num($("policy-chairs").value, 0), 1, 40)));
      alternative.set("nurses", String(clamp(num(base.get("nurses"), 8) + num($("policy-nurses").value, 0), 1, 40)));
      alternative.set("pharmacists", String(clamp(num(base.get("pharmacists"), 2) + num($("policy-pharmacy").value, 0), 1, 12)));

      const [baseResponse, altResponse] = await Promise.all([
        fetch("/api/healthcare-flow-simulation?" + base.toString(), { headers: { Accept: "application/json" } }),
        fetch("/api/healthcare-flow-simulation?" + alternative.toString(), { headers: { Accept: "application/json" } })
      ]);
      if (!baseResponse.ok || !altResponse.ok) {
        const failed = !baseResponse.ok ? baseResponse : altResponse;
        const detail = await readErrorDetail(failed);
        throw new Error("Simulation API returned " + failed.status + (detail ? ": " + detail : ""));
      }
      const [baseData, altData] = await Promise.all([baseResponse.json(), altResponse.json()]);
      const baseSummary = (baseData && baseData.summary) || {};
      const altSummary = (altData && altData.summary) || {};
      const baseWait = num(baseSummary.mean_wait_minutes, 0);
      const altWait = num(altSummary.mean_wait_minutes, 0);
      const waitDelta = altWait - baseWait;
      const throughputDelta = num(altSummary.mean_daily_throughput, 0) - num(baseSummary.mean_daily_throughput, 0);

      $("policy-base-wait").textContent = fmt(baseWait) + " min";
      $("policy-alt-wait").textContent = fmt(altWait) + " min";
      $("policy-base-ci").textContent = "95% simulation interval " + fmt(baseSummary.mean_wait_ci_low) + "–" + fmt(baseSummary.mean_wait_ci_high) + " min";
      $("policy-alt-ci").textContent = "95% simulation interval " + fmt(altSummary.mean_wait_ci_low) + "–" + fmt(altSummary.mean_wait_ci_high) + " min";
      const waitDeltaEl = $("policy-wait-delta");
      waitDeltaEl.textContent = (waitDelta > 0 ? "+" : "") + fmt(waitDelta) + " min";
      waitDeltaEl.className = waitDelta < 0 ? "delta-positive" : waitDelta > 0 ? "delta-negative" : "";
      const throughputDeltaEl = $("policy-throughput-delta");
      throughputDeltaEl.textContent = (throughputDelta > 0 ? "+" : "") + fmt(throughputDelta) + " visits/day";
      throughputDeltaEl.className = throughputDelta > 0 ? "delta-positive" : throughputDelta < 0 ? "delta-negative" : "";

      renderPolicyChart(baseWait, altWait);

      const baseAssumptions = (baseData && baseData.assumptions) || {};
      const altAssumptions = (altData && altData.assumptions) || {};
      setPolicyStatus(
        "Comparison complete · " + POLICY_REPLICATIONS + " paired replications · baseline "
        + (baseAssumptions.chairs ?? "—") + " chairs / " + (baseAssumptions.nurses ?? "—") + " nurses / " + (baseAssumptions.pharmacists ?? "—")
        + " pharmacy; alternative " + (altAssumptions.chairs ?? "—") + " chairs / " + (altAssumptions.nurses ?? "—") + " nurses / "
        + (altAssumptions.pharmacists ?? "—") + " pharmacy. "
        + (waitDelta <= 0 ? "Mean wait decreased or was unchanged." : "Mean wait increased.")
        + " Intervals are simulation quantiles across synthetic replications, not confidence intervals from real patients."
      );
    } catch (error) {
      setPolicyStatus("Policy comparison failed: " + (error && error.message ? error.message : "request failed."), true);
    } finally {
      policyBusy = false;
      button.disabled = false;
      button.textContent = "⇄ Compare policies";
    }
  }

  $("replay-journeys").addEventListener("click", replay);
  ["policy-chairs", "policy-nurses", "policy-pharmacy"].forEach((id) => {
    $(id).addEventListener("input", updatePolicyLabels);
  });
  $("compare-policies").addEventListener("click", comparePolicies);
  document.addEventListener("infusioniq:flow-updated", (event) => {
    const payload = event && event.detail && event.detail.payload ? event.detail.payload : window.__infusionFlowData;
    if (payload) renderTwin(payload);
  });

  updatePolicyLabels();
  if (window.__infusionFlowData) renderTwin(window.__infusionFlowData);
})();
