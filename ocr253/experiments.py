"""CLI for the current parameter, single-artifact, pipeline and control studies."""

from __future__ import annotations
import os

os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["OMP_NUM_THREADS"] = "1"
os.environ["OMP_THREAD_LIMIT"] = "1"
import argparse, hashlib, json, multiprocessing, time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
import cv2, numpy as np
from PIL import Image
from .io import ROOT, load, save, read, write, sha, now, code_hash
from . import datasets, operators, selection
from .ocr import preflight, recognize
from .metrics import exact_score, edit_distance, normalize_text
from .prep import load_rgb, to_gray, to_uint8
from .quality import Reference

PHOTO_SINGLE = {
    "normal": ["Untreated", "Gamma", "CLAHE", "Bako", "Sauvola", "Unsharp", "Wiener"],
    "low_light": ["Untreated", "Gamma", "CLAHE"],
    "shadow": ["Untreated", "Bako", "Sauvola"],
    "blur": ["Untreated", "Unsharp", "Wiener"],
    "compound": [],
}


def initialize():
    cv2.setNumThreads(1)


def single_methods(item):
    if item["dataset"] == "photographs":
        return PHOTO_SINGLE[item["condition"]]
    if item["condition"] == "normal":
        return ["Untreated", "CLAHE"]
    return selection.operators(item["condition"])


def jobs(study, dataset, split):
    items = datasets.manifest(dataset, split)
    if study == "sweep":
        if split != "dev" or dataset == "photographs":
            raise ValueError("Sweeps require --dataset rendered --split dev")
        return [i for i in items if selection.operators(i["condition"])]
    if study == "pipeline-dev":
        if split != "dev" or dataset == "photographs":
            raise ValueError("Pipeline selection requires rendered development only")
        return [i for i in items if i["condition"] in selection.COMPOUNDS]
    if study in ["main", "controls"]:
        if split == "dev":
            raise ValueError(
                "Main/control comparisons are evaluation only; use sweep or pipeline-dev for development"
            )
        return [i for i in items if i["split"] == "eval"]
    raise ValueError(study)


