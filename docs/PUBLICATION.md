# Publication notes

## Included in the current branch

Keep the experiment package, exact environment, input recipes/manifests, frozen parameters, reference CSVs, source photo archive in Git LFS, transcripts, bundled fonts and notices, tests, and reproduction instructions. Each serves reproduction or interpretation of the reported experiments.

Exclude regenerated images, OCR caches, reports/slides, authoring tools, export ZIPs and retired experiment variants. The root `.gitignore` and dataset-specific rules enforce this boundary. The checked-in archive is the only photo binary; extracted photos are ignored.

The photo archive has orientation-only EXIF and essential color metadata. GPS, XMP, IPTC, comments and other nonessential metadata were removed without recompressing JPEG scan data. All 60 oriented RGB arrays and all 55 normalized OCR input RGB arrays match the private originals exactly. `configs/photo_archive.json` records archive/member hashes and this verification. `python -m ocr253.archive` checks the archive before extraction. The original, unsanitized backup is not included.

## Before changing repository visibility

1. Document permission to redistribute the photographed book passages and transcripts, or replace them with text for which the team has redistribution rights. The current archive contains book-page excerpts; the repository does not include such permission.
2. Obtain the owners' choice of license for original team code. Preserve the separate Bako non-commercial conditions and font notices. Do not describe the entire repository as MIT-licensed or unrestricted open source.
3. Review all branches and Git history. Removing files from this branch does not erase earlier commits, and other branches still contain retired experiments/assets. A separately approved history cleanup or a new, clean publication repository may be appropriate after the rights review.
4. Complete team verification of the 11 reference transcripts. `configs/selected.json` and the capture protocol currently mark human sign-off as pending; the publication should retain that limitation until verification is recorded.

This cleanup does not change repository visibility or rewrite shared history. A source-pattern scan is a limited check, not a guarantee that all sensitive material or third-party rights have been identified.
