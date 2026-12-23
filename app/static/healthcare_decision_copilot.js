(() => {
  const $ = (id) => document.getElementById(id);
  if (!$("run-copilot")) return;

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
  const RISK_CLASS = { high: "risk-high", watch: "risk-watch", moderate: "risk-moderate" };
  const WORD_NUMBERS = { one: 1, two: 2, three: 3, four: 4, five: 5 };
  const COST_LABELS = {
    chair_hour: "Chair / hour",
    nurse_hour: "Nurse / hour",
    pharmacy_station_hour: "Pharmacy station / hour",
    overtime_hour: "Overtime / hour",
    contribution_per_completed_visit: "Contribution / completed visit"
  };
  const dateLabel = (value) => {
    const text = String(value ?? "");
    if (!/^\d{4}-\d{2}-\d{2}$/.test(text)) return text || "—";
    const parsed = new Date(text + "T00:00:00");
    if (Number.isNaN(parsed.getTime())) return text;
    return parsed.toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" });
  };

  let busy = false;

  function sync() {
    $("copilot-demand-out").textContent = Number($("copilot-demand").value).toFixed(2) + "×";
    $("copilot-budget-out").textContent = "$" + Number($("copilot-budget").value).toLocaleString("en-US");
    $("copilot-reps-out").textContent = $("copilot-reps").value;
    $("copilot-absence-out").textContent = $("copilot-absence").value;
  }

  function setStatus(message, error = false) {
    const status = $("copilot-status");
    status.textContent = message;
    status.classList.toggle("is-error", error);
  }

  function setControlValue(id, value) {
    const el = $(id);
    const low = num(el.min, value);
    const high = num(el.max, value);
    const step = num(el.step, 0);
    let next = clamp(value, low, high);
    if (step > 0) {
      next = clamp(low + Math.round((next - low) / step) * step, low, high);
    }
    el.value = String(Number(next.toFixed(4)));
  }

  function applyPrompt() {
    const prompt = String($("copilot-prompt").value || "").toLowerCase();
    const demandMatch = prompt.match(/(?:demand|volume|appointments?)\s*(?:rises?|increases?|increase|grows?|up|\+)?\s*(?:by\s*)?(\d{1,3})\s*%/);
    const absenceMatch = prompt.match(/(\d+|one|two|three|four|five)\s+(?:nurses?|rns?)\s+(?:are\s+|is\s+)?(?:unavailable|absent|off|out)\b/);
    let matched = false;
    if (demandMatch) {
      setControlValue("copilot-demand", 1 + Number(demandMatch[1]) / 100);
      matched = true;
    }
    if (absenceMatch) {
      const raw = absenceMatch[1];
      const nurses = /^\d+$/.test(raw) ? Number(raw) : WORD_NUMBERS[raw];
      if (Number.isFinite(nurses)) {
        setControlValue("copilot-absence", nurses);
        matched = true;
      }
    }
    sync();
    setStatus(matched
      ? "Scenario parsed into demand and nurse-availability controls (clamped to the control range). Run analysis to evaluate it."
      : "No demand uplift or nurse-absence pattern recognised; adjust the controls manually, then run analysis.");
  }

  function durationMultiplier() {
    const duration = num($("duration").value, 1) || 1;
    const baseDuration = num(window.__infusionFlowBaseDuration, duration) || duration;
    return clamp(duration / baseDuration, 0.5, 2.0);
  }

  function renderResults(data) {
    const risk = (data && data.risk_assessment) || {};
    const optimisation = (data && data.optimisation) || {};
    const policy = optimisation.recommended_policy || {};
    const impact = (data && data.impact) || {};
    const financial = (data && data.financial) || {};
    const trust = (data && data.model_trust) || {};
    const profile = (data && data.synthetic_profile && typeof data.synthetic_profile === "object") ? data.synthetic_profile : {};

    const riskEl = $("copilot-risk");
    const riskRaw = risk.risk_level != null ? String(risk.risk_level) : "—";
    riskEl.textContent = riskRaw;
    riskEl.className = RISK_CLASS[riskRaw.toLowerCase()] || "";
    $("copilot-peak-date").textContent = dateLabel(risk.peak_date);
    $("copilot-peak-wait").textContent = fmt(risk.peak_p90_wait_minutes) + " min";
    $("copilot-explanation").textContent = risk.explanation || "No explanation returned.";
    const actions = Array.isArray(risk.actions_to_test) ? risk.actions_to_test : [];
    $("copilot-actions-list").innerHTML = actions.map((item) => "<li>" + esc(item) + "</li>").join("");

    const bottlenecks = Array.isArray(data && data.bottlenecks) ? data.bottlenecks : [];
    if (bottlenecks.length) {
      const maxQueue = Math.max(1, ...bottlenecks.map((item) => num(item && item.mean_queue_minutes, 0)));
      $("copilot-bottlenecks").innerHTML = bottlenecks.map((item, index) => {
        const stage = item && item.stage != null ? String(item.stage) : "Stage";
        const minutes = num(item && item.mean_queue_minutes, 0);
        const width = clamp(minutes / maxQueue * 100, 0, 100);
        return '<div class="bottleneck-row"><span>' + esc((index + 1) + ". " + stage) + "</span>"
          + "<b>" + fmt(minutes) + " min</b>"
          + '<i style="--bar-width:' + width.toFixed(1) + '%"></i></div>';
      }).join("");
    } else {
      $("copilot-bottlenecks").innerHTML = '<p class="copilot-muted">No bottleneck breakdown returned.</p>';
    }

    $("copilot-policy").innerHTML =
      '<div class="policy-recommendation"><b>Test this capacity mix</b><strong>+'
      + esc(num(policy.extra_chairs, 0)) + " chairs · +" + esc(num(policy.extra_nurses, 0)) + " nurses · +"
      + esc(num(policy.extra_pharmacy_stations, 0)) + " pharmacy stations</strong></div>"
      + '<div class="policy-facts"><span>Incremental daily cost (illustrative)</span><b>$' + fmt(policy.incremental_cost_per_day, 0) + "</b></div>"
      + '<div class="policy-facts"><span>Estimated overtime cost / day</span><b>$' + fmt(policy.estimated_overtime_cost_per_day, 0) + "</b></div>"
      + '<div class="policy-facts"><span>Simulated mean wait</span><b>' + fmt(policy.mean_wait_minutes) + " min</b></div>"
      + '<div class="policy-facts"><span>Simulated throughput</span><b>' + fmt(policy.mean_daily_throughput, 0) + " visits/day</b></div>"
      + '<div class="policy-facts"><span>Objective score</span><b>' + fmt(policy.objective_score, 2) + "</b></div>"
      + '<div class="policy-facts"><span>Feasible policies evaluated</span><b>' + esc(num(optimisation.feasible_policy_count, 0)) + "</b></div>";
    $("copilot-solver").textContent = [optimisation.solver, optimisation.objective].filter(Boolean).join(" · ")
      || "Optimiser details not returned.";

    const alternatives = Array.isArray(optimisation.ranked_alternatives) ? optimisation.ranked_alternatives.slice(0, 5) : [];
    $("copilot-alternatives-list").innerHTML = alternatives.map((item, index) => {
      const row = item || {};
      return '<div class="alternative-row"><b>#' + (index + 1) + "</b>"
        + "<span>+" + esc(num(row.extra_chairs, 0)) + " chairs · +" + esc(num(row.extra_nurses, 0))
        + " nurses · +" + esc(num(row.extra_pharmacy_stations, 0)) + " pharmacy</span>"
        + "<strong>$" + fmt(row.incremental_cost_per_day, 0) + "/day</strong>"
        + "<small>" + fmt(row.mean_wait_minutes) + " min wait · objective " + fmt(row.objective_score, 2) + "</small></div>";
    }).join("");

    const waitDelta = Number(impact.mean_wait_minutes_delta);
    const waitDeltaEl = $("copilot-wait-delta");
    if (Number.isFinite(waitDelta)) {
      waitDeltaEl.textContent = (waitDelta > 0 ? "+" : "") + fmt(waitDelta) + " min";
      waitDeltaEl.className = waitDelta < 0 ? "delta-positive" : waitDelta > 0 ? "delta-negative" : "";
    } else {
      waitDeltaEl.textContent = "—";
      waitDeltaEl.className = "";
    }
    const throughputDelta = Number(impact.throughput_delta_per_day);
    const throughputDeltaEl = $("copilot-throughput-delta");
    if (Number.isFinite(throughputDelta)) {
      throughputDeltaEl.textContent = (throughputDelta > 0 ? "+" : "") + fmt(throughputDelta) + " visits/day";
      throughputDeltaEl.className = throughputDelta > 0 ? "delta-positive" : throughputDelta < 0 ? "delta-negative" : "";
    } else {
      throughputDeltaEl.textContent = "—";
      throughputDeltaEl.className = "";
    }

    const net = Number(financial.estimated_net_impact_per_day);
    const netEl = $("copilot-net-impact");
    if (Number.isFinite(net)) {
      netEl.textContent = (net < 0 ? "−$" : "$") + fmt(Math.abs(net), 0);
      netEl.className = net > 0 ? "delta-positive" : net < 0 ? "delta-negative" : "";
    } else {
      netEl.textContent = "—";
      netEl.className = "";
    }
    const payback = financial.estimated_payback_days;
    if (payback === null || payback === undefined) {
      $("copilot-payback").textContent = "Not achieved";
    } else {
      $("copilot-payback").textContent = Number.isFinite(Number(payback)) ? fmt(payback) + " days" : "—";
    }

    const assumptions = financial.assumptions && typeof financial.assumptions === "object" ? financial.assumptions : {};
    const costEntries = Object.entries(assumptions);
    $("copilot-costs").innerHTML = "<b>Illustrative financial assumptions · " + esc(financial.currency || "USD") + "</b>"
      + (costEntries.length
        ? "<ul>" + costEntries.map(([key, value]) => {
          const label = COST_LABELS[key] || key.replace(/_/g, " ");
          const digits = Number.isInteger(Number(value)) ? 0 : 2;
          return "<li>" + esc(label) + ": $" + fmt(value, digits) + "</li>";
        }).join("") + "</ul>"
        : "<p>No cost assumptions returned.</p>")
      + (financial.note ? "<p>" + esc(financial.note) + "</p>" : "")
      + (financial.one_time_setup_cost != null
        ? "<p>One-time implementation cost: $" + fmt(financial.one_time_setup_cost, 0) + "</p>"
        : "");

    const mix = profile.treatment_mix && typeof profile.treatment_mix === "object" ? profile.treatment_mix : {};
    const mixText = Object.entries(mix)
      .map(([key, value]) => key + " " + fmt(num(value, 0) * 100, 0) + "%")
      .join(" · ");
    const cancelRate = Number(profile.cancellation_rate);
    const noShowRate = Number(profile.no_show_rate_of_remaining);
    $("copilot-profile").innerHTML =
      "<b>Synthetic workload profile</b>"
      + "<p>Arrivals: " + esc(profile.arrival_pattern || "Configured synthetic arrivals") + "</p>"
      + "<p>Treatment mix: " + esc(mixText || "Not returned") + "</p>"
      + "<p>Cancellation rate: " + (Number.isFinite(cancelRate) ? fmt(cancelRate * 100, 0) + "%" : "—")
      + " · No-show rate of remaining: " + (Number.isFinite(noShowRate) ? fmt(noShowRate * 100, 0) + "%" : "—") + "</p>"
      + "<p>" + esc(profile.provenance || "Illustrative assumptions") + "</p>";

    const validation = Array.isArray(trust.validation_required) ? trust.validation_required : [];
    const reproducible = trust.reproducible === true ? "yes" : trust.reproducible === false ? "no"
      : (trust.reproducible != null ? String(trust.reproducible) : "—");
    $("copilot-validation").innerHTML =
      "<b>Model trust · " + esc(trust.data_status || "Synthetic data") + "</b>"
      + (validation.length
        ? "<ul>" + validation.map((item) => "<li>" + esc(item) + "</li>").join("") + "</ul>"
        : "<p>No validation checklist returned.</p>")
      + "<p>Seed " + esc(trust.seed != null ? trust.seed : "—") + " · "
      + esc(trust.replications != null ? trust.replications : "—") + " replications · reproducible: " + esc(reproducible) + "</p>";
  }

  async function run() {
    if (busy) return;
    busy = true;
    const button = $("run-copilot");
    button.disabled = true;
    button.textContent = "Analysing…";
    setStatus("Running paired synthetic scenarios and searching feasible capacity mixes…");
    try {
      const params = new URLSearchParams({
        chairs: String(num($("chairs").value, 10)),
        nurses: String(Math.max(1, num($("flow-nurses").value, 8) - num($("copilot-absence").value, 0))),
        pharmacists: String(num($("flow-pharmacists").value, 2)),
        demand_multiplier: String(num($("copilot-demand").value, 1)),
        duration_multiplier: String(durationMultiplier()),
        extra_operating_hours: String(num($("hours").value, 0)),
        replications: String(num($("copilot-reps").value, 10)),
        seed: "42",
        budget_per_day: String(num($("copilot-budget").value, 1800)),
        one_time_setup_cost: String(num($("cost-setup").value, 0)),
        chair_hour_cost: String(num($("cost-chair").value, 0)),
        nurse_hour_cost: String(num($("cost-nurse").value, 0)),
        pharmacy_station_hour_cost: String(num($("cost-pharmacy").value, 0)),
        overtime_hour_cost: String(num($("cost-overtime").value, 0)),
        contribution_per_visit: String(num($("cost-contribution").value, 0))
      });
      const response = await fetch("/api/healthcare-decision-intelligence?" + params.toString(), {
        headers: { Accept: "application/json" }
      });
      if (!response.ok) {
        let detail = "";
        try {
          const body = await response.text();
          if (body) {
            try {
              const parsed = JSON.parse(body);
              detail = parsed.detail || parsed.error || parsed.message || "";
            } catch (parseError) {
              detail = body.slice(0, 160);
            }
          }
        } catch (readError) {
          detail = "";
        }
        throw new Error("Decision API returned " + response.status + (detail ? ": " + detail : ""));
      }
      const data = await response.json();
      renderResults(data);
      setStatus("Analysis complete · " + ((data && data.data_label) || "Synthetic operational scenario")
        + ". Review the assumptions and ranked alternatives before treating any result as an operational proposal.");
    } catch (error) {
      setStatus("Analysis failed: " + (error && error.message ? error.message : "request failed."), true);
    } finally {
      busy = false;
      button.disabled = false;
      button.textContent = "Analyse scenario ↗";
    }
  }

  ["copilot-demand", "copilot-budget", "copilot-reps", "copilot-absence"].forEach((id) => {
    $(id).addEventListener("input", sync);
  });
  $("run-copilot").addEventListener("click", run);
  $("apply-copilot-prompt").addEventListener("click", applyPrompt);
  $("copilot-prompt").addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
      event.preventDefault();
      applyPrompt();
    }
  });
  sync();
})();
