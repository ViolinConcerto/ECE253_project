# Current experiment design

## Inputs and splits

The rendered benchmark has 10 independent English passages: four development pages and six evaluation pages. Each has the same 30 conditions: normal (1), low illumination (2), noisy low-illumination stress (2), shadow (2), defocus (2 radii × 2 noise levels = 4), motion (3 lengths × 4 directions = 12), and compound (7). Totals are 120 development and 180 evaluation images. Variants from one page remain in one split. Recipes, deterministic seeds, source text, exact font files and expected hashes are included.

The photographic-source benchmark contains 11 pages × 5 conditions = 55 evaluation images and five excluded setup photographs. The original archive is `data/pic.zip` (Git LFS); `python -m ocr253.archive` verifies and restores source JPEGs in `data/photos/source/pic`; verified-image preparation applies EXIF orientation, clears metadata and uses a 2048-pixel maximum side. The metadata-sanitized archive removes GPS and other personal metadata without JPEG recompression; all 60 oriented RGB arrays and 55 normalized RGB arrays match the private original archive exactly. The human-provided capture protocol is in `configs/capture_protocol.json`: iPhone 13 Pro, three lamps switched off for low light, a shuttlecock tube for shadows, and Lightroom editing for blur. Compound images combine these conditions. These blur images are not evidence about actual camera defocus/motion. Reference transcripts were created by Codex directly reading each normal photograph, followed by one AI visual review; evaluated Tesseract output was not used as the reference. All eleven reference transcripts were manually checked and approved by Wen-Chieh Lo on 2026-12-06 with no corrections; `configs/transcript_review.json` records the approved hashes. All self-collected photographs are transfer evaluation; none select parameters.

## Studies retained

| Study | Inputs and comparisons | Rows |
|---|---|---:|
| Development grid | Four rendered pages, relevant single-artifact inputs plus normal; all current parameter candidates | 4,600 |
| Compound development | 4 pages × 7 compound conditions × 8 stage combinations | 224 |
| Rendered main | Relevant single-artifact subsets (408) and 6 × 7 × 8 compound comparisons (336) | 744 |
| Photographic-source main | Single-artifact comparisons (176) and 55 × 8 pipelines (440) | 616 |
| Controls | Native Sauvola on all 235 evaluation inputs; two fixed Wiener controls on 169 selected inputs | 573 |
| Timing | Three photographic blur inputs × four systems × three timed repetitions | 36 |

Single-artifact correction compares untreated with Gamma/CLAHE for low light, Bako/Sauvola for shadows, and Unsharp/Wiener-bank for blur. Rendered normal main rows retain the final report's untreated/CLAHE comparison; all seven normal methods are present in development and photographic evaluation. Rendered pipeline tests use the seven compound conditions. Photographic pipelines run on all five conditions to measure unnecessary-processing effects too. The eight combinations are untreated, Bako, Wiener, Gamma, Bako→Wiener, Bako→Gamma, Wiener→Gamma, and Bako→Wiener→Gamma (Full).

## Selection and controls

Select single-method parameters on development page-mean CER, requiring normal-image degradation ≤0.5 percentage points. Blur's objective weights defocus and motion equally. CLAHE's active grid has 24 candidates (six clip limits × four tile grids); the best active choice is clip 0.5, grid 2×2. The unrestricted identity policy is reported separately; a poor active filter is not silently replaced with untreated.

The Wiener system examines 14 deconvolutions plus identity. Development selects family-specific K, confidence gain and a high-pass guard. At evaluation, candidates are selected only by OCR confidence and image-derived high-pass deviation, with a deterministic tie rule; no reference text, CER or clean image enters this decision. Bank evaluation therefore costs up to 15 OCR calls, versus one for a fixed filter. The complete system's benefit cannot all be attributed to the Wiener formula alone.

Full is chosen by lowest compound development CER among the eight stage combinations. It does **not** inherit the individual methods' normal-image safety constraint. Two fixed-Wiener controls (r=5,K=.03 and r=5,K=.1) isolate fixed filtering with same/tuned K; all 42 active fixed candidates fail the normal safety constraint, so these remain diagnostic controls. Native Sauvola changes Tesseract's internal binarization; its processed binary image quality is labeled separately from the input quality.

