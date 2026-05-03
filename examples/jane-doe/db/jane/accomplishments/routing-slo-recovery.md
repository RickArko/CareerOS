---
title: Routing service SLO recovery at Globex
kind: accomplishment
company: Globex
role: Senior Backend Engineer
tags:
  - reliability
  - on-call
  - leadership
---
# Accomplishment

Took routing service from "missing SLO most weeks" to 99.95% over four
quarters, while cutting deploy time by 7×.

# Evidence

- Baseline: 99.5% SLO, deploys took 30m, on-call paged ~12×/week.
- Action: Decomposed the monolith into four services, introduced an
  idempotent Kafka event log, ran chaos drills monthly, rewrote the runbook.
- Result: 99.95% SLO sustained for 6+ months; deploys 4m, frequency 12×/day;
  page volume down 60%.

# Reuse Ideas

- Resume bullet: "Drove routing SLO from 99.5% → 99.95% over a year while
  cutting deploy time 7× and reducing on-call pages 60%."
- Interview story: methodical reliability work — what to measure first,
  what to fix second.
