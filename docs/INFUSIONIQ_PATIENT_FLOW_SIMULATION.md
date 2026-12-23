# InfusionIQ patient-flow simulation prototype

## What this adds

The capacity simulator now has a synthetic discrete-event patient-flow simulation panel and API:

- Synthetic arrivals over the existing 14-day forecast horizon.
- Sequential assessment, pharmacy preparation, chair assignment, infusion and discharge stages.
- Shared resource calendars for nurses, pharmacy stations and infusion chairs.
- Stochastic service-time variability and seeded replications.
- Mean and P90 waiting-time indicators, throughput, chair utilisation and overtime.
- A sample synthetic patient journey timeline for inspection.

## API

`GET /api/healthcare-flow-simulation`

Query parameters:

| Parameter | Default | Bounds / meaning |
|---|---:|---|
| chairs | Forecast baseline | 1–40 infusion chairs |
| nurses | 8 | 1–40 nurses |
| pharmacists | 2 | 1–12 pharmacy stations |
| demand_multiplier | 1.0 | 0.5–2.0 |
| duration_multiplier | 1.0 | 0.5–2.0 |
| extra_operating_hours | 0.0 | 0–4 hours/day |
| replications | 30 | 5–100 seeded replications |
| seed | 42 | Reproducible random seed |

The API uses the same role-based access requirement as the existing healthcare simulator.

## Model assumptions

- Arrivals are distributed uniformly across each day's operating window.
- Assessment, pharmacy preparation and treatment durations are sampled from bounded log-normal distributions.
- A patient requires an assessment nurse, a pharmacy preparation station, a compatible chair (compatibility is not yet modelled), and a nurse during treatment.
- Resource assignment is a greedy earliest-available scheduling approximation.
- Each replication simulates the 14-day forecast independently.
- The sample journey table displays up to 30 synthetic visits from the first simulated day.

## Important limitations

This is a prototype DES, not a validated operational digital twin.

- All arrivals and durations are synthetic and illustrative.
- It is not calibrated against a real infusion centre or historical patient-level process data.
- It does not model treatment-specific protocols, acuity, skill mix, chair/equipment compatibility, staff breaks, shift handovers, cancellations, no-shows, drug inventory/shortages, lab readiness, clinical prioritisation or emergency interruptions.
- The pharmacy queue is an aggregate preparation resource, not a medication safety or compounding workflow.
- The model is a simplified resource-constrained flow scheduler; it is not a full event-calendar engine with complex pre-emption or dynamic re-routing.
- No EHR, FHIR, HL7, scheduling, staffing, pharmacy or IoT connection is implemented.
- Results must not be used for clinical decisions, live staffing directives or patient scheduling.

## Validation before real use

A facility pilot should supply approved de-identified operational event data, define process states and resource rules with clinical/operations owners, calibrate arrival and service-time distributions, validate queue/wait-time and throughput outputs against held-out periods, perform sensitivity analysis, and establish privacy, access, audit and human-approval controls.
