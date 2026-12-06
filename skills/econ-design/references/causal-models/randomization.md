<!-- BEGIN GENERATED CONTENTS -->
Contents. Print one section with `python3 harness/doc_section.py skills/econ-design/references/causal-models/randomization.md SECTION` (its number or title).

- RCT design, assignment and diagnosis
  - Covariate-balanced assignment
  - Assignment probabilities and the estimator
  - Randomization inference
  - Power, MDE, adherence and attrition
  - Saved results and official sources
- Survey design and experiments
  - Questionnaire and sampling
  - Recruiting respondents
  - Fielding, attrition and selection
  - Response styles and order effects
  - Social desirability, acquiescence and experimenter demand
  - Experiments and measurement timing
  - Priming treatments
  - Information and pedagogical treatments
  - Vignettes and conjoint experiments
  - Follow-up surveys
<!-- END GENERATED CONTENTS -->

## RCT design, assignment and diagnosis

Use the [experiment method card](rd-iv-experiments.md#rct_design) to choose the outcome population, assignment unit and target.

- The existing command `python skills/econ-data/scripts/research_causal.py run SPEC.json --output RESULT.json` accepts `method="rct_design"` and `inference={"type":"official"}`.
- Its R calculation lives in the sibling `research_rct.R` and inherits the project's R startup profile, working directory and library paths.
- The common specification supplies data, unique row ID, outcome, population, period, outcome unit and estimand. Adopt the intervention and interference mapping before allocation.
- `regressors` names numeric pretreatment covariates; `endogenous` and `instruments` are empty.
- Supply one roster row per outcome unit for `assign` and complete numeric outcomes with observed assignment labels for `analyze`.
- With missing assigned outcomes, record retention by arm and assignment unit and derive the identification condition for complete-case analysis, selection reweighting or bounds for the assigned population. Use the complete-outcome runner for the applicable identified comparison.

Required options are `operation` (`assign`, `analyze` or `diagnose`), `treatment`, integer `seed` and `experimental_design`. For example:

```json
{
  "operation": "assign",
  "treatment": "assignment",
  "seed": 912,
  "weights": "population_weight",
  "experimental_design": {
    "conditions": ["control", "treatment"],
    "blocks": "stratum",
    "clusters": "village",
    "block_m_each": {"north": [4, 2], "south": [2, 4]},
    "interference": "within_cluster"
  }
}
```
- Omit `clusters` for individual assignment and `blocks` for an unblocked design.
- Every cluster belongs to one block. `interference="within_cluster"` defines a cluster-level assignment contrast. Use the [network-exposure method](networks.md#network-exposure-contrasts) for cross-cluster or individual network effects.
- `conditions` gives the adopted arm order, with the first arm as reference.
- Choose one allocation field: `m_each` or `prob_each`, or a block-label map `block_m_each` or `block_prob_each`.
- Counts refer to assignment units, so cluster counts replace row counts in cluster designs.
- Their vector order follows `conditions`; omitted allocation uses the official equal-probability complete design.
- Two-arm probability allocation uses randomizr's complete-randomization rounding distribution.
- Complete multiple-arm and factorial designs require fixed integer arm counts in each block, supplied directly or through matching probabilities, for the official joint-inclusion calculation.
- Every unit has positive probability in every arm.
- IDs and group labels retain their original text, with leading zeros preserved.

- For a two-level factorial, replace `conditions` with `factorial`, for example `{"offer":["no","yes"],"reminder":["no","yes"]}`.
- The full Cartesian cells become named conditions such as `offer=yes|reminder=no`.
- Each allocation vector follows the saved `factorial_cells` order.
- Default factorial contrasts multiply the selected factors' low/high signs and divide by `2^(K-1)`, where K is the factor count.
- For policy experiments define main effects against business-as-usual, effects at specified values of other treatments, joint effects and interactions in the pre-analysis plan. Use explicit contrasts for these estimands: in cell order 00, 10, 01, 11 the weights for the first main effect are (-1, 1, 0, 0), for the second (-1, 0, 1, 0), and for the interaction (1, -1, -1, 1) (Muralidharan et al. 2020, PDF pp. 8–10).
- `contrasts=[{"name":"...","weights":{"cell label":number,...}}]` supplies a finite zero-sum contrast over every cell; the native defaults in a 2-by-2 design yield equal-weight composite effects and half the interaction, so supply the named cell weights above for the business-as-usual effects and full difference-in-differences (Muralidharan et al. 2020, PDF pp. 8–12).

Choose the allocation from the primary parameters: use separate treatment arms sharing a control when the business-as-usual main effects are the objective, and populate the joint treatment cells when interactions are primary (Muralidharan et al. 2020, PDF pp. 28–32). With equal weights on the precision of the two main effects and common residual variance, allocate (2−√2)/2 of the sample to each treatment and √2−1 to control, using the three-arm declaration (Muralidharan et al. 2020, PDF pp. 28–29).

Use factorial experiments for screening candidate interventions, decisions based on mean squared error, effects averaged over subsidiary conditions and conceptual experiments; choose the distribution of the subsidiary treatments to correspond to the intended population or policy (Muralidharan et al. 2020, PDF pp. 6–7).

### Covariate-balanced assignment

- Set `experimental_design.ra_type="balanced"` to call native `randomizr::balanced_ra` through `declare_ra` and `conduct_ra`.
- `formula="~ age + score"` adds native cube-on-X balancing and also selects this design.
- Its one-sided formula uses the numeric pretreatment columns declared in `regressors`.
- The formula's intercept supplies the count constraint.
- `prob` is a shared two-arm treatment probability, `prob_unit` names a column of unit-specific treatment probabilities, and `prob_unit_each` names one probability column per condition in the saved condition order.
- Choose one of these or the existing `prob_each`; omitted probabilities use native equal allocation.
- Fixed count and block-count fields belong to the complete-design path.

- The formula path has two arms and supports clusters; the native API rejects blocks and a `prob_unit_each` matrix on this path.
- With clusters, the native balancing covariates are unweighted within-cluster means and each cluster receives one assignment.
- Probabilities are constant within each cluster.
- On the direct declaration path, balanced allocation supports blocks, clusters, multiple arms and the existing factorial condition map, with unit-specific probability matrices supported.
- The native function holds allocation counts against their probability totals and the formula targets `X'Z` near `X'pi`; its landing step determines attained covariate balance.
- The runner retains that native assignment as returned by the native routine.

- `balanced_ra_probabilities` supplies exact first-order condition probabilities in the same row order as the declaration.
- The saved assignment records every probability, assignment-unit ID, formula matrix and formula-column order.
- Analysis with `assignment_result` restores those identities and requires the same balancing matrix.

- Balanced analysis uses official `estimatr::horvitz_thompson` point estimates with `se_type="none"` and the actual two-condition probability matrix in the native outcome/arm row order.
- A general zero-sum factorial or multi-arm contrast is the specified linear combination of these native pair estimates over the same population denominator.
- Balancing regressors retain their allocation role; this HT calculation uses unadjusted outcomes.
- The native HT call requires observed outcomes in each compared arm.
- `ri.method="monte_carlo"` is required for balanced `analyze` and `diagnose`.
- The main `p_value` entries are computed for the declared sharp null using the actual assignment mechanism. These statistics go to the exhibits and the saved result, while the text states estimates and magnitudes.
- This native path yields the average-effect estimate. Its standard errors and confidence intervals require cube-design joint probabilities from an inference method.

### Assignment probabilities and the estimator

For complete allocation, the default pairwise estimator is `estimatr::horvitz_thompson`, with `condition_prs` set to the complete `ra_declaration` and explicit `condition1`/`condition2`. For positive fixed population weights w, its target and estimate are

\[
\tau_{ba}=\frac{\sum_i w_i\{Y_i(b)-Y_i(a)\}}{\sum_i w_i},\qquad
\widehat\tau_{ba}=\frac{1}{\sum_i w_i}\sum_i w_iY_i
\left\{\frac{1[Z_i=b]}{\pi_i(b)}-\frac{1[Z_i=a]}{\pi_i(a)}\right\}.
\]

- The official call uses transformed outcome `N*w*y/sum(w)` and retains all N rows for a multi-arm contrast. Target-population weights govern estimation; the native cluster-mean balancing rule governs allocation.
- The declaration provides the marginal and joint inclusion probabilities for its `youngs` variance calculation, under block allocation and joint cluster assignment.
- The result saves official standard errors and normal pointwise intervals.
- A multi-contrast HT result retains each native variance and interval; `inference.covariance_available` records availability of the joint contrast covariance.
- For a family of jointly interpreted experimental outcomes or contrasts, define the family before inference and apply an appropriate familywise or false-discovery procedure or joint confidence region. Report the adjustment and the tested family.

- `estimator="difference_in_means"` selects the official unweighted two-arm individual/block complete-design calculation.
- `estimator="lm_robust"` selects a regression containing each block-by-condition cell and its interactions with pretreatment covariates centered at that block's weighted population mean.
- Each block's contribution uses its target population weight share.
- Full rank and observed support in every required cell determine estimability.
- A reversible coefficient-basis change makes each requested standardized contrast an actual `lm_robust` coefficient, preserving the official HC2 or cluster CR2 covariance, contrast-specific degrees of freedom and t interval.
- General factorial contrasts and covariate adjustment select this regression.
- The saved native fits retain coefficients, covariance and interval endpoints.

- In the `assign` result, `diagnostics.assignment` records the row IDs and realized conditions in corresponding order, plus assignment-unit IDs, block/cluster correspondence, marginal and realized assignment probabilities, population weights and the pre- and post-allocation L'Ecuyer-CMRG state.
- Match `diagnostics.assignment.ids` to the analysis data's row IDs, write the corresponding `condition` labels to the declared `treatment` column, retain the roster order and set `assignment_result` to the saved JSON's relative path.
- The runner checks identical design, seed, IDs, row order, group correspondence, probabilities and labels before fitting.
- `receipt` names an observed receipt column for the saved assignment-by-receipt table; the analyzed contrast remains assignment ITT.

Estimate every cell mean and every higher-order interaction for designs with more than two factors, and construct the prespecified contrasts from this saturated fit (Muralidharan et al. 2020, PDF pp. 30–31). Fix the saturated specification in the pre-analysis plan and specify any substantive restrictions on interaction coefficients before examining outcomes (Muralidharan et al. 2020, PDF pp. 20–21).

Use a short regression omitting interactions for a prespecified composite effect weighted by the independent assignment probabilities; its coefficient for treatment 1 is the business-as-usual effect plus the assignment share of treatment 2 times the interaction (Muralidharan et al. 2020, PDF pp. 6–7, 10–12).

For completed factorial experiments, compare the short- and long-model estimates in outcome standard-deviation units and record their absolute differences, relative changes and changes of sign (Muralidharan et al. 2020, PDF pp. 16–19).

### Randomization inference

- Add `ri={"method":"exact","seed":205,"maximum_permutations":10000}` or `ri={"method":"monte_carlo","seed":205,"draws":1999}`.
- Optional `null_effects` names a constant effect for every arm, with zero for the reference arm.
- The sharp null is `Y_i(a)=Y_i(reference)+null_effects[a]` for every unit and arm, with observation status fixed across assignments.
- The statistic is the absolute contrast estimate centered on that null contrast, using the same estimator and population weights.

- Exact inference uses `obtain_permutation_matrix` and `obtain_permutation_probabilities`; the probabilities sum to one and recover the declaration's marginal probabilities.
- The `p_value` sums those actual assignment probabilities over statistics at least as extreme as observed.
- Monte Carlo inference draws independently with `conduct_ra(declaration)` and uses `(1+exceedances)/(1+draws)`.
- The result retains the sharp null, seed, draw count, sampling method and statistic draws, plus enumeration probabilities for an exact test.
- These `p_value` entries belong to the saved sharp null; a complete-design official interval describes the saved average-effect contrast.
- Balanced designs use Monte Carlo draws of the entire declared assignment vector: assignment units within that vector follow the joint cube allocation, and each `conduct_ra` draw is independent.
- Use the native Monte Carlo randomization test for balanced designs. Exact support enumeration requires another procedure beyond `obtain_permutation_probabilities.ra_balanced`.

### Power, MDE, adherence and attrition

Set `operation="diagnose"` and provide `simulation`:

```json
{
  "effect_grid": [0, 0.5, 1, 1.5, 2, 2.5],
  "arm_effects": {"control": 0, "treatment": 1},
  "outcome_sd": 1,
  "icc": 0.2,
  "adherence": {"control": 1, "treatment": 0.7},
  "attrition": 0.15,
  "replications": 300,
  "seed": 1631,
  "target_power": 0.8,
  "test": "wald"
}
```
- The roster supplies N, cluster sizes, cluster count, blocks, covariates and population weights.
- Each replication draws a Gaussian cluster shock with variance `outcome_sd^2*icc`, an independent individual shock with variance `outcome_sd^2*(1-icc)`, and independent unit-by-arm Bernoulli receipt with the declared adherence probabilities.
- Its potential outcome adds `effect*arm_effects[arm]*receipt` to the baseline and shocks.
- Optional `covariate_coefficients` and `block_effects` map every named covariate or block to its baseline coefficient.
- `outcome_sd` defines the residual baseline scale; arm effects and receipt also determine treated-outcome variance.
- Positive ICC requires a declared cluster column.

- MCAR retention is drawn before assignment with probability `1-attrition` and is fixed across potential outcomes.
- The simulation inquiry is the population-weighted finite-population assignment ITT among retained outcome units, with denominator equal to their weight total.
- The original roster and randomization declaration remain intact; official estimation retains the original row-to-probability correspondence after missing outcomes are removed.
- The result saves retained counts, weight totals, effective assignment-unit counts, actual receipt rates and each draw's true estimand.
- The unconditional expected contrast at effect scale e is `e*sum(contrast*arm_effects*adherence)`.
- Receipt LATE uses [IV](rd-iv-experiments.md#instrumental-variables) with assignment as the instrument and the adopted relevance, exclusion and monotonicity conditions.

- The executable design combines official `declare_model`, `declare_inquiry`, `declare_assignment`, `declare_measurement` and `declare_estimator` steps and calls `diagnose_design` for every effect-grid value.
- Every simulation uses the same declaration and estimator as analysis.
- `test="wald"` uses the official `p_value`; `test="randomization"` uses the declared RI test and stores each replication's RI seed.
- Balanced diagnosis selects the randomization test, retains power, bias and RMSE, and records `coverage_available=false` with null coverage because its point-estimation path reports the average effect as a point estimate.
- `confidence_level` sets official interval coverage and the corresponding test size.
- Common random draws across the grid preserve the same model and assignment realizations.
- Keep the estimate from each requested replication. A failed draw stops completion.

- Saved diagnosis rows contain power, bias, RMSE, coverage, Monte Carlo standard errors and retained-population summaries.
- MDE is the smallest supplied grid value whose rejection frequency reaches `target_power`.
- Its row gives the effect scale, expected assignment ITT, mean simulated finite-population ITT, attained power and preceding grid value.
- `attained=false` means the target is above every attained power on the supplied grid.
- This criterion and the complete effect grid remain attached to the result.
- The existing `skills/econ-data/scripts/research.py power` interface retains its pooled two-arm `t_statistic`, noncentral-t power and continuous MDE inversion.

For the interaction contrast choose its own minimum detectable effect; its variance under independent errors of common variance sigma squared is sigma squared times the sum of the four reciprocal cell counts. Equal allocation minimizes this variance; compare the required sample size with the main-effect calculation (Muralidharan et al. 2020, PDF pp. 31–33).

Simulate bias, size and power on a grid with the main effects and interactions varied separately under the proposed allocation; evaluate the standard error, minimum detectable interaction, conditional magnitude exaggeration and probability of a sign error at plausible interaction magnitudes (Muralidharan et al. 2020, PDF pp. 14–15, 31–34).

Obtain likely interaction values or bounds from independent evidence before choosing a test that targets power at particular nuisance values or an interval with a bound on bias; see [STAT-06](../../../econ-knowledge/references/chapters/02-probability-statistics.md#stat-06) (Muralidharan et al. 2020, PDF pp. 23–27).

### Saved results and official sources

- `adopted.experimental_design` and `display.metadata.experimental_design` carry allocation, conditions, factorial cells, contrasts, estimator, inference, weight normalization, seeds and diagnosis definitions.
- Observation arrays and simulation draws remain in `diagnostics`.
- The native serialized result retains the randomization declaration, original data and fitted objects.
- The common `display`/`displays` and named statistics feed the existing gallery and Writing path; input, producer and R-companion hashes identify their calculation.

- The executed interfaces use [randomizr `190d5f2`, `R/declare_ra.R`](https://github.com/DeclareDesign/randomizr/blob/190d5f24cb6b9782ab781952a80c72c17a4c27d4/R/declare_ra.R), its [exact assignment probabilities](https://github.com/DeclareDesign/randomizr/blob/190d5f24cb6b9782ab781952a80c72c17a4c27d4/R/obtain_permutation_probabilities.R), [estimatr `18209f7`, `horvitz_thompson`](https://github.com/DeclareDesign/estimatr/blob/18209f7bdcbb5fd5b25191e4f500d7a10ea9e86b/R/horvitz_thompson.R), [`lm_robust`](https://github.com/DeclareDesign/estimatr/blob/18209f7bdcbb5fd5b25191e4f500d7a10ea9e86b/R/lm_robust.R), [`difference_in_means`](https://github.com/DeclareDesign/estimatr/blob/18209f7bdcbb5fd5b25191e4f500d7a10ea9e86b/R/difference_in_means.R), and [DeclareDesign `faa5b93`, `diagnose_design`](https://github.com/DeclareDesign/DeclareDesign/blob/faa5b939a150205128f329dd4f8f7530e891b6d4/R/diagnose_design.R).
- The declaration-based HT path requires estimatr 2.1.0 or later.
- Native [balanced allocation and probabilities](https://github.com/DeclareDesign/randomizr/blob/190d5f24cb6b9782ab781952a80c72c17a4c27d4/R/balanced_ra.R) use the already pinned randomizr revision.
- The inspected estimatr declaration resolver routes balanced declarations through its complete-design variance branch; the balanced binding therefore uses native point estimation and actual-design Monte Carlo inference.
- `experimental_design` records the assignment function, probability function, full-vector draw unit and covariance availability.
- DeclareDesign receives the adopted alpha explicitly for its power diagnosand.

## Survey design and experiments

### Questionnaire and sampling

Ask about one thing at a time, hold everything else as constant as possible, and make this clear to the respondent (Stantcheva 2023, p. 207).

Choose open-ended and closed-ended questions, the wording, visual design, measurement scales, incentives and question order with reference to the intended analysis; pretest the questions, foster attention and screen for careless answers (Stantcheva 2023, p. 207).

Choose a representative sample for questions about a population's distribution of views or beliefs, a targeted or oversampled group for questions about that group, or sampling for range to secure diversity along the dimensions that matter conceptually (Stantcheva 2023, p. 207).

Choose the recruitment channel according to the respondents it reaches and the control it affords over recruitment: an in-house survey, an existing panel, a marketplace or a convenience sample (Stantcheva 2023, p. 208).

For populations with limited Internet access, consider combining online, phone and in-person interviews or providing Internet access through address-based recruitment; compare answers across survey modes (Stantcheva 2023, p. 208).

Record the target population, sampling frame, intended sample and realized sample, and diagnose errors of coverage, sampling and nonresponse at each stage. In commercial quota samples assess sampling and nonresponse errors jointly as selection bias; compare observable characteristics, such as the tails of income, education, ethnicity, political affiliation and geography, against administrative or representative data and assess whether the survey represents the whole population or its online population (Stantcheva 2023, p. 208–211).

### Recruiting respondents

On the recruitment email and landing page, state the survey length and benefits of participation, use simple language and a welcoming design legible on mobile devices, and set expectations about careful answers where appropriate (Stantcheva 2023, p. 211–212).

Choose how much to disclose about the surveyor and topic to secure legitimacy and engagement while limiting selection on the topic, in accordance with informed consent requirements. In large commercial pools collect background information before disclosing the topic; where full population data permit selection checks, a more informative landing page can encourage participation (Stantcheva 2023, p. 211–212).

Give respondents contact details and explain the storage, use and protection of the data; comply with the institutional review board and applicable data protection requirements and assure respondents of anonymity and confidentiality. Save screenshots of the consent and landing pages and copies of all materials used for independent recruitment (Stantcheva 2023, p. 211–212).

When recruiting independently, personalize invitations as appropriate, arrange the incentives and payment of rewards, and plan and send reminders; when using a panel, establish which of these tasks the company will perform (Stantcheva 2023, p. 213).

Use trusted channels to circulate survey links and use CAPTCHA, open-ended questions or logical tasks to establish that respondents are genuine; inspect the answers for evidence of automation or fraud (Stantcheva 2023, p. 213).

For quota samples, ask screening questions at the outset and end the survey for respondents whose quota cell is full, either through the survey company or in the questionnaire itself (Stantcheva 2023, p. 213).

### Fielding, attrition and selection

Pilot the questions and the content, then conduct a separate soft launch of the entire questionnaire to discover technical problems in the survey flow (Stantcheva 2023, p. 213).

Monitor dropouts by survey point, quotas and emails from respondents, and pause fielding to investigate unusual dropouts or quotas filling too rapidly. Save the technical problems encountered, the first tabulations of answers, answer validity and checks that the answers are being recorded correctly (Stantcheva 2023, p. 213).

When background data are available from administrative or other sources, use them to diagnose differential attrition; otherwise collect socioeconomic and background characteristics early, before disclosure of the topic could induce selective dropout (Stantcheva 2023, p. 214).

Keep the questionnaire short, with quickly loading pages, clear design, well-formulated questions and rewards that appeal to a broad range of people; keep attention checks and personal or complex questions few in number (Stantcheva 2023, p. 214).

Record the number and fraction dropping out after disclosure of the topic, after the socioeconomic questions, after treatment and at other key stages of the survey. Tabulate missing responses to each question, examine the questions with the most missing responses in detail and compare the realized sample with the target population along as many observable dimensions as possible (Stantcheva 2023, p. 214–215).

Ask benchmark questions on attitudes, views or beliefs taken from high-quality surveys representative of the target population, and compare answers to the same questions across surveys. Save raw results alongside the results of the chosen corrections for selection, attrition and item nonresponse (Stantcheva 2023, p. 215).

### Response styles and order effects

Use neutral questions and minimize respondent fatigue and annoyance; allow for differences in response styles across cultures and socioeconomic groups when comparing their answers (Stantcheva 2023, p. 215).

Limit cognitive burden by tailoring the response scale to the question, with well-differentiated options and a genuinely neutral middle option; three-point scales can mechanically generate apparent extreme and middle responding (Stantcheva 2023, p. 216).

Construct an extreme-response index by summing indicators equal to one for answers at either extreme of the scale and zero for other answers, and construct an analogous index for middle responses. Use the indices as controls when the questions cover sufficiently diverse topics; dedicated questions on unrelated topics add to respondent burden (Stantcheva 2023, p. 216).

Model the content and response-style factors jointly: item response theory allows for different informativeness of dichotomized items, and multigroup confirmatory factor analysis or structural equation models assess comparability across groups. Use a monotone structural equation model to correct acquiescence and a latent class factor analysis with multinomial logistic regression on substantive factors and the ERS index for the U-shaped relation between extreme response style and response categories (Stantcheva 2023, p. 216–217).

Keep response lists short; consider a question that initially appears open-ended, with a semantic pause before the options appear, or a forced-choice evaluation of each option in place of a check-all-that-apply list (Stantcheva 2023, p. 217).

Diagnose response-order bias by randomizing nominal response options and reversing the scale for ordinal responses; record the order and compare answers under the different orders separately from the response-style indices, allowing for surprise at an unexpected order even among attentive respondents (Stantcheva 2023, p. 217).

Choose question and block order with priming, carryover, anchoring, evenhandedness, consistency and moderation in mind; randomize order where logical flow permits, keeping positions sufficiently close to separate order from fatigue. To dissociate questions, spread them apart or separate them visually, and check the resulting logic of the survey (Stantcheva 2023, p. 217–218).

### Social desirability, acquiescence and experimenter demand

For sensitive questions, favor responding in private, carefully choose how much to disclose about the surveyor and purpose, assure anonymity on the consent page and reiterate confidentiality before sensitive blocks at most a couple of times where useful; limit the number and choose the position of sensitive questions carefully. At the end ask how the respondent views the surveyor, whether the surveyor is perceived as biased and what the respondent thinks is the purpose and intent of the study (Stantcheva 2023, p. 218–219).

Consider indirect elicitation of sensitive questions to reduce self-image bias; choose the technique according to whether individual responses or the distribution of answers in a group is needed and assess whether respondents understand and trust its protection. For list experiments or randomized response, identify the distribution of answers in the group and characterize individual answers by probabilities (Stantcheva 2023, p. 219).

To reduce acquiescence, use clear direct questions and item-specific alternatives that span the possible views; in bipolar scales give equal numbers of favorable and unfavorable options (Stantcheva 2023, p. 219–220).

When affirmative and reverse-worded items are equally susceptible to acquiescence, balance pro and con items, use negative and double-negative formulations sparingly and intersperse them with affirmative ones. Estimate acquiescence by randomizing a question and its inverse within each group and comparing group mean responses in a common orientation, or adapt the response-style indices and models (Stantcheva 2023, p. 220).

Reduce experimenter demand by assuring anonymity and using neutral, balanced language; offer monetary incentives for truthful revelation on questions with a correct answer and use decisions with real stakes for attitudes and policy views (Stantcheva 2023, p. 220).

In accordance with consent requirements, mask the specific hypothesis by introducing information on different topics or unrelated tasks, by giving a valid explanation for receiving the information, or by arranging a follow-up whose connection with the initial experiment is unobtrusive. Cover different angles in separate blocks and elicit the perceived purpose and respondent feedback after the outcomes (Stantcheva 2023, p. 220–221).

To measure demand effects, introduce explicit signals of the experimenter's wishes, for example by random assignment, and compare self-reported answers with decisions with real stakes; save the feedback and assess the ability of respondents to detect the intent and their willingness to comply (Stantcheva 2023, p. 221).

### Experiments and measurement timing

When the question concerns a causal effect, embed an experiment with a control and one or more treatment groups: information or pedagogical treatments for learning, priming for salience and vignette or conjoint treatments for variation in choice attributes (Stantcheva 2023, p. 221).

In designing the manipulation, establish prior exposure to its content and the background beliefs subjects infer from the treatment; hold other features constant or vary them experimentally to establish information equivalence, and choose a real-world or abstract treatment to suit the intended application and sample. Inspect pretreatment exposures and shifts in background beliefs across arms (Stantcheva 2023, p. 221–222).

For a between-subject experiment choose posttest (outcomes after treatment), prepost (the same elicitations before and after) or quasi-prepost (related measures beforehand); for a within-subject experiment assign treatment order randomly and measure outcomes before treatment in at least one group. Repeated conditions permit estimation controlling for respondent effects and time or order effects and offer power gains at a given sample size; weigh these gains against the sensitivity of the topic, priming, experimenter demand, social desirability, consistency pressure and burden induced by asking twice (Stantcheva 2023, p. 222–224).

Elicit posterior beliefs or knowledge to measure the first-stage effects and, where feasible, elicit priors to measure effects by prior beliefs or the size of the information shock; save these contrasts and the order of conditions. Measure second-stage outcomes after treatment and use pretreatment outcomes or relevant pretreatment covariates to improve precision; when asking twice would induce priming or consistency pressure use similar questions with distinct wording (Stantcheva 2023, p. 222–224).

### Priming treatments

Choose conceptual priming to activate a mental concept and mindset priming to activate a way of thinking; select a construct whose salience varies with context, taking account of accessibility, applicability and initial salience (Stantcheva 2023, p. 224–225).

Use questions, question order, words with different connotations, or illustrations, text, audio and video to make the intended construct salient while keeping information content constant across stimuli. At the end ask whether respondents noticed links between parts of the survey and what they believed the purpose to be, and retain these answers as evidence of awareness (Stantcheva 2023, p. 225–226).

### Information and pedagogical treatments

Use quantitative information when respondents can understand it and precision and uniform interpretation matter; use qualitative information for greater comprehension or a common treatment across different settings, and use narratives or numerical facts illustrated by examples to explain mechanisms (Stantcheva 2023, p. 226–227).

Choose text, pictures, audio, video or interactive exercises suited to the information; disclose the source to establish credibility or vary the source experimentally. Tailor information to the respondent when personal relevance serves the research question and encourages attention (Stantcheva 2023, p. 227).

Keep treatment pages short, clear, visually appealing, neutral and easy to understand; encourage voluntary viewing, match time and content across conditions, and inspect images, video and audio for unintended cues about identity. Save time spent on the treatment page to detect cursory viewing (Stantcheva 2023, p. 227–228).

Adapt first-stage and second-stage elicitation to the information conveyed, eliciting quantities for quantitative information where appropriate and using several measures of key variables (Stantcheva 2023, p. 228).

To measure the effect of learning while holding salience constant, elicit the first-stage variables in both groups before treatment, elicit outcomes after a time interval within the survey or in a follow-up, and consider an active control group (Stantcheva 2023, p. 228).

Check comprehension after elicitation of the outcomes, preferably at the end; ask about the key information at the level of understanding sought, allowing answers in terms of general magnitudes when those suffice (Stantcheva 2023, p. 228).

Choose the control to suit the effect sought: a passive control for the effect of receiving the information, an active control receiving different truthful information on the same topic to account for time, attention and emotions and generate variation even with accurate priors, or a mock control receiving unrelated information genuinely neutral to the topic to equalize survey length. Define the estimated contrast with the corresponding control content (Stantcheva 2023, p. 228).

### Vignettes and conjoint experiments

Choose realistic vignette stories to vary factors with their place in the narrative or conjoint tables and lists to make attributes salient; choose single or paired profiles, using paired profiles for immersion and prediction of actual choices and vignettes where making the variation less conspicuous reduces social desirability bias (Stantcheva 2023, p. 229).

Specify all relevant dimensions, restrict the combinations to plausible profiles and tailor the number of factors and tasks to respondent burden, vignette length and survey length; assess plausibility, omitted attributes and fatigue in the pilot (Stantcheva 2023, p. 229–230).

With many conditions and repeated tasks, construct and inspect sets that supply distinct profiles to each respondent and variation along several dimensions; consider a D-optimal design maximizing statistical power when the full factorial design exceeds available resources or the combinations are constrained (Stantcheva 2023, p. 230).

Randomize attribute order once for each respondent and keep it fixed across their tasks to reduce cognitive burden; a table facilitates this randomization and comparison across tasks (Stantcheva 2023, p. 230).

Favor a within-subject design when repeated tasks permit estimation controlling for respondent fixed effects; in a mixed design administer different sets of vignettes to different groups for both across- and within-subject comparisons (Stantcheva 2023, p. 230).

Select orthogonal attributes in an attribute-driven design or use classes of documented actual profiles; choose a setting close to the real-world decision, using text for simple tasks and pictures, animation or video for immersion. Compare the predictions of the experiment with actual choices where those are available (Stantcheva 2023, p. 230–231).

Use ANOVA or multilevel modeling for vignette experiments and, for conjoints with many attributes, estimate the average marginal component effect (AMCE) from the randomized variation; state the distribution of the remaining attributes over which the effect is averaged (Stantcheva 2023, p. 231).

### Follow-up surveys

For persistence, especially of information or pedagogical treatments, recontact the original sample and elicit outcomes with a single administration of the treatment at the initial survey; priming usually concerns transient salience and factorial treatments concern marginal effects of features (Stantcheva 2023, p. 231).

Offer extra rewards and keep the follow-up short to encourage participation, repeat the original outcome questions verbatim, and keep the link to the original survey unobtrusive within the terms of consent. Record the recontact rate, selection by characteristics and treatment arm, and changes in the treatment effects on identically measured outcomes; apply the selection and attrition corrections when recontact is low (Stantcheva 2023, p. 231–232).
