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

The verifier derives the Lagrangian first-order conditions and solves for each regular branch. It checks primal feasibility, strict complementarity and the second-order sufficient condition on the tangent to the binding constraints. The expressions give local comparative statics wherever the reported branches hold. At active-set switches, use the adjacent regions for one-sided effects. For a model with several local optima, use the branch selected by the economic model.

Record the output in the worksheet and give its sign directly in the answer. A sign region gives the parameter cutoff. Use the named case's parameters to select the sign when the question calls for one signed answer.

Run the same command with [`skills/econ-knowledge/references/verify-models.md`](verify-models.md) as its file argument.
