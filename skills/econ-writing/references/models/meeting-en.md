---
title: "Research meeting: SSI removal at 18 and crime, extension past the Medicaid expansion"
date: ""
lang: en
---

Model research meeting using published estimates and derived values. [Japanese version](meeting-ja.md).

<!-- ers-structure {"genre":"research_meeting","research_type":"empirical","language":"en","format":"meeting","exhibit_ids":["ssi_sample","fiscal_ledger","benefit_and_crime_gaps"],"storyline_id":"ssi_removal"} -->

## Agenda: Set the Medicaid comparison and data request

<!-- ers-slot {"slot":"agenda","primary_message_id":"agenda","message_role":"agenda","exhibit_ids":[],"quantities":[]} -->

- Settled: Use the published cohort as the benchmark.
- New: We have expansion years by state.
- Question: What should we compare and which records should we request?
- Answer: Compare state-years by expansion and request the SSA–CJARS linkage.

## Prior decision: Use the published cohort as the benchmark

<!-- ers-slot {"slot":"previous","primary_message_id":"previous","message_role":"management_decision","exhibit_ids":[],"quantities":[]} -->

- Benchmark: the 1996-cohort estimates of Deshpande and Mueller-Smith (2022), which show 20 percent more criminal charges and a net social loss of $77,500 per removal.

## Previous tasks: Fiscal ledger and state list are done

<!-- ers-slot {"slot":"previous-todos","primary_message_id":"previous-todos","message_role":"management_action","exhibit_ids":[],"quantities":[]} -->

- Rebuild the fiscal ledger from published values: done.
- List Medicaid expansion states: done (expansion year by state and year).

## Current results: The SSA–CJARS application is in draft

<!-- ers-slot {"slot":"active","primary_message_id":"active","message_role":"status","exhibit_ids":[],"quantities":[]} -->

- SSA–CJARS linkage application: in draft; filing it is the next deliverable.

## Hypothesis: A smaller effect points to lost coverage

<!-- ers-slot {"slot":"hypotheses","primary_message_id":"hypotheses","message_role":"comparison","exhibit_ids":[],"quantities":[]} -->

- Issue: Does lost health coverage explain the rise in charges?
- Current hypothesis: Charges rise less after removal in expansion states.
- Decision criterion: A smaller rise in expansion states supports the coverage channel. An equal rise points to cash benefits.
- Verification status: Expansion years are in hand. The SSA–CJARS records await the application.

## Question: Does SSI loss raise crime after Medicaid expands?

<!-- ers-slot {"slot":"question","primary_message_id":"question","message_role":"question","exhibit_ids":[],"quantities":[],"meeting_evidence":{"premise_required":false}} -->

In the cohorts reaching age 18 near the 1996 cutoff, how does Medicaid expansion in adulthood change the long-run criminal justice effect of SSI removal?

## Descriptive statistics: Removal costs recipients $10,000 a year

<!-- ers-slot {"slot":"descriptive_summary","primary_message_id":"descriptive_summary","message_role":"definition","exhibit_ids":["ssi_sample"],"quantities":[{"id":"annual_benefit_loss","role":"main"}],"meeting_evidence":{"premise_required":false,"reading":"direct","panel":"single"}} -->

| Item | Value |
|---|---:|
| Share removed at the age-18 review | about 40% |
| Benefits lost | nearly $10,000 a year |
| Share with adult criminal justice involvement (recent cohorts) | about 40% |
| Population covered by CJARS | about 50% |

## Design: Keep the cutoff and compare expansion state-years

<!-- ers-slot {"slot":"identification","primary_message_id":"identification","message_role":"comparison","exhibit_ids":[],"quantities":[],"meeting_evidence":{"premise_required":true}} -->

- Premise: Retain the 1996 cutoff and estimate the removal effect by state and period. Compare changes in that effect after Medicaid expansion with contemporaneous changes in states in pre-expansion status at that date, under parallel trends in the untreated removal-effect contrast and zero anticipation.

## Main estimates: Enforcement absorbs 84% of savings

<!-- ers-slot {"slot":"main_estimate","primary_message_id":"main_estimate","message_role":"estimate","exhibit_ids":["fiscal_ledger"],"quantities":[{"id":"ssi_saving","role":"main"},{"id":"medicaid_saving","role":"main"},{"id":"tax_gain","role":"main"},{"id":"gross_saving","role":"main"},{"id":"police_court_cost","role":"main"},{"id":"incarceration_cost","role":"main"},{"id":"enforcement_cost","role":"main"},{"id":"net_government_saving","role":"main"},{"id":"victim_cost","role":"main"},{"id":"social_loss","role":"main"},{"id":"enforcement_offset","role":"main"}],"meeting_evidence":{"premise_required":false,"reading":"direct","panel":"single"}} -->

