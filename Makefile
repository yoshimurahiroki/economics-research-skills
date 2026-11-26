# Explicit project operations.
.PHONY: check curate export slop-update status exemplars help prepare-pixi sync lexicon-deps setup-extensions register-kernels format clean r-install r-plan build-paper build-slides quarto-html qmd-pdf slides-pdf quarto-pdf quarto-reveal

PIXI ?= pixi
PIXI_RUN = $(PIXI) run --locked
PIXI_PYTHON = $(PIXI_RUN) python
# Supply an existing Pixi manifest when checking an isolated checkout.
export CHECK_PIXI_MANIFEST
export CHECK_NLTK_DATA
CHECK_RUN = $(if $(CHECK_PIXI_MANIFEST),$(PIXI_RUN) --manifest-path "$$CHECK_PIXI_MANIFEST" --executable bash -c 'cd -- "$$1" && shift && exec "$$@"' bash "$(CURDIR)",$(PIXI_RUN))
CHECK_PYTHON = $(CHECK_RUN) $(if $(CHECK_NLTK_DATA),env NLTK_DATA="$$CHECK_NLTK_DATA") python
CHECK_RESULT = .cache/make-check/result
export R_BUILD_MAKEVARS := $(if $(filter undefined,$(origin R_MAKEVARS_USER)),$(CURDIR)/scripts/r-makevars,$(value R_MAKEVARS_USER))
unexport R_MAKEVARS_USER
FILE ?=
# Keep user paths out of recipe text and prevent Make from expanding them again
# while exporting its original command-line variables to child processes.
export FORMAT_FILE := $(value FILE)
unexport FILE
FORMAT_FILE_INPUT = test -f "$$FORMAT_FILE" || { printf '%s\n' 'Specify FILE=path to an existing file' >&2; exit 2; }; case "$$FORMAT_FILE" in /*) ;; *) FORMAT_FILE="./$$FORMAT_FILE" ;; esac
QMD ?=
export QUARTO_DOCUMENT := $(value QMD)
unexport QMD
QUARTO_INPUT = case "$$QUARTO_DOCUMENT" in /*|./*|../*) ;; *) QUARTO_DOCUMENT="./$$QUARTO_DOCUMENT" ;; esac
PAPER ?= tex/paper/ecta_template.tex
SLIDES ?= tex/slides/main.tex
export LATEX_PAPER := $(value PAPER)
export LATEX_SLIDES := $(value SLIDES)
unexport PAPER SLIDES
export TEXINPUTS := $(CURDIR)/tex/paper:$(TEXINPUTS)
export BSTINPUTS := $(CURDIR)/tex/paper:$(BSTINPUTS)

help:
	@echo "Run these targets from the repository root."
	@echo "Verification and delivery"
	@echo "check: generated entries, hook tests, JSON parsing and slop calibration"
	@echo "check also runs the academic literature, revision and manuscript unittest suite."
	@echo "Isolated check: set CHECK_PIXI_MANIFEST to the existing pyproject.toml and CHECK_NLTK_DATA to a shared model cache."
	@echo "Deno comes from the active Pixi environment. Set CHECK_DENO to select its executable."
	@echo "export: regenerate and check the source distribution"
	@echo "slop-update: update and check the slop policy and regenerate the manifest"
	@echo "status: Git status, five recent commits and the last check result"
	@echo "Environment and exemplar library"
	@echo "exemplars: restore the library and link its assets (ERS_EXEMPLARS_SOURCE and ERS_EXEMPLARS select the source and database)"
	@echo "prepare-pixi / sync: create the Pixi directory / install locked dependencies"
	@echo "setup-extensions / register-kernels: configure the editor / register notebook kernels"
	@echo "lexicon-deps: cache the English POS model used by harness/slopmine.py"
	@echo "r-install / r-plan: install R packages / show the installation plan"
	@echo "Documents and source files"
	@echo "build-paper PAPER=path / build-slides SLIDES=path: build a LaTeX PDF"
	@echo "quarto-html / qmd-pdf (quarto-pdf) / slides-pdf / quarto-reveal QMD=path: render a Quarto document"
	@echo "format FILE=path: format the named source file"
	@echo "clean: remove local Quarto and LaTeX build files"
	@echo "Project packages: see Standalone Project snapshots in docs/ai/integration.md."

exemplars:
	@set -eu; \
	source="$${ERS_EXEMPLARS_SOURCE:-private-config/exemplars}"; \
	database="$$( $(PIXI_PYTHON) -c 'import sys; sys.path.insert(0, "skills/econ-writing/scripts"); from exemplars import project_library_path; print(project_library_path())' )"; \
	assets="$$( $(PIXI_PYTHON) -c 'from pathlib import Path; import sys; sys.path.insert(0, "skills/econ-writing/scripts"); from exemplars import asset_path; print(asset_path(Path(sys.argv[1])))' "$$database" )"; \
	test -d "$$source/library.assets" || { printf 'Missing exemplar assets: %s/library.assets. Set ERS_EXEMPLARS_SOURCE to the private archive directory.\n' "$$source" >&2; exit 1; }; \
	test ! -e "$$assets" || test -L "$$assets" || { printf 'Exemplar assets already exist: %s\n' "$$assets" >&2; exit 1; }; \
	if test -f "$$database"; then status=Reused; else \
		test -f "$$source/library.sqlite.parts/manifest.json" || { printf 'Missing exemplar manifest: %s/library.sqlite.parts/manifest.json. Set ERS_EXEMPLARS_SOURCE to the private archive directory.\n' "$$source" >&2; exit 1; }; \
		$(PIXI_PYTHON) "$$source/archive.py" restore "$$source/library.sqlite.parts" "$$database"; status=Restored; \
	fi; \
	ln -sfnT "$$(realpath -- "$$source/library.assets")" "$$assets"; \
	printf '%s exemplar library: %s\n' "$$status" "$$database"

prepare-pixi:
	mkdir -p .pixi

sync: prepare-pixi
	$(PIXI) install --locked
lexicon-deps:
	$(PIXI_PYTHON) -c "import os, nltk; nltk.download('averaged_perceptron_tagger_eng', download_dir=os.environ.get('NLTK_DATA', '.cache/nltk_data'), quiet=True, raise_on_error=True)"
setup-extensions:
	bash scripts/setup_extensions.sh --sync
register-kernels:
	bash .devcontainer/register-kernels.sh

format:
	@$(FORMAT_FILE_INPUT); $(PIXI_RUN) ruff format -- "$$FORMAT_FILE"
r-install: RV_ACTION = sync
r-plan: RV_ACTION = plan
r-install: prepare-pixi
r-install r-plan:
	$(PIXI_RUN) bash -c ' \
		set -euo pipefail; \
		export PKG_CONFIG="$$CONDA_PREFIX/bin/pkg-config"; \
		export PKG_CONFIG_PATH="$$CONDA_PREFIX/lib/pkgconfig:$$CONDA_PREFIX/share/pkgconfig:$${PKG_CONFIG_PATH:-}"; \
		export LIBRARY_PATH="$$CONDA_PREFIX/lib:$${LIBRARY_PATH:-}"; \
		export LD_LIBRARY_PATH="$$CONDA_PREFIX/lib:$${LD_LIBRARY_PATH:-}"; \
		export R_MAKEVARS_USER="$$R_BUILD_MAKEVARS"; \
		export XML_CONFIG="$$CONDA_PREFIX/bin/xml2-config"; \
		export NANONEXT_LIBS=1; \
		unset NANONEXT_TLS CMAKE_PREFIX_PATH JAVA_HOME; \
		if [ "$(RV_ACTION)" = sync ]; then \
			if pgrep -u "$$(id -u)" -x rv >/dev/null; then \
				echo "Another rv process is running." >&2; exit 1; \
			fi; \
		fi; \
		rv $(RV_ACTION) \
	'

build-paper:
	$(PIXI_PYTHON) scripts/build_latex.py -- "$$LATEX_PAPER"
build-slides:
	$(PIXI_PYTHON) scripts/build_latex.py -- "$$LATEX_SLIDES"
quarto-html: override QUARTO_FORMAT = html
qmd-pdf: override QUARTO_FORMAT = pdf
slides-pdf: override QUARTO_FORMAT = beamer
quarto-reveal: override QUARTO_FORMAT = revealjs
quarto-html qmd-pdf slides-pdf quarto-reveal:
	@test -n "$$QUARTO_DOCUMENT" || { echo "Specify QMD=path" >&2; exit 2; }; $(QUARTO_INPUT); $(PIXI_RUN) quarto render "$$QUARTO_DOCUMENT" --to $(QUARTO_FORMAT)
quarto-pdf: qmd-pdf

clean:
	rm -rf -- .ruff_cache _site _book .quarto
	find tex -type f \( -name '*.aux' -o -name '*.blg' -o -name '*.log' -o -name '*.out' -o -name '*.toc' -o -name '*.synctex.gz' -o -name '*.run.xml' -o -name '*.fdb_latexmk' -o -name '*.fls' \) -delete

export:
	$(PIXI_PYTHON) scripts/export_project.py --generate-entries
	$(PIXI_PYTHON) scripts/export_project.py --check

slop-update:
	$(PIXI_PYTHON) harness/slopmine.py update
	$(PIXI_PYTHON) scripts/export_project.py --generate-manifest
	$(PIXI_PYTHON) harness/slopmine.py check

status:
	git status --short --branch
	git --no-pager log -5 --oneline
	@if [ -f "$(CHECK_RESULT)" ]; then cat "$(CHECK_RESULT)"; fi

export CURATION_PROJECT := $(if $(filter undefined,$(origin PROJECT)),$(CURDIR),$(value PROJECT))
unexport PROJECT

curate:
	$(PIXI_PYTHON) harness/research_curation.py curate --root "$$CURATION_PROJECT"

check: PIXI_PYTHON = $(CHECK_PYTHON)
check: export CHECK_PY = $(CHECK_PYTHON)
check: SHELL := ./harness/promotion.py
check:
	@set -eu; mkdir -p "$(dir $(CHECK_RESULT))"; CHECK_RUN=$$(date +%s%N); export CHECK_RUN; \
	result_file=$$(mktemp "$(CHECK_RESULT).XXXXXX"); trap 'rm -f -- "$$result_file"' EXIT; \
	if python3 scripts/export_project.py --generate-entries >/dev/null && python3 scripts/export_project.py --generate-manifest >/dev/null \
	  && python3 harness/check_cache.py warm \
	  && { python3 harness/check_cache.py hit-all || { true \
	  && { python3 harness/check_cache.py hit export || { $(PIXI_PYTHON) scripts/export_project.py --check && python3 harness/check_cache.py save export; }; } \
	  && { python3 harness/check_cache.py hit hook-tests || { env -u ERS_HARNESS_ROLE $(PIXI_PYTHON) -I -c 'import sys,runpy; sys.path.insert(0,"."); runpy.run_path("hooks/test_check.py", run_name="__main__")' && python3 harness/check_cache.py save hook-tests; }; } \
	  && { python3 harness/check_cache.py hit conduct-tests || { env -u ERS_HARNESS_ROLE $(PIXI_PYTHON) -I hooks/test_conduct.py && python3 harness/check_cache.py save conduct-tests; }; } \
	  && { python3 harness/check_cache.py hit academic-tests || { $(PIXI_PYTHON) -m unittest discover -s harness/tests -p 'test_*.py' && python3 harness/check_cache.py save academic-tests; }; } \
	  && { python3 harness/check_cache.py hit explore || { $(PIXI_PYTHON) harness/research_task.py explore --check && python3 harness/check_cache.py save explore; }; } \
	  && { python3 harness/check_cache.py hit board || { $(PIXI_PYTHON) harness/project_board.py check && python3 harness/check_cache.py save board; }; } \
	  && { python3 harness/check_cache.py hit json || { $(PIXI_PYTHON) -c 'import json; from pathlib import Path; [json.loads(path.read_text()) for directory in ("registry", "quality") for path in sorted(Path(directory).glob("*.json"))]' && python3 harness/check_cache.py save json; }; } \
	  && { python3 harness/check_cache.py hit regulated-prose || { $(PIXI_PYTHON) harness/regulated_prose.py --check && python3 harness/check_cache.py save regulated-prose; }; } \
	  && { python3 harness/check_cache.py hit japanese || { python3 harness/japanese_check.py && python3 harness/check_cache.py save japanese; }; } \
	  && { python3 harness/check_cache.py hit claim-record || { $(PIXI_PYTHON) harness/check_claim_record.py && python3 harness/check_cache.py save claim-record; }; } \
	  && { python3 harness/check_cache.py hit data-intake || { $(PIXI_PYTHON) harness/check_data_intake.py && python3 harness/check_cache.py save data-intake; }; } \
	  && { python3 harness/check_cache.py hit figures || { $(PIXI_PYTHON) harness/check_figures.py && python3 harness/check_cache.py save figures; }; } \
	  && { python3 harness/check_cache.py hit dashboard || { $(PIXI_PYTHON) harness/check_dashboard.py && python3 harness/check_cache.py save dashboard; }; } \
	  && { python3 harness/check_cache.py hit empirical-analysis || { $(PIXI_PYTHON) harness/check_empirical_analysis.py && python3 harness/check_cache.py save empirical-analysis; }; } \
	  && { python3 harness/check_cache.py hit empirical-study || { $(PIXI_PYTHON) harness/check_empirical_study.py && python3 harness/check_cache.py save empirical-study; }; } \
	  && { python3 harness/check_cache.py hit formulation || { $(PIXI_PYTHON) harness/check_formulation.py && python3 harness/check_cache.py save formulation; }; } \
	  && { python3 harness/check_cache.py hit publication || { $(PIXI_PYTHON) harness/check_research_publication.py && python3 harness/check_cache.py save publication; }; } \
	  && { python3 harness/check_cache.py hit publication-curation || { $(PIXI_PYTHON) harness/check_research_publication.py --curation && python3 harness/check_cache.py save publication-curation; }; } \
	  && { python3 harness/check_cache.py hit replication || { $(PIXI_PYTHON) harness/check_replication_and_tasks.py && python3 harness/check_cache.py save replication; }; } \
	  && { python3 harness/check_cache.py hit promotion-test || { $(PIXI_PYTHON) harness/tests/test_promotion.py && python3 harness/check_cache.py save promotion-test; }; } \
	  && { python3 harness/check_cache.py hit exemplars || { $(PIXI_PYTHON) skills/econ-writing/scripts/test_exemplars.py && python3 harness/check_cache.py save exemplars; }; } \
	  && { python3 harness/check_cache.py hit templates || { $(PIXI_PYTHON) -I skills/econ-design/templates/test_simulate_model.py && python3 harness/check_cache.py save templates; }; } \
	  && { python3 harness/check_cache.py hit task-board || { $(PIXI_PYTHON) harness/research_task.py board --check && python3 harness/check_cache.py save task-board; }; }; }; }; then \
		result=0; printf '%s\n' 'make check: passed' > "$$result_file"; \
	else \
		result=$$?; printf 'make check: failed (exit %s)\n' "$$result" > "$$result_file"; \
	fi; \
	mv -f -- "$$result_file" "$(CHECK_RESULT)"; cat "$(CHECK_RESULT)"; exit "$$result"
