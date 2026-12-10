# ECE253: document artifact correction for OCR

This repository contains the final submission and the inputs, code, settings and reference scores for its experiments. We compare Gamma/CLAHE, Bako/Sauvola and Unsharp/Wiener+bank, then test eight subsets of a Bako → Wiener → Gamma pipeline.

| Submission | Description |
|---|---|
| [ECE253_Project_Report.pdf](ECE253_Project_Report.pdf) | Final report, including SmartDoc-QA and our collected photographs |
| [ECE253_Final_Presentation.pptx](ECE253_Final_Presentation.pptx) | Submitted eight-slide presentation with speaker notes |

The later SmartDoc-QA extension is included in the report. The submitted presentation is preserved. Document builders, drafts and retired experiments are excluded; the commands below reproduce measurements and analysis CSVs without LaTeX, plotting or PowerPoint tools.

## What can be reproduced

All deterministic report studies are covered by **10,321 method–image scores**: rendered development and evaluation, collected-photo evaluation, SmartDoc-QA development and evaluation, and thresholding/fixed-Wiener controls. Main results also contain the compound-stage ablations, normal-image regressions and noise-stress subsets; these do not require separate OCR runs.

- `prepare` checks regenerated input/reference/mask hashes against the manifests.
- `verify --strict-reference` checks saved image/OCR files against their recorded hashes and recomputes character/word edit counts from raw text. It compares processed-pixel hashes, edit/reference counts and standard PSNR/SSIM/Text SSIM columns with `reference_results/`; quality values use a tolerance of `1e-9`.
- The full-coverage check below additionally detects missing or duplicate rows. A passing subset/smoke verification alone does not establish complete experiment coverage.
- CPU timing is a separate **72-record diagnostic**. Its procedure, processed pixels and OCR-call counts can be checked; wall/CPU seconds depend on hardware and load and are not expected to match exactly.

Exact comparisons require the pinned Linux environment and recorded Tesseract English model. Reproduction uses the archived photographs; it does not claim that repeating the physical capture will produce identical pixels. The collection statement and approved transcript hashes are in [capture protocol](configs/capture_protocol.json) and [transcript review](configs/transcript_review.json). [Report evidence map](docs/REPORT_EVIDENCE.json) links report claims to sources.

Validation for this handoff used a fresh public checkout: all 495 inputs and reference geometry were regenerated with matching manifest hashes, and all 10,321 rows from the saved full reruns passed current-code verification and complete-coverage checks. Reselection matched the primary settings and the public diagnostic. A separate fresh OCR run matched 113 main scores on 14 inputs and nine control scores on three inputs; all 19 unit tests passed. The coverage, selection and timing-check examples below were executed, including rejection of a partial result. This distinguishes revalidation of full saved reruns from the new representative OCR runs.

## 1. Set up a fresh checkout

Run from a Linux shell with Conda installed. Git is needed for cloning; Git LFS is included in the environment.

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

Keep this environment activated and run all commands from the repository root. If the environment already exists, activate it and run `doctor`; skipping installation does not skip the engine/model check. No Python package installation of this repository is needed.

`doctor` requires Tesseract **5.5.4** and English model SHA-256 `7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2`. Engine/model drift stops execution. Python and numerical/image libraries are pinned in [environment.yml](environment.yml); SciPy, scikit-image and tifffile use the recorded pip wheels inside Conda.

`data/pic.zip` is a Git LFS object, not a small text pointer. Its SHA-256 is `972a734f12582ddf872412744c1a5439f89e6dbb3f32fecf799d6f23bb21c56d`. `ocr253.archive` verifies the archive and restores 55 evaluation photos plus five excluded setup photos. If archive verification reports a pointer/missing archive, run `git lfs pull` before retrying.

## 2. Prepare the data

For the complete report:

```bash
python -m ocr253.smartdoc fetch --workers 4
python -m ocr253.experiments prepare --dataset all
```

| Dataset | Development inputs | Evaluation inputs | Source |
|---|---:|---:|---|
| Rendered | 120 | 180 | Ten passages, exact fonts and 30 conditions/page in `configs/rendered.json` |
| SmartDoc-QA | 56 | 84 | Ten source documents, two phones, six captured conditions plus a separately labeled noise derivative |
| Collected photographs | 0 | 55 | Eleven excerpts × five conditions in `data/pic.zip` |
| **Total** | **176** | **319** | **495 prepared inputs** |

