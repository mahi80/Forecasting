(() => {
  const $ = (id) => document.getElementById(id);
  const fmt = (n) => new Intl.NumberFormat("en-US", {maximumFractionDigits:0}).format(n);
  const shortDate = (value, opts={month:"short",day:"numeric"}) => new Date(value+"T00:00:00").toLocaleDateString("en-US",opts);
  let payload, demandChart, capacityChart, selectedDays = 7;
  const palette = {teal:"#48e0c0",violet:"#b7a0ff",blue:"#76a9ff",amber:"#ffc36d",grid:"rgba(155,180,211,.09)",tick:"#71859d"};
  const common = {responsive:true,maintainAspectRatio:false,interaction:{mode:"index",intersect:false},plugins:{legend:{display:false},tooltip:{backgroundColor:"#0b1523",borderColor:"rgba(160,185,218,.2)",borderWidth:1,titleColor:"#eaf2fc",bodyColor:"#aebfd2",padding:11,displayColors:true}},scales:{x:{grid:{display:false},ticks:{color:palette.tick,font:{family:"DM Mono",size:9},maxRotation:0,autoSkip:true,maxTicksLimit:9}},y:{beginAtZero:true,grid:{color:palette.grid},ticks:{color:palette.tick,font:{family:"DM Mono",size:9},padding:8}}}};
  function renderDemand(days) {
    const history=payload.history.slice(-28), future=payload.forecast.slice(0,days);
    const labels=[...history.map(x=>shortDate(x.date)),...future.map(x=>shortDate(x.date))];
    const observed=[...history.map(x=>x.scheduled_appointments),...future.map(()=>null)];
    const forecast=[...history.slice(0,-1).map(()=>null),history.at(-1).scheduled_appointments,...future.map(x=>x.scheduled_appointments)];
    const ctx=$("demand-chart").getContext("2d");
    if(demandChart)demandChart.destroy();
    demandChart=new Chart(ctx,{type:"line",data:{labels,datasets:[
      {label:"Observed appointments",data:observed,borderColor:palette.teal,backgroundColor:"rgba(72,224,192,.09)",fill:true,borderWidth:2,pointRadius:0,pointHoverRadius:4,tension:.34},
      {label:"Forecast appointments",data:forecast,borderColor:palette.violet,backgroundColor:"rgba(183,160,255,.05)",fill:false,borderWidth:2,borderDash:[5,5],pointRadius:0,pointHoverRadius:4,tension:.32,spanGaps:false}
    ]},options:{...common,plugins:{...common.plugins,tooltip:{...common.plugins.tooltip,callbacks:{label:(c)=>c.dataset.label+": "+fmt(c.parsed.y)}}},scales:{...common.scales,y:{...common.scales.y,title:{display:true,text:"Appointments",color:palette.tick,font:{size:9}}}}}});
  }
  function renderCapacity(days) {
    const future=payload.forecast.slice(0,days), ctx=$("capacity-chart").getContext("2d");
    if(capacityChart)capacityChart.destroy();
    capacityChart=new Chart(ctx,{type:"bar",data:{labels:future.map(x=>shortDate(x.date,{weekday:"short",day:"numeric"})),datasets:[
      {label:"Forecast chair-hours",data:future.map(x=>x.chair_hours_used),backgroundColor:"rgba(183,160,255,.82)",borderRadius:4,maxBarThickness:24},
      {label:"Capacity reference",data:future.map(x=>x.capacity_reference_hours),backgroundColor:"rgba(85,111,139,.35)",borderColor:"rgba(119,147,178,.4)",borderWidth:1,borderRadius:4,maxBarThickness:24}
    ]},options:{...common,plugins:{...common.plugins,tooltip:{...common.plugins.tooltip,callbacks:{label:(c)=>c.dataset.label+": "+Number(c.parsed.y).toFixed(1)+" h"}}},scales:{...common.scales,x:{...common.scales.x,grid:{display:false}},y:{...common.scales.y,title:{display:true,text:"Chair-hours",color:palette.tick,font:{size:9}}}}}});
  }
  function renderSignals() {
    const ranked=[...payload.forecast].sort((a,b)=>b.utilization_percent-a.utilization_percent).slice(0,4);
    $("signals-list").innerHTML=ranked.map((x)=>{
      const pressure=x.utilization_percent>=95?"watch":"steady";
      const label=x.utilization_percent>=100?"Capacity watch":x.utilization_percent>=90?"High utilization":"Within reference";
      return '<div class="signal-row"><div class="signal-date">'+shortDate(x.date,{month:"short",day:"numeric"})+'</div><div class="signal-copy"><b>'+label+'</b><small>'+fmt(x.attended_visits)+' expected visits · '+Number(x.chair_hours_used).toFixed(1)+' chair-hours</small></div><div class="signal-meter"><span style="width:'+Math.min(100,x.utilization_percent)+'%"></span></div><div class="signal-value">'+Math.round(x.utilization_percent)+'%</div><span class="signal-flag '+pressure+'">'+(pressure==="watch"?"WATCH":"STEADY")+'</span></div>';
    }).join("");
  }
  function render() {
    const future=payload.forecast, totalVisits=future.reduce((s,x)=>s+x.attended_visits,0);
    const avgUtil=future.reduce((s,x)=>s+x.utilization_percent,0)/future.length;
    const peak=future.reduce((a,b)=>a.utilization_percent>b.utilization_percent?a:b);
    const attendance=payload.metrics.attended_visits;
    $("as-of").textContent=shortDate(payload.as_of,{month:"short",day:"numeric",year:"numeric"});
    $("kpi-visits").textContent=fmt(totalVisits);
    $("kpi-util").innerHTML=avgUtil.toFixed(1)+'<small>%</small>';
    $("kpi-peak").textContent=shortDate(peak.date,{month:"short",day:"numeric"});
    $("peak-util").textContent=Math.round(peak.utilization_percent)+"% UTILIZATION";
    $("peak-date").textContent=fmt(peak.attended_visits)+" expected visits";
    $("kpi-wape").innerHTML=attendance.WAPE_percent.toFixed(1)+'<small>%</small>';
    $("util-meter").style.width=Math.min(100,avgUtil)+"%";
    $("util-status").textContent=avgUtil>=90?"ELEVATED LOAD":"CAPACITY VIEW";
    $("model-wape").textContent=attendance.WAPE_percent.toFixed(2)+"%";
    $("model-mae").textContent=attendance.MAE.toFixed(2)+" visits";
    $("model-rmse").textContent=attendance.RMSE.toFixed(2)+" visits";
    $("score-label").textContent=attendance.WAPE_percent.toFixed(1)+"%";
    const scoreDegrees=Math.max(0,Math.min(100,100-attendance.WAPE_percent))*3.6;
    $("score-ring").style.background='conic-gradient('+palette.teal+' 0deg '+scoreDegrees+'deg,#2b4055 '+scoreDegrees+'deg 360deg)';
    const pressure=peak.utilization_percent>=100?"capacity may exceed the recent reference on "+shortDate(peak.date):"the highest forecast load is "+Math.round(peak.utilization_percent)+"% of the recent capacity reference";
    $("insight-title").textContent=peak.utilization_percent>=95?"A capacity watch is emerging.":"Your near-term capacity outlook is stable.";
    $("insight-copy").textContent="Across the next 14 days, "+fmt(totalVisits)+" visits are forecast; "+pressure+". Review the flagged dates before finalising the operating plan.";
    renderDemand(selectedDays);renderCapacity(selectedDays);renderSignals();
    document.querySelectorAll(".range-btn").forEach(btn=>btn.classList.toggle("active",Number(btn.dataset.days)===selectedDays));
  }
  async function init() {
    try {
      const response=await fetch("/api/healthcare-demo",{headers:{Accept:"application/json"}});
      if(!response.ok)throw new Error("Dashboard data unavailable ("+response.status+")");
      payload=await response.json();render();
      document.querySelectorAll(".range-btn").forEach(btn=>btn.addEventListener("click",()=>{selectedDays=Number(btn.dataset.days);renderDemand(selectedDays);renderCapacity(selectedDays);document.querySelectorAll(".range-btn").forEach(b=>b.classList.toggle("active",b===btn));}));
    } catch(error) {
      $("insight-title").textContent="The demo data could not be loaded.";
      $("insight-copy").textContent=error.message+" · Check that the app dependencies and demo environment are configured.";
      $("signals-list").innerHTML='<div class="loading-row">No operational signals are available.</div>';
    }
  }
  init();
})();