The evaluation images have been inspected during this project's development. The frozen final comparison is reproducible, but should not be described as a newly blinded test.

## Metrics, pairing and uncertainty

OCR is Tesseract 5.5.4, English LSTM (OEM 1), PSM 6, DPI 300. External methods share internal Otsu; the separately labeled native control uses Tesseract Sauvola. Normalize Unicode and whitespace consistently while preserving punctuation and case. CER/WER sum minimum Levenshtein edit counts and divide by summed reference characters/words. They are pooled ratios, not unweighted means of image percentages.

PSNR and 7×7 SSIM compare processed grayscale to the exact clean rendered reference, or to the same page's normal photograph registered into the degraded image coordinates. Clean reference pixels/transcripts are scoring-only; the external paired full-page ROI uses normal-capture geometry as disclosed below. For photos the frozen homographies and valid/text masks exclude invalid borders; `prepare --recompute-registration` independently checks SIFT/RANSAC estimation against the recorded transforms. Text SSIM averages the SSIM map within the fixed reference-derived text region. Photographic quality is an aligned reference proxy, not ground-truth restoration error. Infinite PSNR is explicitly flagged; summary finite means exclude it.

Each artifact comparison uses matched image IDs and the same reference. Do not rank methods across different condition subsets or mix rendered/photo bars. Pipeline ablations compare the same compound inputs. Analysis resamples independent source pages (10,000 paired bootstrap draws, seed 253), preserving all variants of each sampled page. `paired_comparisons.csv` gives CER percentage-point differences and confidence intervals; `fidelity_differences.csv` provides paired quality/OCR changes. The small number of source pages limits generalization.

Runtime is serial, uncached, on three specified photographic blur images with one warm-up per system and three repetitions. It reports wall/CPU time and OCR-call counts. Hardware differences prevent exact timing reproduction.

## SmartDoc-QA external coverage

SmartDoc-QA is an existing public benchmark separate from both in-house datasets. The pinned subset has 10 English contemporary documents × two phones × six conditions (normal L2, night/table-lamp L3, cast shadow L4, optical defocus, 2-D motion blur and L4+defocus). These conditions are physical captures. Original SDK `Ob` suffixes differ across phones and are not blur radii or matched PSF severity. Both devices of document pages 1–4 are development; pages 5–10 are evaluation. This locks 48/72 captured inputs. Adding independent RGB Gaussian noise (sigma 12, post-resize, documented deterministic seeds) to the 20 night-lamp captures yields 8/12 supplementary development/evaluation stress inputs. These derivatives never masquerade as original captured noise conditions.

All six original correction grids run on external development inputs (2,312 rows). Eight compound subsets run on eight external development compounds (64 rows). The external main evaluation has 264 matched single-method scores and 84 × 8 pipeline scores (936 rows), including normal regression and separately labeled noise stress. Native-Sauvola and both original fixed-Wiener controls run on all 84 evaluation inputs (252 rows). External primary processing keeps `configs/selected.json` unchanged. Development sweeps and compound scores are descriptive transfer diagnostics rather than tuning on held-out external pages.

Full-document cropping uses each group’s normal capture geometry; this is not an evaluation of blind page detection. Registration uses accepted SIFT/RANSAC or four physical paper corners against the known red backdrop. The corner extractor removes thin backdrop guide lines and distinguishes the red/magenta background from the paper, including blue color casts. These transforms and valid/text masks affect fidelity references only, never OCR inputs. Same-page/same-phone normal captures are the references; comparisons are not PSNR against noise-free originals. Both phones share the source-page bootstrap unit (six evaluation clusters). Methods always share exactly the same inputs and quality masks within a comparison.

External timing repeats the four-policy, three-image, three-repeat diagnostic with optical-defocus images, serially and after other CPU work stops. Its 36 records are separate from the original 36-record timing diagnostic. Dataset-specific times should not be interpreted as a causal camera comparison because image content and recognized text lengths differ.