def worker(item, study, out, force=False, settings_path=None):
    initialize()
    out = Path(out)
    settings_path = Path(settings_path or ROOT / "configs/selected.json")
    settings = load(settings_path)
    methods = settings["methods"]
    stamp = code_hash() + sha(settings_path) + sha(ROOT / "configs/ocr.json")
    key = item["dataset"] + "__" + item["image_id"]
    cp = out / "checkpoints" / key / (study + ".json")
    if cp.exists() and not force:
        cached = load(cp)
        if cached["stamp"] != stamp or cached["input_sha256"] != item["input_sha256"]:
            raise RuntimeError("Checkpoint drift; use a fresh --out directory")
        return cached["rows"]
    if sha(ROOT / item["input_image"]) != item["input_sha256"]:
        raise RuntimeError("Input changed: " + key)
    if sha(ROOT / item["transcript_path"]) != item["transcript_sha256"]:
        raise RuntimeError("Transcript changed: " + key)
    rgb = load_rgb(ROOT / item["input_image"])
    folder = out / "raw" / study / key
    cache = {}
    quality_cache = {}
    reference = Reference(item)
    rows = []

    def observe(pixels, native=False):
        digest = hashlib.sha256(pixels.tobytes()).hexdigest()
        ck = (digest, native)
        if ck not in cache:
            cache[ck] = recognize(
                pixels,
                folder,
                digest + ("_native" if native else ""),
                native_sauvola=native,
            )
        return cache[ck]

    def record(group, method, pixels, setting=None, trace=None, native=False):
        info = observe(pixels, native)
        # References/transcripts are consumed only after image processing and OCR.
        truth = (ROOT / item["transcript_path"]).read_text()
        hyp = (ROOT / info["ocr_text"]).read_text()
        score = exact_score(truth, hyp)
        digest = info["prepared_sha256"]
        if digest not in quality_cache:
            quality_cache[digest] = reference.measure(pixels)
        quality = dict(quality_cache[digest])
        if native:
            quality = {"input_" + k: v for k, v in quality.items()}
            binary = np.asarray(
                Image.open(ROOT / info["internal_binary_image"]).convert("L")
            )
            quality.update(
                {"ocr_binary_" + k: v for k, v in reference.measure(binary).items()}
            )
        rows.append(
            dict(
                dataset=item["dataset"],
                split=item["split"],
                study=group,
                image_id=item["image_id"],
                page_id=item["page_id"],
                condition=item["condition"],
                method=method,
                operator=method,
                method_label=(setting or {}).get("label", method),
                setting=json.dumps(setting or {}, sort_keys=True),
                trace=json.dumps(trace or {}, sort_keys=True),
                highpass_std=operators.highpass_std(pixels),
                **info,
                **score,
                **quality,
            )
        )

    if study == "sweep":
        candidates = selection.grid()
        for method in selection.operators(item["condition"]):
            for setting in candidates[method]:
                record("sweep", method, operators.apply(rgb, setting), setting)
    elif study in ["main", "pipeline-dev"]:
        single = single_methods(item) if study == "main" else []
        pipeline = (
            item["dataset"] == "photographs" or item["condition"] in selection.COMPOUNDS
        )
        need_bank = pipeline or "Wiener" in single
        outputs = {}
        trace = {}
        if need_bank:
            outputs, trace = operators.pipeline_outputs(rgb, methods, observe)
        for method in single:
            if method not in outputs:
                outputs[method] = operators.apply(
                    rgb,
                    (
                        dict(mode="identity", label="Untreated")
                        if method == "Untreated"
                        else methods[method]
                    ),
                )
            setting = (
                trace.get("setting")
                if method == "Wiener"
                else (
                    dict(mode="identity", label="Untreated")
                    if method == "Untreated"
                    else methods[method]
                )
            )
            record(
                "single",
                method,
                outputs[method],
                setting,
                trace if method == "Wiener" else None,
            )
        if pipeline:
            for method in operators.COMBOS:
                record("pipeline", method, outputs[method], trace=trace)
    elif study == "controls":
        record(
            "controls",
            "NativeSauvola",
            to_uint8(to_gray(rgb)),
            dict(mode="identity", label="NativeSauvola"),
            native=True,
        )
        fixed = (
            item["dataset"] == "photographs"
            or item["condition"] == "normal"
            or item["condition"]
            in selection.DEFOCUS + selection.MOTION + selection.TRIPLES
        )
        if fixed:
            for key, method in [
                ("fixed_sameK", "FixedWiener_sameK"),
                ("fixed_tunedK", "FixedWiener_tunedK"),
            ]:
                spec = settings["fixed_controls"][key]
                record("controls", method, operators.apply(rgb, spec), spec)
    save(cp, dict(stamp=stamp, input_sha256=item["input_sha256"], rows=rows))
    return rows


def run(args):
    initialize()
    engine = preflight(args.allow_engine_drift)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    selected = jobs(args.study, args.dataset, args.split)
    if args.image_id:
        requested = set(args.image_id.split(","))
        selected = [i for i in selected if i["image_id"] in requested]
        if {i["image_id"] for i in selected} != requested:
            raise ValueError("Unknown or out-of-scope image ID")
    if args.limit:
        selected = selected[: args.limit]
    if not selected:
        raise ValueError("No inputs selected")
    token = dict(
        code_hash=code_hash(),
        selected_config_sha256=sha(args.settings),
        ocr_config_sha256=sha(ROOT / "configs/ocr.json"),
    )
    info_path = out / "run_info.json"
    if info_path.exists() and any(
        load(info_path).get(k) != v for k, v in token.items()
    ):
        raise RuntimeError(
            "Output belongs to another code/config version; use a fresh --out"
        )
    save(
        info_path,
        dict(
            **token,
            started_utc=now(),
            study=args.study,
            dataset=args.dataset,
            split=args.split,
            engine=engine,
            input_ids=[i["image_id"] for i in selected],
            workers=args.workers,
        ),
    )
    rows = []
    if args.workers == 1:
        for n, item in enumerate(selected, 1):
            rows += worker(item, args.study, out, args.force, args.settings)
            print(n, "/", len(selected), item["image_id"], flush=True)
    else:
        with ProcessPoolExecutor(
            max_workers=args.workers,
            mp_context=multiprocessing.get_context("spawn"),
            initializer=initialize,
        ) as pool:
            futures = {
                pool.submit(worker, i, args.study, out, args.force, args.settings): i
                for i in selected
            }
            for n, f in enumerate(as_completed(futures), 1):
                rows += f.result()
                print(n, "/", len(selected), futures[f]["image_id"], flush=True)
    rows.sort(
        key=lambda r: (
            r["dataset"],
            r["study"],
            r["image_id"],
            r["method"],
            r["method_label"],
        )
    )
    write(out / "results.csv", rows)
    save(
        out / "completion.json",
        dict(
            status="complete",
            images=len(selected),
            rows=len(rows),
            results_sha256=sha(out / "results.csv"),
            completed_utc=now(),
            **token,
        ),
    )
    from .analysis import analyze

    analyze(out / "results.csv", out)


