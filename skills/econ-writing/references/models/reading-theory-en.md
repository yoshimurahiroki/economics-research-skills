<!-- ers-reading {"genre": "reading_notes", "format": "markdown"} -->

# Interrogations and evidence disclosure

Alessandro Ispano, Péter Vida (2024). The Review of Economic Studies 91(6), 3504–3531.

## 1. Research question

When should an interrogator disclose evidence so that suspects reveal information and prosecution decisions make fewer errors?

## 2. Why this question?

### (a-a) Economic and policy issues

Before disclosure, suspects weigh the chance of release after a denial against the cost of being caught lying. The police can use those incentives to decide when to disclose evidence and when to let suspects correct a statement.

### (a-b) The puzzle and the value of investigating it

Standard commitment models let an interrogator promise how the case will end, whereas an actual interrogator chooses whether to prosecute after hearing the suspect. The interrogator can revise the disposition after learning the suspect’s account, so the order of disclosure can elicit cooperation wherever a decision follows an inquiry.

### (b) Why this setting?

A criminal interrogation gives the suspect private knowledge of the conduct and the interrogator private knowledge of the evidence.

## 3. How did the authors answer?

### (a) Model

After hearing the first statement, the interrogator can decide the case or disclose evidence and allow the suspect to withdraw the statement before deciding.

**Order of moves with intermediate disclosure（§2.1 / §3.2）**

| Agent | Information | Action | Move |
| --- | --- | --- | --- |
| Nature | Joint distribution of lawfulness and evidence | Draws lawfulness and evidence | Start |
| Suspect | Own conduct | Makes a statement | First |
| Interrogator | Evidence and initial statement | Decides or proves a lower bound on evidence strength | After statement |
| Suspect | Disclosed evidence | Stands by the statement or retracts it and confesses | After disclosure |
| Interrogator | Evidence and both statements | Releases, prosecutes, or prosecutes with a penalty | Last |

### (b) How assumptions shape the result

The interrogator can prove that the evidence meets a minimum strength, prompting the suspect to reassess the cost of sticking to the initial statement. With a zero penalty for a detected lie, guilty suspects keep denying and later disclosure yields the interrogator the same information.

### (c) Equilibrium concept and solution

In the baseline pure-strategy Nash equilibrium, innocent suspects report truthfully, guilty suspects choose a denial, and the interrogator sets a release cutoff for each report. Suspects’ indifference across denials determines the slope of the release cutoff. The interrogator’s indifference between release and prosecution determines the interval in which truthful reports and lies coincide.

The enforcer minimizes expected loss $L(a,y)=\alpha\max(a,0)\mathbf{1}_{y<t}+(1-\alpha)(1-a)\mathbf{1}_{y\ge t}$, where $a\in\{1,0,-b\}$ denotes the disposition, $y$ is the suspect's type, $t$ is the guilt cutoff and $0<\alpha<1$ measures the weight on releasing the guilty. On the equilibrium path, posteriors follow Bayes' rule given the report and evidence. At an interior pooling cutoff the probability of innocence equals $\alpha$. Each type maximizes its expected payoff given the other's strategy; in the staged game assess deviations using complete contingent strategies.

$$g(z(m))z'(m)=-b g(m)$$

| Symbol | Meaning | Unit or range |
| --- | --- | --- |
| $g$ | Factor determining the distribution of evidence | Density factor |
| $z$ | Release cutoff by statement, with prime denoting the derivative | Between zero and one |
| $m$ | Lawfulness asserted in the statement | Between zero and one |
| $b$ | Penalty when a lie is detected | Release payoff net of prosecution is one |

The uniform example sets the penalty for a detected lie at $b=1$ and solves for the release cutoff.

### (d) Logic of the proof

A more favorable claim increases the chance that the evidence refutes it, and a higher chance of release when the claim survives offsets that risk. Strong evidence induces guilty suspects to confess to avoid the penalty for a sustained lie, while innocent suspects keep their truthful statements.

## 4. Results

### (a) Main propositions and intuition

With commitment to a disposition rule, truthful statements reduce erroneous releases and leave wrongful prosecutions at the baseline rate. The disclosure game gives both parties the same expected payoffs as the optimal commitment mechanism.

### (b) Comparative statics

A larger penalty for a detected lie widens the range of types that confess and narrows the interval where truthful reports and lies coincide.

**Equilibrium responses to one parameter at a time（§2.2）**

| Parameter | Outcome | Direction |
| --- | --- | --- |
| Higher $b$ (penalty for a detected lie) | Range of confessors / range where reports coincide | Widens / narrows |
| Higher $\alpha$ (loss from erroneous release) | Range of confessors / range where reports coincide | Widens / widens |
| Higher $t$ (threshold for guilt) | Range of confessors | Widens |

### (c) Testable predictions and policy implications

Researchers can compare confessions after disclosure among initial deniers in cases with comparable evidence and varied disclosure timing. The model supports hearing the account first, then offering a correction after verifiable evidence shows that the case meets the disclosure threshold.

## 5. Why a top journal?

The interrogation model shows how a second opportunity to speak reproduces the gains from a commitment to dispositions. Modeling the evidence as verifiable and capable of refuting an account lets the authors solve the strategic interaction under staged disclosure. The same mechanism applies to audits and regulatory inquiries where an investigator can show evidence and let a respondent amend an account.

[Ispano and Vida, *Review of Economic Studies*](https://doi.org/10.1093/restud/rdae002)
