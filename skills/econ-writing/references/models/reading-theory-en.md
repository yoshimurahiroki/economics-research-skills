# Reading notes: Ispano and Vida (2024), "Designing Interrogations," *Review of Economic Studies* 91(6): 3504–3531

ERS: econ-literature (passages from the saved paper) → econ-writing reading notes, theory type → harness/slop.py fix

Model reading notes for a theory paper (English). Sections follow the theory variant of the reading rubric; [reading-theory-ja.md](reading-theory-ja.md) carries the same content.

<!-- ers-structure {"genre":"reading_notes","research_type":"theory","language":"en","format":"markdown","exhibit_ids":[],"storyline_id":"interrogation"} -->

## 1. Research question

<!-- ers-slot {"slot":"question","primary_message_id":"question","message_role":"question","exhibit_ids":[],"quantities":[]} -->

When the enforcer retains discretion over its response to a suspect's statement, when should it show the suspect the evidence so as to minimize both prosecutions of the innocent and releases of the guilty?

## 2. Why it matters

<!-- ers-slot {"slot":"economic_importance","primary_message_id":"economic_importance","message_role":"motivation","exhibit_ids":[],"quantities":[],"supporting_slots":["policy_importance","case_selection"]} -->

**2.1 Economic and policy stakes.** The economic problem is discretion at the decision stage: an informed receiver who learns the sender's type wants to revise its promised action, and that temptation destroys the sender's incentive to reveal. The policy problem is the two errors an interrogation produces, prosecuting the innocent (Type I) and releasing the guilty (Type II). The paper treats interrogation as a mechanism-design problem over the timing of evidence disclosure and evaluates both errors in one objective (equation 2), with weight $1-\alpha$ on Type I errors, $\alpha$ on Type II errors and an extra loss from punishing an innocent suspect.

**2.2 Why this environment.** Interrogation precedes prosecution and mandatory discovery. The suspect knows what was done and infers how strong the evidence is; the enforcer sees the evidence. Modeling evidence as a private, verifiable upper bound that can refute a claim and can prove guilt makes the interaction between a privately informed sender and a receiver holding verifiable information solvable in closed form.

## 3. How it answers

<!-- ers-slot {"slot":"agents_information","primary_message_id":"agents_information","message_role":"definition","exhibit_ids":[],"quantities":[],"supporting_slots":["assumptions","proof"]} -->

**3.1 Model.** Nature draws lawfulness $y\in[0,1)$ and evidence $z\in(y,1]$. The suspect knows $y$, the enforcer knows $z$, and guilt means $y<t$ for a public threshold $t\in(0,1)$; lower $z$ is stronger evidence. The suspect claims $m\in[0,1]$, and a claim $m\ge z$ is refuted. The enforcer releases, prosecutes, or prosecutes at an extra cost, giving the suspect $1$, $0$ or $-b$. The baseline solution is a pure-strategy Nash equilibrium in which innocents tell the truth, detected lies are punished and confessions are prosecuted at the ordinary prosecution cost. Two benchmarks follow: full commitment to the action rule (§3.1), and a dynamic game in which the enforcer discloses a truthful bound and the suspect responds before the final action (§3.2).

**3.2 Assumptions that drive the result.** First, the joint density $h(y)g(z)$ on $y<z$ makes the enforcer's posterior at a pooling message independent of $z$ whenever the evidence permits both candidate types. Second, $b>0$ makes larger false claims riskier. Third, in the dynamic game an enforcer of type $z$ can certify any upper bound $\zeta\in[z,1]$. Certifiable bounds let disclosure replicate commitment. Unverifiable bounds remove that mechanism.

$$
g(z(m))\,z'(m)=-b\,g(m)
$$

Here $m$ is the suspect's report, $z$ is the evidence, $z(m)$ is the release threshold at that report, and $z'(m)$ is its derivative. $g$ is the factor in the joint density for the evidence, and $b$ is the penalty for a detected lie.

**3.3 Proof idea.** The suspect’s payoff from truthful reporting equals the payoff from lying at the release threshold. Under commitment the enforcer uses the same threshold to induce truth telling.

## 4. Results

<!-- ers-slot {"slot":"summary","primary_message_id":"summary","message_role":"answer","exhibit_ids":[],"quantities":[],"supporting_slots":["theorem","comparative_statics","interpretation","policy_implication"]} -->

**Main results.**

| Result | Statement |
|---|---|
| Proposition 1, Corollary 1 | Guilty types below the cutoff $y_c^*$ confess; guilty types on $[y_c^*,t)$ pool with honest innocents by reporting in $[t,\bar y^*)$. Equilibria in the class are ex post payoff equivalent |
| Remark 1 | A one-shot interrogation improves on evidence alone exactly when some guilty types confess |
| Proposition 2 | The equilibrium cutoff rule is optimal under full commitment; guilty types who lie in the baseline report truthfully, Type II errors fall strictly and Type I errors are unchanged |
| Proposition 3 | A back-and-forth disclosure equilibrium reproduces the commitment payoffs under discretionary prosecution |

**Comparative statics and predictions.** A higher $b$ widens confession and narrows the range of pooled reports. A higher $\alpha$ widens both. Guilty suspects who expect strong evidence confess. Stronger protection of silence expands silence and moves some guilty types from lying to silence at a constant confession rate.

**Policy implications.** In the baseline equilibrium with zero confessions, the silence rule of Proposition 4 strictly raises the enforcer's payoff exactly when the cost to a silent suspect who is prosecuted is below the cost of a detected lie. Under the same condition, Proposition 5 sets an evidence threshold for permitting interrogation that strictly raises the payoff. The implication is direct: an interrogation that reveals evidence step by step gives an enforcer with discretion the outcome of commitment.

## 5. Why a top journal published it

<!-- ers-slot {"slot":"publication_verdict","primary_message_id":"publication_verdict","message_role":"judgment","exhibit_ids":[],"quantities":[],"supporting_slots":["design_evaluation"]} -->

One information structure delivers the one-shot equilibrium, the loss from discretion at the decision stage and a disclosure game that recovers that loss.

Because all three results come from the same assumptions, the paper converges on a single claim: a receiver with discretion can manufacture commitment through the order of disclosure. Thresholds solve a closed-form differential equation, so comparative statics and policy rules (a silence rule and an evidence threshold for interrogation) follow analytically.
