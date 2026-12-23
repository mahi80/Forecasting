(() => {
  const $ = (id) => document.getElementById(id);
  if (!$("run-flow-simulation")) return;
  const fmt = (value, digits = 1) => Number(value).toLocaleString("en-US", {minimumFractionDigits:digits, maximumFractionDigits:digits});
  const clock = (hour) => {
    const h = Math.floor(Number(hour));
    const m = Math.round((Number(hour) - h) * 60);
    return String(h).padStart(2, "0") + ":" + String(m).padStart(2, "0");
  };
  let base = null, chart = null, busy = false;
  const setStatus = (message, error = false) => {
    $("flow-status").textContent = message;
    $("flow-status").classList.toggle("error", error);
  };
  const syncLabels = () => {
    $("flow-nurses-out").textContent = $("flow-nurses").value;
    $("flow-pharmacy-out").textContent = $("flow-pharmacy").value;
    $("flow-demand-out").textContent = fmt($("flow-demand").value, 1) + "×";
    $("flow-reps-out").textContent = $("flow-reps").value;
  };
  const params = () => {
    const currentDuration = Number($("duration").value);
    const baseDuration = Number(base.default_duration_hours || currentDuration);
    return new URLSearchParams({
      chairs: $("chairs").value,
      nurses: $("flow-nurses").value,
      pharmacists: $("flow-pharmacy").value,
      demand_multiplier: $("flow-demand").value,
      duration_multiplier: (currentDuration / baseDuration).toFixed(3),
      extra_operating_hours: $("hours").value,
      replications: $("flow-reps").value
    });
  };
  const render = (data) => {
    window.__infusionFlowData = data;
    window.dispatchEvent(new CustomEvent("infusioniq:flow-updated"));
    const s = data.summary;
    $("flow-mean-wait").textContent = fmt(s.mean_wait_minutes) + " min";
    $("flow-p90-wait").textContent = fmt(s.p90_wait_minutes) + " min";
    $("flow-throughput").textContent = fmt(s.mean_daily_throughput, 0);
    $("flow-overtime").textContent = fmt(s.mean_overtime_hours_per_day) + " h";
    $("flow-cancellations").textContent = fmt(s.mean_daily_cancellations + s.mean_daily_no_shows, 1);
    $("flow-centre-time").textContent = fmt(s.mean_time_in_centre_minutes) + " min";
    if ($("queue-assessment")) {
      $("queue-assessment").textContent = fmt(s.assessment_queue_minutes) + " min";
      $("queue-pharmacy").textContent = fmt(s.pharmacy_queue_minutes) + " min";
      $("queue-chair").textContent = fmt(s.chair_queue_minutes) + " min";
    }
    $("flow-daily-body").innerHTML = data.daily.map(row =>
      "<tr><td>" + row.date + "</td><td>" + row.scheduled + "</td><td>" + row.arrivals + "</td><td>" + row.cancellations + "</td><td>" + row.no_shows + "</td><td>" + row.completed +
      "</td><td>" + fmt(row.mean_wait_minutes) + " min</td><td>" + fmt(row.p90_wait_minutes) +
      " min</td><td>" + fmt(row.overtime_hours) + " h</td></tr>"
    ).join("");
    $("flow-timeline-body").innerHTML = data.sample_timeline.map(row =>
      "<tr><td>" + row.patient + "</td><td>" + clock(row.arrival_hour) +
      "</td><td>" + clock(row.assessment_complete_hour) + "</td><td>" + clock(row.pharmacy_ready_hour) +
      "</td><td>" + clock(row.treatment_start_hour) + "</td><td>" + clock(row.discharge_hour) +
      "</td><td>" + fmt(row.wait_minutes) + " min</td></tr>"
    ).join("") || '<tr><td colspan="7">No synthetic arrivals generated for the first day.</td></tr>';
    if (chart) chart.destroy();
    chart = new Chart($("flow-chart").getContext("2d"), {
      type: "line",
      data: {
        labels: data.daily.map(row => new Date(row.date + "T00:00:00").toLocaleDateString("en-US", {month:"short", day:"numeric"})),
        datasets: [
          {label:"95% simulation range · lower", data:data.daily.map(row=>row.wait_ci_low), borderColor:"transparent", pointRadius:0, borderWidth:0},
          {label:"95% simulation range · upper", data:data.daily.map(row=>row.wait_ci_high), borderColor:"transparent", backgroundColor:"rgba(72,224,192,.10)", pointRadius:0, borderWidth:0, fill:"-1"},
          {label:"Mean wait", data:data.daily.map(row=>row.mean_wait_minutes), borderColor:"#48e0c0", backgroundColor:"rgba(72,224,192,.08)", borderWidth:2, tension:.3, pointRadius:2},
          {label:"P90 wait", data:data.daily.map(row=>row.p90_wait_minutes), borderColor:"#b7a0ff", borderDash:[5,4], borderWidth:2, tension:.3, pointRadius:2}
        ]
      },
      options: {
        responsive:true, maintainAspectRatio:false,
        interaction:{mode:"index",intersect:false},
        plugins:{legend:{labels:{color:"#91a5bb",font:{size:9}}},tooltip:{backgroundColor:"#0b1523",titleColor:"#eaf2fc",bodyColor:"#aebfd2"}},
        scales:{
          x:{grid:{display:false},ticks:{color:"#71859d",font:{family:"DM Mono",size:9},maxTicksLimit:8}},
          y:{beginAtZero:true,grid:{color:"rgba(155,180,211,.09)"},ticks:{color:"#71859d",font:{family:"DM Mono",size:9}},title:{display:true,text:"Waiting time · minutes",color:"#71859d",font:{size:9}}}
        }
      }
    });
    setStatus("Completed " + data.assumptions.replications + " reproducible replications · " + data.assumptions.chairs +
      " chairs · " + data.assumptions.nurses + " nurses · " + data.assumptions.pharmacists +
      " pharmacy stations. " + data.validation_status);
  };
  const run = async () => {
    if (busy) return;
    busy = true;
    $("run-flow-simulation").disabled = true;
    $("run-flow-simulation").textContent = "Running simulation…";
    setStatus("Running synthetic patient-flow replications…");
    try {
      const response = await fetch("/api/healthcare-flow-simulation?" + params().toString(), {headers:{Accept:"application/json"}});
      if (!response.ok) throw new Error("Simulation API returned " + response.status);
      render(await response.json());
    } catch (error) {
      setStatus("Simulation failed: " + error.message, true);
    } finally {
      busy = false;
      $("run-flow-simulation").disabled = false;
      $("run-flow-simulation").textContent = "↻ Run flow simulation";
    }
  };
  ["flow-nurses","flow-pharmacy","flow-demand","flow-reps"].forEach(id => $(id).addEventListener("input", syncLabels));
  $("run-flow-simulation").addEventListener("click", run);
  fetch("/api/healthcare-simulator", {headers:{Accept:"application/json"}})
    .then(response => { if (!response.ok) throw new Error("Could not read capacity baseline"); return response.json(); })
    .then(data => { base = data; window.__infusionFlowBaseDuration = data.default_duration_hours; syncLabels(); run(); })
    .catch(error => setStatus(error.message, true));
})();
