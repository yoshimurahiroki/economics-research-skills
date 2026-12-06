# Numerical calculation and computational resources

<!-- BEGIN GENERATED CONTENTS -->
Contents. Print one section with `python3 harness/doc_section.py skills/econ-data/references/implementation-numerics.md SECTION` (its number or title).

- Computation
- Backend and algorithm changes
- Exact row compression
- Algorithmic subsampling for least squares
- Resampling multiplicities
- Parallel tasks and random streams
- Measured performance and memory
- Numerical methods
- Power calculation inputs
<!-- END GENERATED CONTENTS -->

Use for numerical work: solvers, convergence on the original equations, derivatives, quadrature and simulation, and their tolerances.

Contents:

- [Computation](#computation)
- [Backend and algorithm changes](#backend-and-algorithm-changes)
- [Exact row compression](#exact-row-compression)
- [Algorithmic subsampling for least squares](#algorithmic-subsampling-for-least-squares)
- [Resampling multiplicities](#resampling-multiplicities)
- [Parallel tasks and random streams](#parallel-tasks-and-random-streams)
- [Measured performance and memory](#measured-performance-and-memory)
- [Numerical methods](#numerical-methods)
- [Power calculation inputs](#power-calculation-inputs)

## Computation

- Run relational joins, filters and aggregations in the existing query or vectorized engine; use iteration for a genuine sequential dependency or unsupported operation.
- Push selection, projection and valid aggregation toward the source before collection.
- A path such as `INSERT … SELECT` must specify sample selection, columns and options.
- Materialize the fields and rows the next operation needs.
- Use a whole-frame calculation when its peak working set fits the available budget; estimate peak memory from joins, sorting, design matrices, copies, conversion and writer buffers.
- Choose chunking, streaming or an out-of-core engine when that budget would be exceeded, and preserve cross-chunk groups and sequential state.
- Carry the resulting object through the requested calculation or exhibit.

- For file-based lazy work, start with a scan that permits pushdown.
- When a memory bound matters, inspect the plan for unsupported streaming operators, growing aggregation state and in-memory fallbacks; use a supported sink when collecting the final result would exceed the budget.
- Check partition schemas before combining them.
- Use distributed execution when the existing runner requires it or measured resource needs exceed a suitable single-machine path, accounting for transfer and coordination costs.

When a result combines heterogeneous weights, probabilities or nonlinear transformations, compute the defined object at its relevant unit before aggregating. Preserve the joint distribution needed by products and ratios.

## Backend and algorithm changes

- Before switching a backend or representation, match the complete [estimator contract](implementation-engines.md#estimator-engine-and-algorithm-selection).
- Choose among eligible algorithms using the design's sparsity, fixed-effect structure, conditioning, precision and convergence requirements.
- Run the requested algorithm, precision and device, and retain the effective settings and stopping rule in the existing run record. A backend that falls back to another algorithm, precision or device ends the run as failed; report the fallback and its message.
- Compare those effective settings before attributing changed numerical results or runtime to the backend.
- Establish equivalence on the actual unbalanced panel before applying a panel shortcut.

## Exact row compression

- When repeated design rows suggest compression, establish sufficient statistics for both the estimator and its requested inference before discarding rows.
- Preserve the identical sample, complete encoded design, weight domain, cluster identity and required moments.
- Verify covariance, degrees-of-freedom, prediction and resampling equality separately from coefficient equality. A squared grouped score contains cross products between individual scores.
- Discretizing regressors for compression requires an authorized specification change.
- Label each step exact aggregation or approximate optimizer, and retain its convergence criterion.

## Algorithmic subsampling for least squares

- When a design matrix exceeds the storage, memory or computation budget, use a sketch with fewer rows and the same columns; apply the sketch to the expanded design for sieve regression (Lee and Ng 2020, pp. 46–48).
- For the variance calculations below, take the full-column-rank design $X$ as fixed, the errors as mean zero and uncorrelated with positive diagonal covariance $\Omega$, and draw $\Psi$ independently of the errors (Lee and Ng 2020, p. 63).
- Form $A=[y,X]$ with the complete encoded design of $K$ regressors. Specify the required accuracy of the full-data least squares solution, the prediction at $x_0$ or the coefficient contrast $c'\beta$ according to the object of estimation (Lee and Ng 2020, pp. 47–48, 61–65).
- Use uniform sampling of distinct rows when the same original rows will serve for several specifications and interpretation at the observation level matters; choose CountSketch for one-pass or parallel computation, particularly when the information is concentrated in a few rows. Leverage score sampling and random projection are further choices (Lee and Ng 2020, pp. 56–61, 63–64, 76).
- For uniform sampling, select $m$ rows and multiply them by $\sqrt{n/m}$; for CountSketch assign each original row independently to a uniformly drawn bucket and an independent sign taking values $\pm1$ with equal probability, and accumulate the signed rows in their buckets. Apply the same matrix $\Psi$ to $y$ and $X$ (Lee and Ng 2020, pp. 52, 56–59).
- Specify squared singular-value distortion $\epsilon_\sigma$ and failure probability $\delta_\sigma$, taking $0<\epsilon_\sigma,\delta_\sigma<1$. For $J$ uniform sketches of $X$, take $m\ge6\epsilon_\sigma^{-2}n\ell_{\max}\log(2JK/\delta_\sigma)$; the sufficient CountSketch bound is $m\ge\epsilon^{-2}K(K+1)/\delta$ (Lee and Ng 2020, pp. 72, 75).
- With the smallest eigenvalue of $X'X/n$ bounded below by a positive constant and uniformly bounded $r$th moments, choose an initial size of order $m_1=\Omega(K(nK)^{2/r}\log K)$; with the additional bounded exponential moment use order $\Omega(K\log(nK))$. A smaller $r$ gives a conservative initial CountSketch size (Lee and Ng 2020, pp. 72–73, 75).
- Fit $\tilde\beta$ by minimizing $\|\Psi y-\Psi Xb\|^2$ with respect to $b$, using the same sketch of the response and all columns of the design (Lee and Ng 2020, pp. 61, 63).
- When the available memory holds $m$ rows at a time, draw $J$ nonoverlapping uniform subsamples of equal size, with $mJ\le n$, and average their coefficient estimates; choose $m$ and $J$ jointly (Lee and Ng 2020, pp. 69–71).
- When the full-data gradient can be computed, approximate the quadratic term by $B=X'\Psi'\Psi X$ and retain $X'y$ from the original rows. Use a Hessian sketch based on this curvature and the full-data score, or repeat the update $b_{t+1}=b_t+B_t^{-1}X'(y-Xb_t)$ with a sketched Hessian $B_t$ (Lee and Ng 2020, p. 68).
- With $U$ an orthonormal basis for the columns of $X$, compute the row leverage $\ell_i=\|U_i\|^2$ and its maximum $\ell_{\max}$; high maximum leverage calls for a greater $m$ for uniform sampling or a scheme retaining influential rows (Lee and Ng 2020, pp. 56–57, 72).
- With the original design available, calculate $\|(\Psi U)'\Psi U-I\|_2$ or the extreme squared singular values of $\Psi U$ and compare with the chosen distortion. Compare the distortions of pairwise column distances and the calculation times for the candidate sketches (Lee and Ng 2020, pp. 54–55, 59–61).
- With the full-data solution $\hat\beta$ available, check the near orthogonality of $\Psi U$ and $\Psi(y-X\hat\beta)$, the residual sum-of-squares ratio and coefficient error, and inspect the smallest singular value of $X$ (Lee and Ng 2020, pp. 61–62).
- For a full-rank sketch of the fixed design, put $\tilde X=\Psi X$, $B=\tilde X'\tilde X$ and calculate $\operatorname{Var}(\tilde\beta\mid\Psi)=B^{-1}\tilde X'\Psi\Omega\Psi'\tilde XB^{-1}$. Under homoskedasticity with $\Psi\Psi'=(n/m)I$, this is $\sigma^2(n/m)B^{-1}$ (Lee and Ng 2020, pp. 63–64).
- For uniform sampling of distinct rows under homoskedasticity, compare the variance ratio for a coefficient contrast or a prediction of the conditional mean with its bounds $n/[m(1+\epsilon_\sigma)]$ and $n/[m(1-\epsilon_\sigma)]$. For diagonal heterogeneous error variances, the upper bound uses $\max_i\Omega_{ii}/\min_i\Omega_{ii}$ times $(n/m)(1+\epsilon_\sigma)/(1-\epsilon_\sigma)^2$ (Lee and Ng 2020, pp. 65–66).
- In CountSketch, use $\Psi\Omega\Psi'$ in the covariance calculation with its induced off-diagonal terms, and apply the CS embedding condition in [ECON-12](../../econ-knowledge/references/chapters/10-econometrics.md#econ-12). With homoskedastic errors, small embedding errors and $m/n\to0$, the leading prediction variance inflation is of order $n/m$ (Lee and Ng 2020, pp. 66–67).
- For $J>1$ nonoverlapping sketches with independent errors, use $J^{-2}\sum_j\operatorname{Var}(\tilde\beta_j\mid\Psi_j)$ for the conditional variance of their mean; the adjusted estimated variance of each coefficient's mean is $\sum_j se(\tilde\beta_j)^2/[J(J-1)]$. The alternative average of independent $t$ statistics uses their sample standard deviation, divided by $\sqrt{J}$, with $J-1$ degrees of freedom (Lee and Ng 2020, pp. 69–70).
- For independent homoskedastic errors, use nonoverlapping uniform sketches of equal size with a simultaneous subspace embedding for all $J$ sketches (PI-Avg). The pooled coefficient mean has mean squared error at most $n/[mJ(1-\epsilon_\sigma)]$ times that of the full-data estimator (Lee and Ng 2020, p. 70).

## Resampling multiplicities

- For resampling with replacement, preserve each sampled unit's multiplicity; set membership loses repeated draws.
- A cluster draw must carry its repetitions through joins and weighted moments, with draw-specific identities where the calculation requires separate copies.
- An individual-row bootstrap samples compressed cells in proportion to their multiplicities.
- Compare compressed operations with explicit replication on explicit user instruction or to repair an evident local error.

## Parallel tasks and random streams

- For parallel replications, fits or partitions, bound workers by their working memory as well as CPU availability and avoid nested worker/thread-pool oversubscription.
- Give tasks stable identities, reproducible independent random streams and the result ordering the consumer requires.
- Preserve each task's stream when workers, scheduling or retries change: a failed subset must recover its original streams from the complete task list.
- A deliberately new draw needs a new task identity.
- Use the existing library's supported stream mechanism and retain the generator and task-to-stream mapping with the run inputs.
- Surface failed tasks before combining results.
- For in-place updates, establish object ownership; copy deliberately when a caller still needs the original state.

## Measured performance and memory

- Use this branch when measured runtime or memory identifies a problem on the requested path.
- Locate the bottleneck before adding native code or parallel workers.
- First remove redundant work, unnecessary transfers and unsuitable algorithms.
- Compare eligible alternatives on representative end-to-end work, measuring conversion, startup and peak memory.
- Use native code for a demonstrated hot operation where existing bulk primitives miss the performance target; retain a readable reference where feasible.
- Parallelization requires independent work, separate output owners and savings above scheduling and data-copy costs.

- Use [Computation](#computation) for source-side selection and aggregation, working-set budgeting, scans, collection and streaming.
- Use [Estimator, engine and algorithm selection](implementation-engines.md#estimator-engine-and-algorithm-selection) when the proposed change affects the estimator, compression, resampling or parallel execution.
- Preserve the adopted calculation and rebuild its affected dependencies.

## Numerical methods

- For non-executed learning code with inputs stipulated by the problem, state that domain and implement the formula directly.
- Present the correspondence between the solution and the code in the main text.
- Keep input validation at the public calculation boundary.

Use finite enumeration to construct the requested distribution or finite example; reuse an analytic proof that establishes the requested general claim.

Implement a derived closed-form calculation with the project's existing libraries or the standard library; add a symbolic or numerical solver when the requested calculation requires it.

Define the target, parameters, seeds and convergence criterion. Compare the result with the original equations or an analytic special case. Compute the requested simulation summaries from the adopted draws and retain their generating settings with the result.

- For linear estimation, inspect the matrix actually solved: cross-product normal equations square the design's condition number even when solved by least squares.
- Prefer a direct factorization of the original weighted design when conditioning threatens the required precision and its memory and runtime fit the resource budget; otherwise retain the target and choose a feasible method that meets those requirements.
- Preserve the adopted rank and dropped-term convention. Inspect inference calculations on explicit user instruction or to repair an evident local error.

For an explicitly requested solver or constraint inspection, or to repair an evident local error, substitute the returned candidate into the original equations and constraints. Compare the score, residuals, feasibility and applicable incentive constraints along induced continuation paths with the adopted tolerances. Apply the same comparisons after clipping, damping or regularization, and record the termination reason. Choose a fallback within delegated scope and obtain missing authority before changing a fixed target.

When forming a positive sum or ratio of exponentials, subtract the largest log term before exponentiating and restore or cancel that scale in the result; use expm1 and log1p for exp(x) − 1 and log(1 + z).

Evaluate composed objectives and residuals directly in a stable representation when separately materialized intermediate values overflow or underflow.

- For an expensive structural solve, measure the objective's actual bottleneck and compare eligible methods on the same model, data, moments, initial conditions and accuracy target.
- Derive implicit derivatives from `F(y, theta)=0` through `dy/dtheta = -F_y^{-1} F_theta` when the selected root is locally differentiable and the Jacobian solve is valid; compare a directional derivative with the original objective at the adopted accuracy.
- For JAX, preserve float precision, PRNG keys, parameter transforms and the economic constraints, and measure compilation, transfer and device synchronization in runtime comparisons.
- Compare GPU/batched and CPU outcomes at the same residual and simulation target before selecting the faster feasible route.

- For a learned parameter-to-moment or equilibrium approximation, define its training parameter region, simulated design, targets and separate validation simulations in the existing analysis inputs.
- Compare its recovered parameters and policy quantities with exact solves on those validation cases.
- Evaluate the final candidate and each requested counterfactual through the original model equations, measure simulation and training cost in the comparison, and use the exact solution for a case whose adopted residual or quantity target requires it.
- A neural approximation and an agent-generated implementation each retain their actual producing method and numerical result.

- Reuse a solved numerical problem through the project's existing result or solution note: retain its model revision, observed failure, effective initial values, scaling, integration/grid, derivative and solver settings, returned residuals and the change that resolved it.
- Retrieve that note when the current model and failure mechanism match, apply its settings through the owning solver and verify the affected original equations.
- Keep binding rules and adopted research choices in their existing authoritative sources when recording reusable experience.

Example: log(exp(a) + exp(b)) = h + log1p(exp(l − h)), where h = max(a, b) and l = min(a, b).

## Power calculation inputs

- For the existing `skills/econ-data/scripts/research.py power SPEC --output RESULT` interface, the specification names `design` (`individual` or `cluster`), integer treatment/control assignment-unit counts `n_treatment` and `n_control`, positive `outcome_sd`, the outcome-unit `effect` and `unit`, `alpha`, `target_power` and integer `seed`.
- Cluster designs also specify `cluster_size` and `icc`; the assignment unit is the cluster, and its mean variance is sigma-squared times `icc + (1-icc)/cluster_size`.
- The pooled two-sided `t_statistic` uses `n_treatment+n_control-2` degrees of freedom.
- Analytic power uses the noncentral t distribution, and MDE inverts that same test.
- Optional `replications` (100–100000) adds independently seeded Monte Carlo draws with bias, RMSE, null rejection, power, coverage and their simulation uncertainty.
- Optional `dgp` values `icc_true` and `group_shock_sd` let the adopted simulation expose violated working independence or ICC assumptions.
- Save the actual DGP and report this test's MDE next to the policy-relevant effect; a DID, IV, weak-instrument or structural simulation must execute its own estimator and inference under its own DGP.
- For a prespecified directional contrast $\Delta=c'(\beta_1-\beta_0)$, choose size $\alpha$ and power $\gamma$, and set $S=\Phi^{-1}(\gamma)+\Phi^{-1}(1-\alpha)$. Use $m_2=m_1\operatorname{Var}(c'\tilde\beta)S^2/\Delta^2$ with variance estimated at the pilot size $m_1$, or set $m_3=nS^2/\tau_2(\infty)^2$ for a stipulated full-data standardized effect $\tau_2(\infty)$; take the row count to meet the embedding requirement as well (Lee and Ng 2020, pp. 73–75).
- For Gaussian linear errors, calculate the power of a prespecified linear restriction from its noncentral distribution and the contrast covariance at the chosen sketch size. For a single contrast the squared noncentrality parameter scales inversely with its variance, with effective row count approximately $m(1-\epsilon_\phi)$ where $\epsilon_\phi$ is the variance-ratio distortion (Lee and Ng 2020, pp. 67–68).
