(() => {
  const $ = id => document.getElementById(id);
  if (!$("replay-journeys")) return;
  const fmt = (v,d=1) => Number(v).toLocaleString("en-US",{minimumFractionDigits:d,maximumFractionDigits:d});
  let replayTimer = null, policyChart = null, policyBusy = false;
  const status = (message,error=false) => {
    $("policy-status").textContent = message;
    $("policy-status").classList.toggle("error",error);
  };
  const baseParams = () => new URLSearchParams({
    chairs: $("chairs").value, nurses: $("flow-nurses").value,
    pharmacists: $("flow-pharmacy").value, demand_multiplier: $("flow-demand").value,
    duration_multiplier: (Number($("duration").value) / Number(window.__infusionFlowBaseDuration || $("duration").value)).toFixed(3),
    extra_operating_hours: $("hours").value, replications: $("flow-reps").value, seed: 42
  });
  const resourceMarkup = (items, target, countTarget) => {
    $(countTarget).textContent = items.length + " configured";
    $(target).innerHTML = items.map(item => {
      const busy = item.status === "occupied" || item.status === "assigned" || item.status === "preparing";
      return '<div class="resource-unit ' + (busy ? "busy" : "free") + '"><i></i><b>' + item.id +
        '</b><small>' + item.status + (item.patient ? " · " + item.patient : "") + '</small></div>';
    }).join("");
  };
  const renderTwin = data => {
    const timeline = data.sample_timeline || [];
    const stages = [
      ["stage-arrival",timeline.length],["stage-assessment",timeline.length],
      ["stage-pharmacy",timeline.length],["stage-infusion",timeline.length],["stage-discharge",timeline.length]
    ];
    stages.forEach(([id,value]) => $(id).textContent = value);
    $("replay-caption").textContent = timeline.length + " sample patient journeys · first simulated day";
    $("replay-journeys").disabled = !timeline.length;
    resourceMarkup(data.resource_snapshot?.chairs || [],"chair-resource-grid","chair-resource-count");
    resourceMarkup(data.resource_snapshot?.nurses || [],"nurse-resource-grid","nurse-resource-count");
    resourceMarkup(data.resource_snapshot?.pharmacy_stations || [],"pharmacy-resource-grid","pharmacy-resource-count");
    $("journey-lanes").innerHTML = timeline.slice(0,12).map((row,index) =>
      '<div class="journey-lane" data-journey-index="' + index + '">' +
      '<span class="journey-id">' + row.patient + '</span><div class="journey-track">' +
      '<i class="journey-token" style="--journey-progress:0%"></i></div><span class="journey-stage">Queued</span></div>'
    ).join("") || '<div class="journey-empty">No arrivals in the sample day.</div>';
  };
  const replay = () => {
    const data = window.__infusionFlowData;
    if (!data?.sample_timeline?.length) return;
    if (replayTimer) clearInterval(replayTimer);
    const lanes = [...$("journey-lanes").querySelectorAll(".journey-lane")];
    const rows = data.sample_timeline.slice(0, lanes.length);
    const first = Math.min(...rows.map(row=>row.arrival_hour));
    const last = Math.max(...rows.map(row=>row.discharge_hour));
    const span = Math.max(.1,last-first);
    let elapsed = 0;
    $("replay-journeys").textContent = "↻ Replay running";
    replayTimer = setInterval(() => {
      const simHour = first + elapsed;
      lanes.forEach((lane,index) => {
        const row = rows[index];
        if (!row) return;
        let progress = 0, stage = "Scheduled";
        if (simHour >= row.arrival_hour) { stage = "Arrived"; progress = 8; }
        if (simHour >= row.assessment_complete_hour) { stage = "Assessment complete"; progress = 35; }
        if (simHour >= row.pharmacy_ready_hour) { stage = "Drug ready"; progress = 58; }
        if (simHour >= row.treatment_start_hour) { stage = "Infusion"; progress = 72; }
        if (simHour >= row.discharge_hour) { stage = "Discharged"; progress = 100; }
        else if (simHour >= row.arrival_hour) {
          const journeyStart = Math.max(row.assessment_complete_hour,row.pharmacy_ready_hour);
          const fraction = Math.max(0,Math.min(1,(simHour-journeyStart)/Math.max(.01,row.discharge_hour-journeyStart)));
          progress = Math.max(progress,72+fraction*27);
        }
        lane.querySelector(".journey-token").style.setProperty("--journey-progress",progress+"%");
        lane.querySelector(".journey-stage").textContent = stage;
      });
      elapsed += span / 65;
      if (elapsed > span + .1) {
        clearInterval(replayTimer); replayTimer = null;
        $("replay-journeys").textContent = "▶ Replay journey";
      }
    },120);
  };
  const updatePolicyLabels = () => {
    $("policy-chairs-out").textContent = "+" + $("policy-chairs").value;
    $("policy-nurses-out").textContent = "+" + $("policy-nurses").value;
    $("policy-pharmacy-out").textContent = "+" + $("policy-pharmacy").value;
  };
  const compare = async () => {
    if (policyBusy) return;
    policyBusy = true;
    $("compare-policies").disabled = true;
    $("compare-policies").textContent = "Comparing…";
    status("Running paired baseline and alternative policy simulations…");
    try {
      const base = baseParams();
      base.set("replications","30");
      const alt = new URLSearchParams(base);
      alt.set("chairs",Math.min(40,Number(base.get("chairs"))+Number($("policy-chairs").value)));
      alt.set("nurses",Math.min(40,Number(base.get("nurses"))+Number($("policy-nurses").value)));
      alt.set("pharmacists",Math.min(12,Number(base.get("pharmacists"))+Number($("policy-pharmacy").value)));
      const [bResponse,aResponse] = await Promise.all([
        fetch("/api/healthcare-flow-simulation?"+base.toString()),
        fetch("/api/healthcare-flow-simulation?"+alt.toString())
      ]);
      if (!bResponse.ok || !aResponse.ok) throw new Error("Simulation API returned an error");
      const [b,a] = await Promise.all([bResponse.json(),aResponse.json()]);
      const waitDelta = a.summary.mean_wait_minutes - b.summary.mean_wait_minutes;
      const throughputDelta = a.summary.mean_daily_throughput - b.summary.mean_daily_throughput;
      $("policy-base-wait").textContent = fmt(b.summary.mean_wait_minutes)+" min";
      $("policy-alt-wait").textContent = fmt(a.summary.mean_wait_minutes)+" min";
      $("policy-base-ci").textContent = "95% simulation interval "+fmt(b.summary.mean_wait_ci_low)+"–"+fmt(b.summary.mean_wait_ci_high)+" min";
      $("policy-alt-ci").textContent = "95% simulation interval "+fmt(a.summary.mean_wait_ci_low)+"–"+fmt(a.summary.mean_wait_ci_high)+" min";
      $("policy-wait-delta").textContent = (waitDelta>0?"+":"")+fmt(waitDelta)+" min";
      $("policy-throughput-delta").textContent = (throughputDelta>0?"+":"")+fmt(throughputDelta)+" visits/day";
      if(policyChart) policyChart.destroy();
      policyChart = new Chart($("policy-chart").getContext("2d"),{
        type:"bar",
        data:{labels:["Baseline policy","Alternative policy"],datasets:[{
          label:"Mean wait · minutes",
          data:[b.summary.mean_wait_minutes,a.summary.mean_wait_minutes],
          backgroundColor:["rgba(118,169,255,.42)","rgba(72,224,192,.42)"],
          borderColor:["#76a9ff","#48e0c0"],borderWidth:1,borderRadius:6
        }]},
        options:{responsive:true,maintainAspectRatio:false,plugins:{legend:{labels:{color:"#91a5bb",font:{size:9}}},tooltip:{backgroundColor:"#0b1523",titleColor:"#eaf2fc",bodyColor:"#aebfd2"}},
          scales:{x:{grid:{display:false},ticks:{color:"#91a5bb",font:{size:9}}},y:{beginAtZero:true,grid:{color:"rgba(155,180,211,.09)"},ticks:{color:"#91a5bb"},title:{display:true,text:"Mean wait · minutes",color:"#91a5bb"}}}}
      });
      status("Comparison complete · baseline "+b.assumptions.chairs+" chairs / "+b.assumptions.nurses+" nurses; alternative "+a.assumptions.chairs+" / "+a.assumptions.nurses+". "+(waitDelta<=0?"Mean wait decreased.":"Mean wait increased.")+" Review intervals and assumptions before interpreting.");
    } catch(error) { status("Policy comparison failed: "+error.message,true); }
    finally {
      policyBusy=false;$("compare-policies").disabled=false;$("compare-policies").textContent="⇄ Compare policies";
    }
  };
  $("replay-journeys").addEventListener("click",replay);
  ["policy-chairs","policy-nurses","policy-pharmacy"].forEach(id=>$(id).addEventListener("input",updatePolicyLabels));
  $("compare-policies").addEventListener("click",compare);
  window.addEventListener("infusioniq:flow-updated",()=>renderTwin(window.__infusionFlowData));
  updatePolicyLabels();
  if(window.__infusionFlowData) renderTwin(window.__infusionFlowData);
})();
