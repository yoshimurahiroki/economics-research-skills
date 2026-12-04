# Reading notes: Deshpande and Mueller-Smith (2022), "Does Welfare Prevent Crime? The Criminal Justice Outcomes of Youth Removed from SSI," *Quarterly Journal of Economics* 137(4): 2263–2307

Model reading notes (English). Sections follow the reading rubric; [reading-ja.md](reading-ja.md) carries the same content.

<!-- ers-structure {"genre":"reading_notes","research_type":"empirical","language":"en","format":"markdown","exhibit_ids":[],"storyline_id":"ssi_removal"} -->

## 1. Research question

<!-- ers-slot {"slot":"question","primary_message_id":"question","message_role":"question","exhibit_ids":[],"quantities":[]} -->

Does removing welfare income from disadvantaged youth at age 18 raise their criminal activity in adulthood, and by enough to cancel the fiscal savings from removal?

## 2. Economic and policy outcomes

<!-- ers-slot {"slot":"economic_importance","primary_message_id":"economic_importance","message_role":"motivation","exhibit_ids":[],"quantities":[{"id":"annual_benefit_loss","role":"main"}],"supporting_slots":["policy_importance","case_selection"]} -->

**(a) Economics versus policy.** The policy issue is the age-18 redetermination of Supplemental Security Income (SSI): about 40 percent of child recipients lose eligibility and nearly $10,000 a year. The economics is the income effect of welfare. The standard income effect, less work, is the usual argument against cash benefits. This paper measures a second income effect, less income-generating crime, and finds it larger. The question is a test of Becker's (1968) model of crime as a choice among income sources for liquidity-constrained youth.

**(b) Beyond policy evaluation.** The paper identifies the margin on which youth replace lost income: legal work or illegal income generation. That margin determines the social value of any transfer to young adults with weak labor market prospects, and it carries an externality, crime, that standard welfare evaluations omit.

**(c) Why this context.** SSI children are a high-powered population for crime outcomes: nearly 40 percent of recent cohorts have adult criminal justice involvement. The 1996 reform assigned age-18 reviews by date of birth, which gives a sharp rule-based comparison. Linked administrative records follow the same people for two decades.

## 3. How do they answer the question?

<!-- ers-slot {"slot":"model","primary_message_id":"model","message_role":"assumption","exhibit_ids":[],"quantities":[{"id":"steady_employment_threshold","role":"main"}],"supporting_slots":["data_type","observation_unit","data_collection","estimation","variables","identification"]} -->

**(a) Theory.** The authors present four channels through which removal changes crime.

- An indirect income effect through more work lowers crime.
- A direct income effect from the income loss raises income-generating crime.
- An incentive effect raises crime because removal makes the benefit cost of incarceration zero.
- A Medicaid effect from lost coverage raises crime.

Each channel has an empirical test: joint employment and crime outcomes, income-generating versus other charges, charges by incarceration risk, and variation in Medicaid and health-center availability.

**(b) Data.** Social Security Administration SSI and earnings records linked to the Criminal Justice Administrative Records System (CJARS) by exact name, date of birth and state. CJARS covers about 50 percent of the US population and contains court charges and incarceration records; it omits juvenile records. The unit of observation is the individual former child recipient, with annual outcomes from 1997 to 2017, ages 18 to 38.

**(c) Estimation.**

$$
Y_i=\alpha+\beta D_i+f(B_i)+X_i{}^{\top}\gamma+\varepsilon_i
$$

Here $i$ indexes recipients, $Y_i$ is an outcome such as criminal charges, and $D_i$ indicates assignment to review under the reform. $B_i$ is the date of birth, $f$ is its fitted function, and $X_i$ contains characteristics such as sex and disability type. $\alpha$ is the intercept, $\beta$ is the effect of assignment, $\gamma$ denotes the coefficients on the characteristics, and $\varepsilon_i$ is the error.

The analysis compares recipients born immediately before and after August 22, 1978. Because the 1996 law assigned review procedures by the date a recipient turned eighteen, the birthday cutoff changes the share reviewed under the adult criteria.

