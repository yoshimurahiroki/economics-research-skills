# District-month prediction, causal design, catchments and publication

<!-- BEGIN GENERATED CONTENTS -->
Contents. Print one section with `python3 harness/doc_section.py skills/econ-data/references/empirical-study.md SECTION` (its number or title).

- Prediction targets and splits
  - Prediction from unstructured data
- Causal targets and comparison groups
- Spatial analysis, partitioning and SQL
- Use saved results in tables, figures and manuscripts
<!-- END GENERATED CONTENTS -->

The research DAG's `district-study` generates prediction, causal design, spatial and SQL results from a synthetic employment panel. Each calculation uses district-month IDs. Tables, figures and the manuscript use the saved results.

```sh
pixi run --locked python harness/research.py --root . --profile district-study skills/econ-data/templates/research-project.json
```

## Prediction targets and splits

A training facility predicts hourly wages and job placement two months ahead in districts absent from the training data. Predict at month-end and match outcomes in the calendar month two months later. Code placement as `1`. Use rows from districts 0–4 whose labels became available by month 8 for final training, and evaluate on districts 5–7 in months 8–9. Split the inner folds by district and month as well. Evaluate month 5 in districts 1 and 2, and months 5–6 in districts 3 and 4. The training window opens six months before the forecast origin and closes when the label availability month reaches the origin. Split by individual to generalize to new individuals, by area to generalize to new areas, and chronologically to forecast next month in existing districts. When releases or labels take longer, find the last usable training row from the date its label became available. Use a new district or period to evaluate a specification changed after the final evaluation.

Select wage forecasts by RMSE on the original scale. For appointment allocation with underprediction costing twice as much as overprediction, multiply absolute errors by 2 for underprediction and 1 for overprediction. Weight districts equally for a uniform district budget and consultations equally when measuring total consultation costs. Use Brier loss for placement probabilities and false-positive and false-negative costs and available capacity for intake decisions.

`empirical_prediction.py` records the source columns and their availability months and the month each label becomes available. Save split IDs and random seeds for reproduction. Start with a regression on training hours, then consider log capacity, its interaction with training-group status, a night-appointment flag from documents and the district's historical mean hours. Build histories from training rows before the forecast origin. In each training fold, estimate medians, means and standard deviations, principal components, spline knots and level mappings. Pool service levels by their training frequencies and map unseen levels to a pooled category or an all-zero code. Use IDs and label-availability columns for splitting. Save the fitted preprocessing, training rows and estimators in `prediction-models.joblib` for the pinned environment.

Compare the mean, a simple regression on training hours, ridge, lasso, elastic net, trees, random forest and boosting on common folds. Use penalties of 0.01, 0.1 and 1. Standardize in preprocessing and cross elastic-net penalties with mixing ratios of 0.25 and 0.75. Use tree depths of 2 and 4, minimum leaf size 3 and a pruning parameter of 0.01. For the forest, use 30 trees, a feature fraction of 0.7 at each split and minimum leaf size 3. For boosting, use a learning rate of 0.1 and depth 2 and select among 10, 30 and 60 iterations from the validation curve. Record loss, variation across folds, selected columns and acquisition costs. When intake staff must pay to observe capacity, compare the monetary reduction in loss relative to the model using training hours alone. Capacity and waiting time both measure a service constraint. Use coefficient selection frequencies to document the predictions.

For level forecasts, exponentiate the log prediction and multiply by the mean of exponentiated training residuals before comparing level RMSE. Use district-specific or conditional corrections estimated in training when error dispersion varies across districts. Add residual quantiles to the log prediction and exponentiate to obtain individual interval endpoints. Use a common Gaussian likelihood on level outcomes and the same training rows to compare BIC for the mean and model using training hours alones. Calculate partial dependence near observed hours in validation data by varying hours and its interaction together. Permute raw capacity and its transformations as a group. When future training hours exceed the training support, compare the extrapolation errors of the hours regression and tree on a new sample.

Classify using the probability that `placed=1`. With false-positive cost 1 and false-negative cost 3, the calibrated-probability threshold is 0.25. Compare the cost of candidate thresholds in validation and fix the cheapest threshold before final evaluation. With four consultation slots, choose the largest positive expected cost reductions. Compare the majority class, logit, logit balanced within training, 3- and 5-nearest neighbors and classification trees of depth 2 and 4. Use the original event rate for final evaluation and save ROC, calibration, sensitivity, specificity and precision. Recompute precision for the event rate at deployment. For the three wage categories, calculate one-vs-rest sensitivity, specificity and precision and save both class-equal and frequency-weighted measures. Use equal class weights to assess the intake burden of minority classes.

