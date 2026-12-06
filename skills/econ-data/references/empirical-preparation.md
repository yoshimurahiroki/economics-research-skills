# Empirical questions and data construction

<!-- BEGIN GENERATED CONTENTS -->
Contents. Print one section with `python3 harness/doc_section.py skills/econ-data/references/empirical-preparation.md SECTION` (its number or title).

- Research population and measurement
- Acquisition and intake
- Types, keys and joins
- Linkage with noisy records
- Recognition and document layout
- Aggregation, weights and samples
- Missing and extreme values
<!-- END GENERATED CONTENTS -->

Start with the adopted research specification and available inputs. To change colors, start from saved coordinates. To change denominators or periods, start from the calculation that implements the definition. To revise a lookup table, start from the join that consumes it. Record vintages in the DAG's `inputs` and `depends` and reuse saved values from the same generation. [Research DAG](../templates/research-project.json) [Intake and codebooks](data-intake.md)

## Research population and measurement

| Purpose | Economic quantity and population | Columns, timing and primary exhibit |
| --- | --- | --- |
| Description | For transactions settled in June 2024, divide total revenue in 2020 prices by the number of transactions with observed quantities. The synthetic ledger has JPY 1,460 across four transactions, or JPY 365 per transaction. Show values to the nearest yen. | Use transaction ID as the key, order date for calendar month, CPI as the price base, and observed quantity to define the sample. Show the number of transactions with the distribution of real transaction values. |
| Prediction | Predict the probability of a contract closing the next day from information available when accepting the order. Split by customer ID for new customers and by time for predictions for the next month. Use mean squared prediction error against the settlement status coded 0 or 1. Compare with the current constant-probability forecast. | Use the quoted price and quote time as a covariate, customer ID as the split key and future settlement status as the outcome. List the columns in the model formula. Plot observed settlement rates against predicted probabilities in the evaluation sample. |
| Causal analysis | Estimate the average change in transaction value, in yen, after a new fee took effect in participating regions. Define treatment by adoption region and effective month. Compare with regions whose fee stayed constant during the comparison window. Design for a tolerance of JPY 10 per transaction. | Match pretreatment quantities, prices and adoption dates to institutional records. Plot adoption timing and pre-adoption revenue by region. Align the estimator and weights with the regional unit when aggregating to regions. |

Sellers record transaction value when the order closes. Keep order, settlement and release dates in separate columns. Obtain returns and aggregate to common definitions to compare regional sales net of returns with order price times quantity. Start the comparison in April 2024, when the source columns for the common definition align. Keep the earlier series with its vintage and coverage period. For a new extract, select, transcribe and reshape one source record. Verify the concept, recorder, unit, period and coverage before processing the full collection.

June settlement determines eligibility, and observed quantity determines the analysis sample. Transaction `0006` belongs to the June population and exits the sample because quantity is blank. A positive-quantity specification drops the zero-quantity transaction `0003` and estimates the mean among positive-quantity transactions. Logging price yields a proportional comparison. Send choices of treatment, outcome and pretreatment covariates to [variable roles](../../econ-design/references/designs.md). Save display labels and exclusion reasons in the dictionary and sample record. Link the selection rationale, columns and availability to `rationale`, `role`, `timing` in `definitions` and to the formula. [`clocked_features`](../templates/intake/prepare.py)

## Acquisition and intake

