# Oversight notes

Use for an explicitly requested independent, blinded or comparative assessment. Ordinary review follows [review](review.md) in the current agent. [TEAM](../../../runtime/TEAM.md#review-findings-and-independence) governs an assigned independent reviewer.

1. **Independence.** The reviewer works from a fresh context with the inputs the protocol allows; prior exposure is recorded.
2. **Observed defect and proposed cause** are recorded separately; the explanation changes when passages or calculations contradict it.
3. **Criteria before results.** Set the requested review objective before inspect compared outputs. Economic reviews use the requested objective; an explicit impact-over-accuracy specification prioritizes impact, then assumption economy, conclusion strength and economic implications using the same target and evidence; findings follow the evident-error criterion and Requested work in ECONOMIST. Choice assessments use its Selecting an action procedure for contrasting structures and a concrete adopted action. Editorial reviews also assess whether the reader recovers the question, mechanism and result.
4. **Transfer assessment.** A requested transfer evaluation freezes shared rules before designated unseen material is opened. Record prior exposure and use the authorized evaluation budget. Harness improvements use shared reasoning rules; task answers and numeric keys stay in evaluation records.
5. **Separate outcomes.** Explanation of the development case, choice in the new case and the resulting outcome are assessed separately, from actual returned calculations and artifacts.
6. **Disposition.** The coordinator decides using the findings; a comparison missing the variation or evidence needed to answer the question goes back to the result owner.

## Reader trial of a fixed manuscript

Use this editorial trial when the author requests an independent reading for
the intended audience. In an ordinary local review the writer can apply the
same eight questions. Scientific review still uses the adopted research
specification and its evidence.

1. Freeze the public version after the initial wording review. The reader
   packet contains the audience's prior knowledge and purpose, the body in
   publication order with unit IDs and versions, including headings, figure
   and table captions, and public footnotes. Generate it with
   `run.reader_packet`, selecting public units explicitly wherever the
   publication status of a unit has to be established. Exclude private notes,
   comments, source records, research design, sentence intentions, previous
   versions, and diagnoses or suggested repairs.
2. Ask a designated fresh reviewer to read the packet alone. Give the
   reviewer neither the conversation nor access to the private working
   record. The reviewer uses the knowledge stipulated for that audience
   (e.g. a structural IO specialist, an economist from another field, or a
   policy official). Fix the worker ID and observe the return using
   `run.read_independently` with independent execution explicitly selected
   (`independent=True`). A reading by the current writer
   (`run.record_reader_review`) is a sequential self-review.
3. Ask for the eight types below. For each, return one observation with
   `unit_id`, version, exact short `quote`, integer `type` (1–8),
   `reader_problem`, and `suggested_edit`. A finding spanning
   paragraphs names the first unit and explains the
   relation to other passages. The quote must occur in the fixed version
   identified in the row. Describe absent facts as facts for the author to
   supply and verify. Return an empty list when the text satisfies the
   questions. Wording preferences, spelling, and mechanical style belong to
   the prose review.

### Eight questions for the reader

These are examples of editorial problems and of evidence that justifies
retaining the cited passage. They use illustrative research claims rather
than findings from a particular study.

| Type | Reader's problem and proposed edit | Evidence for retaining the passage |
| --- | --- | --- |
| 1. Unclear referent | “This group received the subsidy” follows descriptions of both treatment and comparison groups. Name the eligible or assigned group established by the institution. | Quote the preceding sentence that uniquely identifies the referent. A pronoun with one determinate antecedent in the same paragraph is sufficient. |
| 2. Renaming or coined term | A model defines a demand shock, then introduces “demand pressure” without explaining whether it denotes the same primitive or another variable. Keep the defined term or state the distinction. | Cite the reader's prior knowledge of the term or the passage defining both terms and their relation. |
| 3. Borrowed term without definition | The text borrows “exposure” from another paper without specifying which initial industry shares and shocks define exposure here. Supply the measurement definition. | Cite the earlier definition or the stated audience's knowledge of the concept when its use here follows that definition. |
| 4. Denial of an unstated claim | “The subsidy does not raise all firms' productivity” appears before any claim of a uniform effect. Lead with the estimated effect and its actual population. | Identify the theory, competing prediction, null hypothesis or source that asserts the negated proposition, with its location. |
| 5. Paragraph repeats earlier information | Two consecutive results paragraphs restate the direction of the estimated price effect without introducing a comparison, magnitude or interpretation. Merge the repeated material. | Quote a new result, condition, economic implication or necessary summary function (e.g. a conclusion that relates the estimate to the policy choice). |
| 6. Changed claim scope | An IV result for borrowers induced to refinance by a change in eligibility is summarized as the effect on all borrowers. State the complier population and setting. | Cite the text stating the population, conditions and period, or an already adopted result establishing the wider claim. |
| 7. Example fails to match the proposition | A proposition about market-clearing prices is illustrated with one firm's optimal output holding price fixed. Give a market equilibrium example or narrow the proposition. The writer also checks the actors, choices, constraints and equilibrium conditions in the example. | Quote the passages showing that the actors, choices, constraints and outcome in the example instantiate the proposition. |
| 8. Superfluous information | A policy brief on transport subsidies describes the author's choice of plotting colors. Remove it from the reader's text. | Name the reader's task the passage enables, such as interpreting a standard error, checking a sample restriction needed for identification or reproducing an estimate. Keep information needed for those tasks, using an appendix when appropriate. |

### Decide and re-read

Process each observation against its original version using
`run.decide_reader_finding`. The author records
adoption, rejection or return for research reassessment, with the reason and
the supporting passage or adopted evidence. In a rejection, name the evidence
of the relevant kind in the last column; a general assertion of readability
does not establish the reason. Check exact quotes against the frozen body.
When a suggested edit needs a fact outside that body, the author verifies it
against existing research evidence. A change to the estimand, identifying
condition, quantitative result, or welfare conclusion returns to
[research review](review.md) before rewriting. Preserve every reader finding
and decision through the versioned review history in the
[paper procedure](../../econ-writing/references/paper-workflow.md#versioned-editorial-revision).

After changes affecting four or more sentences, or a change to paragraph
structure (e.g. removing or moving a paragraph), the initial default is one
further reader trial of the new fixed body. Assign a different fresh worker
for a second independent reading. The new reader receives only that packet,
including the appropriate public captions and notes. Consult
`run.reader_recheck_status` for the changed sentence IDs, paragraph IDs and
structural change; `run.second_reader_due` returns the default decision. Resolve the new findings
as above; further trials require a new reason. The two-reading default does
not replace a substantive evidence review when scientific claims change.
