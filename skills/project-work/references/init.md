# Initialize a research project

`ERS` below is the adopted ERS installation. The first run is one command whose output confirms that the project works.

1. Create `AGENTS.md` pointing to `ERS` and its research entry instructions.
2. Create the folders. Both kinds use `work/`, `code/`, `outputs/tables/`, `paper/` and `slides/`. An empirical project adds `data/raw/`, `data/intermediate/`, `data/analysis/`, `outputs/figures/` and `outputs/qa/`.
3. Copy [WORKSHEET](../../../runtime/WORKSHEET.md) into `work/<topic>.md`. Record the decision maker and the research question; an empirical project adds the data source.
4. Run the first command for the project kind.
   - Theory: copy `ERS/skills/econ-design/templates/simulate_model.py` to `code/model.py`, replace its four marked blocks with the case's parameters, rungs and decision, and run `python3 code/model.py outputs/tables/model.json`. The run exits 0 and prints each rung with `checks_ok: true` and the rung where `stopped_at` ends the ladder; the full result is in `outputs/tables/model.json`.
   - Empirical: save the received table in `data/raw/`, copy `ERS/skills/econ-data/templates/data_audit.py` to `code/audit.py`, set `READ`, `KEY` and `CODEBOOK` for the table, and run `python3 code/audit.py data/raw/<file> outputs/qa/<file>_audit.json`. The report ends with `status` PASS, or FLAG with the values to review; `key.rows_in_duplicate_keys` is 0 when the key identifies one observation per row.
5. Create a `Makefile` with `data`, `analysis`, `paper` and `slides` targets. Prepare `data/intermediate/` and `data/analysis/` from `data/raw/`, run estimation on `data/analysis/` and save results in `outputs/`. Build documents from those saved results. A theory project's `analysis` target runs `code/model.py`.
