---
title: Disagreeing with the vendor pick (STAR)
kind: story
company: Acme Corp
role: Staff Engineer
tags:
  - leadership
  - influence
  - technical-judgment
---
# Situation

Six months into the feature store project, the head of infra advocated for
adopting vendor X's commercial API as our internal contract.  It would have
saved us 6 weeks of design work, and the vendor's marketing materials
matched our requirements on paper.

# Task

I had to either go along with a decision I disagreed with, or push back
with enough evidence to change the direction — without alienating the head
of infra, who was a peer and would remain one.

# Action

I spent a weekend writing a 4-page memo that walked through three failure
modes I expected: leader-election under network partitions, schema
evolution at our write volume, and the vendor's stated SLA against our
actual blast radius.  I built a small load test that reproduced the first
one.  I shared the memo with the infra lead 1:1 before the next platform
review, then we co-presented the findings.

# Result

We chose to build, not buy.  My 4-page memo became the design doc's
"alternatives considered" section.  The infra lead and I worked closely on
the next two platform decisions and our partnership got noticeably stronger.

# Themes

- Disagreeing without being disagreeable.
- Evidence-led influence: the load test was the unlock.
- Treating peers as collaborators on the decision, not opponents.
