<!-- BEGIN GENERATED CONTENTS -->
Contents. Print one section with `python3 harness/doc_section.py skills/econ-design/references/causal-models/native.md SECTION` (its number or title).

- Bayesian project-model execution
- Julia fixed effects and IV
- Model averaging
  - Choice of procedure and model space
  - Prior distributions
  - Model-space computation
  - Bayesian inference and prediction
  - Extensions of Bayesian model averaging
  - Frequentist averaging and forecast combinations
  - Software and sensitivity of model weights
<!-- END GENERATED CONTENTS -->

## Bayesian project-model execution

Use for Bayesian project models (PyMC, CausalPy, Stan engines) and Julia fixed effects and IV.

`bayesian_model` uses the same causal `run` command with `inference={"type":"posterior","credible_level":0.95}`. Required options are `engine`, `model_file`, `builder`, `posterior_output`, `var_names` and `sampling`. The selector sets the package environment to `engine`:

| Engine | Official package versions | Native posterior |
| --- | --- | --- |
| `pymc` | PyMC 6.4.0, ArviZ 1.3.0, arviz-stats 1.3.3 | `xarray.DataTree` |
| `causalpy` | CausalPy 0.9.0, PyMC 5.28.5, ArviZ 0.23.4, pymc-extras 0.10.0, PyTensor 2.38.3, PreliZ 0.25.0 | `arviz.InferenceData` |
- Both environments use the selected NumPy/pandas inputs, SciPy 1.18.1, xarray 2026.9.0, h5netcdf 1.8.2 and h5py 3.16.0.
- The CausalPy closure also pins better-optimize 0.5.1, arviz-stats 1.3.3 and scikit-learn 1.7.2.
- CausalPy 0.9.0's official `fit` calls `InferenceData.extend`; its package requires `pymc<6`, `arviz<1.0` and `pytensor<3`.
- The runner enforces these API families before executing the project builder.
- Register each selected interpreter and its package closure to the existing research stage.

