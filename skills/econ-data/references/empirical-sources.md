# Empirical analysis teaching index and official APIs

<!-- BEGIN GENERATED CONTENTS -->
Contents. Print one section with `python3 harness/doc_section.py skills/econ-data/references/empirical-sources.md SECTION` (its number or title).

- Choose an implementation from the teaching materials
- Adapt exercises to research specifications
  - Text and image embeddings
- Official API references
- Pinned source index
  - BK chapter locators
  - OT subsection and exhibit locators
  - MSU pinned file locators
<!-- END GENERATED CONTENTS -->

## Choose an implementation from the teaching materials

Use the teaching index to locate the operation that answers the research question. Save the printed page, section or versioned file path in the research record. Before running the ERS specification, confirm the arguments and return values against the official documentation for the installed version.

| ID | Edition and locator |
| --- | --- |
| BK | In *Data Analysis for Business, Economics, and Policy* (2021), Gábor Békés and Gábor Kézdi cover the applications indexed below. In the teaching PDF, printed page 1 appears on viewer page 29. [Cambridge University Press](https://www.cambridge.org/highereducation/books/data-analysis-for-business-economics-and-policy/D67A1B0B56176D6D6A92E27F3F82AA20/data-analysis-for-business-economics-and-policy/B091FDA3B191100CB5634108FBC11DE6) |
| OT | Melissa Ouellet and Michael W. Toffel, *Empirical Guidance*, Working Paper 25-010, 30 August 2024. In the teaching PDF, printed page 1 appears on viewer page 3. [Harvard Business School](https://www.hbs.edu/ris/download.aspx?name=25-010.pdf) |
| MSU | *Advanced Data Analytics in Economics*: lectures by Nick Hagerty (Montana State University) and labs by Laura Sikoski. The file index uses revision `001e6a2d75a998b161251d582c7323f55af1ec78`. [Teaching materials](https://github.com/msu-econ-data-analytics/course-materials/tree/001e6a2d75a998b161251d582c7323f55af1ec78) [Attribution and license](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/LICENSE.md) |
| ERS | The empirical analysis skills correspond to revision `014e289a5bf6a7683816f58b80ee4b1ec95f99fb`. Record the repository revision actually used for the run specification and results. |

## Adapt exercises to research specifications

| Teaching locator | Rule and synthetic example |
| --- | --- |
| OT §1a, §1b, §2a, MSU03 and MSUL | Start a new process in the locked Pixi environment. Resolve geographic ties by ID and record named random streams and software versions. Convert classroom locators to pinned intake conditions, absolute paths to project-relative paths, sample selection to row IDs and repeated outputs to named lists. [Reproduction](reproducible-workflow.md) |
| OT §4b, MSU05 | Preserve region code `01` as a string. Keep both reported strings and parsed values for amounts with thousands separators. Choose types from the value range and required precision. Measure memory use when it constrains processing. Double precision has 53 bits of significand precision, and 1/49 has a repeating binary expansion. Reconcile store revenue at a tolerance finer than one-hundredth of a displayed yen. [Intake and types](empirical-preparation.md#acquisition-and-intake) |
| OT §5b, §5c, §5d, MSU05 | Rank candidate store names using string similarity. Calibrate match probabilities with human labels. For pivots, ensure uniqueness by store and month or select an aggregation rule. Keep observation states for cells added to a calendar spine. Specify join keys, multiplicity and handling of missing keys and unmatched rows. Join store prices many-to-one by month. [Assembly walkthrough](empirical-workflows.md#store-month-walkthrough) |
| OT §6b, MSU10 | Use adopted measurement and sample rules for district-month causal comparisons. Choose imputation for prediction by predictive loss and fit it within each training fold. [Prediction and comparison design](empirical-study.md) |
| OT §7d, MSU10 | Multiply training hours by the treatment-group indicator and use factor combinations for categorical levels. Interpret linear regressions as projection slopes and evaluate local changes in curves over common support. Use `log(2)` for doubling the regressor in a log-X specification. [Functional form and diagnostics](empirical-analysis.md) |
| OT §10a, §10b, §10c | Examine variable distributions before fitting and residuals and leverage afterward. Cluster covariance by district when assignment is by district. Specify the design that determines the coefficient and the inference method that determines the interval. [Run regressions](empirical.md) |
| OT §10c, §10d, §10f | Estimate linear fixed effects with `PanelOLS` and random effects with `RandomEffects`. Use `survival::clogit` for within-district changes in conditional logit and `lme4::glmer` for a generalized linear mixed model with district random intercepts. Compare training estimates across specifications using an interaction on the common sample, joint covariance or the same district resamples. [Estimation engines](implementation-engines.md) |
| OT §11d, §12c | Average training predictions on the outcome scale. Vary treatment for the same district-months, compute each prediction difference and aggregate with the specified weights. For comparison-group adjustment, use pretreatment SMDs, distributions, support, weights and retained district-months. [Saved prediction contrasts](empirical-analysis.md) [Comparison groups](empirical-study.md#causal-targets-and-comparison-groups) |
| MSU12B and MSU17 | A station on a shared boundary matches multiple districts. Count each district once for a presence measure and recompute catchment area after clipping. Use `IS NOT NULL` in SQL to retain observed zeros. [Spatial analysis and SQL](empirical-study.md#spatial-analysis-partitioning-and-sql) |
| MSU14B, MSU15A, MSU15B and MSU16 | Split by district and calendar time to predict future months for unseen districts. Use IDs for splitting and publish final predictions from the fitted pipeline. Use class loss for nominal classes, Brier loss for binary probabilities, group average treatment effects for heterogeneity and policy value net of stated costs for allocation. [Prediction](empirical-study.md#prediction-targets-and-splits) [Allocation evaluation](empirical-study.md#causal-targets-and-comparison-groups) |

### Text and image embeddings

#### Method and metric space

Use sparse representations (e.g., TF–IDF) for problems where exact term overlap is highly informative; use dense contextual representations where semantic similarity, synonyms, abbreviations, typos or OCR errors determine performance (Dell 2025, p. 29).

Use a cross-encoder with full cross-attention when the cost of comparing M × N text pairs is feasible and pairwise accuracy is paramount; a bi-encoder forms M + N representations for comparison by vector similarity. For large corpora, retrieve a small number of nearest neighbors with the bi-encoder and apply the cross-encoder to rerank them (Dell 2025, p. 31).

Pool token-level embeddings to represent each text in a bi-encoder, and use contrastive training to improve isotropy and alignment of representations; compare vectors on the unit hypersphere by cosine similarity (Dell 2025, p. 33).

Match the loss to the training data: contrastive loss with a distance margin for positive and negative pairs, cosine loss for a continuous measure of difference, and triplet loss for an anchor paired with a positive and a negative. Use InfoNCE for a positive with several negatives and supervised contrastive loss for several positives and negatives (Dell 2025, p. 33).

Interpret distances in the metric space created by the training loss: threshold contrastive loss contracts within-class distances and gives different-class pairs beyond the margin a loss contribution of zero; use local distances to measure similarity (Dell 2025, p. 34).

Try a symmetric bi-encoder (shared weights) for a parsimonious model with smaller data and computing requirements, for queries paired with their documents as well; asymmetric encoders permit separate weights for the two types of input (Dell 2025, p. 34).

Select hard negatives using prior knowledge or mine similar examples using pretrained embeddings when negative status is known ex ante; have a human verify hard negatives mined from unlabeled data. Random negatives can suffice when large batches fit the computing budget (Dell 2025, p. 34).

Compare off-the-shelf embeddings (e.g., Sentence-BERT and larger embedding models, whose average zero-shot performance can be better) with lightweight embeddings tuned on pairs from the target data when similarity concerns some narrowly defined aspects of the text or image (Dell 2025, p. 34).

Plot distributions of cosine similarity within and across known classes for off-the-shelf and tuned models, with identical vectors having similarity one. Evaluate separation in the target domain and in related domains to assess generalization (Dell 2025, p. 35).

Choose classifiers and embedding models by performance with limited labels, ease of training, and cost of deployment on the available hardware; compare architectures by sample and computational efficiency (Dell 2025, p. 45).

#### Named entities and disambiguation

Define named entities consistently and use token classification; adopt a model pretrained on a benchmark such as CoNLL or WNUT when its entity definitions and texts suit the task, or label the first token B, subsequent entity tokens I and other tokens O for the new entity types. Evaluate generative AI extraction into tables on representative validation and test sets (Dell 2025, p. 30).

In contrastive training for entity coreference, use contexts referring to the same knowledge-base entry as positives; for disambiguation pair contexts with the linked entry. Mine hard negatives from disambiguation pages and family relationships when available, and retain random negatives to preserve performance on easy cases (Dell 2025, p. 39).

Embed entity contexts and retrieve the nearest entry in the knowledge base; classify an entity name whose cosine similarity falls below the adopted threshold as out of the knowledge base (Dell 2025, p. 40).

Choose bi-encoder retrieval when the target has entities outside the 50,000-class vocabulary of LUKE, entities absent from the knowledge base, or a corpus for which autoregressive sequence-to-sequence inference (e.g., GENRE) is costly (Dell 2025, p. 49).

#### Class discovery and corpus exploration

To identify noisy reproductions of a source text, curate groups of same-source articles for training and evaluation; train a bi-encoder with positive pairs from the same source, hard negative pairs with high n-gram overlap from different sources, and random negatives. Cluster the resulting representations with single-linkage, inspect chains of spurious links against the curated groups, and break spurious links with community detection (Dell 2025, p. 40).

Use optimized vector similarity search (e.g., FAISS) for clustering at corpus scale, and compare the retrieval accuracy and measured elapsed time of exact and approximate searches with tuned hyperparameters. For the selected radius in embedding space evaluate gains from cross-encoder reranking among neighbors (Dell 2025, p. 41).

To identify noisy reproductions of images, contrastively train a lightweight CNN or vision transformer on positive pairs of the same image and negatives of different images. Simulate the noise of target images with synthetic augmentations to economize on annotation and add labeled target examples when they improve held-out performance (Dell 2025, p. 41).

For exploratory analysis of discovery of story classes or stylized facts, train on pairs covering the same story and cluster their representations; for a defined measure used in a causal estimating equation, train a classifier on carefully crafted labels. When retrieving semantically similar stories across eras, mask named entities before embedding (Dell 2025, p. 41).

## Official API references

| Operation | Settings to pass |
| --- | --- |
| [dplyr joins](https://dplyr.tidyverse.org/reference/mutate-joins.html) | Set `relationship`, `na_matches` and which rows must have a match in the left table. Count unmatched left-hand rows with `anti_join`. |
| [pandas.merge](https://pandas.pydata.org/docs/reference/api/pandas.merge.html) | Set `validate`, `indicator` and keys for both tables. Check for missing join keys in the store-month data before joining. |
| [ggplot2 histograms](https://ggplot2.tidyverse.org/reference/geom_histogram.html) | Set the breaks, width, closed side and count or density. With unequal bins, use area proportional to counts. |
| [ggplot2 smooths](https://ggplot2.tidyverse.org/reference/geom_smooth.html) | Save exploratory `method`, `formula` and evaluation points. Draw the adopted model from saved prediction points. |
| [recipes::prep](https://recipes.tidymodels.org/reference/prep.html) | Pass each fold's training data as `training` and apply the fitted recipe in evaluation. |
| [rsample time-series splits](https://rsample.tidymodels.org/reference/slide-resampling.html) | Choose row, time or period indexing. Use time or calendar periods to generalize to the next calendar month. |
| [splines::ns](https://stat.ethz.ch/R-manual/R-devel/library/splines/html/ns.html) | Record knots, boundary knots and the intercept setting from the training sample for natural cubic bases. |
| [sf::st_transform](https://r-spatial.github.io/sf/reference/st_transform.html) | Specify the source and target CRS. Save coordinates for distance and equal-area calculations. |
| [sf spatial predicates](https://r-spatial.github.io/sf/reference/geos_binary_pred.html) | Choose `within`, `covered_by` or `intersects` according to how boundaries count and record the number of matches per original ID. |
| [sf area and distance](https://r-spatial.github.io/sf/reference/geos_measures.html) | Pass the values and units from `st_area` and `st_distance` to the denominator and distance specifications. |
| [sandwich::vcovCL](https://cran.r-project.org/web/packages/sandwich/refman/sandwich.html#vcovCL) | Save cluster IDs, the correction and the number of clusters used for inference. |
| [linearmodels RandomEffects](https://bashtage.github.io/linearmodels/panel/panel/linearmodels.panel.model.RandomEffects.html) | Use for random effects in linear panels. Record entity and time keys and weights. |
| [lme4::glmer](https://lme4.github.io/lme4/reference/glmer.html) | Specify fixed terms, random terms and the family for a generalized linear mixed model. |
| [survival::clogit](https://stat.ethz.ch/R-manual/R-devel/library/survival/html/clogit.html) | Specify strata for conditional logit and record the sample with outcome variation within strata. |
| [marginaleffects predictions](https://marginaleffects.com/man/r/predictions.html) | Specify the prediction scale, comparison rows and averaging population. |
| [statsmodels GLM predictions](https://www.statsmodels.org/stable/generated/statsmodels.genmod.generalized_linear_model.GLMResults.get_prediction.html) | Set `exog`, `offset`, `exposure` and the averaging rule. |
| [statsmodels GLM marginal effects](https://www.statsmodels.org/stable/generated/statsmodels.genmod.generalized_linear_model.GLMResults.get_margeff.html) | With offsets, exposure or weights, compute predictions on the adopted outcome scale under both scenarios and use their difference with the specified covariance. |
| [MatchIt CEM](https://kosukeimai.github.io/MatchIt/reference/method_cem.html) | Save bin cutpoints, groups, retained samples and strata. |
| [MatchIt balance diagnostics](https://kosukeimai.github.io/MatchIt/articles/assessing-balance.html) | Compare SMDs, support, distributions and weights before and after matching. |

## Pinned source index

### BK chapter locators

| Chapter | Printed pages and sections | ID | ERS entry point |
| --- | --- | --- | --- |
| 1 | pp.3–29 §§1.3–1.11 | BK-01, BK-02, BK-07 | [Preparation][] |
| 2 | pp.30–57 §§2.1–2.12, 2.U1 | BK-03, BK-04, BK-05, BK-06, BK-07, BK-41 | [Preparation][] and [District study][] |
| 3 | pp.58–95 §§3.1–3.8, 3.10 | BK-06, BK-08, BK-09, BK-12, BK-41 | [Preparation][] and [Analysis][] and [District study][] |
| 4 | pp.96–117 §§4.1–4.8, 4.U1 | BK-10, BK-11, BK-13, BK-31 | [Analysis][] and [District study][] |
| 5 | pp.118–142 §§5.1–5.9 | BK-01, BK-24, BK-27 | [Preparation][] and [Analysis][] and [District study][] |
| 6 | pp.143–168 §§6.1–6.10 | BK-24, BK-34 | [Analysis][] and [District study][] |
| 7 | pp.171–199 §§7.1–7.12 | BK-11, BK-23, BK-39 | [Analysis][] and [District study][] |
| 8 | pp.200–235 §§8.1–8.13 | BK-06, BK-07, BK-11, BK-15, BK-16, BK-17, BK-18, BK-19, BK-22 | [Preparation][] and [Analysis][] |
| 9 | pp.236–265 §§9.1–9.7 | BK-23, BK-24, BK-29 | [Analysis][] and [District study][] |
| 10 | pp.266–296 §§10.1–10.12 | BK-14, BK-18, BK-19, BK-20, BK-21, BK-23, BK-33 | [Analysis][] and [District study][] |
| 11 | pp.297–328 §§11.1–11.9, 11.U3 | BK-16, BK-21, BK-25, BK-31 | [Analysis][] and [District study][] |
| 12 | pp.329–362 §§12.1–12.9 | BK-04, BK-26, BK-32, BK-41 | [Preparation][] and [Analysis][] and [District study][] |
| 13 | pp.365–390 §§13.1–13.12 | BK-14, BK-27, BK-28, BK-29 | [Analysis][] and [District study][] |
| 14 | pp.391–416 §§14.1–14.10, 14.U1–14.U2 | BK-05, BK-13, BK-27, BK-28, BK-29, BK-41 | [Preparation][] and [Analysis][] and [District study][] |
| 15 | pp.417–437 §§15.1–15.8 | BK-30 | [District study][] |
| 16 | pp.438–456 §§16.1–16.8 | BK-30 | [District study][] |
| 17 | pp.457–486 §§17.1–17.8 | BK-25, BK-31, BK-41 | [Analysis][] and [District study][] |
| 18 | pp.487–516 §§18.1–18.9, 18.U1–18.U2 | BK-26, BK-32 | [Analysis][] |
| 19 | pp.519–554 §§19.1–19.18 | BK-01, BK-14, BK-33 | [Preparation][] and [Analysis][] and [District study][] |
| 20 | pp.555–587 §§20.1–20.12, 20.U1–20.U2 | BK-09, BK-24, BK-34 | [Analysis][] and [District study][] |
| 21 | pp.588–619 §§21.1–21.10 | BK-14, BK-33, BK-35, BK-36 | [Analysis][] and [District study][] |
| 22 | pp.620–648 §§22.1–22.6 | BK-37, BK-39 | [District study][] |
| 23 | pp.649–680 §§23.1–23.14 | BK-24, BK-26, BK-38, BK-39 | [Analysis][] and [District study][] |
| 24 | pp.681–703 §§24.1–24.5 | BK-39, BK-40 | [District study][] |

### OT subsection and exhibit locators

| Subsection | Printed pages | ID | ERS entry point |
| --- | --- | --- | --- |
| 1a | 3–4 | OT-01, OT-32 | [Preparation][] and [Exercise specifications][] |
| 1b | 4–7 | OT-01, OT-02 | [Preparation][] |
| 1c | 7–8 | OT-01, OT-16 | [Preparation][] |
| 1d | 8–9 | OT-01 | [Preparation][] |
| 1e | 9–10 | OT-01 | [Preparation][] |
| 2a | 10 | OT-01 | [Preparation][] |
| 2b | 10–11 | OT-02 | [Preparation][] |
| 2c | 11 | OT-01, OT-02, OT-31 | [Preparation][] and [District study][] |
| 2d | 11–12 | OT-12 | [Preparation][] |
| 3a | 12 | OT-03, OT-13 | [Preparation][] |
| 3b | 12 | OT-04 | [Preparation][] |
| 4a | 13 | OT-03, OT-13 | [Preparation][] |
| 4b | 13–14 | OT-13 | [Preparation][] |
| 5a | 14–15 | OT-06 | [Preparation][] |
| 5b | 15–16 | OT-07 | [Preparation][] |
| 5c | 16 | OT-09, OT-10 | [Preparation][] |
| 5d | 16 | OT-11 | [Preparation][] |
| 5e | 16–17 | OT-08 | [Preparation][] |
| 6a | 17 | OT-05 | [Preparation][] |
| 6b | 17–18 | OT-14 | [Preparation][] |
| 6c | 18–19 | OT-15 | [Preparation][] |
| 7a | 19–20 | OT-16 | [Preparation][] |
| 7b | 20 | OT-13, OT-17 | [Preparation][] |
| 7c | 20 | OT-17 | [Preparation][] |
| 7d | 20–21 | OT-18 | [Analysis][] |
| 8a | 21 | OT-21 | [Analysis][] |
| 8b | 21 | OT-21 | [Analysis][] |
| 8c | 22 | OT-20, OT-21 | [Analysis][] |
| 8d | 22 | OT-21 | [Analysis][] |
| 8e | 22 | OT-22 | [Analysis][] |
| 8f | 22–23 | OT-22 | [Analysis][] |
| 9a | 23 | OT-19 | [Analysis][] |
| 9b | 23 | OT-20 | [Analysis][] |
| 9c | 23–24 | OT-23 | [Analysis][] |
| 10a | 24 | OT-25 | [Analysis][] |
| 10b | 24 | OT-26 | [Analysis][] |
| 10c | 25 | OT-24 | [Analysis][] |
| 10d | 25–26 | OT-24, OT-27 | [Analysis][] |
| 10e | 26 | OT-24, OT-27 | [Analysis][] |
| 10f | 26–27 | OT-28 | [Analysis][] |
| 11a | 27 | OT-31 | [District study][] |
| 11b | 27–28 | OT-26, OT-31 | [Analysis][] and [District study][] |
| 11c | 28 | OT-27 | [Analysis][] |
| 11d | 28–29 | OT-18, OT-27 | [Analysis][] |
| 12a | 29 | OT-29 | [District study][] |
| 12b | 29–30 | OT-29 | [District study][] |
| 12c | 30 | OT-30 | [District study][] |
| 13a | 31 | OT-01, OT-02 | [Preparation][] |
| 13b | 32 | OT-12 | [Preparation][] |
| 13c | 33 | OT-31 | [District study][] |
| 13d | 34 | OT-30 | [District study][] |
| 13e | 35 | OT-30 | [District study][] |
| 13f | 36 | OT-21, OT-30 | [Analysis][] and [District study][] |

### MSU pinned file locators

The pinned tree contains 30 R Markdown files, 10 R scripts, two overview and license documents, and two standalone teaching PDFs. Use lecture numbers to locate source files.

| File | Lecture or lab | ERS entry point |
| --- | --- | --- |
| [`README.md`](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/README.md) | Course structure | [Teaching revision](#choose-an-implementation-from-the-teaching-materials) |
| [`LICENSE.md`](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/LICENSE.md) | Attribution and terms | [Teaching revision](#choose-an-implementation-from-the-teaching-materials) |
| [`data-cleaning-checklist/Data-Cleaning-Checklist.Rmd`](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/data-cleaning-checklist/Data-Cleaning-Checklist.Rmd) | MSU05C | [Preparation][] |
| [`lecture-slides/01-R-basics/01-R-basics-with-solutions.Rmd`](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/lecture-slides/01-R-basics/01-R-basics-with-solutions.Rmd) | MSU01 | [Preparation][] |
| [`lecture-slides/01-R-basics/01-R-basics.Rmd`](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/lecture-slides/01-R-basics/01-R-basics.Rmd) | MSU01 | [Preparation][] |
| [`lecture-slides/02-Programming/02-Programming-with-solutions.Rmd`](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/lecture-slides/02-Programming/02-Programming-with-solutions.Rmd) | MSU02 | [Preparation][] |
| [`lecture-slides/02-Programming/02-Programming.Rmd`](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/lecture-slides/02-Programming/02-Programming.Rmd) | MSU02 | [Preparation][] |
| [`lecture-slides/03-Productivity/R-Markdown-example.Rmd`](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/lecture-slides/03-Productivity/R-Markdown-example.Rmd) | MSU03 | [Assembly and publication][] |
| [`lecture-slides/04-Wrangling/04-Wrangling-with-solutions.Rmd`](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/lecture-slides/04-Wrangling/04-Wrangling-with-solutions.Rmd) | MSU04 | [Preparation][] |
| [`lecture-slides/04-Wrangling/04-Wrangling.Rmd`](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/lecture-slides/04-Wrangling/04-Wrangling.Rmd) | MSU04 | [Preparation][] |
| [`lecture-slides/05-Cleaning/05-Cleaning.Rmd`](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/lecture-slides/05-Cleaning/05-Cleaning.Rmd) | MSU05 | [Preparation][] |
| [`lecture-slides/06-Acquisition/06-Acquisition-with-solutions.Rmd`](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/lecture-slides/06-Acquisition/06-Acquisition-with-solutions.Rmd) | MSU06 | [Preparation][] |
| [`lecture-slides/06-Acquisition/06-Acquisition.Rmd`](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/lecture-slides/06-Acquisition/06-Acquisition.Rmd) | MSU06 | [Preparation][] |
| [`lecture-slides/07-Best-Practices/07-Best-Practices.Rmd`](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/lecture-slides/07-Best-Practices/07-Best-Practices.Rmd) | MSU07 | [Preparation][] |
| [`lecture-slides/08-Distinguishing-Goals/08-Distinguishing-Goals.Rmd`](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/lecture-slides/08-Distinguishing-Goals/08-Distinguishing-Goals.Rmd) | MSU08 | [Preparation][] |
| [`lecture-slides/09-Exploratory/08-Exploratory-part1.Rmd`](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/lecture-slides/09-Exploratory/08-Exploratory-part1.Rmd) | MSU09A, B | [Analysis][] |
| [`lecture-slides/09-Exploratory/08-Exploratory-part2-with-solutions.Rmd`](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/lecture-slides/09-Exploratory/08-Exploratory-part2-with-solutions.Rmd) | MSU09A, B | [Analysis][] |
| [`lecture-slides/09-Exploratory/08-Exploratory-part2.Rmd`](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/lecture-slides/09-Exploratory/08-Exploratory-part2.Rmd) | MSU09A, B | [Analysis][] |
| [`lecture-slides/10-Regression/10-Regression.Rmd`](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/lecture-slides/10-Regression/10-Regression.Rmd) | MSU10 | [Analysis][] |
| [`lecture-slides/11-Visualization/11-Visualization.Rmd`](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/lecture-slides/11-Visualization/11-Visualization.Rmd) | MSU11 | [Analysis][] |
| [`lecture-slides/12-Spatial/16-Spatial-part1.Rmd`](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/lecture-slides/12-Spatial/16-Spatial-part1.Rmd) | MSU12A, B | [District study][] |
| [`lecture-slides/12-Spatial/16-Spatial-part2-with-solutions.Rmd`](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/lecture-slides/12-Spatial/16-Spatial-part2-with-solutions.Rmd) | MSU12A, B | [District study][] |
| [`lecture-slides/12-Spatial/16-Spatial-part2.Rmd`](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/lecture-slides/12-Spatial/16-Spatial-part2.Rmd) | MSU12A, B | [District study][] |
| [`lecture-slides/12-Spatial/data/census/description.Rmd`](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/lecture-slides/12-Spatial/data/census/description.Rmd) | MSU12A, B | [District study][] |
| [`lecture-slides/13-Learning/13-Learning.Rmd`](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/lecture-slides/13-Learning/13-Learning.Rmd) | MSU13 | [District study][] |
| [`lecture-slides/14-Prediction/14a-Shrinkage.Rmd`](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/lecture-slides/14-Prediction/14a-Shrinkage.Rmd) | MSU14A, B | [District study][] |
| [`lecture-slides/14-Prediction/14b-Tidymodels.Rmd`](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/lecture-slides/14-Prediction/14b-Tidymodels.Rmd) | MSU14A, B | [District study][] |
| [`lecture-slides/15-Classification/14a-Classification.Rmd`](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/lecture-slides/15-Classification/14a-Classification.Rmd) | MSU15A, B | [District study][] |
| [`lecture-slides/15-Classification/14b-Examples.Rmd`](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/lecture-slides/15-Classification/14b-Examples.Rmd) | MSU15A, B | [District study][] |
| [`lecture-slides/16-ML-Applications/16-ML-Applications.Rmd`](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/lecture-slides/16-ML-Applications/16-ML-Applications.Rmd) | MSU16 | [District study][] |
| [`lecture-slides/17-Databases/17-Databases-with-solutions.Rmd`](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/lecture-slides/17-Databases/17-Databases-with-solutions.Rmd) | MSU17 | [District study][] |
| [`lecture-slides/17-Databases/17-Databases.Rmd`](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/lecture-slides/17-Databases/17-Databases.Rmd) | MSU17 | [District study][] |
| [`supplemental-lab-scripts/Lecture 0 - Getting Started.R`](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/supplemental-lab-scripts/Lecture%200%20-%20Getting%20Started.R) | MSUL | [Preparation][] and [Analysis][] |
| [`supplemental-lab-scripts/Lecture 1 - Intro.R`](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/supplemental-lab-scripts/Lecture%201%20-%20Intro.R) | MSUL | [Preparation][] and [Analysis][] |
| [`supplemental-lab-scripts/Lecture 2 - Cleaning.R`](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/supplemental-lab-scripts/Lecture%202%20-%20Cleaning.R) | MSUL | [Preparation][] and [Analysis][] |
| [`supplemental-lab-scripts/Lecture 3 - Merges.R`](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/supplemental-lab-scripts/Lecture%203%20-%20Merges.R) | MSUL | [Preparation][] and [Analysis][] |
| [`supplemental-lab-scripts/Lecture 4 - Pivots.R`](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/supplemental-lab-scripts/Lecture%204%20-%20Pivots.R) | MSUL | [Preparation][] and [Analysis][] |
| [`supplemental-lab-scripts/Lecture 5 - OLS Intro.R`](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/supplemental-lab-scripts/Lecture%205%20-%20OLS%20Intro.R) | MSUL | [Preparation][] and [Analysis][] |
| [`supplemental-lab-scripts/Lecture 6 - If Else Statements.R`](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/supplemental-lab-scripts/Lecture%206%20-%20If%20Else%20Statements.R) | MSUL | [Preparation][] and [Analysis][] |
| [`supplemental-lab-scripts/Lecture 7 - For Loops.R`](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/supplemental-lab-scripts/Lecture%207%20-%20For%20Loops.R) | MSUL | [Preparation][] and [Analysis][] |
| [`supplemental-lab-scripts/Lecture 8 - Functions.R`](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/supplemental-lab-scripts/Lecture%208%20-%20Functions.R) | MSUL | [Preparation][] and [Analysis][] |
| [`supplemental-lab-scripts/Lecture 9 - Intro to ggplot.R`](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/supplemental-lab-scripts/Lecture%209%20-%20Intro%20to%20ggplot.R) | MSUL | [Preparation][] and [Analysis][] |
| [`lecture-slides/03-Productivity/Git_and_GitHub.pdf`](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/lecture-slides/03-Productivity/Git_and_GitHub.pdf) | MSU03, p. 23 | [Assembly and publication][] |
| [`lecture-slides/12-Spatial/Overview_Geospatial_Data.pdf`](https://github.com/msu-econ-data-analytics/course-materials/blob/001e6a2d75a998b161251d582c7323f55af1ec78/lecture-slides/12-Spatial/Overview_Geospatial_Data.pdf) | MSU12O, p. 22 | [District study][] |

[Preparation]: empirical-preparation.md
[Analysis]: empirical-analysis.md
[District study]: empirical-study.md
[Assembly and publication]: reproducible-workflow.md
[Exercise specifications]: #adapt-exercises-to-research-specifications
