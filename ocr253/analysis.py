"""CSV aggregation, source-page bootstrap and paired fidelity differences."""

from collections import defaultdict
from pathlib import Path
import math
import numpy as np
from .io import read, write
from .selection import LOW, STRESS, SHADOW, DEFOCUS, MOTION, COMPOUNDS, TRIPLES


def summary(rows):
    def mean(key):
        values = [
            float(r[key])
            for r in rows
            if r.get(key) not in [None, ""] and math.isfinite(float(r[key]))
        ]
        return float(np.mean(values)) if values else None

    return dict(
        images=len(rows),
        source_pages=len({r["page_id"] for r in rows}),
        cer_pct=100
        * sum(int(r["char_edits"]) for r in rows)
        / sum(int(r["ref_chars"]) for r in rows),
        wer_pct=100
        * sum(int(r["word_edits"]) for r in rows)
        / sum(int(r["ref_words"]) for r in rows),
        psnr_db_mean_finite=mean("psnr_db"),
        ssim_mean=mean("ssim"),
        text_ssim_mean=mean("text_ssim"),
    )


def scopes(rows):
    if rows[0]["dataset"] == "smartdoc":
        groups = {
            c: [c]
            for c in [
                "normal",
                "night_lamp",
                "night_lamp_stress",
                "shadow",
                "defocus",
                "motion",
            ]
        }
        groups["compound"] = ["shadow_defocus"]
        groups["all_captured"] = [
            "normal",
            "night_lamp",
            "shadow",
            "defocus",
            "motion",
            "shadow_defocus",
        ]
        return {
            s: [r for r in rows if r["condition"] in conditions]
            for s, conditions in groups.items()
        }
    if rows[0]["dataset"] == "photographs":
        output = {
            c: [r for r in rows if r["condition"] == c]
            for c in ["normal", "low_light", "shadow", "blur", "compound"]
        }
        if rows[0]["study"] == "pipeline":
            output["all_55"] = rows
        return output
    groups = {
        "normal": ["normal"],
        "low_light": LOW,
        "low_light_stress": STRESS,
        "shadows": SHADOW,
        "defocus": DEFOCUS,
        "motion": MOTION,
        "compound": COMPOUNDS,
        "all_three": TRIPLES,
    }
    return {
        s: [r for r in rows if r["condition"] in conditions]
        for s, conditions in groups.items()
    }


def paired(rows, method, baseline):
    a = {r["image_id"]: r for r in rows if r["method"] == method}
    b = {r["image_id"]: r for r in rows if r["method"] == baseline}
    if not a or a.keys() != b.keys():
        return None
    pages = sorted({r["page_id"] for r in a.values()})
    delta = []
    den = []
    better = worse = ties = 0
    for page in pages:
        group = [i for i, r in a.items() if r["page_id"] == page]
        delta.append(
            sum(int(a[i]["char_edits"]) - int(b[i]["char_edits"]) for i in group)
        )
        den.append(sum(int(a[i]["ref_chars"]) for i in group))
    for image in a:
        d = int(a[image]["char_edits"]) - int(b[image]["char_edits"])
        better += d < 0
        worse += d > 0
        ties += d == 0
    delta = np.asarray(delta)
    den = np.asarray(den)
    samples = np.random.default_rng(253).integers(
        0, len(pages), size=(10000, len(pages))
    )
    values = 100 * delta[samples].sum(1) / den[samples].sum(1)
    return dict(
        method=method,
        reference_method=baseline,
        images=len(a),
        source_pages=len(pages),
        delta_cer_pp=100 * float(delta.sum() / den.sum()),
        ci95_low_pp=float(np.percentile(values, 2.5)),
        ci95_high_pp=float(np.percentile(values, 97.5)),
        improved=better,
        worsened=worse,
        tied=ties,
    )


def analyze(path, out):
    rows = read(path)
    if not rows:
        raise ValueError("Cannot analyze an empty experiment result")
    groups = defaultdict(list)
    for row in rows:
        groups[row["dataset"], row["study"]].append(row)
    summaries = []
    pairs = []
    differences = []
    for (dataset, study), group in sorted(groups.items()):
        if study == "sweep":
            continue
        for scope, subset in scopes(group).items():
            if not subset:
                continue
            methods = sorted({r["method"] for r in subset})
            for method in methods:
                summaries.append(
                    dict(
                        dataset=dataset,
                        study=study,
                        scope=scope,
                        method=method,
                        **summary([r for r in subset if r["method"] == method])
                    )
                )
            for method in methods:
                if method == "Untreated":
                    continue
                value = paired(subset, method, "Untreated")
                if value:
                    pairs.append(
                        dict(dataset=dataset, study=study, scope=scope, **value)
                    )
            if study == "pipeline" and scope in ["compound", "all_three"]:
                for base in methods:
                    if base in ["Full", "Untreated"]:
                        continue
                    value = paired(subset, "Full", base)
                    if value:
                        pairs.append(
                            dict(dataset=dataset, study=study, scope=scope, **value)
                        )
            if study == "single" and scope in [
                "low_light",
                "shadows",
                "shadow",
                "defocus",
                "motion",
                "blur",
                "night_lamp",
            ]:
                baseline = {
                    r["image_id"]: r for r in subset if r["method"] == "Untreated"
                }
                for row in subset:
                    if row["method"] == "Untreated" or row["image_id"] not in baseline:
                        continue
                    b = baseline[row["image_id"]]
                    point = dict(
                        dataset=dataset,
                        scope=scope,
                        image_id=row["image_id"],
                        page_id=row["page_id"],
                        method=row["method"],
                        delta_cer_pp=100 * (float(row["cer"]) - float(b["cer"])),
                    )
                    for field in ["psnr_db", "text_ssim"]:
                        point["delta_" + field] = (
                            float(row[field]) - float(b[field])
                            if row.get(field) not in ["", None]
                            and b.get(field) not in ["", None]
                            else None
                        )
                    differences.append(point)
    parameters = [
        dict(
            dataset=dataset,
            study="sweep",
            method=method,
            label=label,
            **summary(
                [
                    row
                    for row in rows
                    if row["study"] == "sweep"
                    and row["dataset"] == dataset
                    and row["method"] == method
                    and row["method_label"] == label
                ]
            )
        )
        for dataset, method, label in sorted(
            {
                (row["dataset"], row["method"], row["method_label"])
                for row in rows
                if row["study"] == "sweep"
            }
        )
    ]
    tables = {
        "summary.csv": summaries,
        "paired_comparisons.csv": pairs,
        "fidelity_differences.csv": differences,
        "parameter_summary.csv": parameters,
    }
    source = Path(path).resolve()
    if any((out / name).resolve() == source for name in tables):
        raise ValueError("Analysis outputs must not overwrite the input CSV")
    written = []
    for name, table in tables.items():
        target = out / name
        if table:
            write(target, table)
            written.append(name)
        else:
            target.unlink(missing_ok=True)
    print("Wrote", ", ".join(written), "to", out, flush=True)