- The existing Python `model_file` defines `builder(data, specification)`.
- For `engine="pymc"`, it returns the adopted `pm.Model` with its likelihood, priors, coordinates and economic quantities.
- For `engine="causalpy"`, it returns a fitted official `PyMCModel` or a Bayesian `BaseExperiment`.
- A model such as `causalpy.pymc_models.LinearRegression` executes its official `fit(X, y, coords)`; an experiment constructor executes its own fit.
- Associate `specification["options"]["sampling"]` with the model's `sample_kwargs`.
- The wrapper loads the model's native `idata`.
- The builder owns transformations, priors, named economic quantities and observation mapping; for marginal-likelihood comparisons apply the [model-averaging prior distributions](#prior-distributions) (Steel 2020, p. 659–661).
- For a policy decision, elicit the decision maker's prior beliefs about the magnitude of the effect and specify the prior mean and dispersion; when earlier experiments are available, use their estimates and sampling variances to fit an empirical Bayes prior for the effect of the new intervention (Imbens 2021, pp. 164–165).
- `pm.compute_deterministics` can calculate requested parameter transformations from the existing posterior.
- Input IDs and the native observed-data coordinates remain attached.

- `sampling` declares integer `draws`, `tune`, `chains` and `random_seed`, with at least two chains and four retained draws per chain.
- Other arguments go to the selected official `pm.sample`; the project chooses its actual inference budget.
- Optional `prior_predictive` and `posterior_predictive` objects execute the corresponding official PyMC function with the declared arguments.
- PyMC 5.28.5 and 6.4.0 prior prediction use `draws`.
- The CausalPy fit retains its native prior and posterior predictive groups; explicit predictive options replace the corresponding groups with their requested draws.
- These updates preserve the fitted `observed_data` and `constant_data`.
- The result records actual call order, effective seeds and groups.
- `model_dependencies` lists model helpers or inputs whose content hashes belong to the saved calculation.

- ArviZ receives the selected `var_names`, `round_to="none"` and `kind="all"`.
- ArviZ 1 uses `ci_prob=credible_level` and `ci_kind="hdi"`; ArviZ 0.23.4 uses `hdi_prob=credible_level`.
- The result saves native posterior means, posterior SDs, HDI endpoints, bulk/tail ESS, rank R-hat, Monte Carlo errors and sampler divergence counts.
- Optional `diagnostics` declares `r_hat_max`, `ess_bulk_min`, `ess_tail_min` and `divergences_max`; each saved criterion contains its actual value, threshold and outcome.
- A threshold applies to every selected posterior quantity; an undefined diagnostic fails that adopted criterion.
- A failed criterion retains the complete posterior that failed the criterion at the unique sibling path returned in the error and preserves the preceding accepted `posterior_output`.
- `definitions.parameter_units` maps exact posterior-summary term labels to their units; other terms use `spec.unit`.

- `observation_coord` names the coordinate that indexes the native `observed_data` outcome.
- Its unique values must match canonical input IDs; the common result then retains actual fitted membership and can satisfy a required shared sample.
- Model-specific aggregation keeps its native observation map.

- `posterior_output` is a `.nc` or `.netcdf` path relative to the specification.
- The native `DataTree.to_netcdf` or `InferenceData.to_netcdf` with `h5netcdf` and `h5py` writes the full posterior, sampler statistics and generated predictive groups to a temporary sibling, followed by atomic replacement.
- The common JSON identifies the native format and stores its path, SHA-256, group/dimension map, summaries and actual producer/model/dependency versions.
- Figures and prose consume those saved posterior quantities.
- Posterior SDs and HDIs retain their Bayesian definitions.

For a decision based on a posterior distribution, the Bernstein–von Mises approximation in a regular model gives posterior intervals approximately equal to confidence intervals. For models with weak instruments or unit roots, examine the adequacy of the approximation using the model's own identification conditions and asymptotic distribution and calculate the posterior for the decision (Imbens 2021, p. 164).

Official APIs: [PyMC sampling](https://www.pymc.io/projects/docs/en/stable/api/generated/pymc.sample.html), [PyMC 5.28.5](https://pypi.org/project/pymc/5.28.5/), [PyMC posterior transformations](https://www.pymc.io/projects/docs/en/stable/api/generated/pymc.compute_deterministics.html), [ArviZ 1 summary](https://arviz-stats.readthedocs.io/en/stable/api/generated/arviz_stats.summary.html), [ArviZ 0.23.4 summary](https://github.com/arviz-devs/arviz/blob/v0.23.4/arviz/stats/stats.py), [InferenceData storage](https://github.com/arviz-devs/arviz/blob/v0.23.4/arviz/data/inference_data.py), [CausalPy 0.9.0 metadata](https://pypi.org/project/causalpy/0.9.0/), [CausalPy model implementation](https://github.com/pymc-labs/CausalPy/blob/v0.9.0/causalpy/pymc_models.py), [pymc-extras 0.10.0](https://pypi.org/project/pymc-extras/0.10.0/), and [DataTree NetCDF](https://docs.xarray.dev/en/stable/generated/xarray.DataTree.to_netcdf.html).

- An adopted Stan, NumPyro or Turing model uses the same `design="bayesian_model"` selector with its selected `options.engine` and the [official project-script stage](../../../econ-data/references/implementation-calls.md#official-project-scripts).
- The [Bayesian implementation selection](../../../econ-data/references/implementation-engines.md#bayesian-project-implementations) owns those native calls and installation conditions.
- An adopted PyMC model retains this runner's existing interface; a project-specific posterior decision or predictive comparison can consume its saved native posterior through the same stage/result dependencies.

## Julia fixed effects and IV

- `fixed_effects_julia` calls official `FixedEffectModels.reg` on the canonical CSV, Parquet or Arrow table through the shared reader.
- `regressors`, `endogenous` and `instruments` retain the adopted linear/IV formula; `options.fixed_effects` lists the absorbed groups, and uses an empty list for the unabsorbed model.
- Select `inference.type="robust"`, `"homoskedastic"` or `"cluster"` with one `cluster` or a `clusters` list.
- Native `Vcov` supplies the covariance and its residual-degree-of-freedom reference.
- Weights require `options.weights` and `weights_type="analytic"`.

- The entry fixes CPU Float64 and supplies `tol`, `maxiter`, `drop_singletons` and `confidence_level` to the native operations.
- It requires convergence and positive residual degrees of freedom and retains official `esample`, omitted IDs, dropped terms, cluster counts and the Kleibergen–Paap `f_statistic`.
- The existing `iv_ar_robust` owns effective F and weak-IV-robust confidence sets.
- Selection of Julia preserves the existing identification and inference contract.

- The research stage's Julia companion supplies the executable and complete `probe_argv` prefix to this entry through `ERS_JULIA_ARGV`.
- The actual fit uses that same prefix, with its `--project` and startup options, with the stage's `JULIA_PROJECT`, `JULIA_DEPOT_PATH` and `JULIA_LOAD_PATH`.
- Bind Project.toml, Manifest.toml and the package closure in that runtime.
- An explicit `options.julia` must resolve to the companion's executable.
- Standalone calls use `options.julia` or `julia` with `--startup-file=no`.
- The result retains the effective Julia prefix and actual active project.

- Optional `native_output` retains the fitted object using Julia Serialization with its runtime version, table hash and fitted IDs.
- The default embeds that same fit as base64 for compatibility with the existing saved-model convention.
- Named coefficients, full covariance, `p_value`, intervals and display rows are exported from this fit. These statistics go to the exhibits and the saved result, while the text states estimates and magnitudes.
- Later use reuses the saved object and these quantities.

Sources: [FixedEffectModels.jl 2.2.0 reg](https://github.com/FixedEffects/FixedEffectModels.jl/blob/d2ed2c727072af20a79767bc66f4b5a562e2ad98/src/fit.jl) and [fitted model and StatsAPI methods](https://github.com/FixedEffects/FixedEffectModels.jl/blob/d2ed2c727072af20a79767bc66f4b5a562e2ad98/src/FixedEffectModel.jl). Use the existing [language and engine selection](../../../econ-data/references/implementation-engines.md#estimator-engine-and-algorithm-selection) for NPDemand's specialized shape-constrained demand model and its Julia research stage.

## Model averaging

Apply this procedure when the investigation concerns several plausible models; implement the corresponding model-space calculation through the research's selected package or project procedure.

### Choice of procedure and model space

- Relate model selection and model averaging to the loss function: average quantities with the same interpretation across models, such as predictions and policy consequences; select a model when the object is the true model in an M-closed setting or one model receives virtually all the support (Steel 2020, p. 648–650, 708).
- Bayesian model averaging (BMA) supplies finite-sample posterior distributions, model probabilities and inclusion probabilities, and is particularly useful with very large model spaces; frequentist model averaging (FMA) chooses weights for sampling-theoretic optimality under the loss pertinent to the investigation (Steel 2020, p. 645–647, 708).
- Form the model space from the theories, empirical specifications and assumptions about heterogeneity at stake; combine possible functional forms with the subsets of doubtful covariates, keeping core covariates in each model. For a continuous model index integrate over the space (Steel 2020, p. 651–654).
- In an M-closed problem the data-generating model belongs to the space; in an M-open problem use the candidate models as proxies for the data-generating process and consider mixture elaboration to approximate distributions outside the class (Steel 2020, p. 654).
- In normal linear regression center regressors, use a common intercept and scale, and consider the 2^k subsets of k doubtful regressors. Require full rank of the regressors and intercept; for k≥n assign zero probability to subsets of size k_j≥n, retaining full-rank models or adopting generalized g-priors (Steel 2020, p. 654–655).
- For single-model selection, AIC serves prediction, particularly with an infinite-dimensional true model, while BIC gives consistent selection with a finite-dimensional true model in the space. Select the highest posterior probability model for identification of the model, or for squared-error prediction under orthogonality or the applicable nested correlated designs and priors, the median probability model of variables with inclusion probability at least 1/2 (Steel 2020, p. 656–658).

### Prior distributions

- For BMA specify the model probabilities and the parameter priors before analysis; normalize priors for model-specific parameters to determine the relative scales of marginal likelihoods. Use an improper prior for a common parameter when its arbitrary constant is the same in all models and cancels from the posterior odds (Steel 2020, p. 650–651, 659–661).
- In the centered normal linear model use p(intercept,σ)∝1/σ and Zellner's g-prior N(0,σ²g(Z_j′Z_j)⁻¹) on coefficients of active regressors, g>0, with a point mass at zero on coefficients of inactive regressors (Steel 2020, p. 661–662).
- Fixed choices are unit information g=n, risk inflation g=k², and the benchmark g=max(n,k²); give g a hyperprior to average over shrinkage values (Steel 2020, p. 662–663).
- Use block mixtures of g-priors for groups of regressors requiring group-specific shrinkage; use separate groups in rank-deficient ANOVA designs; stochastic search variable selection (SSVS) assigns small prior variances to inactive regressors and larger ones to active regressors (Steel 2020, p. 663).
- For independent inclusion with w=m/k, assign P(M_j)=w^k_j(1−w)^(k−k_j); w=1/2 gives equal model probabilities, and the prior mean size is m. Use w∼Beta(1,(k−m)/m) to elicit the prior mean m. Beta(1,1) gives m=k/2 and multiplicity adjustment; elicit m from the application (Steel 2020, p. 663–665).
- Dilute the prior mass on collections of similar models, such as alternative proxies for the same theory; impose strong heredity for interactions requiring both main effects, weak heredity for those requiring either. A Poisson model-size prior or model probabilities proportional to exp(−c k_j), c>0, also penalize complexity (Steel 2020, p. 665–666).
- Scale mixtures are Zellner–Siow g∼inverse-gamma(1/2,n/2), hyper-g p(g)=(a−2)(1+g)^(−a/2)/2 with 2<a≤4, and the benchmark g/(1+g)∼Beta(b,c) with c=0.01 and b=c max(n,k²). The robust prior truncates to g>(n+1)/(k_j+1)−1, forcing large g when n far exceeds typical k_j; consider the Maruyama–George choice b+c=(n−k_j−1)/2, c<1/2 (Steel 2020, p. 666–667).
- Local empirical Bayes maximizes each marginal likelihood over g; global empirical Bayes maximizes the model-averaged marginal likelihood over common g and w. Prefer fully Bayesian inference, especially for w, since empirical Bayes can assign probability one to the full or null model, and can select the full GLM under null-generated data with local empirical Bayes (Steel 2020, p. 667–668).
- For model-selection consistency at fixed k choose unit information or benchmark g, Zellner–Siow, hyper-g/n or benchmark beta priors in place of fixed RIC, ordinary hyper-g or local/global empirical Bayes; for k=O(n^b), unit information, Zellner–Siow and intrinsic priors yield consistency for 0≤b<1/2 with uniform model probabilities and 0≤b≤1 with Beta(1,1) on w under the respective regularity conditions. For sparse truth penalize complexity for optimal contraction and consider nonlocal priors for stronger shrinkage of spurious coefficients (Steel 2020, p. 668–670).
- Very large fixed g favors the null (Bartlett's paradox); for the information paradox as R_j²→1 use empirical Bayes or a hyperprior satisfying ∫(1+g)^((n−k_j−1)/2)p(g)dg=∞ for each k_j≤k, such as Zellner–Siow, hyper-g or benchmark beta under their applicable conditions (Steel 2020, p. 670).
- Check prior beliefs using interpretable parameters and prior predictive quantities; examine consistency, measurement and group invariance, predictive matching, frequentist performance and benchmark properties (Steel 2020, p. 660–661).

### Model-space computation

- Enumerate the models when feasible; for large spaces explore by MCMC, Occam's window for dominated models, or leaps and bounds for best subsets, checking posterior mass covered by restricted searches (Steel 2020, p. 672–674).
- Use model-space random-walk Metropolis (MC³) with analytical marginal likelihoods, joint-space SSVS Gibbs sampling for nonconjugate priors with intractable marginal likelihoods, and adaptive MCMC or evolutionary Monte Carlo for correlated predictors; Bayesian adaptive sampling (BAS) samples distinct models by design (Steel 2020, p. 673).
- Prefer posterior MCMC visit frequencies for model probabilities; SSVS with nonconjugate priors uses frequencies, while BAS with distinct draws and restricted searches use analytical probabilities renormalized over explored models. Where both estimates are available, calculate their correlation as a convergence diagnostic (Steel 2020, p. 674).
- In sparse model spaces mix addition, deletion and swap proposals with equal probabilities for move types, and consider blocks of several variables with binomial block size adapted to a target acceptance probability (Steel 2020, p. 674–675).
- For intractable model-space MCMC approximate marginal likelihoods cheaply or estimate them model by model with Chib's method or bridge sampling; use the Savage–Dickey ratio in nested models satisfying its prior conditions (Steel 2020, p. 675).
- For regular likelihoods use BIC as an approximation to −2 log marginal likelihood up to model-independent constants, corresponding to unit-information g=n; AIC weights imply a different prior. BACE uses classical regression estimates, BAMLE extends the approach to panel likelihood and BIC-weighted 2SLS addresses endogenous regressors (Steel 2020, p. 680–681).

### Bayesian inference and prediction

- For a common quantity Δ, mix p(Δ|y,M_j) with weights P(M_j|y); for prediction calculate the posterior predictive density within each model and mix the model-specific predictive distributions with the same probabilities (Steel 2020, p. 650–651).
- In centered normal linear regression the marginal likelihood at fixed g is proportional to (1+g)^((n−1−k_j)/2)[1+g(1−R_j²)]^(−(n−1)/2); the model-specific Student t posterior and predictive distribution have n−1 degrees of freedom, coefficient mean g/(1+g) times OLS for n>2 and finite covariance for n>3. For random g integrate the marginal likelihood against p(g), using quadrature, Laplace approximation or a Gibbs update for g as appropriate (Steel 2020, p. 662, 667).
- Use the mixture mean for squared-error loss and posterior probability intervals from the full mixture; under the prior predictive mixture these estimates minimize prior-weighted MSE and intervals of posterior probability α have average coverage at least α (Steel 2020, p. 647, 671–672).
- Evaluate model-averaged and single-model predictions on the same held-out observations using proper scores for calibration and sharpness, LPS=−log p(y) or CRPS=∫(F(z)−1{z≥y})²dz, with CRPS less sensitive to outliers. Evaluate point predictions by mean squared or absolute forecast error (Steel 2020, p. 670–671).

### Extensions of Bayesian model averaging

- For GLMs (binomial, Poisson, multinomial or gamma) extend the g-prior using covariance gc(Z_j′WZ_j)⁻¹, with c the scale and W the likelihood weight matrix; use Laplace approximations for Bayes factors and consider Zellner–Siow, hyper-g/n or benchmark beta mixing priors for their consistency properties (Steel 2020, p. 683).
- For probit use a normal coefficient prior with data augmentation; when parameter dimensions vary and marginal likelihoods are intractable use reversible-jump Metropolis–Hastings (Steel 2020, p. 683–684).
- For nonlinear covariate effects use fractional polynomials with hyper-g and an Occam's-window-adapted sampler, or spline smooths with hyper-g under the iteratively weighted least-squares approximation to the likelihood (Steel 2020, p. 684).
- Prescreen potential outliers and average over subsets of regressors and outlier indicators with variance inflation; alternatively model errors by Student t, location-scale mixtures or transformations such as Box–Cox. Recalculate the model weights under the adopted error distribution (Steel 2020, p. 684–685).
- For dynamic model averaging use a state-space model with forgetting factors for state covariance and model probabilities, approximated by Kalman filtering; average predictions at each date or select the highest probability model for dynamic model selection. Consider dynamic Occam's window for large spaces and structural breaks where relevant (Steel 2020, p. 685–686).
- For deterministic forecast ensembles generated from alternative initial conditions or physical assumptions, associate a predictive density with each member and estimate the calibration weights by maximum likelihood using EM (Steel 2020, p. 686).
- For competing sets of endogenous and exogenous regressors average model-specific 2SLS estimates (equivalent to LIML for just-identified models); when instruments also vary, average first-stage regressions and use averaged fitted endogenous regressors in second-stage BMA with BIC weights in both stages. Alternatives are simulated tempering or IVBMA with conditional Bayes factors, joint normal errors and conditionally conjugate priors (Steel 2020, p. 686–687).
- For panels with strictly exogenous regressors or dynamic likelihoods use a unit-information g-prior, with separate within and between effects; for short-T endogenous panels use the GMM approximation (LIBMA), or BIC weights for dynamic fixed-effects likelihood with weak exogeneity. Reversible-jump MCMC can average over instrument and exogeneity restrictions (Steel 2020, p. 687–688).
- For spatial autoregression define spatial weights with zero diagonal and unit row sums and average over spatial specifications; eigenvector filtering and SSVS can reduce computations, and Gaussian process regression offers a nonparametric approach (Steel 2020, p. 688).
- For duration models with proportional hazards use BIC-based averaging, permitting time-dependent covariates; logistic likelihood with g-prior and Laplace approximation is another route. For discrete-time competing risks use multinomial logit with hyper-g/n (Steel 2020, p. 688–689).

### Frequentist averaging and forecast combinations

- Information criterion weights are ω_j=exp(−I_j/2)/Σ_i exp(−I_i/2); choose AIC corrected for small samples when n/k<40 and consider focused information criteria for the specific parameter of interest (Steel 2020, p. 689–690).
- For ordered nested full-rank regressions with K≤n candidate models use Mallows model averaging (MMA) minimizing Cp; for heteroskedastic or nonnested candidates use jackknife model averaging (JMA) minimizing leave-one-out squared error, or for heteroskedasticity average GLS with estimated error variances and Cp-like risk. Plug-in weights minimize estimated asymptotic MSE (Steel 2020, p. 690).
- For GLMs and generalized linear mixed models choose weights by estimated Kullback–Leibler loss plus a penalty; partial-linear regression uses kernel fits and squared prediction loss, varying coefficients can use Mallows weights, and fully nonparametric models can average over kernels, bandwidths and local polynomial orders (Steel 2020, p. 690–691).
- Weighted average least squares (WALS) separates core and auxiliary regressors by a semiorthogonal transformation and combines constrained least squares fits using admissible risk-based weights, preferably Bayesian weights with robust reflected generalized gamma priors. Hierarchical WALS separates concepts from measurements and GLM WALS combines one-step maximum likelihood estimates; the output comprises averaged covariate effects; posterior inclusion probabilities belong to BMA (Steel 2020, p. 691–692).
- For large model spaces reduce computations by screening models (inference then conditions on the screening), using semiorthogonal transformation to reduce 2^k calculations to order k, or keeping a subset of regressors in every model (Steel 2020, p. 693).
- Compare estimated point forecast combinations with the equal-weight average and individual forecasts over common evaluation periods; when optimal weights are close to equal, estimation error can give equal weights lower MSFE. Consider time-varying weights (Steel 2020, p. 693–694).
- Combine densities by a weighted linear pool and choose weights by minimizing Kullback–Leibler distance, equivalently optimizing the realized log predictive score; consider weights depending on the forecast variable, e.g. piecewise linear with known thresholds. Evaluate the entire pool, since individual weights and individual forecast scores give different information about contributions to the pool (Steel 2020, p. 694).
- For stochastic frontiers average over inefficiency distributions and covariates in the frontier or variance equations; choose FMA for nested inefficiency structures or J-fold cross-validation weights for nonnested distributions (Steel 2020, p. 703–704).
- For FMA intervals account for the nonstandard limit distribution induced by estimated weights under local misspecification, using Hjort–Claeskens or Liu inference. For linear combinations of regression coefficients the Hjort–Claeskens interval is asymptotically equivalent to the full-model interval (Steel 2020, p. 690, 692–693).

### Software and sensitivity of model weights

- For normal linear BMA consider BAS with visit frequencies when memory permits, BayesVarSel for smaller samples under memory constraints and BMS for larger samples; these comparisons cover model spaces up to about k=100. For GLMs consider BAS, for endogenous regressors ivbma, for additive models glmBfp or hypergsplines, for dynamic averaging eDMA, and for information-criterion FMA MuMIn or AICcmodavg; use the MMA/JMA or WALS implementations for their own criteria (Steel 2020, p. 706–707).
- Under weak data let g adapt through a hyperprior and use economically warranted core regressors; compare posterior inclusion probabilities across data vintages for a common sample and record posterior and benchmark g (Steel 2020, p. 676–678, 708).
- For models of equal fit plot prior and posterior odds across model sizes and values of g, w and m; decompose the log odds into a model-space complexity penalty, marginal-likelihood complexity penalty and penalty for poor fit, checking whether fixed g and w offset each other (Steel 2020, p. 664–665, 675–677, 681–682).
- Record marginal inclusion probabilities and joint probabilities for correlated regressors, whose collinearity can make the posterior multimodal; Ley–Steel jointness divides joint inclusion by exactly-one inclusion (values above one denote jointness, below one disjointness), and Doppelhofer–Weeks uses log inclusion odds ratios given inclusion or exclusion of the other regressor. Choose interpretable, calibrated measures attaining their maximum at always-joint inclusion and defined whenever either inclusion probability is positive; latent class clustering can summarize model profiles (Steel 2020, p. 678–680).
- Map model probabilities, parameter priors and sampling distributions with joint variation in fixed and hierarchical g and w to the principal estimates and policy quantities; favor hierarchical priors with an elicited mean model size. When weak data yield small g and undesirably large models, center the model-space prior on smaller models (Steel 2020, p. 681–682, 708–709).
