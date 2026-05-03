---
title: Staff Engineer / ML Platform at Acme Corp
kind: experience
company: Acme Corp
role: Staff Engineer
status: active
tags:
  - python
  - machine-learning
  - platform
  - kubernetes
  - feature-store
---
# Situation

Acme Corp's ML org had grown from 5 to 60 engineers in two years.  Each team
had built its own training pipelines, feature transforms, and deploy paths.
There was no shared platform; the same business KPI was computed three
different ways across three models.

# Work

- Hired into the founding role for the ML Platform team; co-authored the
  one-pager that justified its existence to the CTO.
- Designed the feature store API surface, pushed back on early proposals
  that copied a vendor design without understanding the failure modes.
- Shipped the v1 platform (feature store, training service, model registry)
  in 9 months with a team of 4.  Migrated 12 of 20 production models in the
  first 6 months post-launch.
- Now lead a team of 8.  Spend ~50% of time on architecture / cross-team
  alignment and ~50% on hands-on code review and critical-path features.

# Impact

- Time-to-deploy a new model: 6 weeks → 4 days.
- Single source of truth for 80% of business-critical features (was 0%).
- Two formerly-fragile models are now boringly reliable; on-call burden
  dropped 70% for the teams that own them.
