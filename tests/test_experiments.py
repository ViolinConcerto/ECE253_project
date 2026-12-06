"""Independent checks of scoring, study design, selection and portable inputs."""

import hashlib, random, unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from io import BytesIO
from PIL import Image, ImageOps
from collections import Counter
import numpy as np
from ocr253 import datasets, operators, selection
from ocr253.analysis import paired, analyze
from ocr253.experiments import jobs, single_methods
from ocr253.io import ROOT, load, read, sha, write
from ocr253.metrics import distance, edit_distance, exact_score
from ocr253.prep import to_gray, to_uint8


class Scoring(unittest.TestCase):
    def test_bitvector_matches_independent_dynamic_programming(self):
        rng = random.Random(253)
        for _ in range(250):
            a = "".join(rng.choices("aBé中 ,", k=rng.randrange(70)))
            b = "".join(rng.choices("aBé中 ,", k=rng.randrange(70)))
            self.assertEqual(distance(a, b), edit_distance(a, b))
            self.assertEqual(
                distance(a.split(), b.split()), edit_distance(a.split(), b.split())
            )

    def test_normalization_and_long_insertion(self):
        self.assertEqual(
            exact_score("ﬁ  CAT\nend.", "fi CAT end."),
            exact_score("fi CAT end.", "fi CAT end."),
        )
        self.assertGreater(exact_score("a", "abcd")["cer"], 1)
        self.assertGreater(exact_score("CAT", "cat")["char_edits"], 0)


class StudyDesign(unittest.TestCase):
    def test_splits_are_by_source_page(self):
        rows = datasets.manifest("rendered")
        self.assertEqual(len(rows), 300)
        self.assertEqual(Counter(r["split"] for r in rows), {"dev": 120, "eval": 180})
        dev = {r["page_id"] for r in rows if r["split"] == "dev"}
        ev = {r["page_id"] for r in rows if r["split"] == "eval"}
        self.assertFalse(dev & ev)
        for page in dev | ev:
            self.assertEqual(sum(r["page_id"] == page for r in rows), 30)

    def test_study_counts(self):
        self.assertEqual(
            sum(
                len(single_methods(i))
                + (8 if i["condition"] in selection.COMPOUNDS else 0)
                for i in jobs("main", "rendered", "eval")
            ),
            744,
        )
        self.assertEqual(
            sum(
                len(single_methods(i)) + 8 for i in jobs("main", "photographs", "eval")
            ),
            616,
        )
        self.assertEqual(
            sum(
                sum(
                    len(selection.grid()[m])
                    for m in selection.operators(i["condition"])
                )
                for i in jobs("sweep", "rendered", "dev")
            ),
            4600,
        )
        self.assertEqual(8 * len(jobs("pipeline-dev", "rendered", "dev")), 224)
        self.assertEqual(len(datasets.manifest("photographs", "eval")), 55)

    def test_evaluation_cannot_select_parameters(self):
        with self.assertRaises(ValueError):
            selection.select_development([{"split": "eval"}])
        with self.assertRaises(ValueError):
            jobs("sweep", "photographs", "dev")

    def test_saved_development_reproduces_frozen_selection(self):
        selected = selection.select_development(
            read(ROOT / "reference_results/development.csv"),
            read(ROOT / "reference_results/pipeline_development.csv"),
        )
        expected = load(ROOT / "configs/selected.json")
        self.assertEqual(selected["methods"], expected["methods"])
        self.assertEqual(selected["fixed_controls"], expected["fixed_controls"])
        self.assertEqual(selected["compound_selected"], "Full")
        self.assertFalse(selected["compound_uses_normal_safety_constraint"])
        self.assertEqual(selected["active_fixed_safety_eligible"], 0)
        self.assertEqual(selected["clahe_unrestricted_policy"], "Untreated")


