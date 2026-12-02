# Code of the paper

This folder holds the code behind the results of the paper on extracting
structured fields from Health Canada product monographs. It is kept as it was
run, so that the numbers in the paper can be traced back to it.

The paper compares two versions of the pipeline:

- **Original pipeline**: the package at the root of this repository, as it was
  on August 27, 2026 (tag `paper-original`, commit `3d08736`). It is the
  baseline of the evaluation, and it produced the 14 fields of the released
  dataset that were not evaluated.
- **Final version**: `v3/`. It changes how the sections are found and how long
  sections are sent to the model, for the nine evaluated fields. Its code was
  frozen on November 6, 2026, before the held-out run; `v3/FROZEN.txt` has the
  SHA-256 of each file (`sha256sum -c v3/FROZEN.txt` from inside `v3/`).
  It produced the nine evaluated fields of the released dataset (run on all
  1,433 monographs with Llama 3.1 8B, `full_v3/`).

After the model answers, a cleaning step is applied to the lists (added after
the code was frozen; applied to the development set and the full corpus, and
applied in the same way to the test set when it is scored): `v3/clean_examples.py` removes the two example
items of the prompts when the model copied them and the text does not contain
them, and `v3/clean_grounding.py` removes the items that are not found in the
text given to the model when they are most of a list (three or more items,
fewer than half found; an item is found when 75% of its words are in the text).

## Contents

| Folder | What it does |
|---|---|
| `v3/` | Final version: section location from PDF bookmarks (`sections_v3.py`), splitting and cleaning (`pipeline_v3.py`), prompts (`prompts_v3.py`), runner (`run_v3.py`, `run_all_v3.sh`), the cleaning step (`clean_examples.py`, `clean_grounding.py`), and two tools used while building it (`check_sections.py`, `score_quick.py`) |
| `full_v3/` | Run of the final version on the full corpus (`run_full_v3.py`, started with `start_run.bat`; resumable, one line per monograph; `monitor.py` shows progress), the cleaning of its output (`clean_full.py`), the export to a table (`export.py`), and the checks on the full corpus: section location on 100 random monographs (`check_corpus_sections.py`) and the "contraindicated" answers (`check_categorical.py`) |
| `heldout/` | Random draw of the held-out test set (`draw_heldout_set.py`, seed 20261005) and the runner of the original pipeline on both evaluation sets (`runs/run_setB.py`) |
| `heldout/runs/modelfiles/` | Ollama settings of the local runs (context of 32,768 tokens, answer limit of 2,048 tokens) |
| `results_ci/` | Scoring against the gold standard (`score_against_ground_truth.py`), confidence intervals and paired comparisons (`compute_ci.py`, `compute_ci_rerun.py`), the error analysis (`error_analysis.py`), and the critical-item recall at three matching thresholds (`critical_thresholds.py`); the `*_clean.py` versions score the cleaned outputs of the final version, which are the numbers in the paper |
| `figures/` | Figure 1 of the paper (`figure1_pipeline.py`, needs matplotlib) |
| `table1/` | Description of the corpus (Table 1) and the check of the PDF bookmarks |
| `release/` | Building the released dataset: check of the DIN and Health Canada links (`check_links.py`, `verify_pdf_links.py`, `decide_links.py`, result in `link_verdicts.csv`), the table (`build_release.py` for the first version with all fields from the original pipeline, `build_release_v3.py` for the current version with the nine fields of the final version) and its description (`DATA_README.md`) |

## Running it

The scripts expect the layout used during the project:

- the original pipeline at `heldout/runs/code_aug27/pharma_extractor_package`.
  Create it with `git worktree add paper/heldout/runs/code_aug27/pharma_extractor_package paper-original`
  from the root of this repository;
- the monograph PDFs, the gold standards and the result files at the paths set
  at the top of each script (`CORPUS`, `FINAL`, `V2_DIR`, `PDF_DIR`). These are
  absolute paths of the project machine and have to be changed.

The PDFs are public and can be downloaded from the Drug Product Database of
Health Canada; they are not included. The scoring uses `sentence-transformers`
with `NeuML/pubmedbert-base-embeddings`.

Example, final version on the development set with a local Ollama model:

```
ollama create qwen2.5-7b-ctx32k -f heldout/runs/modelfiles/qwen2.5-7b-ctx32k.Modelfile
cd v3
PHARMA_EXTRACTOR_MODEL=qwen2.5-7b-ctx32k python run_v3.py --set A --out qwen_v3_setA.xlsx
```
