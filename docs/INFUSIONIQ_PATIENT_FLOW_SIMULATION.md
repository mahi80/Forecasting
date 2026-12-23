# InfusionIQ Patient-Flow Simulation Engine

## What this adds

Section **06 / Patient-flow simulation engine** is integrated into the existing light-themed `/healthcare-simulator` page, not a separate application. It uses the same navy/ink, teal, violet and amber palette and the same panel, table, RAG pill and canvas styles.

The engine adds a synthetic discrete-event simulation (DES) over the existing 14-day forecast horizon:

- Synthetic arrivals spread across each day's operating window.
- Sequential assessment, pharmacy preparation, chair + nurse infusion treatment and discharge.
- Shared resource calendars for nurses, pharmacy preparation stations and infusion chairs.
- Stochastic service times drawn from bounded log-normal distributions.
- Seeded replications that are reproducible for identical inputs.
- Mean and P90 waiting-time indicators, daily throughput, chair utilisation, overtime and days with overtime.
- A daily flow table and an inspectable sample of up to 30 synthetic patient journeys from replication 1.

The panel's nurse, pharmacy-station and replication sliders sit alongside the section 01 scenario controls. Infusion chairs, extra operating hours, demand change and occupancy duration stay synchronised with the scenario above through the page's existing client-side scenario event.

## API

`GET /api/healthcare-flow-simulation`

Query parameters:

| Parameter | Default | Bounds / meaning |
|---|---:|---|
| chairs | Forecast baseline | 1–40 infusion chairs |
| nurses | 8 | 1–40 nurses |
| pharmacists | 2 | 1–12 pharmacy preparation stations |
| demand_multiplier | 1.0 | 0.5–2.0 multiplier on forecast baseline arrivals |
| duration_multiplier | 1.0 | 0.5–2.0 multiplier on forecast occupancy duration |
| extra_operating_hours | 0.0 | 0–4 extra opening hours per day |
| replications | 30 | 5–100 seeded replications |
| seed | 42 | Reproducible random seed |

Inputs are clamped to these bounds by `build_flow_simulation`. The endpoint uses the same role-based access requirement as the existing healthcare simulator (`viewer`, `operator` or `reviewer`).

## Model assumptions

- Arrivals are distributed uniformly across each day's schedulable arrival window. The window ends one mean treatment duration plus the mean assessment/pharmacy lead time before closing so a capacity-feasible schedule can finish on time; queueing and longer treatments still create overtime.
- There is no abandonment, diversion, cancellation or rescheduling; severe under-capacity within a simulated day can produce very long queues and overtime.
- Assessment, pharmacy preparation and treatment durations are sampled from bounded log-normal distributions.
- Assessment uses an available nurse, pharmacy preparation uses an available pharmacy station in parallel, and treatment requires both an available chair and an available nurse.
- Resource assignment is a greedy earliest-available scheduling approximation.
- Waiting time is measured from arrival to infusion start and includes assessment and pharmacy queueing.
- Each replication simulates the 14-day forecast independently; the API returns daily means across replications and a P90 of the per-replication daily P90 wait.
- The sample journey timeline shows up to 30 synthetic visits from the first simulated day of replication 1.

### Demo RAG guardrails

The panel labels flow metrics with illustrative demo guardrails, not clinical or staffing standards:

- Mean wait to infusion: green ≤30 min, amber ≤60 min, red above 60 min.
- P90 daily wait: green ≤45 min, amber ≤90 min, red above 90 min.
- Mean daily overtime: green ≤0.5 h, amber ≤1.5 h, red above 1.5 h.
- Chair utilisation: green ≤85%, amber ≤95%, red above 95%.

The overall panel chip is the highest severity across those four indicators.

## Important limitations

This is a prototype discrete-event simulation, not a validated operational digital twin.

- All arrivals and durations are synthetic and illustrative.
- It is not calibrated against a real infusion centre or historical patient-level process data.
- It does not model treatment-specific protocols, acuity, skill mix, chair/equipment compatibility, staff breaks, shift handovers, cancellations, no-shows, drug inventory or shortages, lab readiness, clinical prioritisation or emergency interruptions.
- The pharmacy queue is an aggregate preparation resource, not a medication safety or compounding workflow.
- The model is a simplified resource-constrained flow scheduler; it is not a full event-calendar engine with complex pre-emption or dynamic re-routing.
- No EHR, FHIR, HL7, scheduling, staffing, pharmacy or IoT connection is implemented.
- Results must not be used for clinical decisions, live staffing directives or patient scheduling.

## Validation before real use

A facility pilot should supply approved de-identified operational event data, define process states and resource rules with clinical and operations owners, calibrate arrival and service-time distributions, validate queue/wait-time and throughput outputs against held-out periods, perform sensitivity analysis, and establish privacy, access, audit and human-approval controls.