def verify(args):
    rows = read(args.results)
    seen = set()
    checked = 0
    references = []
    for name in [
        "main_rendered.csv",
        "main_photographs.csv",
        "pipeline_development.csv",
        "controls.csv",
        "development.csv",
    ]:
        references += read(ROOT / "reference_results" / name)
    index = {}
    for r in references:
        key = (
            r["dataset"],
            r["study"],
            r["image_id"],
            r["method"],
            r.get("method_label", "") if r["study"] == "sweep" else "",
        )
        index[key] = r
    for row in rows:
        image = ROOT / row["prepared_image"]
        pixels = np.asarray(Image.open(image))
        assert hashlib.sha256(pixels.tobytes()).hexdigest() == row["prepared_sha256"]
        assert sha(ROOT / row["ocr_text"]) == row["ocr_sha256"]
        item = next(
            i
            for i in datasets.manifest(row["dataset"])
            if i["image_id"] == row["image_id"]
        )
        truth = normalize_text((ROOT / item["transcript_path"]).read_text())
        hyp = normalize_text((ROOT / row["ocr_text"]).read_text())
        if row["ocr_text"] not in seen:
            assert edit_distance(truth, hyp) == int(row["char_edits"])
            assert edit_distance(truth.split(), hyp.split()) == int(row["word_edits"])
            seen.add(row["ocr_text"])
        key = (
            row["dataset"],
            row["study"],
            row["image_id"],
            row["method"],
            row.get("method_label", "") if row["study"] == "sweep" else "",
        )
        expected = index.get(key)
        if expected:
            for field in [
                "prepared_sha256",
                "char_edits",
                "ref_chars",
                "word_edits",
                "ref_words",
            ]:
                if expected.get(field):
                    assert str(row[field]) == str(expected[field]), (
                        key,
                        field,
                        row[field],
                        expected[field],
                    )
            for field in ["psnr_db", "ssim", "text_ssim"]:
                if expected.get(field) not in ["", None]:
                    assert abs(float(row[field]) - float(expected[field])) < 1e-9, (
                        key,
                        field,
                    )
            checked += 1
        elif args.strict_reference:
            raise RuntimeError("No matching current reference row: " + str(key))
    result = dict(
        status="passed",
        rows=len(rows),
        unique_ocr_outputs_independently_checked=len(seen),
        matching_reference_rows=checked,
        results_sha256=sha(args.results),
    )
    save(args.results.parent / "verification.json", result)
    print(json.dumps(result, indent=2))


