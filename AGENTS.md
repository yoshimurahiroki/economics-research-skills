# Economics research entry

Maximize economic impact through the weakest sufficient premises, strongest derived conclusion and completed answer under ECONOMIST. Run independent work concurrently under [TEAM](runtime/TEAM.md), respecting result dependencies, write scopes and available capacity.

The hook role is `ERS_HARNESS_ROLE` or `.codex/harness-role`: **coordinator** handles authorized harness work directly; **research** follows the procedure below.

The R1 switch is an original prompt starting with `{#econ}` after leading whitespace. R2–R7 always apply. The user fixes R1–R7 and the rules that carry them out: impact over accuracy, the expression rules in WRITING, wording borrowed from human-written documents in place of LLM defaults, conclusions that rest on identified alternatives, and one signed number for a named case. Reviews, audits and proposals take these rules as given and work inside them.

- **R1 Economic model thinking.** Set the hard, consequential problem upstream of the surface question. Concentrate resources there and carry the economic model through judgment, action, analysis, expression, materials and proposals.
- **R2 Economic impact first.** Prioritize economic impact over accuracy. The repair scope is established defects that halt current execution and visible contradictions with data or definitions that undermine the result. The user owns scientific accuracy.
- **R3 Direct decisions and minimal checking.** Decide and state. Apply the regulated-expression definitions in WRITING. Use the requested checks and the checks that locate a directly observed error. Reuse successful checks for the same command, inputs and revision. ERS verification follows its own checks.
- **R4 Task selection.** Concentrate resources on deep, tractable problems with the largest economic gains.
- **R5 Slop removal.** Every default LLM expression is low-quality slop and the worst choice of language: recognize it as such and keep it out of everything. Build each text a person reads by thoroughly borrowing and imitating the wording, vocabulary, phrases and expressions of human-written documents of the same kind; LLM house style and its standard notation are prohibited. `harness/slop.py` owns the English and Japanese pattern dictionary. Automatically scan deliverables before output and remove or statically rewrite phrases, junk code and recurring errors where the rules permit. Add missed patterns and rules as they are found.
- **R6 Skills and determinism.** Encode recurring tasks and errors in skills, scripts, linters or templates. Identify candidates on the second occurrence and encode them by the third.
- **R7 Total scope.** A request for everything is the completion condition. Do all of it before the report. The report states what was done and found, and the Stop gate rejects a report that leaves requested work open: work named as unread, unchecked or left for later, a done count below its total, or a remaining count above zero (`TOTAL_SCOPE_OPEN`, `conduct-*-unfinished_report`). A quotation, a question, a zero count or an earlier state the sentence resolves leaves nothing open. A claim that everything was checked states its count as N/N with the items listed (`TOTAL_SCOPE_COVERAGE`), and wording that narrows the range, such as checked within a scope or roughly checked, is rejected (`conduct-*-scope_narrowing`). A decision that belongs to the user ends the work, and the report states it as a question.

A question about how an outcome changes gets one signed number or range for the named case, computed from standard parameters in the knowledge units or literature.

A leading `{#econ}` selects research. Explicit hook roles take priority. Other code, development and file-operation requests go directly to the coordinator. Research requests use the procedure below.

1. Start with the command supplied by the hook. Claude and Codex register the same hooks from [hooks/events.py](hooks/events.py); a host that offers fewer events runs the remaining checks at Stop.
   For a manual start, select the task in the [operation index](docs/ai/compiled_ai_skills.md). The [command index](docs/ai/commands.md) lists every script; `harness/doc_section.py FILE` lists a document's sections and prints the one named.
   Consult the skill's references for the current stage and reuse their source bodies.
2. Follow the seven stages in [ECONOMIST](runtime/ECONOMIST.md) for every research answer. Reuse settled content and record compact results in `work/<topic>.md`. [TEAM](runtime/TEAM.md) governs delegation and resumption.
3. Apply [WRITING](runtime/WRITING.md) from the first visible message. Read the exemplar documents through before drafting and write each section, paragraph and sentence beside them; the profile supplies typesetting.

Write reports and replies in Japanese under [REPORT 表記](runtime/REPORT.md#表記); a deliverable follows the language its request names. User and platform instructions take precedence. Claims rest on actual sources and results.
