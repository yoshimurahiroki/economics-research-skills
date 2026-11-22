# Initialize a research project

1. Create `AGENTS.md` pointing to the adopted ERS installation and its research entry instructions.
2. Create `work/`, `data/raw/`, `data/intermediate/`, `data/analysis/`, `code/`, `outputs/tables/`, `outputs/figures/`, `paper/` and `slides/`.
3. Copy [WORKSHEET](../../../runtime/WORKSHEET.md) into `work/<topic>.md`. Record the decision maker, research question and data source in this first worksheet.
4. Create a `Makefile` with `data`, `analysis`, `paper` and `slides` targets. Prepare `data/intermediate/` and `data/analysis/` from `data/raw/`, run estimation on `data/analysis/` and save results in `outputs/`. Build documents from those saved results.