def benchmark(args):
    import resource

    initialize()
    preflight()
    settings = load(ROOT / "configs/selected.json")
    methods = settings["methods"]
    items = datasets.manifest("photographs", "eval")
    chosen = [i for i in items if i["image_id"] in args.image_ids.split(",")]
    if len(chosen) != len(set(args.image_ids.split(","))):
        raise ValueError("Unknown benchmark image")
    out = args.out.resolve()
    records = []

    def cpu():
        return sum(
            r.ru_utime + r.ru_stime
            for r in [
                resource.getrusage(resource.RUSAGE_SELF),
                resource.getrusage(resource.RUSAGE_CHILDREN),
            ]
        )

    def execute(item, method, repeat):
        rgb = load_rgb(ROOT / item["input_image"])
        folder = out / "raw" / f'{item["image_id"]}_{method}_{repeat}'
        start = time.perf_counter()
        before = cpu()
        calls = 0
        if method == "Wiener":
            candidates = []
            for idx, spec in enumerate(operators.bank_settings(methods["WienerBank"])):
                pixels = operators.apply(rgb, spec)
                info = recognize(pixels, folder, str(idx))
                calls += 1
                candidates.append(
                    dict(
                        setting=spec,
                        pixels=pixels,
                        confidence=info["confidence"],
                        highpass_std=operators.highpass_std(pixels),
                    )
                )
            pixels = operators.choose_candidate(candidates, methods["WienerBank"])[
                "pixels"
            ]
        else:
            spec = (
                dict(mode="identity")
                if method == "Untreated"
                else (
                    methods["Unsharp"]
                    if method == "Unsharp"
                    else settings["fixed_controls"]["fixed_tunedK"]
                )
            )
            pixels = operators.apply(rgb, spec)
            recognize(pixels, folder, "output")
            calls = 1
        return dict(
            image_id=item["image_id"],
            method=method,
            repeat=repeat,
            wall_seconds=time.perf_counter() - start,
            cpu_seconds=cpu() - before,
            ocr_calls=calls,
            prepared_sha256=hashlib.sha256(pixels.tobytes()).hexdigest(),
        )

    labels = ["Untreated", "Unsharp", "FixedWiener", "Wiener"]
    for method in labels:
        execute(chosen[len(chosen) // 2], method, "warmup")
    for repeat in range(1, args.repeats + 1):
        for item in chosen:
            for method in labels:
                records.append(execute(item, method, repeat))
                write(out / "runtime.csv", records)
                print(item["image_id"], method, repeat, flush=True)
    summary = []
    for method in labels:
        group = [r for r in records if r["method"] == method]
        values = [r["wall_seconds"] for r in group]
        summary.append(
            dict(
                method=method,
                images=len(chosen),
                repeats=args.repeats,
                ocr_calls=group[0]["ocr_calls"],
                median_wall_seconds=float(np.median(values)),
                q25_wall_seconds=float(np.percentile(values, 25)),
                q75_wall_seconds=float(np.percentile(values, 75)),
                median_cpu_seconds=float(np.median([r["cpu_seconds"] for r in group])),
            )
        )
    write(out / "runtime_summary.csv", summary)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    s = sub.add_parser("doctor")
    s.add_argument("--allow-engine-drift", action="store_true")
    s = sub.add_parser("prepare")
    s.add_argument(
        "--dataset", choices=["all", "rendered", "photographs"], default="all"
    )
    s.add_argument("--force", action="store_true")
    s.add_argument("--recompute-registration", action="store_true")
    s = sub.add_parser("run")
    s.add_argument(
        "--study", choices=["main", "sweep", "pipeline-dev", "controls"], default="main"
    )
    s.add_argument(
        "--dataset", choices=["all", "rendered", "photographs"], default="all"
    )
    s.add_argument("--split", choices=["dev", "eval", "all"], default="eval")
    s.add_argument("--out", type=Path, required=True)
    s.add_argument("--workers", type=int, default=4)
    s.add_argument("--image-id")
    s.add_argument("--limit", type=int)
    s.add_argument("--force", action="store_true")
    s.add_argument("--allow-engine-drift", action="store_true")
    s.add_argument("--settings", type=Path, default=ROOT / "configs/selected.json")
    s = sub.add_parser("select")
    s.add_argument("--results", type=Path, required=True)
    s.add_argument("--pipeline-results", type=Path)
    s.add_argument("--out", type=Path, required=True)
    s = sub.add_parser("analyze")
    s.add_argument("--results", type=Path, required=True)
    s.add_argument("--out", type=Path, required=True)
    s = sub.add_parser("verify")
    s.add_argument("--results", type=Path, required=True)
    s.add_argument("--strict-reference", action="store_true")
    s = sub.add_parser("benchmark")
    s.add_argument("--out", type=Path, required=True)
    s.add_argument("--image-ids", default="pic_p01_blur,pic_p06_blur,pic_p11_blur")
    s.add_argument("--repeats", type=int, default=3)
    args = p.parse_args()
    if args.command == "doctor":
        print(json.dumps(preflight(args.allow_engine_drift), indent=2))
    elif args.command == "prepare":
        datasets.prepare(args.dataset, args.force, args.recompute_registration)
    elif args.command == "run":
        run(args)
    elif args.command == "select":
        save(
            args.out,
            selection.select_development(
                read(args.results),
                read(args.pipeline_results) if args.pipeline_results else None,
            ),
        )
        print("Saved development-only selection:", args.out)
    elif args.command == "analyze":
        from .analysis import analyze

        analyze(args.results, args.out)
    elif args.command == "verify":
        verify(args)
    elif args.command == "benchmark":
        benchmark(args)


if __name__ == "__main__":
    main()