SmartDoc-QA has 120 original captures and 20 added-noise inputs. Source pages 1–4 are development and 5–10 are evaluation; both phones and all variants stay together. The official archive supplies its reference transcripts. Our eleven collected-photo transcripts were prepared from normal photos with Codex assistance and manually checked and approved by Wen-Chieh Lo.

The downloader reads only pinned members (about 440 MB) from the official 13 GB ZIP, with bounded HTTP ranges, retries and CRC32/SHA-256 checks. Network access to Zenodo is needed on first download. Third-party raw data remain local and ignored. See [SmartDoc-QA](https://smartdoc.univ-lr.fr/smartdoc-qa/) and [licensing status](LICENSE.md) for the source and redistribution terms.

Photo preparation applies EXIF orientation, RGB conversion and a maximum side of 2048 pixels. Collected photos have no extra OCR crop. Public inputs use a 90° clockwise rotation and a full-paper box from the same page/phone's normal capture, shared across conditions. This paired framing does not test blind page detection. Reference registration/masks affect fidelity scores only; OCR inputs are not homography-warped.

To independently recompute reference registration rather than use frozen transforms:

```bash
python -m ocr253.experiments prepare --dataset photographs --recompute-registration
python -m ocr253.experiments prepare --dataset smartdoc --recompute-registration
```

### Short smoke check without the public download

This checks two inputs and **14 scores**, rather than the full report:

```bash
python -m ocr253.experiments prepare --dataset rendered
python -m ocr253.experiments prepare --dataset photographs
python -m ocr253.experiments run --study main --dataset all --split eval --out results/smoke --workers 2 --image-id u_p05_dim,pic_p01_shadow
python -m ocr253.experiments verify --results results/smoke/results.csv --strict-reference
```

The pinned [GitHub Actions workflow](.github/workflows/experiments.yml) runs the archive check, unit tests, input regeneration and this smoke comparison. CI does not run every parameter candidate.

## 3. Reproduce development sweeps and parameter selection

Run both grids separately. Mixing public and rendered development rows would change the selection objective.

```bash
python -m ocr253.experiments run --study sweep --dataset rendered --split dev --out results/reproduce/rendered_sweep --workers 2
python -m ocr253.experiments verify --results results/reproduce/rendered_sweep/results.csv --strict-reference
python -m ocr253.experiments run --study pipeline-dev --dataset rendered --split dev --out results/reproduce/rendered_pipeline_dev --workers 2
python -m ocr253.experiments verify --results results/reproduce/rendered_pipeline_dev/results.csv --strict-reference
python -m ocr253.experiments select --results results/reproduce/rendered_sweep/results.csv --pipeline-results results/reproduce/rendered_pipeline_dev/results.csv --out results/reproduce/rendered_selected.json

python -m ocr253.experiments run --study sweep --dataset smartdoc --split dev --out results/reproduce/smartdoc_sweep --workers 2
python -m ocr253.experiments verify --results results/reproduce/smartdoc_sweep/results.csv --strict-reference
python -m ocr253.experiments run --study pipeline-dev --dataset smartdoc --split dev --out results/reproduce/smartdoc_pipeline_dev --workers 2
python -m ocr253.experiments verify --results results/reproduce/smartdoc_pipeline_dev/results.csv --strict-reference
python -m ocr253.experiments select --results results/reproduce/smartdoc_sweep/results.csv --pipeline-results results/reproduce/smartdoc_pipeline_dev/results.csv --out results/reproduce/smartdoc_selected_diagnostic.json
```

Check that reselection gives the primary settings:

```bash
python - <<'PY'
import json
from pathlib import Path
chosen = json.loads(Path('results/reproduce/rendered_selected.json').read_text())
frozen = json.loads(Path('configs/selected.json').read_text())
for key in ('methods', 'fixed_controls', 'normal_safety_pp',
            'compound_selected', 'compound_uses_normal_safety_constraint'):
    assert chosen[key] == frozen[key], key
print('Rendered reselection matches all frozen processing choices.')
PY
```

Individual methods minimize development page-mean CER subject to a **0.5-percentage-point** normal-image limit. Full minimizes compound-development CER without that limit. All primary evaluation runs use `configs/selected.json` by default. The SmartDoc-QA selection is a development-only transfer diagnostic; **do not substitute it for the primary settings**. Its reported choices are recorded in [smartdoc_development_diagnostics.json](reference_results/smartdoc_development_diagnostics.json).

For a fast selection-only check, `select` also accepts the corresponding `reference_results/development.csv` and `pipeline_development.csv`, or the two SmartDoc-QA development CSVs. This reconstructs selection from existing measurements and does not rerun OCR.

## 4. Reproduce evaluation, pipeline ablations and controls

After preparing all datasets:

```bash
python -m ocr253.experiments run --study main --dataset all --split eval --out results/reproduce/main --workers 2
python -m ocr253.experiments verify --results results/reproduce/main/results.csv --strict-reference
python -m ocr253.experiments run --study controls --dataset all --split eval --out results/reproduce/controls --workers 2
python -m ocr253.experiments verify --results results/reproduce/controls/results.csv --strict-reference
```

`main` includes relevant single-artifact comparisons and eight pipeline subsets: Untreated, Gamma, Bako, Wiener, Bako→Wiener, Bako→Gamma, Wiener→Gamma and Full. Compound ablations compare the same inputs. Collected/public pipelines also run on normal and other single-artifact inputs for regression checks. `controls` runs native Tesseract Sauvola and the two diagnostic fixed-Wiener settings. The report uses the same source/condition subsets within each comparison.

### Expected full coverage

| Output directory under `results/reproduce/` | Expected rows | Frozen reference CSVs under `reference_results/` |
|---|---:|---|
| `rendered_sweep` | 4,600 | `development.csv` |
| `rendered_pipeline_dev` | 224 | `pipeline_development.csv` |
| `smartdoc_sweep` | 2,312 | `smartdoc_development.csv` |
| `smartdoc_pipeline_dev` | 64 | `smartdoc_pipeline_development.csv` |
| `main` | 2,296 | `main_rendered.csv` (744), `main_photographs.csv` (616), `smartdoc_main.csv` (936) |
| `controls` | 825 | `controls.csv` (573), `smartdoc_controls.csv` (252) |
| **Total deterministic scores** | **10,321** | Timing records excluded |

After all six outputs pass `verify`, check that none is partial or duplicated:

```bash
python - <<'PY'
import csv
from pathlib import Path
checks = {
    'rendered_sweep': ['development.csv'],
    'rendered_pipeline_dev': ['pipeline_development.csv'],
    'smartdoc_sweep': ['smartdoc_development.csv'],
    'smartdoc_pipeline_dev': ['smartdoc_pipeline_development.csv'],
    'main': ['main_rendered.csv', 'main_photographs.csv', 'smartdoc_main.csv'],
    'controls': ['controls.csv', 'smartdoc_controls.csv'],
}
def read(path):
    with Path(path).open(newline='') as f:
        return list(csv.DictReader(f))
def key(r):
    return (r['dataset'], r['study'], r['image_id'], r['method'],
            r.get('method_label', '') if r['study'] == 'sweep' else '')
total = 0
for study, names in checks.items():
    actual = read(Path('results/reproduce') / study / 'results.csv')
    expected = [r for name in names for r in read(Path('reference_results') / name)]
    assert len(actual) == len(expected), study
    assert len({key(r) for r in actual}) == len(actual), study
    assert {key(r) for r in actual} == {key(r) for r in expected}, study
    total += len(actual)
    print(study, len(actual), 'complete')
assert total == 10321, total
print('All 10,321 deterministic scores are covered.')
PY
```

## 5. Find the metrics and statistical comparisons

Every `run` writes `results.csv`, raw processed images, OCR TXT/TSV, candidate-selection traces, `run_info.json` and `completion.json`. `verify` writes `verification.json`; expect `status: passed` and `matching_reference_rows` equal to `rows`.

Analysis runs automatically. To regenerate the aggregate tables from measured rows:

```bash
python -m ocr253.experiments analyze --results results/reproduce/main/results.csv --out results/reproduce/main
python -m ocr253.experiments analyze --results results/reproduce/controls/results.csv --out results/reproduce/controls
```

| Output | Contents |
|---|---|
| `results.csv` | Per-image CER/WER, edit counts, processed-pixel/OCR hashes and available PSNR/SSIM/Text SSIM |
| `summary.csv` | Source, study, condition subset and method; pooled CER/WER and mean image quality |
| `paired_comparisons.csv` | Paired CER differences, 95% source-page bootstrap intervals and regression counts; includes Full versus stage subsets |
| `fidelity_differences.csv` | Matched quality/OCR changes for single-artifact comparisons |
| `parameter_summary.csv` | Candidate measurements from `sweep` outputs |

Only nonempty analysis tables are written. Sweeps produce `parameter_summary.csv`; they are not aggregated as a single mixed-parameter method. CER/WER use pooled edit/reference totals. Bootstrap draws use 10,000 source-page resamples, seed 253, retaining related variants and both public phones together. Infinite PSNR is explicitly flagged and omitted from finite means. Native Sauvola's input/binary quality fields are labeled separately. Definitions and subset details are in [experiment design](docs/EXPERIMENTS.md) and [method details](docs/METHODS.md).

The normal photographs are aligned reference proxies for photo PSNR/SSIM, not noise-free scans. Their transforms/masks are shared by methods and are used only for scoring.

## 6. Reproduce the timing diagnostic

Run these **serially after other experiment jobs finish**:

```bash
python -m ocr253.experiments benchmark --dataset photographs --image-ids pic_p01_blur,pic_p06_blur,pic_p11_blur --out results/reproduce/runtime_photographs --repeats 3
python -m ocr253.experiments benchmark --dataset smartdoc --image-ids sd_s_p05_defocus,sd_s_p08_defocus,sd_n_p10_defocus --out results/reproduce/runtime_smartdoc --repeats 3
```

Each writes `runtime.csv` (36 measured records) and `runtime_summary.csv`. Four policies process three inputs with three repetitions; each policy gets one untimed warm-up. Untreated, Unsharp and fixed Wiener make one OCR call each; Wiener+bank makes fifteen. This is not Full-pipeline timing. Do not expect archived wall/CPU seconds to match a different machine or workload.

Check the deterministic parts of timing against the archived diagnostics:

```bash
python - <<'PY'
import csv
from pathlib import Path
aliases = {'FixedWiener_tunedK': 'FixedWiener', 'WienerBank': 'Wiener'}
def read(path):
    with Path(path).open(newline='') as f:
        return list(csv.DictReader(f))
def key(r):
    return (r['image_id'], aliases.get(r['method'], r['method']), r['repeat'])
for source, filename in [('photographs', 'runtime.csv'), ('smartdoc', 'smartdoc_runtime.csv')]:
    actual = read(Path('results/reproduce') / ('runtime_' + source) / 'runtime.csv')
    expected = {key(r): r for r in read(Path('reference_results') / filename)}
    assert len(actual) == len(expected) == 36, source
    assert {key(r) for r in actual} == set(expected), source
    for row in actual:
        for field in ('prepared_sha256', 'ocr_calls'):
            assert row[field] == expected[key(row)][field], (source, field)
        assert float(row['wall_seconds']) > 0 and float(row['cpu_seconds']) > 0
    print(source, '36 timing records: pixels and OCR-call counts match')
PY
```

## Resuming, failures and resource use

- Use a fresh `--out` for a new independent run. A partially completed run can resume with the exact same command and unchanged code/settings. `--force` does not bypass an incompatible output directory's provenance check.
- A metadata-only edit to `configs/selected.json` also changes its hash. Old checkpoints remain historical evidence; start a fresh output directory to execute the current checkout.
- If `doctor` fails, fix the environment/model mismatch before measuring. Do not disable the check or overwrite reference scores to make a comparison pass.
- On limited memory, use `--workers 1`. Wiener+bank evaluates multiple OCR candidates, and full sweeps are much longer than the smoke check. Keep enough disk space for processed inputs and raw per-method OCR outputs.
- SmartDoc download failures can be retried with the same `fetch` command; existing members are hash-checked. Extracted/generated data and result caches stay ignored.

## Repository layout and licensing

| Path | Purpose |
|---|---|
| `ocr253/` | Input preparation, corrections, OCR, metrics, parameter selection and analysis |
| `configs/` | Data recipes/manifests, hashes, capture protocol, OCR and frozen settings |
| `data/pic.zip` | Sanitized photo archive in Git LFS |
| `data/photos/transcripts/`, `data/fonts/` | Approved scoring text, exact fonts and notices |
| `reference_results/` | Frozen score tables for comparison; never overwrite these during reproduction |
| `tests/`, `.github/workflows/` | Unit tests and the reproducibility smoke workflow |
| `docs/`, `third_party/` | Experiment design, evidence, implementation attribution and publication terms |

JPEG personal metadata was removed without changing decoded image pixels. Authoring tools, draft/duplicate documents, raw third-party downloads and generated experiment artifacts are ignored. The supplied PDF/PPTX are directly downloadable; their layout/build tools are not part of the experiment environment.

See [licensing status](LICENSE.md). Bako code retains its non-commercial conditions; font notices are preserved. No repository-wide open-source or dataset redistribution license is asserted. The photographed book passages require a separate rights review before a public dataset release.