The per-removal fiscal ledger, rebuilt from the published items:

| Item | Amount |
|---|---:|
| Savings (SSI 37,700 + Medicaid 8,400 + taxes 3,000) | $49,100 |
| Enforcement costs (police and courts 10,800 + incarceration 30,200) | $41,000 |
| Net government saving | $8,100 |
| Share of savings offset by enforcement | 84% |
| Victim costs | $85,600 |
| Net social loss | $77,500 |

Enforcement costs absorb 84% of the savings ($41,000 of $49,100), and victim costs make the net social loss $77,500.

## Timing: The crime gap grows as the benefit gap closes

<!-- ers-slot {"slot":"event_study","primary_message_id":"event_study","message_role":"estimate","exhibit_ids":["benefit_and_crime_gaps"],"quantities":[{"id":"early_income_crime_gap","role":"main"},{"id":"late_income_crime_gap","role":"main"}],"meeting_evidence":{"premise_required":false,"reading":"interpretation","panel":"exhibit_interpretation"}} -->

| Period | Gap in SSI receipt | Gap in income-generating charges |
|---|---:|---:|
| 1997–2001 | 45 points | 3.6 points |
| 2007–2012 | 14 points | 5.7 points |

- Observation: The SSI receipt gap narrows as the gap in income-generating charges widens.
- Interpretation: Charges move opposite to current receipt, so the persistence traces to the income lost at removal.
- Research implication: Compare the effect of income at removal with the effect of income received later.

## Mechanism: Cash and coverage channels are combined

<!-- ers-slot {"slot":"mechanism","primary_message_id":"mechanism","message_role":"mechanism","exhibit_ids":[],"quantities":[],"meeting_evidence":{"premise_required":true}} -->

The published estimate combines a cash channel and a coverage channel.

- Premise: The 1996 cohort lost cash and health coverage together, because removal preceded the Medicaid expansion.

## Additional specifications: Estimates hold across bandwidths

<!-- ers-slot {"slot":"additional","primary_message_id":"additional","message_role":"comparison","exhibit_ids":[],"quantities":[],"meeting_evidence":{"premise_required":false}} -->

- Published robustness: the unadjusted and nonparametric estimates agree across a wide range of bandwidths.
- Composition of the later effect: equal thirds come from youth previously charged with income-generating crimes, youth previously charged with other crimes, and youth with a clean charge record who worked in the formal labor market.

## Discussion: Choose the comparison and the main outcome

<!-- ers-slot {"slot":"discussion","primary_message_id":"discussion","message_role":"management_decision","exhibit_ids":[],"quantities":[]} -->

- Comparison unit: state-period removal-effect contrasts for the same cutoff cohorts, compared by expansion cohort against states unaffected at each comparison date.
- Main outcome: income-generating charges isolate the income channel, while the annual likelihood of incarceration also reflects enforcement intensity.

## Decisions: Use income-related charges as the main outcome

<!-- ers-slot {"slot":"decisions","primary_message_id":"decisions","message_role":"management_decision","exhibit_ids":[],"quantities":[]} -->

- Adopted claims: Use the 1996 cutoff and count income-generating charges as the main outcome.
- Revised claims or reasons: Estimate how adult Medicaid expansion changes the long-run removal effect for the 1996 cohorts.
- Issues for further verification: Do charges rise less in expansion states?
- Work continued: Prepare the linkage application and the expansion crosswalk.
- Work stopped or changed: Move annual incarceration to the secondary outcomes.
- Next owner, due date and deliverable: Research team, 2026-12-18, application and crosswalk.
- Target for the next meeting: Submit the application and settle the state-year comparison.

## Next tasks: Submit the data request and map the expansions

<!-- ers-slot {"slot":"next","primary_message_id":"next","message_role":"management_action","exhibit_ids":[],"quantities":[]} -->

- Task: Submit the SSA data application
- Owner: Research team
- Due: 2026-12-18
- Deliverable: Filed application

- Task: Link expansion dates to published estimates
- Owner: Research team
- Due: 2026-12-18
- Deliverable: State-year crosswalk
