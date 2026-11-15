"""Aggregate runtimes over repeated runs of the same configuration.

Single-run wall times on a laptop are noisy (other apps, Low Power Mode,
sleep). Run the same command N times, then:
  * per (image, method): min over runs of method_wall_ms, method_cpu_ms,
    ocr_wall_ms (min = time with the least interference),
  * per method: median over images of those minima.
CER/WER must be identical across runs; a mismatch is reported (it would mean
the runs are not the same configuration).

    python3 -m ocr253.timing --runs results/B1_x results/B1_x_rep2 results/B1_x_rep3 \
        --out results/B1_x
writes timing_per_image.csv and timing_summary.csv into --out.
"""

from __future__ import annotations

import argparse
import csv
import statistics
from pathlib import Path

TIMES = ("method_wall_ms", "method_cpu_ms", "ocr_wall_ms")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Min-of-N runtime aggregation over repeated runs.")
    ap.add_argument("--runs", nargs="+", required=True, type=Path, help="run dirs with results.csv")
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args(argv)

    runs = []
    for d in args.runs:
        with (d / "results.csv").open(newline="", encoding="utf-8") as fh:
            runs.append({(r["image_id"], r["method_label"]): r
                         for r in csv.DictReader(fh) if r["status"] == "ok"})
    keys = list(runs[0])
    mismatches = [k for k in keys for run in runs[1:]
                  if k not in run or (run[k]["cer"], run[k]["wer"]) != (runs[0][k]["cer"], runs[0][k]["wer"])]

    per_image = []
    for k in keys:
        rec = {"image_id": k[0], "method_label": k[1], "condition": runs[0][k]["condition"],
               "n_runs": sum(k in run for run in runs)}
        for t in TIMES:
            vals = [float(run[k][t]) for run in runs if k in run and run[k][t]]
            rec[f"min_{t}"] = f"{min(vals):.1f}"
            rec[f"max_{t}"] = f"{max(vals):.1f}"
        per_image.append(rec)

    labels = list(dict.fromkeys(k[1] for k in keys))
    summary = []
    for label in labels:
        rows = [r for r in per_image if r["method_label"] == label]
        rec = {"method_label": label, "n_images": len(rows), "n_runs": len(runs)}
        for t in TIMES:
            rec[f"median_min_{t}"] = f"{statistics.median(float(r[f'min_{t}']) for r in rows):.1f}"
        summary.append(rec)

    args.out.mkdir(parents=True, exist_ok=True)
    for name, data in (("timing_per_image.csv", per_image), ("timing_summary.csv", summary)):
        with (args.out / name).open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(data[0]))
            w.writeheader()
            w.writerows(data)

    print(f"{len(runs)} runs; CER/WER mismatches across runs: {len(mismatches)}")
    print(f"{'method':<18} {'n':>3} {'method_wall':>12} {'method_cpu':>11} {'ocr_wall':>9}   (ms, median of per-image min)")
    for s in summary:
        print(f"{s['method_label']:<18} {s['n_images']:>3} {s['median_min_method_wall_ms']:>12} "
              f"{s['median_min_method_cpu_ms']:>11} {s['median_min_ocr_wall_ms']:>9}")
    print(f"wrote {args.out}/timing_per_image.csv, timing_summary.csv")


if __name__ == "__main__":
    main()
