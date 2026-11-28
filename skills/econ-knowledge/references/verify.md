# Verify comparative statics

When a task asks for the direction of an effect in a stated model, put the program in a fenced `yaml model` or `json model` block in the worksheet's Model section. Run the verifier from the project root.

```sh
pixi run --locked python skills/econ-knowledge/scripts/verify_model.py work/TOPIC.md
```

The same command takes a standalone YAML or JSON file containing one program. Use one block per objective or specification when comparing programs.

| Field | Input |
|---|---|
| `objective` | A scalar payoff in the choice variables and parameters. |
| `sense` | `max` by default or `min`. |
| `choices`, `parameters` | Maps from names to signs given by `positive`, `negative`, `nonnegative`, `nonpositive` or `real`. |
| `constraints` | Choice comparisons using `==`, `>=` or `<=`. An empty list leaves choices governed by their declared domains. |
| `assumptions` | Optional parameter comparisons. Also accepts `>` and `<`. |
| `outcomes` | Optional map from outcome names to expressions in the choices and parameters. Choice names are available directly. |
| `comparative_statics` | Ordered list of `{outcome: NAME, parameter: NAME}` requests. |

Write powers with `**` and functions with `exp`, `log` or `sqrt`. A choice with a strict sign restricts its domain. Use a weak sign or a constraint for bounds that can bind.

The verifier derives the Lagrangian first-order conditions and solves for each regular branch. It checks primal feasibility, strict complementarity, the second-order sufficient condition on the tangent to the binding constraints, and the real domain of every `log`, `sqrt` and non-integer power (the root with `x<0` drops out of `log(x)`). The sign is a local result on that branch.

Each output line ends with its scope.

| Field | Content |
|---|---|
| `scope` | Local regular branch; the derivative and sign hold on the reported parameter region. |
| `domain` | Declared choice signs and the real-domain conditions used. |
| `boundary` | The inequality constraints that bind on the branch, or `interior`. At an active-set switch use the adjacent regions for one-sided effects. |
| `global` | `unique global maximizer` when the objective is strictly concave on a convex domain with linear constraints. Otherwise `not established`: compare the branch with the boundary and other local optima, or prove concavity, before stating a global result. |

A boundary or degenerate optimum (a zero multiplier on a binding constraint, zero curvature) is reported as outside the local computation. Solve those cases directly and compare the values.

Record the output in the worksheet and give its sign directly in the answer. A sign region gives the parameter cutoff. Use the named case's parameters to select the sign when the question calls for one signed answer.

Run the same command with [`skills/econ-knowledge/references/verify-models.md`](verify-models.md) as its file argument.
