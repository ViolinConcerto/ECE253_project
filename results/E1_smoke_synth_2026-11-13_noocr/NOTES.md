# E1 smoke test, synthetic page, 2026-11-13 — OCR NOT RUN

- Input: `data/synthetic/pilot_v1/syn_p001_clear.png` (synthetic, not a real capture) + `syn_p001.txt` (139 words; known by construction).
- Ran: shared prep → Untreated (`--no-ocr`). `prepared/syn_p001_clear__untreated.png` is the exact image Tesseract would receive (2140×890 uint8 gray).
- Blocked: Tesseract is not installed on this machine. Actual error from the entry point (exit code 2):

```
[ocr253] Tesseract check failed:
[Errno 2] No such file or directory: 'tesseract'
```

  `brew install tesseract` with the Intel Homebrew in /usr/local (Rosetta on an M1) began compiling 62 dependencies from source and was stopped. Downloading micromamba to create a local conda-forge environment was not permitted in that session.
- To finish E1: install Tesseract (README §1), then re-run without `--no-ocr` into a new folder:

```bash
python3 -m ocr253.run --image data/synthetic/pilot_v1/syn_p001_clear.png \
    --ref data/synthetic/pilot_v1/syn_p001.txt --image-id syn_p001_clear --page-id syn_p001 \
    --source synthetic --condition clear --split pilot --out results/E1_smoke_synth_<date>
```
