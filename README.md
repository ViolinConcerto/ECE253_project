# ECE253: document artifact correction for OCR

This repository contains the final submission files and the code/data needed to reproduce their experiments: six correction methods, development-only parameter search, matched single-artifact comparisons, compound pipelines, OCR thresholding/fixed-filter controls and paired analysis.

## Final submission files

| File | Purpose |
|---|---|
| [ECE253_Project_Report.pdf](ECE253_Project_Report.pdf) | Final report in the Handout 7 format; includes SmartDoc-QA external evaluation |
| [ECE253_Final_Presentation.pptx](ECE253_Final_Presentation.pptx) | Final presentation: 8 slides with speaker notes |

Report/presentation authoring tools, intermediate outputs and retired experiments are excluded. The presentation is the submitted version; the later SmartDoc-QA extension updates the report and experiment code.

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

The shallow clone downloads the final files without the retired Git history. The commands below reproduce the submitted experiments.

## Quick verification for the TA

```bash
python -m ocr253.experiments prepare --dataset rendered
python -m ocr253.experiments prepare --dataset photographs
python -m ocr253.experiments run --study main --dataset all --split eval --out results/smoke --workers 2 --image-id u_p05_dim,pic_p01_shadow
python -m ocr253.experiments verify --results results/smoke/results.csv --strict-reference
```

This checks two inputs and 14 method–image scores against the frozen results. It is a smoke check; use the complete commands below to reproduce the report's comparisons.

## Reproduce the final comparisons

```bash
# Download the pinned 120-capture public subset directly from its official ZIP.
python -m ocr253.smartdoc fetch --workers 4

# Prepare 300 rendered inputs, 55 self-collected inputs, 120 external captures
# and 20 separately labeled noise-stress derivatives.
python -m ocr253.experiments prepare --dataset all

# Current frozen parameters, original inputs, new OCR and quality measurements.
python -m ocr253.experiments run --study main --dataset all --split eval --out results/main --workers 2
python -m ocr253.experiments verify --results results/main/results.csv --strict-reference

# Native Tesseract Sauvola and two diagnostic fixed-Wiener controls.
python -m ocr253.experiments run --study controls --dataset all --split eval --out results/controls --workers 2
python -m ocr253.experiments verify --results results/controls/results.csv --strict-reference
```

The combined main comparison produces 2,296 rows (744 rendered, 616 self-collected photographic-source, 936 SmartDoc-QA). Controls produce 825 rows (573 original, 252 external). Results include prepared pixels, raw OCR TXT/TSV, CER/WER, PSNR, global/text SSIM, per-image selection traces and provenance. CSV analysis runs automatically and writes only nonempty tables; repeat it with `analyze --results results/main/results.csv --out results/main`. Exact pixel/edit/quality matching is checked against the small, frozen `reference_results/` tables.

For a short smoke test, add `--image-id u_p05_dim,pic_p01_low_light` and choose a new output directory. Use `--workers 1` to minimize memory use. Independent runs need separate output directories; checkpoint reuse rejects changed code/configuration. Partially completed runs can resume the exact same command.

## Repository layout

| Path | Purpose |
|---|---|
| `ECE253_Project_Report.pdf`, `ECE253_Final_Presentation.pptx` | Final files to submit |
| `ocr253/` | Corrections, OCR, data preparation, metrics and analysis |
| `configs/` | Input recipes, external source/split manifest, hashes, capture protocol and frozen settings |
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

See [experiment design](docs/EXPERIMENTS.md), [method details and attribution](docs/METHODS.md), and [capture protocol](configs/capture_protocol.json). The phone-source data are the 11-page, five-condition dataset supplied in `data/pic.zip`. The 11 reference transcripts were prepared with Codex assistance from the normal photographs, following the user’s instruction. Wen-Chieh Lo confirmed that all eleven transcripts had been checked and were correct; [configs/transcript_review.json](configs/transcript_review.json) records the reviewed hashes. [Report evidence map](docs/REPORT_EVIDENCE.json) links collection statements to the supplied description and experiment claims to code, manifests, frozen scores and primary references.

## SmartDoc-QA external experiments

