<!-- ers-reading {"genre": "reading_notes", "format": "markdown"} -->

# Judge votes and treatment effect weights

Henrik Sigstad (2026). American Economic Review 116(1), 189–208.

## 1. Research question

How often do judges reverse their usual ordering on the same case, and how much do those reversals change a judge-IV estimate?

## 2. Why this question?

### (a-a) The problem with existing methods

A single-judge hearing records the assigned judge’s decision, and panel votes reveal the ranking within a case.

### (a-b) The statistics and economics behind the problem

Judges weigh evidence and offense types according to their own criteria, and a usually stringent judge can favor a defendant whom a usually lenient judge votes against. When that reversal also reverses the average stringency of the judges voting for treatment, two-stage least squares gives the case’s treatment effect a negative weight.

### (b) Applications where the method helps

Researchers studying incarceration or pretrial detention can use panel votes to see how much their estimates reflect the treatment effects of particular cases.

## 3. How did the authors answer?

### (a) Estimand and the basis for identification

The targets are the share of split decisions that reverse the usual stringency ordering and the weights that two-stage least squares assigns to those cases. Individual panel votes show which judges favor treatment in a given case, so the researcher can compare those votes with each judge’s usual treatment rate. Panel and individual violation rates agree when deliberation suppresses disagreements in line with and against the usual ordering by the same proportion.

### (b) Estimator

The estimator uses each judge’s prosecution vote share as stringency and divides its covariance with the votes in the case by its variance.

$$w_i=\frac{\operatorname{Cov}_J(\hat p(J),D_{iJ})}{\operatorname{Var}_J(\hat p(J))}$$

The population weight is Cov_J(p(J),D_i(J))/Var_J(p(J)) under the assignment distribution, where p(J)=E_i[D_i(J)]; its mean across cases is one under common random assignment. The displayed panel-vote weight estimates the analogous covariance ratio. In judge-IV estimation use leave-case-out propensities or JIVE with the assignment strata.

| Symbol | Meaning | Unit or range |
| --- | --- | --- |
| $w_i$ | Estimated weight on a case’s treatment effect | Unitless |
| $i$ | Case | Case identifier |
| $J$ | Judge drawn from the judges voting in the case | Judge identifier |
| $p$ | Judge stringency function, estimated by the vote share | Between zero and one |
| $D_{iJ}$ | Whether the judge votes for the prosecution in the case | Zero or one |

### (c) Properties and guarantees

With random assignment, an exclusion restriction and variation in treatment rates across judges, two-stage least squares converges to a weighted average of treatment effects. The São Paulo analysis compares how often each kind of disagreement surfaces before and after the final judge votes.

### (d) Simulation and application design

The bootstrap uses observed prosecution vote shares and disagreements as population rates, and it re-estimates stringency and violations in each sample of cases. The application uses individual votes from the São Paulo Appeal Court, the Brazilian Superior Court and the US Supreme Court.

## 4. Results

### (a) Main theorems and properties

A case receives a nonnegative weight when judges favoring treatment are at least as stringent on average as judges opposing it. When cases with negative weights have larger treatment effects, the estimate falls below the average with positive weights in proportion to the sum of the negative weights.

### (b) Simulation and application results

Resampling São Paulo cases gives a bias of −0.34 percentage points for the estimated reversal rate. The São Paulo panel sample shows ranking reversals in 34.6% of split cases and negative weights in 10.6%. When negative-weight cases have twice the effect of cases with positive weights, the São Paulo estimate is about 9% below the positive-weight average.

**Bootstrap bias and observed reversals in panel votes（Table 2 / Table B.4 (Supplemental Appendix)）**

| Design or setting | Outcome | Estimate | Standard error | Magnitude |
| --- | --- | --- | --- | --- |
| Bootstrap (São Paulo) | Bias in reversal rate | −0.34 percentage points | — | Estimated stringency slightly lowers the reversal rate |
| São Paulo Appeal Court | Cases with at least one reversal | 34.6% | 1.5 percentage points | Several cases in each panel reverse the usual ordering |
| São Paulo Appeal Court | Cases assigned a negative weight | 10.6% | 1.1 percentage points | Fewer cases receive a negative weight |
| Brazilian Superior Court | Cases with at least one reversal | 48.7% | 8.1 percentage points | Several cases in each panel reverse the usual ordering |
| Brazilian Superior Court | Cases assigned a negative weight | 9.2% | 3.2 percentage points | Fewer cases receive a negative weight |
| US Supreme Court | Cases with at least one reversal | 41.9% | 1.5 percentage points | Several cases in each panel reverse the usual ordering |
| US Supreme Court | Cases assigned a negative weight | 3.8% | 0.5 percentage points | Fewer cases receive a negative weight |

![Table 2 (redrawn)　Share of split cases with reversals and negative weights](reading-metrics-results.png)

**Table 2 (redrawn)　Share of split cases with reversals and negative weights**

The bars show the share of split decisions with at least one reversed ordering and the share assigned negative weights. The share receiving negative weights is smaller than the share with a reversal in all three courts.

### (c) Implications for empirical practice

Researchers with panel votes can calculate case weights and multiply their negative mass by a treatment effect gap to gauge how much their estimates change.

## 5. Why a top journal?

The same comparison of votes within a case quantifies reversals and the resulting shift in estimates for studies of incarceration and pretrial detention. Individual votes let researchers check each judge's usual ordering against that judge's vote in every case. Researchers can compute the weights before estimating treatment effects by tabulating each judge's vote share and the votes within each case.

[Sigstad, *American Economic Review*](https://doi.org/10.1257/aer.20231104)
