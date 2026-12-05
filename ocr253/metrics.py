"""Text normalization and CER/WER.

Normalization (applied identically to the reference and the OCR output):
  1. Unicode NFKC (e.g. the ligature "ﬁ" -> "fi", NBSP -> space, fullwidth -> ASCII).
  2. Every run of whitespace (spaces, tabs, newlines, form feeds) -> one space;
     leading/trailing whitespace removed.
  Case and punctuation are preserved. Quote styles are NOT folded.

CER = Levenshtein(ref chars, hyp chars) / len(ref chars); the single spaces
      between words count as characters.
WER = Levenshtein(ref words, hyp words) / len(ref words); words are the
      space-separated tokens, so punctuation stays attached ("end." is one word).
Both can exceed 1.0 when the OCR output has many insertions.

Pooled CER over a set = sum(char_edits) / sum(ref_chars), so every result row
stores the raw edit counts and lengths as well as the ratios.

CLI: python3 -m ocr253.metrics --ref REF.txt --hyp OCR.txt
"""

from __future__ import annotations

import argparse
import json
import unicodedata
from pathlib import Path
from typing import Dict, Sequence

NORMALIZATION = (
    "unicode NFKC; whitespace runs -> single space; strip; "
    "case and punctuation preserved; quotes not folded"
)


def normalize_text(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    return " ".join(text.split())


def edit_distance(a: Sequence, b: Sequence) -> int:
    """Levenshtein distance with unit costs for insert, delete, substitute."""
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        cur_append = cur.append
        for j, cb in enumerate(b, 1):
            sub = prev[j - 1] + (ca != cb)
            dele = prev[j] + 1
            ins = cur[j - 1] + 1
            cur_append(
                sub if sub < dele and sub < ins else (dele if dele < ins else ins)
            )
        prev = cur
    return prev[-1]


def score(reference: str, hypothesis: str) -> Dict[str, float]:
    ref = normalize_text(reference)
    hyp = normalize_text(hypothesis)
    if not ref:
        raise ValueError("reference text is empty after normalization")
    ref_words = ref.split()
    hyp_words = hyp.split()
    char_edits = edit_distance(ref, hyp)
    word_edits = edit_distance(ref_words, hyp_words)
    return {
        "cer": char_edits / len(ref),
        "wer": word_edits / len(ref_words),
        "char_edits": char_edits,
        "ref_chars": len(ref),
        "hyp_chars": len(hyp),
        "word_edits": word_edits,
        "ref_words": len(ref_words),
        "hyp_words": len(hyp_words),
    }


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(
        description="Score an OCR text file against a reference."
    )
    ap.add_argument(
        "--ref", required=True, type=Path, help="reference transcript (UTF-8)"
    )
    ap.add_argument("--hyp", required=True, type=Path, help="OCR output (UTF-8)")
    args = ap.parse_args(argv)
    result = score(
        args.ref.read_text(encoding="utf-8"), args.hyp.read_text(encoding="utf-8")
    )
    result["normalization"] = NORMALIZATION
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()


def distance(reference, hypothesis):
    """Exact bit-vector Levenshtein; checked against edit_distance dynamic programming."""
    if not reference:
        return len(hypothesis)
    masks = {}
    for index, token in enumerate(reference):
        masks[token] = masks.get(token, 0) | (1 << index)
    mask = (1 << len(reference)) - 1
    top = 1 << (len(reference) - 1)
    positive, negative, edits = mask, 0, len(reference)
    for token in hypothesis:
        equal = masks.get(token, 0)
        vertical = equal | negative
        horizontal = (((equal & positive) + positive) ^ positive) | equal
        plus = negative | ~(horizontal | positive)
        minus = positive & horizontal
        edits += int(bool(plus & top)) - int(bool(minus & top))
        plus = ((plus << 1) | 1) & mask
        minus = (minus << 1) & mask
        positive = (minus | ~(vertical | plus)) & mask
        negative = plus & vertical
    return edits


def exact_score(reference, hypothesis):
    r, h = normalize_text(reference), normalize_text(hypothesis)
    if not r:
        raise ValueError("empty normalized reference")
    rw, hw = r.split(), h.split()
    ce, we = distance(r, h), distance(rw, hw)
    return dict(
        cer=ce / len(r),
        wer=we / len(rw),
        char_edits=ce,
        ref_chars=len(r),
        hyp_chars=len(h),
        word_edits=we,
        ref_words=len(rw),
        hyp_words=len(hw),
    )
