"""Development-only parameter grids and selection rules used in the study."""

import itertools, json
import numpy as np

LOW = ["dim", "very_dim", "night_lamp"]
STRESS = ["dim_high_noise", "very_dim_high_noise", "night_lamp_stress"]
SHADOW = ["mild_shadow", "strong_shadow", "shadow"]
DEFOCUS = [f"defocus_r{r}_noise{n}" for r in [3, 5] for n in [6, 12]] + ["defocus"]
MOTION = [
    f"motion_l{length}_a{angle}" for angle in [0, 45, 90, 135] for length in [9, 15, 21]
] + ["motion"]
COMPOUNDS = [
    "dim_shadow",
    "dim_defocus",
    "shadow_defocus",
    "dim_motion",
    "shadow_motion",
    "dim_shadow_defocus",
    "dim_shadow_motion",
]
TRIPLES = ["dim_shadow_defocus", "dim_shadow_motion"]


def grid():
    result = {"Untreated": [dict(label="Untreated", mode="identity")]}
    result["Gamma"] = [
        dict(label=f"Gamma_g{g}", mode="gamma", gamma=g)
        for g in [1, 0.85, 0.7, 0.55, 0.4, 0.25]
    ]
    result["CLAHE"] = [
        dict(label=f"CLAHE_c{c:g}_t{t}", mode="clahe_grid", clip=c, tiles=[t, t])
        for c in [0.5, 1, 2, 4, 8, 16]
        for t in [2, 4, 8, 16]
    ]
    result["Bako"] = [dict(label="Bako_identity", mode="identity")] + [
        dict(label=f"Bako_b{b}", mode="bako", block=b) for b in [21, 41, 61, 81]
    ]
    result["Sauvola"] = [dict(label="Sauvola_identity", mode="identity")] + [
        dict(label=f"Sauvola_w{w}_k{k}", mode="sauvola", window=w, k=k)
        for w in [31, 51, 71, 91]
        for k in [0.2, 0.34]
    ]
    result["Unsharp"] = [
        dict(label=f"Unsharp_s{s}_a{a}", mode="unsharp", sigma=s, amount=a)
        for s in [0.5, 1, 2]
        for a in [0, 0.5, 1, 2]
    ]
    result["Wiener"] = [
        dict(label="Wiener_identity", mode="identity", family="identity")
    ]
    for k in [0.01, 0.03, 0.1]:
        result["Wiener"] += [
            dict(
                label=f"Wiener_disk_r{r}_K{k}",
                mode="wiener",
                family="disk",
                K=k,
                psf=dict(type="disk", radius=r),
            )
            for r in [3, 5]
        ]
        result["Wiener"] += [
            dict(
                label=f"Wiener_motion_l{l}_a{a}_K{k}",
                mode="wiener",
                family="motion",
                K=k,
                psf=dict(type="motion", length=l, angle_deg=a),
            )
            for a in [0, 45, 90, 135]
            for l in [9, 15, 21]
        ]
    return result


def operators(condition):
    if condition == "normal":
        return ["Untreated", "Gamma", "CLAHE", "Bako", "Sauvola", "Unsharp", "Wiener"]
    if condition in LOW + STRESS:
        return ["Untreated", "Gamma", "CLAHE"]
    if condition in SHADOW:
        return ["Untreated", "Bako", "Sauvola"]
    if condition in DEFOCUS + MOTION:
        return ["Untreated", "Unsharp", "Wiener"]
    return []


def page_mean(rows):
    if not rows:
        raise ValueError("Selection scope is empty")
    return float(
        np.mean(
            [
                sum(int(r["char_edits"]) for r in rows if r["page_id"] == p)
                / sum(int(r["ref_chars"]) for r in rows if r["page_id"] == p)
                for p in sorted({r["page_id"] for r in rows})
            ]
        )
    )


def _candidate(rows, label, normal_base, groups):
    target = [r for r in rows if any(r["condition"] in g for g in groups)]
    normal = [r for r in rows if r["condition"] == "normal"]
    safety = 100 * (page_mean(normal) - normal_base)
    objective = float(
        np.mean([page_mean([r for r in target if r["condition"] in g]) for g in groups])
    )
    return dict(
        label=label,
        objective=objective,
        normal_delta_pp=safety,
        eligible=safety <= 0.5000001,
        setting=json.loads(rows[0]["setting"]),
    )


