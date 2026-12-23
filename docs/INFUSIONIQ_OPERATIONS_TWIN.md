# InfusionIQ Operations Twin (light showcase)

This document describes the operational resource-twin and simulation-laboratory capabilities added around the synthetic patient-flow discrete-event simulation (DES) on the light-themed `/healthcare-simulator` page. Everything here is a synthetic showcase: it is offline, illustrative and not a live operational digital twin.

## Showcase additions

### A. Patient-flow replay (client-side, synthetic sample)

- The flow simulation response provides daily stage-related metrics and a `sample_timeline` of up to 30 synthetic journeys from the first simulated day of replication 1.
- The light-themed Operational Resource Twin panel replays those sample journeys client-side across synthetic patient lanes, showing arrival, assessment, pharmacy, infusion and discharge timings.
- Daily rows include scheduled visits, arrivals, cancellations, no-shows and completions so attrition is visible day by day.
- This is an animation of sample output, not a live feed or a reconstruction of real patients.

### B. Resource twin snapshot

- Individual synthetic chair, nurse and pharmacy-station tiles are rendered from `resource_snapshot` in the flow-simulation response.
- The snapshot is inferred deterministically from the first replication's sample journeys:
  - chairs that appear in the sample are labelled `occupied` with the first sample patient id; other chairs are `available`;
  - the first `min(nurses, sample_size)` nurses are `assigned`, with placeholder skill labels (`General infusion · synthetic`);
  - the first `min(pharmacists, sample_size)` pharmacy stations are `preparing`; the rest are `available`.
- The snapshot is **not live occupancy** and is **not time-synchronised** to the replay. Because the sample can include up to 30 visits, all chairs may appear occupied in a busy run; the panel labels this explicitly as a synthetic snapshot, not a live feed.
- Nurse skill labels, chair/equipment compatibility, treatment protocols and shift rosters are not modelled.

### C. Operational performance

The flow-simulation API exposes synthetic operational indicators used by the panel:

- Mean and P90 waiting time.
- Daily throughput and overtime, plus days with overtime.
- Illustrative synthetic cancellations and no-shows.
- Mean patient time in centre (arrival to discharge).
- Mean queue delay at assessment, pharmacy preparation and chair/nurse synchronisation.
- Chair utilisation and treatment hours.

### D. Simulation laboratory

- Seeded Monte Carlo replications (default 30, bounded 5–100) with reproducible seeds.
- Daily 95% simulation ranges (2.5%–97.5% quantiles across synthetic replications) for mean waiting time, plus pooled mean-wait and throughput ranges. These are quantiles across synthetic replications, **not confidence intervals estimated from real patient observations**.
- Baseline versus alternative resource policy comparison by adding chairs, nurses and pharmacy stations, using the same seeded assumptions and paired replication count.
- Comparison of mean wait and throughput deltas.
- Policy comparisons are scenario experiments, not operational recommendations.

### E. Twin synchronisation readiness

- Explicit offline / synthetic-only status: no external feeds are connected and no live refresh is performed.
- A checklist of future integration work: ADT/FHIR/HL7 feeds, appointment scheduling, staffing rosters, pharmacy/inventory systems, equipment telemetry and model monitoring.
- All costs, rates and resource states in the showcase are illustrative.

## API

The existing `GET /api/healthcare-flow-simulation` endpoint remains the single source for the simulation results. Its response includes:

- `synthetic_profile` and model label showing synthetic arrival waves and treatment-complexity mix.
- Daily `scheduled`, `arrivals`, `cancellations`, `no_shows`, `completed`, wait metrics, `wait_ci_low`/`wait_ci_high`, `chair_utilisation_percent`, `treatment_hours`, `overtime_hours`, `mean_time_in_centre_minutes` and the three stage queue delays.
- Summary means for cancellations/no-shows, time in centre, stage queues, chair utilisation, overtime days, and pooled simulation intervals (`mean_wait_ci_low/high`, `throughput_ci_low/high`).
- `sample_timeline` with `SYN-###` patient ids, chair assignment and treatment `complexity` (`short` / `standard` / `extended`).
- `resource_snapshot` with `chairs`, `nurses` and `pharmacy_stations` tiles.

See [Patient-flow simulation guide](INFUSIONIQ_PATIENT_FLOW_SIMULATION.md) for the full parameter bounds and response field list.

## Model assumptions and limitations

- Arrivals follow synthetic morning/afternoon waves plus a background component, centred and clipped inside each day's schedulable arrival window (`open_hours − mean_treatment − 0.6`, at least 1 hour). The booking-window guard avoids artificial closing-time overtime in capacity-feasible scenarios; queueing and long/extended treatments can still create overtime.
- Illustrative cancellations (3% of scheduled) and no-shows (6% of remaining scheduled visits) are sampled binomially per replication.
- Treatment complexity is a synthetic short/standard/extended mix (34% / 43% / 23%) affecting pharmacy preparation and infusion durations.
- Assessment, pharmacy preparation and treatment durations are bounded log-normal samples.
- Resources are assigned using an earliest-available greedy approximation.
- Each simulated patient receives a chair and a nurse during treatment.
- The resource tile view is derived from the sample timeline, not a time-synchronised occupancy state.
- Staff skill mix, shifts, breaks, chair/equipment compatibility, treatment-specific protocols, clinical priority, inventory constraints, dynamic interruptions and real-world workflow exceptions are not represented.
- No real patient, EHR, ADT, pharmacy, staffing or IoT data is used; no external feeds are connected.

## Production digital-twin work still required

A real deployment requires facility-approved event data, canonical patient/appointment/resource identifiers, secure integration, operational-state reconciliation, process discovery, calibration against historical and held-out periods, drift monitoring, access controls, audit trails and human approval. Validate model outputs with clinical and operations owners before using them to inform real capacity decisions.
