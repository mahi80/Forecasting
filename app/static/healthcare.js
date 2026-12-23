(() => {
  const $ = (id) => document.getElementById(id);
  const fmt = (n) => new Intl.NumberFormat("en-US", {maximumFractionDigits:0}).format(Math.round(Number(n) || 0));
  const fmt1 = (n) => (Number(n) || 0).toFixed(1);
  const fmtPct = (n, digits=1) => (n === null || n === undefined || Number.isNaN(Number(n))) ? "—" : Number(n).toFixed(digits) + "%";
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  const shortDate = (value, opts={month:"short",day:"numeric"}) => new Date(value+"T00:00:00").toLocaleDateString("en-US",opts);
  let payload, demandChart, capacityChart, selectedDays = 14;
  const palette = {teal:"#48e0c0",violet:"#b7a0ff",blue:"#76a9ff",amber:"#ffc36d",red:"#ff8f8f",grid:"rgba(155,180,211,.09)",tick:"#71859d"};
  const common = {
    responsive:true,maintainAspectRatio:false,
    interaction:{mode:"index",intersect:false},
    plugins:{
      legend:{display:false},
      tooltip:{backgroundColor:"#0b1523",borderColor:"rgba(160,185,218,.2)",borderWidth:1,titleColor:"#eaf2fc",bodyColor:"#aebfd2",padding:11,displayColors:true,filter:(item)=>item.datasetIndex>=2}
    },
    scales:{
      x:{grid:{display:false},ticks:{color:palette.tick,font:{family:"DM Mono",size:9},maxRotation:0,autoSkip:true,maxTicksLimit:9}},
      y:{beginAtZero:true,grid:{color:palette.grid},ticks:{color:palette.tick,font:{family:"DM Mono",size:9},padding:8}}
    }
  };
  const riskMeta = {
    capacity_watch:{
      title:"Capacity watch",flag:"WATCH",cls:"watch",
      action:(row)=>`Open an extra chair or rebalance low-acuity visits: forecast exceeds planned capacity by ${fmt1(Math.max(0,row.capacity_gap_hours))} chair-hours.`
    },
    high_utilization:{
      title:"High utilization",flag:"HIGH",cls:"high",
      action:(row)=>`Hold a staffing buffer: forecast leaves only ${fmt1(Math.max(0,-row.capacity_gap_hours))} chair-hours of headroom against planned capacity.`
    },
    within_reference:{
      title:"Within reference",flag:"STEADY",cls:"steady",
      action:(row)=>`Standard monitoring: ${fmt1(Math.max(0,-row.capacity_gap_hours))} chair-hours of headroom against planned capacity.`
    }
  };

  function renderDemand(days) {
    const history = payload.history.slice(-28);
    const future = payload.forecast.slice(0, days);
    const histLen = history.length;
    const labels = [...history.map(x=>shortDate(x.date)), ...future.map(x=>shortDate(x.date))];
    const observed = [...history.map(x=>x.attended_visits), ...future.map(()=>null)];
    const forecast = [...history.map((x,i)=>i===histLen-1?x.attended_visits:null), ...future.map(x=>x.attended_visits)];
    const bandLower = [...history.map((x,i)=>i===histLen-1?x.attended_visits:null), ...future.map(x=>x.attended_visits_lower_80)];
    const bandUpper = [...history.map((x,i)=>i===histLen-1?x.attended_visits:null), ...future.map(x=>x.attended_visits_upper_80)];
    const ctx = $("demand-chart").getContext("2d");
    if (demandChart) demandChart.destroy();
    demandChart = new Chart(ctx,{type:"line",data:{labels,datasets:[
      {label:"80% interval",data:bandLower,borderColor:"transparent",backgroundColor:"rgba(183,160,255,.13)",fill:"+1",borderWidth:0,pointRadius:0,pointHoverRadius:0,tension:.3,spanGaps:false},
      {label:"Interval upper",data:bandUpper,borderColor:"transparent",backgroundColor:"transparent",fill:false,borderWidth:0,pointRadius:0,pointHoverRadius:0,tension:.3,spanGaps:false},
      {label:"Observed visits",data:observed,borderColor:palette.teal,backgroundColor:"rgba(72,224,192,.07)",fill:false,borderWidth:2,pointRadius:0,pointHoverRadius:4,tension:.34},
      {label:"Forecast visits",data:forecast,borderColor:palette.violet,backgroundColor:"rgba(183,160,255,.05)",fill:false,borderWidth:2,borderDash:[5,5],pointRadius:0,pointHoverRadius:4,tension:.32,spanGaps:false}
    ]},options:{...common,plugins:{...common.plugins,tooltip:{...common.plugins.tooltip,callbacks:{
      label:(c)=>c.dataset.label+": "+fmt(c.parsed.y)+" visits",
      afterBody:(items)=>{
        const item=items.find(i=>i.datasetIndex===3) || items[0];
        if(!item || item.dataIndex < histLen) return "";
        const row=future[item.dataIndex-histLen];
        if(!row) return "";
        return "80% interval: "+fmt(row.attended_visits_lower_80)+" – "+fmt(row.attended_visits_upper_80)+" visits";
      }
    }}},scales:{...common.scales,y:{...common.scales.y,title:{display:true,text:"Attended visits",color:palette.tick,font:{size:9}}}}}});
  }

  function renderCapacity(days) {
    const future = payload.forecast.slice(0, days);
    const ctx = $("capacity-chart").getContext("2d");
    if (capacityChart) capacityChart.destroy();
    capacityChart = new Chart(ctx,{type:"bar",data:{labels:future.map(x=>shortDate(x.date,{weekday:"short",day:"numeric"})),datasets:[
      {label:"Forecast chair-hours",data:future.map(x=>x.chair_hours_used),backgroundColor:"rgba(183,160,255,.82)",borderRadius:4,maxBarThickness:24},
      {label:"Planned capacity",data:future.map(x=>x.capacity_reference_hours),backgroundColor:"rgba(85,111,139,.35)",borderColor:"rgba(119,147,178,.4)",borderWidth:1,borderRadius:4,maxBarThickness:24}
    ]},options:{...common,plugins:{...common.plugins,legend:{display:false},tooltip:{...common.plugins.tooltip,filter:()=>true,callbacks:{
      label:(c)=>c.dataset.label+": "+Number(c.parsed.y).toFixed(1)+" h",
      afterBody:(items)=>{
        const item=items.find(i=>i.datasetIndex===0) || items[0];
        const row=future[item ? item.dataIndex : -1];
        if(!row) return "";
        const gap=Number(row.capacity_gap_hours)||0;
        return [
          "Utilization: "+fmtPct(row.utilization_percent)+" · "+(gap>=0?"shortfall +":"headroom ")+Math.abs(gap).toFixed(1)+" h",
          "80% interval: "+Number(row.chair_hours_used_lower_80).toFixed(1)+" – "+Number(row.chair_hours_used_upper_80).toFixed(1)+" h"
        ];
      }
    }}},scales:{...common.scales,x:{...common.scales.x,grid:{display:false}},y:{...common.scales.y,title:{display:true,text:"Chair-hours",color:palette.tick,font:{size:9}}}}}});

    const worst = future.reduce((a,b)=>Number(a.capacity_gap_hours)>Number(b.capacity_gap_hours)?a:b);
    const gap = Number(worst.capacity_gap_hours)||0;
    const summary = gap>0
      ? `Peak shortfall +${gap.toFixed(1)} chair-hours on ${shortDate(worst.date,{month:"short",day:"numeric"})} (${fmtPct(worst.utilization_percent)} utilization).`
      : `Tightest day is ${shortDate(worst.date,{month:"short",day:"numeric"})}: ${Math.abs(gap).toFixed(1)} chair-hours of headroom (${fmtPct(worst.utilization_percent)} utilization).`;
    $("capacity-summary").textContent = summary;
  }

  function renderSignals() {
    const counts = {capacity_watch:0,high_utilization:0,within_reference:0};
    payload.forecast.forEach(x=>{ counts[x.risk_level] = (counts[x.risk_level]||0)+1; });
    $("risk-summary").innerHTML =
      '<div class="risk-chip watch"><b>'+counts.capacity_watch+'</b><span>Capacity watch</span></div>'+
      '<div class="risk-chip high"><b>'+counts.high_utilization+'</b><span>High utilization</span></div>'+
      '<div class="risk-chip steady"><b>'+counts.within_reference+'</b><span>Within reference</span></div>';

    const sorted = [...payload.forecast].sort((a,b)=>Number(b.utilization_percent)-Number(a.utilization_percent));
    const flagged = sorted.filter(x=>x.risk_level!=="within_reference");
    const steady = sorted.filter(x=>x.risk_level==="within_reference");
    const shown = flagged.length ? flagged.slice(0,7) : steady.slice(0,4);
    $("signals-list").innerHTML = shown.map((x)=>{
      const meta = riskMeta[x.risk_level] || riskMeta.within_reference;
      const width = Math.max(0,Math.min(100,Number(x.utilization_percent)||0));
      return '<div class="signal-row"><div class="signal-date">'+shortDate(x.date,{month:"short",day:"numeric"}).replace(" ","<br>")+'</div>'+
        '<div class="signal-copy"><b>'+meta.title+'</b><small>'+fmt(x.attended_visits)+' expected visits · '+fmt1(x.chair_hours_used)+' chair-hours · '+fmt(x.cancellations)+' cancellations</small><span class="signal-action">'+esc(meta.action(x))+'</span></div>'+
        '<div class="signal-meter"><span style="width:'+width+'%"></span></div>'+
        '<div class="signal-value">'+Math.round(Number(x.utilization_percent)||0)+'%</div>'+
        '<span class="signal-flag '+meta.cls+'">'+meta.flag+'</span></div>';
    }).join("");
  }

  function renderModel() {
    const attended = payload.metrics.attended_visits;
    $("model-wape").textContent = Number(attended.WAPE_percent).toFixed(2)+"%";
    $("model-mae").textContent = Number(attended.MAE).toFixed(2)+" visits";
    $("model-rmse").textContent = Number(attended.RMSE).toFixed(2)+" visits";
    $("score-label").textContent = Number(attended.WAPE_percent).toFixed(1)+"%";
    const scoreDegrees = Math.max(0,Math.min(100,100-attended.WAPE_percent))*3.6;
    $("score-ring").style.background = 'conic-gradient('+palette.teal+' 0deg '+scoreDegrees+'deg,#2b4055 '+scoreDegrees+'deg 360deg)';

    const interval = payload.interval_evaluation || {};
    const coverage = interval.coverage_percent || {};
    $("coverage-attended").textContent = fmtPct(coverage.attended_visits);
    $("coverage-chair").textContent = fmtPct(coverage.chair_hours_used);

    const models = payload.model_comparison || {};
    const rows = Object.entries(models).map(([key,value])=>({key,value,m:value.metrics.attended_visits}));
    const bestKey = rows.reduce((best,row)=>!best || row.m.WAPE_percent < best.m.WAPE_percent ? row : best, null)?.key;
    const shortName = (key,value) => key==="hist_gradient_boosting" ? "HistGradientBoosting" : key==="weekday_seasonal_naive" ? "Seasonal naive (lag-7)" : (value.label || key);
    let comparisonHtml = '<div class="comparison-row head"><span>Model</span><span>WAPE</span><span>MAE</span><span>RMSE</span></div>';
    rows.forEach(row=>{
      comparisonHtml += '<div class="comparison-row'+(row.key===bestKey?' best':'')+'"><span><b>'+esc(shortName(row.key,row.value))+'</b><small>'+(row.key===bestKey?'Best WAPE on holdout':'Baseline benchmark')+'</small></span>'+
        '<span>'+fmtPct(row.m.WAPE_percent,2)+'</span><span>'+Number(row.m.MAE).toFixed(2)+'</span><span>'+Number(row.m.RMSE).toFixed(2)+'</span></div>';
    });
    const gb = models.hist_gradient_boosting?.metrics?.chair_hours_used?.WAPE_percent;
    const naive = models.weekday_seasonal_naive?.metrics?.chair_hours_used?.WAPE_percent;
    if(gb!==undefined && naive!==undefined){
      comparisonHtml += '<div class="comparison-foot">Chair-hours WAPE: '+fmtPct(gb,2)+' vs '+fmtPct(naive,2)+' baseline</div>';
    }
    $("comparison-table").innerHTML = comparisonHtml;

    $("method-protocol").textContent = payload.backtest_protocol || "Chronological holdout evaluation.";
    $("method-rows").textContent = (payload.rows_total||"—")+" synthetic days generated · "+(payload.rows_train||"—")+" train / "+(payload.rows_test||"—")+" holdout rows after lag features. Forecast: "+(payload.forecast_method||"model-driven")+".";
    $("method-interval").textContent = interval.method || "";
    $("method-leakage").innerHTML = (payload.leakage_controls||[]).map(x=>"<li>"+esc(x)+"</li>").join("");
    $("model-note-copy").textContent = payload.data_warning || "Metrics are computed on generated synthetic data. They are not evidence of real-world healthcare performance.";
  }

  function sparkline(values, color) {
    if(!values.length) return "";
    const min=Math.min(...values), max=Math.max(...values), span=(max-min)||1;
    const points=values.map((v,i)=>{
      const x=(values.length===1?50:(i/(values.length-1))*100).toFixed(1);
      const y=(29-((v-min)/span)*25).toFixed(1);
      return x+","+y;
    }).join(" ");
    return '<svg viewBox="0 0 100 32" preserveAspectRatio="none" aria-hidden="true"><polyline points="'+points+'" fill="none" stroke="'+color+'" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  }

  function render() {
    const future = payload.forecast;
    const totalVisits = future.reduce((s,x)=>s+Number(x.attended_visits||0),0);
    const totalScheduled = future.reduce((s,x)=>s+Number(x.scheduled_appointments||0),0);
    const totalCancellations = future.reduce((s,x)=>s+Number(x.cancellations||0),0);
    const totalChairHours = future.reduce((s,x)=>s+Number(x.chair_hours_used||0),0);
    const totalCapacity = future.reduce((s,x)=>s+Number(x.capacity_reference_hours||0),0);
    const avgUtil = totalCapacity>0 ? totalChairHours/totalCapacity*100 : 0;
    const peak = future.reduce((a,b)=>Number(a.utilization_percent)>Number(b.utilization_percent)?a:b);
    const attended = payload.metrics.attended_visits;
    const watchCount = future.filter(x=>x.risk_level==="capacity_watch").length;
    const highCount = future.filter(x=>x.risk_level==="high_utilization").length;

    $("as-of").textContent = shortDate(payload.as_of,{month:"short",day:"numeric",year:"numeric"});
    $("outlook-window").innerHTML = future.length+' <span>days</span>';
    $("kpi-visits").textContent = fmt(totalVisits);
    $("visits-subtle").textContent = fmt(totalScheduled)+" scheduled · "+fmt(totalCancellations)+" expected cancellations";
    $("spark-visits").innerHTML = sparkline(future.map(x=>Number(x.attended_visits||0)),palette.teal);
    $("kpi-util").innerHTML = avgUtil.toFixed(1)+'<small>%</small>';
    $("kpi-peak").textContent = shortDate(peak.date,{month:"short",day:"numeric"});
    $("peak-util").textContent = Math.round(Number(peak.utilization_percent)||0)+"% UTILIZATION";
    const peakGap = Number(peak.capacity_gap_hours)||0;
    $("peak-date").textContent = fmt(peak.attended_visits)+" expected visits · "+(peakGap>=0?"+"+peakGap.toFixed(1):Math.abs(peakGap).toFixed(1))+" h "+(peakGap>=0?"shortfall":"headroom");
    $("kpi-wape").innerHTML = Number(attended.WAPE_percent).toFixed(1)+'<small>%</small>';
    $("util-meter").style.width = Math.max(0,Math.min(100,avgUtil))+"%";
    $("util-status").textContent = avgUtil>=90 ? "ELEVATED LOAD" : "CAPACITY VIEW";

    const pressure = peakGap>0
      ? peakGap.toFixed(1)+" chair-hours above planned capacity on "+shortDate(peak.date,{month:"short",day:"numeric"})
      : Math.abs(peakGap).toFixed(1)+" chair-hours of headroom on the tightest day, "+shortDate(peak.date,{month:"short",day:"numeric"});
    $("insight-title").textContent = watchCount>0 ? "Capacity watch is emerging." : highCount>0 ? "High utilization days need a staffing check." : "Your near-term capacity outlook is stable.";
    $("insight-copy").textContent = "Across the next "+future.length+" days, "+fmt(totalVisits)+" visits are forecast at "+avgUtil.toFixed(1)+"% average chair utilization. "+
      (watchCount>0 ? watchCount+" day"+(watchCount>1?"s":"")+" exceed planned capacity" : highCount>0 ? highCount+" day"+(highCount>1?"s":"")+" sit at 90%+ utilization" : "all days sit within the recent capacity reference")+
      "; the tightest is "+pressure+". Review the flagged dates before finalising the staffing plan.";

    renderDemand(selectedDays);
    renderCapacity(selectedDays);
    renderSignals();
    renderModel();
    document.querySelectorAll(".range-btn").forEach(btn=>btn.classList.toggle("active",Number(btn.dataset.days)===selectedDays));
  }

  async function init() {
    try {
      const response = await fetch("/api/healthcare-demo",{headers:{Accept:"application/json"}});
      if(!response.ok) throw new Error("Dashboard data unavailable ("+response.status+")");
      payload = await response.json();
      render();
      document.querySelectorAll(".range-btn").forEach(btn=>btn.addEventListener("click",()=>{
        selectedDays = Number(btn.dataset.days);
        renderDemand(selectedDays);
        renderCapacity(selectedDays);
        document.querySelectorAll(".range-btn").forEach(b=>b.classList.toggle("active",b===btn));
      }));
    } catch(error) {
      $("insight-title").textContent = "The demo data could not be loaded.";
      $("insight-copy").textContent = error.message+" · Check that the app dependencies and demo environment are configured.";
      $("signals-list").innerHTML = '<div class="loading-row">No operational signals are available.</div>';
    }
  }
  init();
})();