The cutoff raises medical review by 85.3 percentage points and unfavorable review by 36 points. Under continuity, exclusion and monotonicity, the removal LATE equals the reduced-form jump divided by the latter first stage.

## 4. Results

<!-- ers-slot {"slot":"summary","primary_message_id":"summary","message_role":"answer","exhibit_ids":[],"quantities":[{"id":"charges_kept","role":"main"},{"id":"charges_removed","role":"main"},{"id":"incarceration_kept","role":"main"},{"id":"incarceration_removed","role":"main"},{"id":"men_incarceration_kept","role":"main"},{"id":"men_incarceration_removed","role":"main"},{"id":"women_incarceration_kept","role":"main"},{"id":"women_incarceration_removed","role":"main"},{"id":"illicit_income_charge_change","role":"main"},{"id":"steady_employment_change","role":"main"},{"id":"early_income_crime_gap","role":"main"},{"id":"late_income_crime_gap","role":"main"},{"id":"gross_saving","role":"main"},{"id":"ssi_saving","role":"main"},{"id":"medicaid_saving","role":"main"},{"id":"tax_gain","role":"main"},{"id":"enforcement_cost","role":"main"},{"id":"net_government_saving","role":"main"},{"id":"victim_cost","role":"main"},{"id":"social_loss","role":"main"},{"id":"mvpf","role":"main"},{"id":"mvpf_with_victims","role":"main"}],"supporting_slots":["results","interpretation","policy_implication"]} -->

**(a) Main results and interpretation.**

| Outcome | Kept SSI | Removed | Change |
|---|---:|---:|---:|
| Criminal charges per person, 1997–2017 | 2.04 | 2.50 | +20% |
| Income-generating charges | | | +60% |
| Other charges | | | +10% |
| Annual incarceration likelihood | 4.7% | 7.6% | +60% |
| Men | 7.2% | 10.8% | +50% |
| Women | 0.7% | 2.4% | +220% |

IV effects (SE) are 0.464 (0.249) charges, 0.380 (0.105) income-generating charges, 0.098 (0.205) other charges; incarceration effects are 2.9 (1.0) percentage points for all recipients, 3.6 (1.5) for men, and 1.6 (0.7) for women. The sex difference is 2.0 points on the absolute scale; its interval uses the joint covariance of the two effects.

Removal raises the probability of an illicit income-generating charge by 9.3 percentage points and steady minimum-wage-level employment by 4.4 points. The authors interpreted this as the direct income effect: youth replace lost SSI income through crime more than through work. 

The effect persists: the gap in SSI receipt falls from 45 to 14 points between 1997–2001 and 2007–2012, while the gap in income-generating charges rises from 3.6 to 5.7 points. They attribute persistence to the Great Recession and to path dependence.

Each third of the later effect comes from youth previously charged with income crimes, youth previously charged with other crimes, and youth with a clean charge record and formal work.

**(b) Policy implications.** Per removal, the government saves $49,100 (SSI $37,700, Medicaid $8,400, taxes $3,000) and spends $41,000 on police, courts and incarceration, keeping $8,100. With $85,600 in victim costs, society loses $77,500. The marginal value of public funds of youth SSI is 5.6, and 16.1 with victim costs. Incarceration effects concentrate among Black youth and youth with low parental earnings, so removal widens inequality in incarceration. Ending age-18 removals avoids this loss.

## 5. Why a top journal?

<!-- ers-slot {"slot":"publication_verdict","primary_message_id":"publication_verdict","message_role":"judgment","exhibit_ids":[],"quantities":[],"supporting_slots":["design_evaluation"]} -->

The paper reverses a standard argument in welfare economics with a credible design. It shows that the anti-crime income effect of welfare exceeds the work-discouraging income effect, which changes how every cash transfer to disadvantaged young adults is valued. The cutoff raises the removal probability by 36 percentage points, the data link SSA and CJARS records over two decades for the first time, and the welfare calculation (MVPF) turns the estimates into a public finance verdict. The persistence result adds a dynamic fact the literature lacked.
