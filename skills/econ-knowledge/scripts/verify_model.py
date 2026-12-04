"""Derive comparative statics from a YAML or JSON economics model.

Each result line states its scope. The sign comes from a regular local branch:
a Karush-Kuhn-Tucker point with strict complementarity and the second-order
sufficient condition. The line also reports the domain used (declared choice
signs and the real domain of log, sqrt and fractional powers), the constraints
that bind on the branch, and whether global optimality is certified (strictly
concave objective, linear constraints and a convex domain) or left open.
"""

import argparse
import ast
import itertools
import json
import operator
import re
from pathlib import Path

import sympy as sp
import yaml


SIGNS = {
    "real": {},
    "positive": {"positive": True},
    "negative": {"negative": True},
    "nonnegative": {"nonnegative": True},
    "nonpositive": {"nonpositive": True},
}
ARITHMETIC = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
}
FUNCTIONS = {"exp": sp.exp, "log": sp.log, "sqrt": sp.sqrt}
RELATIONS = {
    ast.Eq: sp.Eq,
    ast.Gt: sp.Gt,
    ast.GtE: sp.Ge,
    ast.Lt: sp.Lt,
    ast.LtE: sp.Le,
}
MODEL_BLOCK = re.compile(r"^```(yaml|json) model[ \t]*\n(.*?)^```[ \t]*$", re.M | re.S)


