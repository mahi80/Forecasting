(() => {
  const $ = (id) => document.getElementById(id);
  const fmt = (value, digits=1) => Number(value).toLocaleString("en-US",{minimumFractionDigits:digits,maximumFractionDigits:digits});
  const dateLabel = (value) => new Date(value+"T00:00:00").toLocaleDateString("en-US",{weekday:"short",month:"short",day:"numeric"});
  const palette = {teal:"#48e0c0",violet:"#b7a0ff",amber:"#ffc36d",blue:"#76a9ff",capacity:"#6c849f",grid:"rgba(155,180,211,.09)",tick:"#71859d"};
  let payload = null, chart = null;
  const inputs = ["chairs","hours","uplift","duration"];
  const read = () => ({
    chairs:Number($("chairs").value),
    extraHours:Number($("hours").value),
    uplift:Number($("uplift").value)/100,
    duration:Number($("duration").value)
  });
  function calculate(config) {
    const rows = payload.forecast.map(day => {
      const available = config.chairs * (day.operating_hours + config.extraHours);
      const p50Demand = day.p50 * (1+config.uplift) * config.duration;
      const p80Demand = day.p80 * (1+config.uplift) * config.duration;
      const p95Demand = day.p95 * (1+config.uplift) * config.duration;
      return {
        ...day, available,
        p50Hours:p50Demand,p80Hours:p80Demand,p95Hours:p95Demand,
        p50Util:available ? p50Demand/available*100 : 0,
        p80Util:available ? p80Demand/available*100 : 0,
        p95Util:available ? p95Demand/available*100 : 0
      };
    });
    const avg = key => rows.reduce((sum,row)=>sum+row[key],0)/rows.length;
    return {
      rows,
      avgP50:avg("p50Util"),
      gapP80:rows.reduce((sum,row)=>sum+Math.max(0,row.p80Hours-row.available),0),
      pressureP95:rows.filter(row=>row.p95Util>90).length,
      totalP80Demand:rows.reduce((sum,row)=>sum+row.p80Hours,0),
      totalAvailable:rows.reduce((sum,row)=>sum+row.available,0),
      avgP80:avg("p80Util")
    };
  }
  function renderChart(result) {
    if(chart) chart.destroy();
    const ctx=$("scenario-chart").getContext("2d");
    chart=new Chart(ctx,{
      type:"line",
      data:{labels:result.rows.map(row=>dateLabel(row.date)),datasets:[
        {label:"P50 demand",data:result.rows.map(row=>row.p50Hours),borderColor:palette.teal,backgroundColor:"rgba(72,224,192,.06)",borderWidth:2,pointRadius:2,tension:.3},
        {label:"P80 demand",data:result.rows.map(row=>row.p80Hours),borderColor:palette.violet,borderWidth:2,borderDash:[5,4],pointRadius:2,tension:.3},
        {label:"P95 demand",data:result.rows.map(row=>row.p95Hours),borderColor:palette.amber,borderWidth:1.7,borderDash:[2,4],pointRadius:2,tension:.3},
        {label:"Available chair-hours",data:result.rows.map(row=>row.available),borderColor:palette.capacity,borderWidth:2,pointRadius:0,borderDash:[7,4],tension:0}
      ]},
      options:{responsive:true,maintainAspectRatio:false,interaction:{mode:"index",intersect:false},plugins:{legend:{display:false},tooltip:{backgroundColor:"#0b1523",borderColor:"rgba(160,185,218,.2)",borderWidth:1,titleColor:"#eaf2fc",bodyColor:"#aebfd2",padding:11,callbacks:{label:c=>c.dataset.label+": "+fmt(c.parsed.y)+" h"}}},scales:{x:{grid:{display:false},ticks:{color:palette.tick,font:{family:"DM Mono",size:9},maxRotation:0,autoSkip:true,maxTicksLimit:8}},y:{beginAtZero:true,grid:{color:palette.grid},ticks:{color:palette.tick,font:{family:"DM Mono",size:9}},title:{display:true,text:"Chair-hours / day",color:palette.tick,font:{size:9}}}}}
    });
  }
  function setDelta(value, suffix="", inverse=false) {
    const sign=value>0?"+":value<0?"−":"";
    const node=document.createElement("span");
    node.textContent=sign+fmt(Math.abs(value))+suffix;
    node.className=(inverse ? value<0 : value>0)?"delta-positive":(value===0?"":"delta-negative");
    return node;
  }
  function renderComparison(base, scenario) {
    const rows=[
      ["Average P50 utilisation",base.avgP50,scenario.avgP50,"%",true],
      ["P80 capacity gap",base.gapP80,scenario.gapP80," h",true],
      ["P95 pressure days",base.pressureP95,scenario.pressureP95," days",true],
      ["Total available chair-hours",base.totalAvailable,scenario.totalAvailable," h",false]
    ];
    $("comparison-body").innerHTML=rows.map(([label,before,after,suffix,inverse])=>{
      const delta=after-before;
      return "<tr><td>"+label+"</td><td>"+fmt(before)+(suffix.includes("%")?"%":suffix.includes("days")?"":"")+"</td><td>"+fmt(after)+(suffix.includes("%")?"%":suffix.includes("days")?"":"")+"</td><td class=\""+(inverse?(delta<0?"delta-positive":delta>0?"delta-negative":""):(delta>0?"delta-positive":delta<0?"delta-negative":""))+"\">"+(delta>0?"+":delta<0?"−":"")+fmt(Math.abs(delta))+suffix+"</td></tr>";
    }).join("");
    const improvement=base.gapP80-scenario.gapP80;
    const msg=improvement>0.5
      ?"Your scenario reduces the modelled P80 capacity gap by "+fmt(improvement)+" chair-hours over the 14-day horizon. The largest remaining pressure point is "+dateLabel(scenario.rows.reduce((a,b)=>a.p80Util>b.p80Util?a:b).date)+"."
      :improvement< -0.5
        ?"Your scenario increases the modelled P80 capacity gap by "+fmt(Math.abs(improvement))+" chair-hours. Review the demand and duration assumptions before using this scenario."
        :"Your scenario does not materially change the modelled P80 capacity gap. Try changing available chair-hours or occupancy duration.";
    $("scenario-insight").querySelector("p").textContent=msg;
  }
  function renderOptions(current) {
    const options=[
      {name:"Add two chairs",detail:"Increase available chair count by two across the horizon.",config:{...read(),chairs:Math.min(24,read().chairs+2)}},
      {name:"Extend by one hour",detail:"Add one operating hour to each forecast day.",config:{...read(),extraHours:Math.min(4,read().extraHours+1)}},
      {name:"Reduce occupancy duration",detail:"Model a 0.2-hour reduction in average chair occupancy. Requires workflow evidence.",config:{...read(),duration:Math.max(1.5,read().duration-.2)}}
    ];
    $("options-grid").innerHTML=options.map(option=>{
      const result=calculate(option.config);
      const reduction=current.gapP80-result.gapP80;
      const text=reduction>0.2?"−"+fmt(reduction)+" chair-hours gap":reduction<-.2?"+"+fmt(Math.abs(reduction))+" chair-hours gap":"No material gap change";
      return '<article class="option-card"><span class="option-label">SCENARIO LEVER</span><b>'+option.name+'</b><p>'+option.detail+'</p><small>'+text+'</small></article>';
    }).join("");
  }
  function render() {
    const config=read(), baseline=calculate({chairs:payload.default_chairs,extraHours:0,uplift:0,duration:payload.default_duration_hours});
    const scenario=calculate(config);
    $("chairs-out").textContent=config.chairs+" chairs";
    $("hours-out").textContent="+"+fmt(config.extraHours,1)+" h";
    $("uplift-out").textContent=(config.uplift>0?"+":"")+Math.round(config.uplift*100)+"%";
    $("duration-out").textContent=fmt(config.duration,2)+" h";
    $("avg-util").textContent=fmt(scenario.avgP50)+"%";
    $("gap-p80").textContent=fmt(scenario.gapP80)+" h";
    $("pressure-days").textContent=scenario.pressureP95+" / 14";
    renderChart(scenario);
    renderComparison(baseline,scenario);
    renderOptions(scenario);
  }
  function init() {
    fetch("/api/healthcare-simulator",{headers:{Accept:"application/json"}})
      .then(response=>{if(!response.ok)throw new Error("Forecast service returned "+response.status);return response.json();})
      .then(data=>{
        payload=data;
        $("chairs").value=data.default_chairs;
        $("duration").value=data.default_duration_hours;
        render();
        inputs.forEach(id=>$(id).addEventListener("input",render));
        $("reset-btn").addEventListener("click",()=>{
          $("chairs").value=payload.default_chairs;$("hours").value=0;$("uplift").value=0;$("duration").value=payload.default_duration_hours;render();
        });
      })
      .catch(error=>{
        $("scenario-insight").querySelector("p").textContent="Unable to load the synthetic forecast: "+error.message;
        $("comparison-body").innerHTML='<tr><td colspan="4">Forecast unavailable. Check the application logs.</td></tr>';
        $("options-grid").innerHTML='<div class="loading-row">Scenario options unavailable.</div>';
      });
  }
  init();
})();