- Follow the data section to the provider and obtain the dictionary, questionnaire, revision history and acquisition location. Use the transaction ledger for June sales per transaction and the municipality's monthly table for total regional revenue. Use a release with stable customer IDs for a study of returning customers. Record geographic coverage and conversions already applied when using a redistributed release.
- For sources that meet the same grain, definition and history, prefer a distribution file, then the official API, public HTML and document extraction. Use the archived Excel workbook for the older municipal release and the captioned HTML table for the revision. Record the API request URL, parameters, time range, pagination and series codes. Read the Census credential from `CENSUS_API_KEY` and record the request URL with public parameters. Record the acquisition vintage used in analysis. [API pagination and series](research-data.md#paged-and-coded-sources)
- In the pinned workbook, load `A3:D8` from the `Municipal sales` sheet. Consult the title, units and source information in the original and omit the repeated header in row 5 and total in row 7. Use the cached value 100000 in analysis and inspect `=1000*100` when auditing the formula. Record row locations in the pinned source. Key corrections to repeated years by source record ID, original value, release and evidence.
- For regular HTML intake, select the caption and expanded headings. In a pinned release, pair table number with the hash. Expand merged headings to `Sales / Revenue` and parse 30 April 2024 with `%d/%m/%Y` and Tokyo time. Use the provider's fiscal start month for a fiscal year beginning in April. Map Excel date cells using the workbook's calendar base, Japanese dates using the era and year, and quarters by their final month.
- Declare CSV delimiters, encoding, quoting, headers and per-column missing codes. Preserve ID `01` and category `NA` as strings. Reload the original release when leading zeros were lost. For scientific notation and mixed units, record unparsed original values and their count. Reconcile amounts to half the published unit and require exact keys.
- Store raw customer ID crosswalks under access control. For public aggregates, select region IDs and aggregate values. Reuse a research customer ID for the same customer across years, and follow the data terms when selecting application contacts and release columns. Link originals, code, parent tables, dictionaries, settings and outputs in the DAG.

[`municipal_releases`](../templates/intake/prepare.py) [Acquisition specification and vintage](../templates/normalized-data.json)

## Types, keys and joins

- Treat industry code `01` as nominal. Aggregate ordinal data as ordered categories. Average differences between categories when the survey design supports equal spacing. Code settled transactions as 1, cancellations as 0 and blanks as missing. Parse numeric labels from the original strings. An increase from 10% to 15% is +5 percentage points, or +50% relative to the original rate.
- Use `transaction_id × line_id` for transactions with several lines. Consult the intake record to select one exact duplicate and use publication time and revision number to resolve competing releases. Gather evidence to break ties. Sum amounts within cells sharing currency, period and transaction. Use position IDs to trace rows within a pinned release, and issued transaction IDs or stable crosswalks to match across releases.
- Left-join customer attributes to retain transactions. Use an inner join for the population covered by both ledgers and a full outer join to audit unmatched rows. To attach industry-year information to region-year records, aggregate to region-year first or adopt region × industry × year as the grain. Pass the hierarchy to models that estimate variation across levels. For regional industry allocations, output region × industry pairs and pass industry allocation weights to downstream aggregates.
- Count matches by the presence of the right-hand row and retain status codes. Map the institutional zero code to zero transactions. Report matches for policy regions overall and by year. When a region receiving outreach is missing, check the ID vintage and effective date. For decisions made at the start of the month, use the vintage of a month-end attribute already released by that date. Join fiscal years to the adopted calendar-month crosswalk.
- Normalize Unicode and case before matching candidates like `Ａ商店` and `a商店` within a region. Preserve branch names for branch-level analysis. In the synthetic tie, use the address and known ID `002`. For automatic matches at similarity of at least 0.95 and a lead of at least 0.05 over the runner-up, use a review sample to count false and missed matches by year and region. Review candidates when a false match costs more than a follow-up inquiry. Calibrate similarity as a probability against an already matched evaluation sample.
- Extract feet and inches from `5 ft 8 in` and convert to 172.72 cm. Apply the centimeter rule to rows whose units are supported by input instructions and nearby columns. Save converted values as resolved. Order remaining spellings by frequency and choose the next rule based on recoverable counts and the cost of a wrong conversion.
- Append rows with harmonized columns, region codes, units and definitions. Convert sen to yen in the older release and select JPY 1,200.50 for region `01` in April 2024 from the revised release. Save coverage, counts and distributions by year and region. Retain older series whose definitions change with their coverage periods.
- When reshaping long, extract the measured concept and year from column names. When several transactions map to one wide cell, define total sales by entity and year or retain transaction ID at the finer grain. Expand delimited products into a child table keyed by parent ID and item order. Map empty wide cells to observed zero, missing record or ineligible period according to the source. Build a region-month spine from eligibility periods and match exposure to those periods. For two scenarios, reuse entity IDs and weights and the count of independent entities.

[Reshaping and matching](../templates/intake/prepare.py) [Preserve observation states when reshaping](data-intake.md#carry-observation-states-through-reshaping)

## Linkage with noisy records

Encode records with a transformer and use cosine similarity search (e.g., FAISS) to retrieve nearest neighbors in the other dataset. Retain rankings, cosine scores and records below the match threshold as nonmatches, select matches for the adopted one-to-one, one-to-many or many-to-many join, and evaluate link accuracy on a hand-linked test set (Dell 2025, p. 36).

For linkage across multiple noisy fields, concatenate field values with the separator token supported by the language model tokenizer; use a multilingual encoder to match records across languages in their original language (Dell 2025, p. 36).

Compare target-trained linkage embeddings with off-the-shelf Sentence Transformer and OpenAI embeddings on the same task. Train contrastively on linked records with random negative pairs when labels consist of linked records alone, and use known hard negative pairs when available (Dell 2025, p. 37).

For scanned records whose image crops have informative visual similarity, consider OCR-free vision embeddings alongside language embeddings. Where names have alternative spellings or OCR errors, combine visual and semantic similarity using aligned image and text encoders (e.g., CLIP) (Dell 2025, p. 37).

For Levenshtein distance on OCR output, learn a homoglyph space contrastively from augmentations of digital fonts and use cosine distances between character representations in this space as character substitution costs (Dell 2025, p. 38).

## Recognition and document layout

Customize a sample-efficient OCR model (e.g., EffOCR) when commercial recognition error exceeds the tolerated error rate, errors in numbers are costly, new characters must enter the vocabulary, or the corpus is vast; use object detection to localize characters or words and contrastive training on augmented digital fonts to recognize the crops. Embed crops and retrieve neighbors in the index of rendered characters or words, adding new symbols to the index as needed after training (Dell 2025, p. 43).

For handwriting recognition, use synthetic handwriting generators as a source of pretraining data, analogous to digital fonts for print (Dell 2025, p. 44).

For object detection, use a regression head for the top-x, top-y, height and width of each box and a classification head for its object category; detect document layout before transcribing structured documents, and localize objects before counting them (Dell 2025, p. 44).

Use an off-the-shelf layout detector when the target resembles its fine-tuning domain; customize the detector (e.g., with Layout Parser) on target labels for historical documents and other settings with substantial domain shift. Use object-level active learning to select objects for labeling with the greatest predictive uncertainty (Dell 2025, p. 44).

Examine the predicted object locations and classes against labeled target documents by layout category (e.g., articles, headlines and table cells), and compare recovery with off-the-shelf models (Dell 2025, p. 44).

Compare sample-efficient OCR by retrieval (e.g., EffOCR) with alternative OCR architectures (e.g., TrOCR, CRNN and SVTR) using identical small training splits; prefer inexpensive parallel recognition for large collections or low-resource languages under severe annotation and deployment constraints. Plot character error rates against training sample shares and measure inference time and cost for the candidate architectures (Dell 2025, p. 48).

## Aggregation, weights and samples

- Sum sales across months in the target period. For region `01` in months 4–5 of 2024, save the two-month period and observation count. Annualize by multiplying by six in a separate series. Use the stock on the final day of month 5 to answer a question about vehicles operating at month-end. For the average stock, use observations in the period and time weights. Published April 2024 revenue was JPY 2,000.50 across two regions. Revenue in the second month was −JPY 75.25 in one region. For growth and the index, use region `01` alone, which published in both months, and normalize April's JPY 1,200.50 to 100.
- Weight the four transactions equally for a transaction mean and by quantity for a product-unit mean. Weight valid facility rates equally for a facility mean. For the patient mean, use the ratio of totals with patient count as the denominator. Use distinct patients for patient incidence and total visits for a per-visit rate. Share the denominator, population and time window between the specification and result.
- Survey weights are inverse sampling probabilities. Frequency weights represent the number of people with the same value. Population weights are regional population and precision weights are inverse measurement variance. Give each region one vote for a regional mean and use population weights for a resident mean. Obtain individual records for individual-level estimates. Pass frequency weights through the estimator API and save the original independent observation count. For survey variance, pass strata, PSU and sampling weights through `describe`'s `survey` specification as in [survey design](implementation-descriptive.md). Save the weight sum, minimum, maximum and maximum weight's share, and the denominator of each rate.
- In the dictionary, put `order_value`, its display label for nominal revenue, currency, meaning, vintage, original columns, formula, transaction and availability dates, domain, missingness rule and generation code together. Use `role`, `timing`, `measurement` and `inputs` for the role and measurement details. Record codes, reference levels and labels for binary and ordinal measures. Keep real and nominal amounts in separate columns. Align the estimand, unit and specification ID across functional-form candidates. Record any constant added before logging in the quantity's units and in the formula. Draw axis labels from the dictionary's saved name and unit.
- For sequential exclusions, save the first and all applicable reasons. Use the same flow to report rows, customers, regions and region clusters, settlement groups and months. Use common IDs to compare estimates on the same sample and each specification's own IDs to compare their coverage. Find the three transactions shared by the two four-transaction samples and supply their IDs to both models. Record row counts after joins, expansions and aggregation.

[`measurement_example` and `series_quantities`](../templates/intake/prepare.py) [Transaction samples and codebooks](data-intake.md#record-derived-variables-and-sample-identities)

## Missing and extreme values

- The zero quantity for transaction `0003` is observed. The blank for `0006` is unreported. Copy codes for loss to follow-up, ineligibility, suppression and failed matching to observation state columns. Use the source's missingness rules to report variable-specific and joint-observation denominators by group, period and source. When attrition rises for the treated group, account for treatment-induced attrition in the causal design and save results for the followed population and counts for the common sample.
- When quantity can be missing at prediction time, compute the imputation mean on observed training IDs. Pass the imputed value and missing indicator into validation and test data. Split by customer or time according to the deployment case. For causal imputation, choose variables, auxiliary variables, number of imputations, seed and pooling rule under the adopted identification strategy. Apply an adopted missingness model to the same sample IDs.
- Audit the highest and lowest revenue rows by original ID, checking digits, currency, period, double counting, summary rows and top codes against the source. When the source confirms that transaction `0001` has a price transcription error, correct JPY 10000 to JPY 100 and save the original, correction, evidence and one affected record. Use the adopted recording-error status while the correction is pending. Define the eligible comparison population as employees other than company officers. Count the observed JPY 1,000 bulk purchase in transaction `0007` in total sales.
- Examine large synthetic transactions by revenue contribution, quantity weight and price leverage. The unweighted slope against unit price is 5/3 across four transactions and −5/3 after dropping the largest sale. Plot the original scale and a log panel for positive values. Use all values for total sales and the median for the typical transaction. Match the robust regression objective to residual loss. For a tail exclusion, save the threshold year, group, reference sample and quantile method. The example uses the June settled sample's 25th and 75th percentiles to compare counts and means for the original, winsorized and trimmed values on the same yen scale.

[`observation_support`, `tail_summary` and correction records](../templates/intake/prepare.py)

Sources are *Empirical Economics Data Analysis: Operations, Decisions and Implementation*, Chapters 1–4, the operations entry and ERS-01–07. ERS produced the regional sales and transaction records.
