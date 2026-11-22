# Worked comparative statics

## Monopoly unit-tax pass-through

With linear inverse demand, the monopolist chooses output `q`. The buyer price is `p`.

```yaml model
objective: (A - b*q - c - tax)*q
choices: {q: positive}
parameters: {A: positive, b: positive, c: positive, tax: nonnegative}
assumptions: [A > c + tax]
constraints: []
outcomes: {p: A - b*q}
comparative_statics:
  - {outcome: p, parameter: tax}
```

With demand elasticity `1 + eta`, the monopolist chooses price `p`.

```yaml model
objective: (p - c - tax)*scale*p**(-1 - eta)
choices: {p: positive}
parameters: {scale: positive, eta: positive, c: positive, tax: nonnegative}
constraints: []
comparative_statics:
  - {outcome: p, parameter: tax}
```

## Monopsony employment under a minimum wage

Inverse labour supply is `w = L` and marginal revenue product is `6*a - L`. The firm hires `L` workers and pays wage `w`. The floor `w_min` ranges up to the zero-employment threshold `6*a`.

```yaml model
objective: (6*a - L/2 - w)*L
choices: {L: positive, w: real}
parameters: {a: positive, w_min: positive}
assumptions: [w_min < 6*a]
constraints: [w >= L, w >= w_min]
comparative_statics:
  - {outcome: L, parameter: w_min}
```

## Two-type screening and information rent

The principal assigns quantities and transfers to two equally likely supplier types. The low type's marginal cost is `c`. The high type's cost is `c + gap`. The constraints give participation for each type and truthful reporting for each type. A change in `gap` changes the high type's cost holding the low type's cost fixed.

```yaml model
objective: (c + a)*(q_low + q_high)/2 - (q_low**2 + q_high**2)/4 - (t_low + t_high)/2
choices: {q_low: positive, q_high: positive, t_low: real, t_high: real}
parameters: {a: positive, c: positive, gap: positive}
assumptions: [a > 2*gap]
constraints:
  - t_low - c*q_low >= 0
  - t_high - (c + gap)*q_high >= 0
  - t_low - c*q_low >= t_high - c*q_high
  - t_high - (c + gap)*q_high >= t_low - (c + gap)*q_low
outcomes: {rent: t_low - c*q_low}
comparative_statics:
  - {outcome: rent, parameter: gap}
```