def read_expression(node, symbols):
    if isinstance(node, ast.Name) and node.id in symbols:
        return symbols[node.id]
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return sp.Rational(str(node.value))
    if isinstance(node, ast.BinOp) and type(node.op) in ARITHMETIC:
        left = read_expression(node.left, symbols)
        right = read_expression(node.right, symbols)
        return ARITHMETIC[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        value = read_expression(node.operand, symbols)
        return -value if isinstance(node.op, ast.USub) else value
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        if node.func.id in FUNCTIONS and len(node.args) == 1 and not node.keywords:
            return FUNCTIONS[node.func.id](read_expression(node.args[0], symbols))
    raise ValueError(f"Invalid model expression: {ast.unparse(node)}")


def expression(source, symbols):
    return read_expression(ast.parse(str(source).strip(), mode="eval").body, symbols)


def comparison(source, symbols, allowed):
    node = ast.parse(str(source).strip(), mode="eval").body
    if isinstance(node, ast.Compare) and len(node.ops) == 1 and type(node.ops[0]) in allowed:
        relation = RELATIONS[type(node.ops[0])]
        left = read_expression(node.left, symbols)
        right = read_expression(node.comparators[0], symbols)
        if relation in (sp.Le, sp.Lt):
            relation = sp.Ge if relation is sp.Le else sp.Gt
            left, right = right, left
        return relation, left - right
    raise ValueError(f"Invalid model comparison: {source}")


def symbols_from(signs):
    return {name: sp.Symbol(name, real=True, **SIGNS[sign]) for name, sign in signs.items()}


def condition(relation, expression):
    factors = sp.Mul.make_args(sp.factor(expression))
    signed_part = sp.Mul(*(factor for factor in factors if not factor.is_positive))
    return sp.simplify(relation(signed_part, 0))


def domain_requirements(*expressions):
    """Real-domain conditions of log, sqrt and non-integer powers: (argument, relation)."""
    found = {}
    for expr in expressions:
        for atom in expr.atoms(sp.log):
            found[atom.args[0]] = sp.Gt
        for atom in expr.atoms(sp.Pow):
            base, power = atom.args
            if power.is_integer is True or base.is_number:
                continue
            found.setdefault(base, sp.Ge if power.is_positive and power.is_Rational else sp.Gt)
    return found


def negative_definite(hessian):
    return sp.And(*(
        condition(sp.Gt, (-1) ** size * hessian[:size, :size].det())
        for size in range(1, hessian.rows + 1)
    ))


def second_order(lagrangian, choices, active, solution):
    """Test negative curvature along the tangent to the active constraints."""
    hessian = sp.hessian(lagrangian, choices).xreplace(solution)
    if not active:
        return negative_definite(hessian)

    jacobian = sp.Matrix(active).jacobian(choices).xreplace(solution)
    columns = range(len(choices))
    regions = []
    for pivots in itertools.combinations(columns, len(active)):
        block = jacobian[:, pivots]
        regular = condition(sp.Ne, block.det())
        if regular is sp.false:
            continue
        free = tuple(column for column in columns if column not in pivots)
        if free:
            # The binding constraints determine pivot changes from free changes.
            tangent = (-block.inv() * jacobian[:, free]).col_join(sp.eye(len(free)))
            order = pivots + free
            reduced = (tangent.T * hessian.extract(order, order) * tangent).applyfunc(sp.factor)
            curvature = negative_definite(reduced)
        else:
            curvature = sp.true
        if regular is sp.true:
            return curvature
        regions.append(sp.And(regular, curvature))
    return sp.Or(*regions)


def stationary_branches(objective, choices, equalities, inequalities, assumptions, domain=()):
    """Enumerate regular KKT branches on open parameter regions."""
    for count in range(min(len(inequalities), len(choices) - len(equalities)) + 1):
        for binding in itertools.combinations(inequalities, count):
            active = (*equalities, *binding)
            multipliers = [sp.Dummy(f"lambda_{index}", real=True) for index in range(len(active))]
            lagrangian = objective + sum(
                multiplier * gap for multiplier, gap in zip(multipliers, active)
            )
            unknowns = (*choices, *multipliers)
            focs = [sp.factor(lagrangian.diff(choice)) for choice in choices]
            solutions = sp.solve([*focs, *active], unknowns, dict=True)
            for solution in sorted(solutions, key=sp.default_sort_key):
                if any(
                    variable not in solution or solution[variable].free_symbols.intersection(unknowns)
                    for variable in unknowns
                ):
                    continue
                values = solution.values()
                if any(value.is_real is False or value.is_finite is False for value in values):
                    continue
                in_domain = sp.simplify(sp.And(*(
                    condition(relation, argument.xreplace(solution)) for argument, relation in domain
                )))
                if sp.simplify(sp.And(assumptions, in_domain)) is sp.false:
                    continue
                requirements = [sp.Contains(value, sp.S.Reals) for value in values]
                requirements.extend(
                    condition(sp.Ne, value.as_numer_denom()[1]) for value in values
                )
                requirements.extend(condition(sp.Eq, foc.xreplace(solution)) for foc in (*focs, *active))
                requirements.extend(
                    condition(sp.Gt, gap.xreplace(solution))
                    for gap in inequalities
                    if gap not in binding
                )
                requirements.extend(
                    condition(sp.Gt, solution[multiplier])
                    for multiplier in multipliers[len(equalities):]
                )
                requirements.append(in_domain)
                for choice in choices:
                    if choice.is_positive:
                        requirements.append(condition(sp.Gt, solution[choice]))
                    elif choice.is_negative:
                        requirements.append(condition(sp.Lt, solution[choice]))
                feasible = sp.simplify(sp.And(*requirements))
                if sp.simplify(sp.And(assumptions, feasible)) is sp.false:
                    continue
                curvature = second_order(lagrangian, choices, active, solution)
                region = sp.simplify(sp.And(feasible, curvature))
                if sp.simplify(sp.And(assumptions, region)) is not sp.false:
                    yield solution, region, binding


def global_certificate(objective, choices, equalities, inequalities, domain, assumptions):
    """Return True when strict concavity on a convex domain makes a regular branch the unique global maximizer."""
    linear = [*equalities, *inequalities, *(argument for argument, _ in domain)]
    if any(not sp.hessian(item, choices).is_zero_matrix for item in linear):
        return False
    # A choice whose domain is its own log or sqrt argument is positive on the domain.
    positive = {
        choice: sp.Dummy(choice.name, real=True, positive=True)
        for choice in choices
        if any(argument == choice for argument, _ in domain) and not choice.is_positive
    }
    hessian = sp.hessian(objective, choices).xreplace(positive)
    return sp.simplify(sp.Implies(assumptions, negative_definite(hessian))) is sp.true


def describe_branches(choices, choice_signs, branches, domain, certified):
    """One scope clause: what the sign covers, its domain, its boundary and its global status."""
    domain_parts = [f"{name}{ {'positive': '>0', 'negative': '<0', 'nonnegative': '>=0', 'nonpositive': '<=0'}[sign]}"
                    for name, sign in choice_signs.items() if sign != "real"]
    domain_parts += [f"{argument}{'>0' if relation is sp.Gt else '>=0'} (real domain)" for argument, relation in domain
                     if not (argument in choices and argument.is_positive and relation is sp.Gt)]
    bindings = sorted({tuple(sorted(str(gap) for gap in binding)) for _, _, binding in branches})
    boundary = "; ".join("interior" if not binding else "binding " + ", ".join(f"{gap}=0" for gap in binding)
                         for binding in bindings)
    global_text = ("unique global maximizer (strictly concave objective, linear constraints, convex domain)"
                   if certified else "not established; the sign describes the local branch only")
    return (f"scope: local regular branch (strict complementarity, second-order sufficient condition); "
            f"domain: {', '.join(domain_parts) or 'unrestricted'}; boundary: {boundary}; global: {global_text}")


def format_result(outcome, parameter, values, assumptions):
    derivative_parts = []
    sign_regions = {"+": [], "−": [], "0": []}
    for derivative, regions in values.items():
        region = sp.simplify(sp.Or(*regions))
        covered = sp.simplify(sp.Implies(assumptions, region)) is sp.true
        derivative_parts.append(str(derivative) if covered else f"{derivative} if {region}")
        for sign, relation in (("+", sp.Gt), ("−", sp.Lt), ("0", sp.Eq)):
            where = sp.simplify(sp.And(region, condition(relation, derivative)))
            if sp.simplify(sp.And(assumptions, where)) is not sp.false:
                sign_regions[sign].append(where)

    signs = {sign: sp.simplify(sp.Or(*regions)) for sign, regions in sign_regions.items() if regions}
    if len(signs) == 1 and "0" not in signs:
        sign_text = next(iter(signs))
    else:
        parts = [
            f"{sign} everywhere" if sp.simplify(sp.Implies(assumptions, region)) is sp.true
            else f"{sign} if {region}"
            for sign, region in signs.items()
        ]
        sign_text = f"region [{'; '.join(parts)}]"
    return f"d {outcome}*/d {parameter} = {' | '.join(derivative_parts)}; sign {sign_text}"


def verify(model):
    parameters = symbols_from(model["parameters"])
    choice_signs = model["choices"]
    decisions = symbols_from({
        name: "real" if sign in ("nonnegative", "nonpositive") else sign
        for name, sign in choice_signs.items()
    })
    if not decisions or parameters.keys() & decisions.keys():
        raise ValueError("Provide choices with names distinct from the parameters")
    symbols = parameters | decisions
    assumptions = sp.And(*(
        condition(*comparison(item, parameters, RELATIONS))
        for item in model.get("assumptions", [])
    ))
    if assumptions is sp.false:
        raise ValueError("Parameter assumptions are inconsistent")
    objective = expression(model["objective"], symbols)
    sense = model.get("sense", "max")
    if sense not in ("max", "min"):
        raise ValueError("Objective sense must be max or min")
    if sense == "min":
        objective = -objective
    equalities, inequalities = [], []
    for item in model.get("constraints", []):
        relation, gap = comparison(item, symbols, (ast.Eq, ast.GtE, ast.LtE))
        (equalities if relation is sp.Eq else inequalities).append(gap)
    for name, sign in choice_signs.items():
        if sign == "nonnegative":
            inequalities.append(decisions[name])
        elif sign == "nonpositive":
            inequalities.append(-decisions[name])
    inequalities = list(dict.fromkeys(inequalities))
    outcomes = decisions | {
        name: expression(value, symbols) for name, value in model.get("outcomes", {}).items()
    }
    domain = tuple(domain_requirements(
        objective, *equalities, *inequalities, *(outcomes[name] for name in model.get("outcomes", {}))
    ).items())
    choices = tuple(decisions.values())
    branches = list(stationary_branches(
        objective, choices, equalities, inequalities, assumptions, domain
    ))
    if not branches:
        raise ValueError(
            "No regular local optimum: feasibility, the declared domain or the second-order condition fails, "
            "or the optimum is a boundary or degenerate case (zero multiplier on a binding constraint, "
            "zero curvature) outside this local computation; compare the boundary cases directly"
        )
    certified = global_certificate(objective, choices, equalities, inequalities, domain, assumptions)
    scope = describe_branches(choices, choice_signs, branches, domain, certified)
    requests = model["comparative_statics"]
    if not requests:
        raise ValueError("Provide at least one comparative static")
    results = []
    for request in requests:
        outcome, parameter = request["outcome"], request["parameter"]
        values = {}
        for solution, region, _ in branches:
            optimum = outcomes[outcome].xreplace(solution)
            derivative = sp.factor(optimum.diff(parameters[parameter]))
            values.setdefault(derivative, []).append(region)
        results.append(f"{format_result(outcome, parameter, values, assumptions)}; {scope}")
    return results


def load_models(path):
    source = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".md":
        models = [
            json.loads(body) if syntax == "json" else yaml.safe_load(body)
            for syntax, body in MODEL_BLOCK.findall(source)
        ]
    else:
        models = [json.loads(source) if path.suffix.lower() == ".json" else yaml.safe_load(source)]
    if not models or any(not isinstance(model, dict) for model in models):
        raise ValueError("Provide a model object or a fenced yaml model or json model block")
    return models


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path, help="Worksheet, YAML or JSON model file")
    args = parser.parse_args()
    try:
        results = [line for model in load_models(args.model) for line in verify(model)]
    except (KeyError, NotImplementedError, OSError, SyntaxError, TypeError, ValueError, yaml.YAMLError) as error:
        parser.exit(1, f"verify_model: {error}\n")
    print("\n".join(results))


if __name__ == "__main__":
    main()
