# Implementation and provenance

RGB loading respects EXIF orientation. Grayscale uses the original deterministic BT.601-style coefficients and uint8 rounding in `ocr253/prep.py`. Each standalone method receives the original RGB/native float grayscale. Pipeline stages quantize only completed stage outputs; the chosen blur model is estimated from the original image and held fixed across that image's stage combinations.

- **Gamma:** power transform `255*(gray/255)**gamma`; six development values from 1 to .25; selected .25.
- **CLAHE:** OpenCV local histogram equalization on uint8 grayscale, clips [.5,1,2,4,8,16] and square tile grids [2,4,8,16]. Selected clip .5, 2×2.
- **Bako:** Python port of local RGB paper modeling, background association/propagation and multiplicative shadow correction; block sizes [21,41,61,81] plus identity. Selected block21, stride20, deterministic OpenCV RNG seed253. Original numerical implementation retained. See the original copyright and license in `third_party/bako/README.md` and upstream provenance in `third_party/bako/provenance.json`.
- **Sauvola:** external local thresholding, windows [31,51,71,91], k [.2,.34], plus identity. Selected31/.2. Tesseract's internal Sauvola is a distinct control, not this external method.
- **Unsharp:** `gray + amount*(gray - Gaussian(gray,sigma))`, sigma [.5,1,2] and amount [0,.5,1,2]. Selected sigma2/amount2.
- **Wiener:** padded/tapered Fourier inverse `conj(H)/(abs(H)**2+K)`, followed by cropping, scaling and clipping. Candidates: disks r3/r5; motion lengths9/15/21 at0/45/90/135; K [.01,.03,.1]. Current bank uses K=.03, confidence-gain threshold0, high-pass-ratio guard2. The guard is the std of the image minus a sigma1 Gaussian smooth, relative to untreated. If no active candidate meets the guard/gain rule, retain identity. Confidence is word-confidence weighted by recognized word length, not CER. This is a candidate-search system, not a single fixed Wiener pass.

Reference-only photograph registration uses CLAHE feature enhancement, SIFT, ratio .70, RANSAC3px, fixed seed253 and documented geometric acceptance checks. Frozen homographies allow exact metric reproduction; they do not alter OCR inputs. Original source and prepared-image hashes live in the manifests. DejaVu font redistribution notices are included in `data/fonts/LICENSE.txt`.

Report/PPT builders, LaTeX sources, layout tests, rasterization helpers and retired pilot pipelines are outside the tracked experiment. No experiment imports them.
