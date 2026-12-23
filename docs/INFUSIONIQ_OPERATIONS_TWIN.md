# InfusionIQ operations command centre extension

This follow-on adds the requested operational digital-twin interface to the synthetic patient-flow DES prototype.

## Interface additions

### A. Patient-flow replay
- Stage counts for arrival, assessment, pharmacy, infusion and discharge.
- Animated sample journey replay across synthetic patient lanes.
- Daily arrivals, cancellations, no-shows and completions.

### B. Resource twin
- Individual synthetic chair, nurse and pharmacy-station tiles.
- Resource status snapshot from the first replication's sample journeys.
- Resource counts and basic assignment indicators.

These are synthetic resource representations. Nurse skills are placeholders; chair compatibility, shift rosters and treatment protocols are not modelled.

### C. Operational performance
- Mean and P90 waiting time.
- Daily throughput and overtime.
- Synthetic cancellations and no-shows.
- Mean patient time in centre.
- Mean queue delay at assessment, pharmacy and chair assignment.

### D. Simulation laboratory
- Seeded Monte Carlo replications.
- Daily 95% simulation ranges for mean waiting time.
- Baseline versus alternative policy comparison by adding chairs, nurses and pharmacy stations.
- Comparison of mean wait and throughput deltas.

The intervals are quantiles across synthetic replications, not confidence intervals estimated from real patient observations. Policy comparisons are scenario experiments, not operational recommendations.

### E. Twin synchronisation readiness
- Explicit offline/synthetic-only status.
- Checklist for future ADT/FHIR/HL7, scheduling, staffing, pharmacy/inventory, equipment telemetry and model monitoring integrations.
- No external feeds are connected and no live refresh is performed.

## API

The existing `GET /api/healthcare-flow-simulation` endpoint remains the source for the simulation results. Its response now includes daily appointment attrition, time-in-centre and queue-delay metrics, confidence ranges, and a resource snapshot.

## Model assumptions and limitations

- Arrivals are uniformly distributed over the operating window.
- Illustrative cancellations (3%) and no-shows (6% of remaining scheduled visits) are sampled independently per replication.
- Assessment, pharmacy preparation and treatment durations are bounded log-normal samples.
- Resources are assigned using an earliest-available greedy approximation.
- Each simulated patient receives a chair and a nurse during treatment.
- The resource tile view is derived from the sample timeline, not a time-synchronised occupancy state.
- Staff skill mix, shifts, breaks, chair/equipment compatibility, treatment-specific protocols, clinical priority, inventory constraints, dynamic interruptions and real-world workflow exceptions are not represented.
- No real patient, EHR, ADT, pharmacy, staffing or IoT data is used.

## Production digital-twin work still required

A real deployment requires facility-approved event data, canonical patient/appointment/resource identifiers, secure integration, operational-state reconciliation, process discovery, calibration against historical and held-out periods, drift monitoring, access controls, audit trails and human approval. Validate model outputs with clinical and operations owners before using them to inform real capacity decisions.