### Prediction from unstructured data

Specify the structured information to be imputed and its unit of observation (e.g., a document, a token, a pair of texts or a region of an image). Use classification for discrete outcomes and regression for continuous values, with an output layer suited to the task (Dell 2025, p. 8).

Use embeddings for open-ended class sets, when new classes are to be added at deployment with the fitted model, or when the number of classes makes estimating a classifier computationally intractable. For a modest number of specified classes, a customized classifier is suited to substantial domain shift from the pretraining corpus or fine-grained definitions; try off-the-shelf generative AI for straightforward tasks close to the pretraining domain and train a classifier when its validation error exceeds the required level (Dell 2025, p. 7).

Use transfer learning: initialize from a pretrained language or vision model and fine-tune on labeled examples from the target domain. Fine-tuning often takes a few hundred to a few thousand examples; training a deep network from scratch requires massive amounts of data and compute (Dell 2025, p. 10).

Learn representations from annotated examples when noisy or complex unstructured data call for contextual and nonlinear combinations of features (Dell 2025, p. 12).

Use transformers for natural language processing: tokens enter in parallel, with attention spanning the sequence (Dell 2025, p. 14; Dell 2025, p. 15). Select a generative decoder with causal attention for autoregressive generation, a bidirectional masked encoder for representations formed from the entire input text, or an encoder-decoder for tasks combining the two (Dell 2025, p. 16).

Self-attention scales quadratically with input length; check whether chunks of text or the first 512 tokens retain the information needed for the task. Consider sparse attention for longer context windows (Dell 2025, p. 15).

With a BERT-like encoder, attach a classifier to the final-layer `<cls>` representation for sequence classification, or to each token representation for token classification. Join two texts with `<sep>` to classify their relationship using `<cls>`; for span extraction, predict start and end positions (Dell 2025, p. 16).

Start vision tasks with a lightweight convolutional neural network (CNN); examine a larger CNN or vision transformer when the small model misses the predictive accuracy sought (Dell 2025, p. 16).

Use supervised learning to extract characteristics defined by labels, and consider continued self-supervised pretraining on the target corpus (e.g., prediction of masked tokens) for substantial domain shift. Use unsupervised clustering of embeddings for exploration of empirical regularities (Dell 2025, p. 18).

#### Ground truth and evaluation samples

Draw a random labeled test sample representative of the unlabeled population; severe class imbalance, such as one positive in ten thousand documents, can necessitate stratification. Save the partition IDs and check the support of the labeled sample across domains and rare classes in the target corpus (Dell 2025, p. 19).

With comparable class sizes, use discriminative active learning to select examples that maximize errors in predicting labeled versus unlabeled membership; under severe imbalance, sampling at the decision boundary improves training and shifts the sample distribution. For representative evaluation or training under imbalance, stratify by embedding distance to class queries, giving every instance a positive sampling probability (keyword selection creates zero-probability strata) and drawing informative negative examples from the strata near queries (Dell 2025, p. 19).

Exploit large existing or web-derived training datasets and tune further using a smaller set of hand-crafted target-domain labels to account for domain shift (Dell 2025, p. 20).

For difficult labeling tasks, have at least two annotators independently label every example and resolve discrepancies by hand; for straightforward tasks have multiple annotators label a subset. Report their congruence, record the resolved discrepancies and publish the annotator instructions (Dell 2025, p. 20).

Choose tasks with a clearly defined ground truth on which humans can agree. Assess whether the labels reflect subjective biases of annotators, whether complex distinctions have sufficient examples, and whether pretrained models introduce systematic bias in predictions (Dell 2025, p. 20).

#### Training classifiers and tuning prompts

Use a cloud server designed for deep learning for training and deployment when first learning the methods; compare the costs of dedicated GPUs for experienced researchers making extensive use of deep learning (Dell 2025, p. 18).

Use binary classification for two classes, multiclass classification for mutually exclusive classes numbering more than two, and multi-label classification for multiple simultaneous positive labels. Attach the classifier to the final layer of the pretrained network and typically allow all parameters to update (Dell 2025, p. 22).