def select_development(rows, pipeline_rows=None):
    if any(r.get("split") != "dev" for r in rows):
        raise ValueError("Selection accepts development pages only")
    baseline = page_mean(
        [r for r in rows if r["operator"] == "Untreated" and r["condition"] == "normal"]
    )
    methods = {}
    audit = {}
    for method, groups in [
        ("Gamma", [LOW]),
        ("CLAHE", [LOW]),
        ("Bako", [SHADOW]),
        ("Sauvola", [SHADOW]),
        ("Unsharp", [DEFOCUS, MOTION]),
    ]:
        candidates = []
        for label in sorted(
            {r["method_label"] for r in rows if r["operator"] == method}
        ):
            group = [
                r
                for r in rows
                if r["operator"] == method and r["method_label"] == label
            ]
            candidates.append(_candidate(group, label, baseline, groups))
        eligible = [r for r in candidates if r["eligible"]]
        if not eligible:
            raise RuntimeError("No eligible " + method + " setting")
        chosen = min(
            eligible, key=lambda r: (r["objective"], r["normal_delta_pp"], r["label"])
        )
        methods[method] = chosen["setting"]
        audit[method] = candidates
    # The active CLAHE search is separate from the unrestricted identity policy.
    identity = page_mean(
        [r for r in rows if r["operator"] == "Untreated" and r["condition"] in LOW]
    )
    best_clahe = min(
        [r for r in audit["CLAHE"] if r["eligible"]],
        key=lambda r: (r["objective"], r["normal_delta_pp"], r["label"]),
    )
    unrestricted = (
        "Untreated" if identity <= best_clahe["objective"] else best_clahe["label"]
    )
    by_image = {}
    for row in rows:
        if row["operator"] == "Wiener":
            by_image.setdefault(row["image_id"], []).append(row)
    policies = []
    for kd, km, tau, ratio in itertools.product(
        [0.01, 0.03, 0.1], [0.01, 0.03, 0.1], [0, 2, 5], [1.25, 1.5, 2.0]
    ):
        policy = dict(
            K_disk=kd,
            K_motion=km,
            confidence_gain_threshold=tau,
            ringing_ratio_max=ratio,
        )
        chosen = []
        for group in by_image.values():
            original = next(
                r for r in group if json.loads(r["setting"])["mode"] == "identity"
            )
            hp = float(original["highpass_std"])
            eligible = []
            for r in group:
                s = json.loads(r["setting"])
                k = (
                    kd
                    if s.get("family") == "disk"
                    else km if s.get("family") == "motion" else None
                )
                if (
                    k is not None
                    and abs(float(s["K"]) - k) < 1e-9
                    and float(r["highpass_std"]) / max(hp, 1e-9) <= ratio
                ):
                    eligible.append(r)
            best = (
                max(eligible, key=lambda r: (float(r["confidence"]), r["method_label"]))
                if eligible
                else original
            )
            chosen.append(
                best
                if float(best["confidence"]) - float(original["confidence"]) >= tau
                else original
            )
        safety = 100 * (
            page_mean([r for r in chosen if r["condition"] == "normal"]) - baseline
        )
        objective = 0.5 * page_mean(
            [r for r in chosen if r["condition"] in DEFOCUS]
        ) + 0.5 * page_mean([r for r in chosen if r["condition"] in MOTION])
        policies.append(
            dict(
                **policy,
                objective=objective,
                normal_delta_pp=safety,
                eligible=safety <= 0.5000001,
            )
        )
    selected = min(
        [p for p in policies if p["eligible"]],
        key=lambda p: (
            p["objective"],
            -p["K_disk"],
            -p["K_motion"],
            -p["confidence_gain_threshold"],
            p["ringing_ratio_max"],
        ),
    )
    methods["WienerBank"] = {
        k: selected[k]
        for k in [
            "K_disk",
            "K_motion",
            "confidence_gain_threshold",
            "ringing_ratio_max",
        ]
    }
    audit["WienerBank"] = policies
    fixed = []
    for label in sorted({r["method_label"] for r in rows if r["operator"] == "Wiener"}):
        group = [
            r for r in rows if r["operator"] == "Wiener" and r["method_label"] == label
        ]
        if json.loads(group[0]["setting"])["mode"] == "identity":
            continue
        fixed.append(_candidate(group, label, baseline, [DEFOCUS, MOTION]))
    key = lambda r: (r["objective"], r["normal_delta_pp"], r["label"])
    fixed_same = min([r for r in fixed if r["setting"]["K"] == 0.03], key=key)
    fixed_tuned = min(fixed, key=key)
    result = dict(
        methods=methods,
        clahe_unrestricted_policy=unrestricted,
        normal_safety_pp=0.5,
        normal_development_page_mean_cer=baseline,
        fixed_controls=dict(
            fixed_sameK=fixed_same["setting"], fixed_tunedK=fixed_tuned["setting"]
        ),
        active_fixed_safety_eligible=sum(r["eligible"] for r in fixed),
        fixed_controls_are_diagnostic=True,
        audit=audit,
        fixed_audit=fixed,
    )
    if pipeline_rows is not None:
        if any(r["split"] != "dev" for r in pipeline_rows):
            raise ValueError("Pipeline selection accepts development only")
        candidates = [
            dict(
                method=m,
                page_mean_cer=page_mean([r for r in pipeline_rows if r["method"] == m]),
            )
            for m in sorted({r["method"] for r in pipeline_rows})
        ]
        result["compound_selected"] = min(
            candidates, key=lambda r: (r["page_mean_cer"], r["method"])
        )["method"]
        result["compound_uses_normal_safety_constraint"] = False
        result["compound_audit"] = candidates
    return result
