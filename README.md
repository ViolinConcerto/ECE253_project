# ECE253: document artifact correction for OCR

This repository contains the final submission files and the code/data needed to reproduce their experiments: six correction methods, development-only parameter search, matched single-artifact comparisons, compound pipelines, OCR thresholding/fixed-filter controls and paired analysis.

## Final submission files

| File | Purpose |
|---|---|
| [ECE253_Project_Report.pdf](ECE253_Project_Report.pdf) | Final report: 10 pages in the Handout 7 format |
| [ECE253_Final_Presentation.pptx](ECE253_Final_Presentation.pptx) | Final presentation: 8 slides with speaker notes |

The report pins computational snapshot [`ac971660`](https://github.com/ViolinConcerto/ECE253_project/tree/ac971660c9eaca4d90ebd10c8ce996123154ce8b). The current handoff adds the final documents and human-review records; experiment code, numerical parameters and reference score CSVs match that snapshot. Report/presentation authoring tools, intermediate outputs and retired experiments are excluded.

A pinned GitHub Actions workflow checks the photo archive, tests, regenerated input hashes and a matched OCR smoke comparison on pushes and pull requests.

## Setup

For a fresh checkout on Linux:

```bash
git clone --depth 1 https://github.com/ViolinConcerto/ECE253_project.git
cd ECE253_project
conda env create -f environment.yml
conda activate ece253-ocr
git lfs install --local
git lfs pull
python -m ocr253.archive
python -m ocr253.experiments doctor
python -m unittest discover -s tests -v
```

`data/pic.zip` is stored with Git LFS. `git lfs pull` downloads the archive after cloning; the archive command verifies all hashes and restores 55 evaluation photos plus five setup photos under `data/photos/source/pic/`. The metadata-sanitized ZIP SHA-256 is `972a734f12582ddf872412744c1a5439f89e6dbb3f32fecf799d6f23bb21c56d`. Extracted and processed photographs are ignored rather than stored twice in Git. The archive contains only orientation EXIF and essential color metadata; GPS and personal metadata have been removed without JPEG recompression. Manual extraction is also supported: `unzip -oq data/pic.zip -d data/photos/source`.

`doctor` checks Tesseract 5.5.4 and the exact English model SHA-256 recorded in `configs/ocr.json`. A matching package version alone does not guarantee a matching trained model. Engine/model drift stops the run; reproduction always requires the recorded engine and model. The environment pins the numerical and image libraries used for the recorded results. SciPy, scikit-image and tifffile use pip wheels inside the Conda environment, matching the measured installation and avoiding conflicting Conda imagecodecs/libjxl requirements. No PDF, PowerPoint, plotting or LaTeX dependency is needed.

The shallow clone downloads the final snapshot without the retired Git history. The commands below reproduce this handoff. To inspect the report's archived computational snapshot instead, fetch it explicitly before following the report's commands:

```bash
git fetch --depth 1 origin ac971660c9eaca4d90ebd10c8ce996123154ce8b
git checkout --detach FETCH_HEAD
```

That archived snapshot predates the final submission files and subsequent transcript-review metadata; its processing code, reference text and numerical scores are the same.

## Quick verification for the TA

```bash
python -m ocr253.experiments prepare --dataset all
python -m ocr253.experiments run --study main --dataset all --split eval --out results/smoke --workers 2 --image-id u_p05_dim,pic_p01_shadow
python -m ocr253.experiments verify --results results/smoke/results.csv --strict-reference
```

This checks two inputs and 14 method–image scores against the frozen results. It is a smoke check; use the complete commands below to reproduce the report's comparisons.

## Reproduce the final comparisons

```bash
# Regenerate 300 rendered inputs and prepare 55 phone-source inputs/references.
python -m ocr253.experiments prepare --dataset all

# Current frozen parameters, original inputs, new OCR and quality measurements.
python -m ocr253.experiments run --study main --dataset all --split eval --out results/main --workers 2
python -m ocr253.experiments verify --results results/main/results.csv --strict-reference

# Native Tesseract Sauvola and two diagnostic fixed-Wiener controls.
python -m ocr253.experiments run --study controls --dataset all --split eval --out results/controls --workers 2
python -m ocr253.experiments verify --results results/controls/results.csv --strict-reference
```

The main comparison produces 1,360 rows (744 rendered, 616 photographic-source). Controls produce 573 rows. Results include prepared pixels, raw OCR TXT/TSV, CER/WER, PSNR, global/text SSIM, per-image selection traces and provenance. CSV analysis runs automatically and writes only nonempty tables; repeat it with `analyze --results results/main/results.csv --out results/main`. Exact pixel/edit/quality matching is checked against the small, frozen `reference_results/` tables.

For a short smoke test, add `--image-id u_p05_dim,pic_p01_low_light` and choose a new output directory. Use `--workers 1` to minimize memory use. Independent runs need separate output directories; checkpoint reuse rejects changed code/configuration. Partially completed runs can resume the exact same command.

## Repository layout

| Path | Purpose |
|---|---|
| `ECE253_Project_Report.pdf`, `ECE253_Final_Presentation.pptx` | Final files to submit |
| `ocr253/` | Corrections, OCR, data preparation, metrics and analysis |
| `configs/` | Input recipes, hashes, capture protocol and frozen settings |
| `data/pic.zip` | Metadata-sanitized photographs in Git LFS |
| `data/photos/transcripts/`, `data/fonts/` | Scoring text and exact rendering fonts |
| `reference_results/` | Small frozen result tables for independent comparisons |
| `tests/`, `.github/workflows/` | Unit tests and a reproducibility smoke check |
| `docs/`, `third_party/` | Design, limitations, attribution and publication notes |

Run the module commands directly from the checkout in the Conda environment; no package installation is needed.

## Reproduce parameter selection

```bash
python -m ocr253.experiments run --study sweep --dataset rendered --split dev --out results/development --workers 2
python -m ocr253.experiments run --study pipeline-dev --dataset rendered --split dev --out results/pipeline_development --workers 2
python -m ocr253.experiments select --results results/development/results.csv --pipeline-results results/pipeline_development/results.csv --out results/selected.json
```

The current development grid contains 4,600 rows; pipeline development adds 224. `configs/selected.json` records the frozen settings used in the final results. `select` also accepts the checked-in development CSVs, allowing a fast independent audit without rerunning OCR. New settings may be passed to `run --settings results/selected.json`; keep their output separate from the final reference comparison.

See [experiment design](docs/EXPERIMENTS.md), [method details and attribution](docs/METHODS.md), and [capture protocol](configs/capture_protocol.json). The phone-source data are the 11-page, five-condition dataset supplied in `data/pic.zip`. The 11 reference transcripts were produced by Codex directly reading the normal photographs and performing one AI visual review. They were not copied from the evaluated Tesseract output. Wen-Chieh Lo manually checked and approved all eleven reference transcripts on 2026-12-06, with no corrections; [configs/transcript_review.json](configs/transcript_review.json) records the reviewed hashes.

## Optional timing diagnostic

The report mentions a limited three-image CPU diagnostic separately from its main comparisons. Its 36 records and reproduction command are retained:

```bash
python -m ocr253.experiments benchmark --out results/runtime --repeats 3
```

This measures four standalone policies on three selected edited-blur photos. It does not measure Full-pipeline latency; timing varies with hardware.

## Repository boundaries

Tracked files are the two final submission documents, source photo archive (Git LFS), transcripts, fonts, recipes, frozen configuration, small reference tables, experiment code, tests and necessary documentation. Extracted photographs, generated inputs, OCR caches, local audit logs, document builders, templates and draft/duplicate documents are ignored. JPEG metadata is sanitized; decoded image pixels match the private originals exactly. Regeneration checks every input hash; photographic PSNR/SSIM uses reference-only registration and never feeds a clean reference into a correction method.

The final PDF/PPTX can be downloaded directly. Their authoring tools are unnecessary for experiment reproduction. Historical commits are unchanged by this cleanup.

## Licensing and publication

See [licensing status](LICENSE.md). Third-party Bako code is subject to its non-commercial conditions; font notices are preserved. No repository-wide open-source or dataset redistribution license is asserted. The photographed book passages require a separate rights review before a public dataset release.
