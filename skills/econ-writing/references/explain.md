# Explain economics prose

## Explain

1. Read a paper through [paper reading](../../econ-literature/references/paper-reading.md); recover its question, mechanism, comparison and results with population and units. For a theory, institution or method use the corresponding economic work in [ECONOMIST](../../../runtime/ECONOMIST.md).
2. State the answer first in the question's economic names. For comparisons, name both observations or choices and the outcome being compared. Select one economic point per paragraph and express it with complete clauses. Borrow source expression under [WRITING](../../../runtime/WRITING.md) for that plain meaning; use the existing finish review to remove extra methodological commentary. Match its length to the request.

### Paper readings

A request to explain or summarize a paper uses `reading_notes` for Markdown or `reading_deck` for slides. Choose `empirical`, `theory` or `econometrics` and the requested language.

1. Use reading checklists to locate the paper’s claims and citations. Select the claims for the output in an `ers-claim-record-v1` JSON record with `genre`, `research_type`, `language`, `title` and `slots`. Give each claim an `id`, `type`, `text`, a section, table or figure in `source`, and each numeric occurrence in `numbers`. State each policy implication as a use supported by the evidence. When a critique overturns the main claim, state it in the single publication verdict and record the summary claim ID in *overturns*.
2. Record the empirical estimating equation in `estimation`, the theory equation in `model`, or the econometrics equation in `estimand` or `estimator`. Write the `equation` text as a LaTeX display with double dollar delimiters. Follow it in the same slot with `definition` claims that give every symbol and index its meaning. Begin each definition clause with the inline symbol and a verb such as “denotes” or the Japanese topic particle `は`.
3. In `identification`, write the comparison as type `identification`. Give its `design` a `kind` and name the `variation` in the text. For an RCT record `assignment` and `unit`. For an RDD record `running_variable` and `cutoff`. For IV record `instrument` and `treatment`. For DiD record `treated`, `comparison` and `timing`. For a panel record `absorbed` and `within_variation`. For a structural model record `parameter`. For prediction record the `holdout` and `outcome` used to measure performance. Use the same wording for these fields and the claim.
4. When the paper gives an institutional or economic fact explaining how the variation changes treatment, write one `reason` for that variation. Record the verified fact in `reason_facts`, keyed by the cited section, and use the same words in the reason. Write “Because FACT, VARIATION changes TREATMENT” or `事実のため、変動によって処置が変わる`, using the variation named in the comparison. Describe modeling assumptions in `model` and the hypotheses of a paper’s reported tests in `test` claims. Select the design’s comparison and the paper’s results for the reading.
5. Validate the record and render the marked draft. The writer receives the record and an exemplar. Each claim carries its `<!-- c:ID -->` marker. The equation retains its exact LaTeX, with the marker after the display.

   ```sh
   pixi run --locked python harness/claim_record.py validate work/paper-record.json
   pixi run --locked python harness/claim_record.py render work/paper-record.json reading_notes ja --output work/paper-marked.md
   ```

6. Publish the passing draft. With a worksheet, run `python3 hooks/check.py publish-reading work/paper.md --session SESSION --claim-record work/paper-record.json < work/paper-marked.md`. Use `finish` with the same arguments to receive a receipt. For standalone publication run `pixi run --locked python harness/claim_record.py check work/paper-record.json work/paper-marked.md --output work/paper-reading.md`. With a deck, choose `reading_deck` and `--format beamer` or `--format quarto`. To deliver a separately saved reading through a worksheet, place its `-record.json` and `-marked.md` beside it with the same filename stem.

The registry supplies the default writer command. Set `ERS_CLAIM_WRITER` to select a command that takes the prompt on stdin and writes the marked draft to stdout.