Obtain sufficient labeled training examples from each class, with comparable counts across classes (Dell 2025, p. 23).

For classification, compare multiclass hinge loss, with a margin of 1 between the correct-class score and each incorrect-class score, and cross-entropy loss computed from the one-hot label and softmax scores. Both typically perform comparably (Dell 2025, p. 23).

When performance is unexpectedly poor, check the input format and transformations applied during training and the size of the optimizer's steps: very small learning rates stall updates and very large ones produce oscillating weights. Inspect these updates and example inputs and select the learning rate on validation data (Dell 2025, p. 18).

Calculate the API cost of applying generative AI to the entire corpus before undertaking prompt tuning and model evaluation. Choose a customized classifier at the outset when reproducibility is imperative, when domain shift is substantial, or when fine-grained control is required; under confidential-data restrictions consider local training or an open-source foundation model with its hardware costs (Dell 2025, p. 26).

Tune prompts on validation data and reserve test data for final evaluations; break lengthy instructions into a sequence of simple tasks and prompt the model for each. Record next-token sampling settings and model version, using a supported deterministic setting where required (Dell's GPT implementation used `top_p=0`) (Dell 2025, p. 24).

Compare zero-shot prompts with demonstrations on validation data; use prefix prompts for autoregressive language models (Dell 2025, p. 25).

Train separate binary classifiers where the number of topic definitions makes multiclass annotation difficult; the negative examples for each topic can contain positive examples for the other topics. Binary definitions also keep generative prompts simple (Dell 2025, p. 26).

Start with a small set of labels, analyze errors for the types of text in need of training examples, label more of those examples and retrain as needed. Diverse topics and complex definitions require more examples; topics well represented in the pretraining corpus tend to require fewer (Dell 2025, p. 26).

Compare a distilled language model with a larger language model in predictive performance and computation, selecting hyperparameters and the stopping checkpoint on validation data (Dell's examples use 82M-parameter DistilRoBERTa and 335M-parameter RoBERTa Large, learning rates 1e-6 or 1e-5, and batch size eight). Tabulate test-set F1 for each competing classifier and generative model with numbers of training, validation and test labels, and save the prompts used (Dell 2025, p. 27).

Where generative AI produces very high-quality labels, train a lightweight classifier on these labels to economize on deployment costs. Compare F1 against hand-labeled test data and examine whether training on generated labels magnifies original prediction errors (Dell 2025, p. 28).

#### Evaluation and model comparison

Use F1 for binary classifiers, especially with class imbalance, and save precision = TP/(TP+FP), recall = TP/(TP+FN) and F1 = 2 × precision × recall/(precision+recall), on the scale zero to one. Use class-equal macro F1 for equal performance across classes, or frequency-weighted F1 or micro F1 (from pooled class counts of TP, FP and FN) when performance on frequent classes matters most (Dell 2025, p. 24).

Save softmax outputs as class scores; their concentration depends on the regularization of the neural network. For decisions requiring statistical probabilities, assess calibration on representative labeled data (Dell 2025, p. 23).

Evaluate generative-model classification on a representative test set, counting absent responses and departures from the specified output format as errors. Examine individual errors and assess whether prediction performance meets the research task's requirements before deployment (Dell 2025, p. 25).

Share trained models, code and datasets when data privacy permits; provide model cards, dataset metadata and the applicable ethical framework for release to facilitate reuse and reproduction (Dell 2025, p. 21).

## Causal targets and comparison groups

For the ATT in the adoption month, compare the change in hourly wages for districts adopting in month 5 with the change in `never-treated` districts observed in both months. To study the ATE across all districts, define the comparison for that population by varying adoption group composition and timing. For continuous treatment that expands loan capacity, compare zero with 10 slots and 10 with 20 slots, and compare untreated outcomes by dose. Map announcement, operation and exposure to the outcome measurement month. Adjust for pretreatment placement prospects when they affect both assignment and wages. A post-training interview is a mediator, and registration determined by training and employment history is a collider. Use pretreatment assignment and the wage outcome for the total effect. Use vacancy counts as a proxy when conditioning on the counts makes assignment exchangeable with potential outcomes.

In a district experiment, set the administrative hourly wage as the primary outcome and month-end as the follow-up before assignment. The example assigns half of each stratum of four districts. Record take-up, take-up in neighboring districts, survey follow-up and administrative follow-up for all districts in separate ledgers. For the ITT, count every assigned district using administrative records and save pretreatment wages and follow-up rates by group. For survey wages, use group follow-up rates to identify the observed population. When intradistrict correlation is high, recruit enough districts. Use 1:1 assignment in the example with equal costs and variance across groups. Save the first stage and ITT for noncompliance. Interpret their Wald ratio as the complier effect under independent assignment, an exclusion restriction through take-up and monotonicity of take-up. Use `rct_design` for inference and `iv_ar` when the first stage is weak. When fees change at a score of zero, save counts, wages, baseline outcomes and take-up on both sides within a bandwidth of 3. Investigate score manipulation and concurrent policies before passing the design to `rdrobust_r`.

For an observational study, match pretreatment district-months exactly by region and use training-hour bins of 0–2, 3–5 and 6 or more for CEM. In strata with both groups, set the control weight to the ratio of treated to control counts. For propensity matching, use at most two neighbors within the same region and a distance of 0.35, breaking ties in ID order. Add weights for reused control rows. Divide standardized mean differences by the pretreatment treated-group SD. Compute quantiles from the weighted empirical distribution and ESS as squared total weight divided by the sum of squared weights. Compare wage distributions on the same saved axis and use the specification that balances past outcomes and hours. After selecting the bins, estimate ATT for retained district-months.

For panels, save one-calendar-month differences and within-district and between-district standard deviations. First differences use rows with an observed prior month. Fixed effects account for differences between districts and common monthly shocks. Cluster standard errors by assignment district. Use months in which the comparison districts can be followed. A balanced sample targets continuing districts. Use pretreatment trends and the institution to assess the counterfactual represented by the comparison districts' changes. For repeated cross sections, check changes in group composition. For district panels, estimate changes for common districts. Set the event-study base period to one period before implementation. Eligible controls are observed in both the base and comparison months and either start after both months or are untreated throughout. When responses begin at announcement, define the window from the announcement month. Choose placebo event dates from the contemporaneous risk set of untreated districts. When deterioration triggers adoption, use pretreatment trends to assess regression to the mean. Pass cohort effects to `staggered_did`.

Linear fixed effects require strict exogeneity given the individual effects and sufficient within variation. Random effects additionally require mean independence of the individual effect from the regressor history. A dynamic panel with feedback requires its own identifying moments.

With a common adoption date, a saturated unit- and time-fixed-effects regression with group-by-time interactions omitting g−1 yields the same unconditional DiD contrasts as separate long differences on a common balanced panel with fixed unit weights. A pooled post indicator subtracts the average preperiod contrast from the average postperiod contrast. The two sample estimates coincide when the average preperiod contrast equals zero. Interpreting its coefficient as the postperiod average ATT requires parallel trends in the preperiods as well as the postperiods (Baker et al. 2026, §5.1.3).

For adoption in month 8, fit synthetic control weights in months 0–3 and assess fit in months 4–7. Use four donor districts with comparable measurement and institutions outside the spillover area. Inspect saved observed and synthetic paths, gaps and pretreatment RMSPE. Drop the highest-weight donor and refit and run placebo adoption in controls. Revisit donors and pretreatment periods when an adoption-month shock or differences in pretreatment fit are substantial.

Use the synthetic control as the primary comparison when its pretreatment trajectory and relevant predictors are reproduced within the economically adopted fit criterion and its donors remain unaffected by the intervention.

Link training hours extracted from documents to the image ID, extraction version, human label and extracted value. Mark corrupt images missing. Hold out districts to assess errors in the levels and monthly changes of hours used to explain wages. Double selection uses the union of pretreatment columns selected for treatment and outcome prediction. For an orthogonal score built from residual products, cross-fit by district and pass inference to `dml_plr`. Define losses for low- and high-risk priorities and net training benefits for each use. With eight training slots and a cost of JPY 1.5, form allocation candidates from wage differences by stratum in training and measure the adopted rule's value by IPW in the independently assigned evaluation group.

## Spatial analysis, partitioning and SQL

Represent stations as points and districts as polygons, and aggregate by district code. For population grids, allocate using cell populations and areas. Use longitude-latitude EPSG:4326 for source coordinates, local UTM 54N for distances and EPSG:6933 for area. Align the boundary and population vintages to 2024. For self-intersecting polygons, save geometry, validity and area before and after `make_valid`.

Assign stations with `covered_by` to count boundary points. Record shared boundaries as multiple matches. Count each original district once when summing the population of districts with stations. To measure area within 600 m of a station, create buffers for stations inside and outside the districts and clip their union to the target districts. Compute numerator and denominator in the same equal-area projection. With district-level residence records, allocate district population in proportion to intersection area under uniform density. Use grid population when a residential grid is available and road distance for commuting routes. Interpret income attached to a school point as income in the district where the school is located.

Construct bilateral travel times by finding least-time paths on the network, assigning link travel times from lengths and mode-specific speeds; use origin and destination effects and account for access to alternative workplaces in estimating the commuting gravity equation (Redding 2023, p. 82).

Use geocoded retail and firm-to-firm transactions for consumption travel and production linkages, GPS and transport records for trips and commuting costs, records of working from home for workplace choice, and satellite imagery for the geography of development (Redding 2023, p. 96).

Select five columns for months 0–7 and save each period partition's Parquet file, hash, row IDs, count and sum. Combine counts, sums and centered sums of squares to calculate the mean and variance. Compute quantiles and calendar lags after aggregating partitions to district-month. Read partitions in name order and record even empty partitions with their schema and a zero count. Use named random streams per partition to preserve draws under changes of processing order. Reuse the DAG generation when resuming. Prototype SQL on the first two fixed months and use the same expression for all months 0–7. Project columns and select period partitions for cloud inputs.

Select observations with capacity at least 20 into the right-hand Parquet and left-join by district-month ID. Month 3 predates delivery of the capacity ledger. Retain every district-month and the zero denominator. Run SQL with `sql_frame` in `skills/econ-data/scripts/research_data.py` and save the version, hash, join counts and query. `COUNT(*)` counts all district-months. `COUNT(a.score)` counts district-months with observed capacity. Use that count to calculate the proportion with capacity at least 34, and yield NULL when the denominator is zero. Save preparation and execution/retrieval times in separate timing files. The connection context closes the connection after retrieval.

## Use saved results in tables, figures and manuscripts

For maps, save districts, population year, boundary vintage, CRS, area numerators and denominators, and bin boundaries. For calibration, use common probability boundaries, mean predictions, placement rates and N by bin, and a 45-degree line. For the event study, use the cohort adopting in month 5 and month 4 as the base. In each comparison month, use adopting and `never-treated` districts observed in both months. Attach comparison districts and cohort weights to the coordinates. For a summary of the post-adoption trajectory, average the saved postperiod effects with the adopted horizon weights (Baker et al. 2026, §5.1.3). Reuse those coordinates to change colors or dimensions.

Show three OLS specifications: all district-months, district-months with observed capacity, and an adjustment for capacity on those same rows. Use saved estimates and dictionary labels in the table and identify the comparison group. Record the estimation method, standard errors, intervals, observations, districts, weights and mean outcome. Record the three rows with missing capacity as exclusions from the adjusted sample. Use a yen coefficient for training-group wage differences, a probability difference for placement predictions, an odds ratio for odds and an incidence rate ratio for rates. Average prediction differences over the entire specified population. Use the same coefficient and interval in the table, coefficient plot and manuscript. Present two decimal places in the table and prose.

`study-results` records the adopted formula, split, comparison and values together. `study-coordinates` turns saved results into points, intervals, cumulative curves and maps. `study-exhibits` publishes tables and figures from Gallery values and manuscript text and source traces from scalar bindings. Use the [restart table](empirical-workflows.md#resume-from-the-first-changed-step) after changing colors, samples or training folds. For input defects, fix the producer settings where the first count or type mismatch occurs. Load the generated table or figure in Quarto. Chunk options `eval`, `echo` and `include` control execution, the display of code and the display of the entire chunk, respectively. Use `eval: true` and `echo: false` to load saved results. Start R in a separate session with pinned files.

Sources are *Empirical Economics Data Analysis*, Chapters 10–13 and 14. Prediction uses BK-27–31 and MSU-S22–25. Causal design uses BK-33–40, OT-29–30 and MSU-S26. Spatial and partitioned work uses MSU-S19–21, MSU-S27 and OT-04. Publication uses BK-41, MSU-S28 and OT-31.
