# L1 synthetic progress experiment — protocol

Owner: Wen-Chieh Lo. Basis: Revised Project Proposal §4–6 (low light).
Branch: feature/low-light, based on main c354f9d. This is a synthetic progress
experiment; real photographs, SmartDoc-QA and full Bako/deblur/L1 integration
remain subsequent work. No inference that synthetic gains transfer to cameras.

## Data fixed before selection

Ten authored English passages (100–200 words), two DejaVu font families and
24–32 px sizes. Pages 1–4: development; pages 5–10: held out. All six variants
of a page share its split. Independent capture seeds, source text and page IDs
are recorded in `data/synthetic/l1_v1/generation.json`.

Six conditions: normal (gain 1, read std 1.5), dim (.2, 2), very dim (.06, 3),
dim/high noise (.2, 8), very dim/high noise (.06, 6), dim/shadow (.2, 2,
shadow strength .55). Per RGB channel: gain × clean linear scene × optional
smooth shadow → Poisson(signal × 4000)/4000 → Gaussian read noise → uint8.
No camera ISP, JPEG, perspective, or actual phone acquisition. Normal references
are synthetic controls. Shadow is a stress condition; L1 does not implement S1.

## Methods, calibration and controls

- Shared RGB crop and BT.601 luma, uint8 output, existing OCR runner/metrics.
- Tesseract 5.5.4, fixed English model, OEM1, PSM6, DPI300, internal Otsu;
  OMP_THREAD_LIMIT=1. Version and model hashes recorded for every run.
- Fixed gamma grid .25/.4/.55/.7/.85; CLAHE grid 1/2/4, tile grid 8×8.
- Adaptive gamma = clip(log(target)/log(background), .25, 1), with epsilon
  safeguards. Target = median normal-development background/255.
- Adaptive CLAHE = clip(clip_max/(1+(sigma_hat/knee)^2), 1, clip_max), with
  clip_max in 1/2/4 and knee in 3/6/12 selected by development OCR CER.
  sigma_hat comes from shared `noise.estimate_noise`; backgrounds only.
- Text mask: locally smoothed text detection + 3 px dilation; background tiles
  need >=25% unmasked pixels, at least four tiles. L1 detector uses minimum
  threshold 2 gray levels (B1 uses 8), to retain faint low-light strokes.
  Text/background gap uses dark pixels within the coarse text mask.
- Gate: enhance if background OR text/background gap is below 90% of the
  minimum normal-development value. This rule and 90% factor are prescribed,
  not optimized on heldout. Fixed/Gated/Adaptive share the selected operator.
- Fixed applies the selected fixed strength; Gated uses that strength under
  the common gate; Adaptive changes strength under that identical gate.
  All matched policies fall back to shared Untreated when support is invalid.
- Choose minimum equal-page development CER with normal-image increase <=.005.
  Tie order is weaker correction first; matched operator tie favors identity.
  Each independent method and matched system is reported, even when it loses.
- Separate native Sauvola control: shared gray, thresholding_method=2,
  thresholding_kfactor=.34. It is not the CLAHE output with a new threshold.

## Freeze, analysis and reporting

`l1_frozen.audit.json` saves chosen parameters, dev-only evidence, file hashes
and UTC freeze time. Run no heldout OCR before this file exists. No retuning on
heldout. Any later design revision requires a new development/assessment cycle.

Primary pooled CER, secondary pooled WER, equal-page CER; conditions and splits
reported separately. Paired bootstrap resamples original pages with ALL SIX
conditions (10,000 draws, seed 2531606). Six synthetic holdout pages provide
exploratory uncertainty only. Report normal regressions, fraction worsened,
bound hits, fallback and gating decisions. Preserve all raw OCR, including empty
outputs. Independently rescore saved final OCR texts.

Timing: one warm-up per image/method, three repeats, per-image minimum then
median across images. Include statistics and gating; exclude IO, PNG and OCR.
Verify output pixel hashes on repeats. Host power state not independently
verified; timing is exploratory, within this machine only.

Presentation must label results as synthetic, retain negative findings, and
list real-photo validation and full-pipeline integration as future work.