class InputsAndSelection(unittest.TestCase):
    def test_public_photo_archive_metadata_and_pixels(self):
        metadata = load(ROOT / "configs/photo_archive.json")
        self.assertEqual(sha(ROOT / metadata["archive"]), metadata["sha256"])
        expected = {item["path"]: item for item in metadata["members"]}
        with ZipFile(ROOT / metadata["archive"]) as archive:
            self.assertEqual(len(archive.namelist()), 60)
            for member in archive.namelist():
                payload = archive.read(member)
                self.assertEqual(
                    hashlib.sha256(payload).hexdigest(), expected[member]["sha256"]
                )
                with Image.open(BytesIO(payload)) as image:
                    self.assertLessEqual(set(image.getexif()), {274})
                    rgb = ImageOps.exif_transpose(image).convert("RGB")
                    self.assertEqual(
                        hashlib.sha256(np.asarray(rgb).tobytes()).hexdigest(),
                        expected[member]["oriented_rgb_sha256"],
                    )

    def test_portable_source_bytes(self):
        for row in datasets.manifest("photographs"):
            self.assertEqual(sha(ROOT / row["source_image"]), row["source_sha256"])
            self.assertEqual(
                sha(ROOT / row["transcript_path"]), row["transcript_sha256"]
            )
        recipe = load(ROOT / "configs/rendered.json")
        for page in recipe["pages"]:
            self.assertEqual(sha(ROOT / page["font"]), page["font_sha256"])

    def test_bank_selection_guard_and_identity(self):
        identity = dict(
            setting={"mode": "identity", "label": "identity"},
            confidence=90.0,
            highpass_std=2.0,
        )
        noisy = dict(
            setting={"mode": "wiener", "label": "a"}, confidence=99.0, highpass_std=8.0
        )
        good = dict(
            setting={"mode": "wiener", "label": "b"}, confidence=93.0, highpass_std=3.0
        )
        p = dict(ringing_ratio_max=2.0, confidence_gain_threshold=0)
        self.assertIs(operators.choose_candidate([identity, noisy, good], p), good)
        self.assertIs(operators.choose_candidate([identity, noisy], p), identity)
        p["confidence_gain_threshold"] = 5
        self.assertIs(operators.choose_candidate([identity, good], p), identity)

    def test_bootstrap_preserves_paired_source_pages(self):
        rows = []
        for page in ["p1", "p2"]:
            for n in range(3):
                for m, e in [("Untreated", 10), ("Full", 5)]:
                    rows.append(
                        dict(
                            page_id=page,
                            image_id=f"{page}_{n}",
                            method=m,
                            char_edits=e,
                            ref_chars=100,
                        )
                    )
        result = paired(rows, "Full", "Untreated")
        self.assertEqual(result["delta_cer_pp"], -5.0)
        self.assertEqual(result["ci95_low_pp"], -5.0)
        self.assertEqual(result["source_pages"], 2)

    def test_native_float_and_quantization(self):
        x = np.array([[[1, 2, 3], [200, 100, 50]]], dtype=np.uint8)
        self.assertEqual(to_gray(x).dtype, np.float32)
        self.assertTrue(
            np.array_equal(
                operators.apply(x, {"mode": "identity"}), to_uint8(to_gray(x))
            )
        )


class AnalysisOutputs(unittest.TestCase):
    def test_control_analysis_removes_empty_and_stale_tables(self):
        with TemporaryDirectory() as directory:
            base = Path(directory)
            source = base / "input.csv"
            row = read(ROOT / "reference_results/controls.csv")[0]
            write(source, [row])
            out = base / "analysis"
            out.mkdir()
            (out / "parameter_summary.csv").write_text("obsolete result")
            analyze(source, out)
            self.assertEqual({path.name for path in out.iterdir()}, {"summary.csv"})
            self.assertEqual(read(out / "summary.csv")[0]["images"], "1")

    def test_analysis_preserves_input_when_output_name_collides(self):
        with TemporaryDirectory() as directory:
            out = Path(directory)
            source = out / "parameter_summary.csv"
            write(source, [read(ROOT / "reference_results/controls.csv")[0]])
            original = source.read_bytes()
            with self.assertRaisesRegex(ValueError, "overwrite the input"):
                analyze(source, out)
            self.assertEqual(source.read_bytes(), original)

    def test_empty_experiment_is_rejected(self):
        with TemporaryDirectory() as directory:
            base = Path(directory)
            source = base / "input.csv"
            write(source, [])
            with self.assertRaisesRegex(ValueError, "empty experiment"):
                analyze(source, base / "analysis")


if __name__ == "__main__":
    unittest.main()
