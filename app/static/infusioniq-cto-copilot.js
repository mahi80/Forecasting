(() => {
  const $ = id => document.getElementById(id);
  if (!$("run-copilot")) return;
  const fmt = (value,d=1) => Number(value).toLocaleString("en-US",{minimumFractionDigits:d,maximumFractionDigits:d});
  let busy = false;
  const sync = () => {
    $("copilot-demand-out").textContent = Number($("copilot-demand").value).toFixed(2)+"×";
    $("copilot-budget-out").textContent = "$"+Number($("copilot-budget").value).toLocaleString("en-US");
    $("copilot-reps-out").textContent = $("copilot-reps").value;
    $("copilot-absence-out").textContent = $("copilot-absence").value;
  };
  const setStatus = (message,error=false) => {
    $("copilot-status").textContent = message;
    $("copilot-status").classList.toggle("error",error);
  };
  const applyPrompt = () => {
    const prompt = $("copilot-prompt").value.toLowerCase();
    const demandMatch = prompt.match(/(?:demand|volume|appointments?)\s*(?:rises?|increases?|up|\+)?\s*(\d{1,3})\s*%/);
    const absenceMatch = prompt.match(/(\d+)\s+(?:nurses?|rn|rn's)\s+(?:unavailable|absent|off|out)/);
    if (demandMatch) $("copilot-demand").value = Math.max(.7,Math.min(1.8,1+Number(demandMatch[1])/100)).toFixed(2);
    if (absenceMatch) $("copilot-absence").value = Math.max(0,Math.min(5,Number(absenceMatch[1])));
    sync();
    setStatus("Scenario parsed into demand and nurse-availability controls. Run analysis to evaluate it.");
  };
  const run = async () => {
    if (busy) return;
    busy = true;
    $("run-copilot").disabled = true;
    $("run-copilot").textContent = "Analysing…";
    setStatus("Running paired synthetic scenarios and searching feasible capacity mixes…");
    try {
      const params = new URLSearchParams({
        chairs:$("chairs").value,
        nurses:Math.max(1,Number($("flow-nurses").value)-Number($("copilot-absence").value)),
        pharmacists:$("flow-pharmacy").value,
        demand_multiplier:$("copilot-demand").value,
        duration_multiplier:(Number($("duration").value)/Number(window.__infusionFlowBaseDuration || $("duration").value)).toFixed(3),
        extra_operating_hours:$("hours").value,
        replications:$("copilot-reps").value,
        budget_per_day:$("copilot-budget").value,
        one_time_setup_cost:$("cost-setup").value,
        chair_hour_cost:$("cost-chair").value,
        nurse_hour_cost:$("cost-nurse").value,
        pharmacy_station_hour_cost:$("cost-pharmacy").value,
        overtime_hour_cost:$("cost-overtime").value,
        contribution_per_visit:$("cost-contribution").value,
        seed:"42"
      });
      const response = await fetch("/api/healthcare-decision-intelligence?"+params.toString(),{headers:{Accept:"application/json"}});
      if(!response.ok) throw new Error("Decision API returned "+response.status);
      const data = await response.json();
      const risk = data.risk_assessment;
      const policy = data.optimisation.recommended_policy;
      $("copilot-risk").textContent = risk.risk_level;
      $("copilot-risk").className = "risk-"+risk.risk_level.toLowerCase();
      $("copilot-peak-date").textContent = risk.peak_date;
      $("copilot-peak-wait").textContent = fmt(risk.peak_p90_wait_minutes)+" min";
      $("copilot-explanation").textContent = risk.explanation;
      $("copilot-actions-list").innerHTML = risk.actions_to_test.map(item=>"<li>"+item+"</li>").join("");
      $("copilot-bottlenecks").innerHTML = data.bottlenecks.map((item,index)=>
        '<div class="bottleneck-row"><span>'+(index+1)+'. '+item.stage+'</span><b>'+fmt(item.mean_queue_minutes)+' min</b><i style="--bar-width:'+Math.min(100,item.mean_queue_minutes/Math.max(1,data.bottlenecks[0].mean_queue_minutes)*100)+'%"></i></div>'
      ).join("");
      $("copilot-policy").innerHTML =
        '<div class="policy-recommendation"><b>Test this capacity mix</b><strong>+'+policy.extra_chairs+' chairs · +'+policy.extra_nurses+' nurses · +'+policy.extra_pharmacy_stations+' pharmacy stations</strong></div>'+
        '<div class="policy-facts"><span>Incremental daily cost</span><b>$'+fmt(policy.incremental_cost_per_day,0)+'</b></div>'+
        '<div class="policy-facts"><span>Simulated mean wait</span><b>'+fmt(policy.mean_wait_minutes)+' min</b></div>'+
        '<div class="policy-facts"><span>Simulated throughput</span><b>'+fmt(policy.mean_daily_throughput,0)+' visits/day</b></div>'+
        '<div class="policy-facts"><span>Feasible policies evaluated</span><b>'+data.optimisation.feasible_policy_count+'</b></div>';
      $("copilot-solver").textContent = data.optimisation.solver+" · "+data.optimisation.objective;
      $("copilot-alternatives-list").innerHTML = data.optimisation.ranked_alternatives.map((item,index)=>
        '<div class="alternative-row"><b>#'+(index+1)+'</b><span>+'+item.extra_chairs+' chairs · +'+item.extra_nurses+' nurses · +'+item.extra_pharmacy_stations+' pharmacy</span><strong>
      $("copilot-wait-delta").textContent = (data.impact.mean_wait_minutes_delta>0?"+":"")+fmt(data.impact.mean_wait_minutes_delta)+" min";
      $("copilot-throughput-delta").textContent = (data.impact.throughput_delta_per_day>0?"+":"")+fmt(data.impact.throughput_delta_per_day)+" visits/day";
      $("copilot-net-impact").textContent = (data.financial.estimated_net_impact_per_day<0?"−":"$")+fmt(Math.abs(data.financial.estimated_net_impact_per_day),0);
      $("copilot-payback").textContent = data.financial.estimated_payback_days===null?"Not achieved":fmt(data.financial.estimated_payback_days)+" days";
      $("copilot-costs").innerHTML = '<b>Illustrative financial assumptions · USD</b><ul>'+
        Object.entries(data.financial.assumptions).map(([key,value])=>'<li>'+key.replaceAll("_"," ")+': $'+fmt(value,0)+'</li>').join("")+'</ul><p>'+data.financial.note+'</p>';
      $("copilot-profile").innerHTML = '<b>Synthetic workload profile</b><p>'+(data.synthetic_profile.arrival_pattern || "Configured synthetic arrivals")+'</p><p>Treatment mix: '+Object.entries(data.synthetic_profile.treatment_mix || {}).map(([k,v])=>k+" "+Math.round(v*100)+"%").join(" · ")+'</p><p>Cancellation rate: '+fmt(data.synthetic_profile.cancellation_rate*100,0)+'% · No-show rate of remaining: '+fmt(data.synthetic_profile.no_show_rate_of_remaining*100,0)+'%</p><p>'+(data.synthetic_profile.provenance || "Illustrative assumptions")+'</p>';
      $("copilot-validation").innerHTML = '<b>Model trust · '+data.model_trust.data_status+'</b><ul>'+
        data.model_trust.validation_required.map(item=>'<li>'+item+'</li>').join("")+'</ul><p>Seed '+data.model_trust.seed+' · '+data.model_trust.replications+' replications · reproducible: '+data.model_trust.reproducible+'</p>';
      setStatus("Analysis complete. Review the assumptions and ranked alternatives before treating any result as an operational proposal.");
    } catch(error) {
      setStatus("Analysis failed: "+error.message,true);
    } finally {
      busy=false;
      $("run-copilot").disabled=false;
      $("run-copilot").textContent="Analyse scenario ↗";
    }
  };
  ["copilot-demand","copilot-budget","copilot-reps","copilot-absence"].forEach(id=>$(id).addEventListener("input",sync));
  $("run-copilot").addEventListener("click",run);
  $("apply-copilot-prompt").addEventListener("click",applyPrompt);
  sync();
})();
+fmt(item.incremental_cost_per_day,0)+'/day</strong><small>'+fmt(item.mean_wait_minutes)+' min wait</small></div>'
      ).join("");
      $("copilot-wait-delta").textContent = (data.impact.mean_wait_minutes_delta>0?"+":"")+fmt(data.impact.mean_wait_minutes_delta)+" min";
      $("copilot-throughput-delta").textContent = (data.impact.throughput_delta_per_day>0?"+":"")+fmt(data.impact.throughput_delta_per_day)+" visits/day";
      $("copilot-net-impact").textContent = (data.financial.estimated_net_impact_per_day<0?"−":"$")+fmt(Math.abs(data.financial.estimated_net_impact_per_day),0);
      $("copilot-payback").textContent = data.financial.estimated_payback_days===null?"Not achieved":fmt(data.financial.estimated_payback_days)+" days";
      $("copilot-costs").innerHTML = '<b>Illustrative financial assumptions · USD</b><ul>'+
        Object.entries(data.financial.assumptions).map(([key,value])=>'<li>'+key.replaceAll("_"," ")+': $'+fmt(value,0)+'</li>').join("")+'</ul><p>'+data.financial.note+'</p>';
      $("copilot-validation").innerHTML = '<b>Model trust · '+data.model_trust.data_status+'</b><ul>'+
        data.model_trust.validation_required.map(item=>'<li>'+item+'</li>').join("")+'</ul><p>Seed '+data.model_trust.seed+' · '+data.model_trust.replications+' replications · reproducible: '+data.model_trust.reproducible+'</p>';
      setStatus("Analysis complete. Review the assumptions and ranked alternatives before treating any result as an operational proposal.");
    } catch(error) {
      setStatus("Analysis failed: "+error.message,true);
    } finally {
      busy=false;
      $("run-copilot").disabled=false;
      $("run-copilot").textContent="Analyse scenario ↗";
    }
  };
  ["copilot-demand","copilot-budget","copilot-reps","copilot-absence"].forEach(id=>$(id).addEventListener("input",sync));
  $("run-copilot").addEventListener("click",run);
  $("apply-copilot-prompt").addEventListener("click",applyPrompt);
  sync();
})();