The [official SmartDoc-QA benchmark](https://smartdoc.univ-lr.fr/smartdoc-qa/) provides captured lighting, shadows, defocus and motion blur plus manually keyed English transcripts. Scoring uses its official `Ground_truth/page_*.txt` files; Tesseract is run anew on each prepared image. `configs/smartdoc.json` fixes 120 original captures: ten contemporary English pages, two phones and six capture conditions per page/phone. Pages 1–4 are development (48 captures); pages 5–10 are evaluation (72 captures). Both phones and every variant of a source page stay in one split. Twenty additional Gaussian-noise derivatives of the night-lamp inputs are labeled `night_lamp_stress`, giving 56 development/84 evaluation inputs including stress.

```bash
python -m ocr253.smartdoc fetch --workers 4
python -m ocr253.experiments prepare --dataset smartdoc
python -m ocr253.experiments run --study sweep --dataset smartdoc --split dev --out results/smartdoc_development --workers 2
python -m ocr253.experiments run --study pipeline-dev --dataset smartdoc --split dev --out results/smartdoc_pipeline_development --workers 2
python -m ocr253.experiments run --study main --dataset smartdoc --split eval --out results/smartdoc_main --workers 2
python -m ocr253.experiments run --study controls --dataset smartdoc --split eval --out results/smartdoc_controls --workers 2
python -m ocr253.experiments verify --results results/smartdoc_main/results.csv --strict-reference
python -m ocr253.experiments verify --results results/smartdoc_controls/results.csv --strict-reference
python -m ocr253.experiments verify --results results/smartdoc_development/results.csv --strict-reference
python -m ocr253.experiments verify --results results/smartdoc_pipeline_development/results.csv --strict-reference
```

External row counts are 2,312 development, 64 pipeline-development, 936 main and 252 controls. The full report therefore has 10,321 deterministic score rows. External sweeps diagnose parameter sensitivity on development pages; main/control processing uses the original rendered-selected settings. No external evaluation score selects correction parameters. The external compound is captured **shadow plus defocus**, and is not described as an all-three-artifact capture. Night-lamp lighting is not assumed to equal the severity of the team's low-light setup.

Reproduce the external development-only choices (a diagnostic, without replacing the primary settings):

```bash
python -m ocr253.experiments select --results reference_results/smartdoc_development.csv --pipeline-results reference_results/smartdoc_pipeline_development.csv --out results/smartdoc_selected_diagnostic.json
```

Each source member is checked by ZIP CRC32 and pinned SHA-256. The downloader transfers only the required members (about 440 MB) from the official 13 GB ZIP, with bounded HTTP ranges and retries. Raw third-party data, including transcripts, are downloaded locally and stay ignored. The source archive contains an older research-only/no-redistribution license, while its Zenodo metadata says CC-BY-4.0; the repo publishes the source recipe and download procedure rather than a new dataset copy.

Inputs receive a fixed 90° clockwise rotation, a full-paper bounding box from the same page/phone's normal capture (shared across its conditions), and a 2048-pixel maximum side. The full-page ROI uses reference geometry; this paired setup does not evaluate blind document detection. Official text loses only its UTF-8 BOM and platform line endings. For fidelity, accepted SIFT/RANSAC or physical paper-corner geometry registers normal reference pixels into input coordinates, with paper intersection/text masks. Derived stress reuses its parent's transform. OCR inputs are never homography-warped. A normal photograph is a reference proxy rather than an ideal scan. Recompute reference geometry independently with `prepare --dataset smartdoc --recompute-registration`.

## Optional timing diagnostic

The report mentions a limited three-image CPU diagnostic separately from its main comparisons. Its 36 records and reproduction command are retained:

```bash
python -m ocr253.experiments benchmark --out results/runtime --repeats 3
```

The corresponding external diagnostic is:

```bash
python -m ocr253.experiments benchmark --dataset smartdoc --image-ids sd_s_p05_defocus,sd_s_p08_defocus,sd_n_p10_defocus --out results/smartdoc_runtime --repeats 3
```

Each diagnostic has 36 timed records (72 total). This measures four standalone policies on three selected edited-blur photos or three external optical-defocus captures. It does not measure Full-pipeline latency; timing varies with hardware.

## Repository boundaries

Tracked files are the two final submission documents, source photo archive (Git LFS), transcripts, fonts, recipes, frozen configuration, small reference tables, experiment code, tests and necessary documentation. Extracted photographs, generated inputs, OCR caches, local audit logs, document builders, templates and draft/duplicate documents are ignored. JPEG metadata is sanitized; decoded image pixels match the private originals exactly. Regeneration checks every input hash; photographic PSNR/SSIM uses reference-only registration and never feeds a clean reference into a correction method.

The final PDF/PPTX can be downloaded directly. Their authoring tools are unnecessary for experiment reproduction. Historical commits are unchanged by this cleanup.

## Licensing and publication

See [licensing status](LICENSE.md). Third-party Bako code is subject to its non-commercial conditions; font notices are preserved. No repository-wide open-source or dataset redistribution license is asserted. The photographed book passages require a separate rights review before a public dataset release.
