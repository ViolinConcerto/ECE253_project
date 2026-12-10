"""Source integrity, page-disjoint evaluation and external experiment coverage."""

import hashlib, json, unittest, zlib
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from io import BytesIO
from zipfile import ZipFile, ZIP_DEFLATED
from collections import Counter
from ocr253 import smartdoc, datasets, selection
from ocr253.experiments import jobs, single_methods
from ocr253.io import ROOT, read, save
import cv2
import numpy as np


class PaperGeometry(unittest.TestCase):
    def test_purple_backdrop_and_thin_guide_line_do_not_move_paper_corners(self):
        rgb = np.full((1000, 700, 3), [100, 20, 80], dtype=np.uint8)
        corners = np.array(
            [[120, 120], [580, 110], [600, 850], [100, 860]], dtype=np.int32
        )
        cv2.fillConvexPoly(rgb, corners, (120, 120, 180))
        cv2.line(rgb, (580, 0), (580, 150), (255, 255, 255), 2)
        found = smartdoc.paper_quad(rgb)
        self.assertTrue(np.all(np.linalg.norm(found - corners, axis=1) < 8))

    def test_unsegmented_frame_is_rejected(self):
        with self.assertRaisesRegex(RuntimeError, "registration failed"):
            smartdoc.paper_quad(np.ones((1000, 700, 3), dtype=np.uint8) * 200)


class ExternalDesign(unittest.TestCase):
    def test_source_pages_never_cross_splits_or_devices(self):
        rows = datasets.manifest("smartdoc")
        self.assertEqual(len(rows), 140)
        self.assertEqual(Counter(r["split"] for r in rows), {"dev": 56, "eval": 84})
        self.assertEqual(sum(r["derived_stress"] == "True" for r in rows), 20)
        dev = {r["page_id"] for r in rows if r["split"] == "dev"}
        ev = {r["page_id"] for r in rows if r["split"] == "eval"}
        self.assertFalse(dev & ev)
        for page in dev | ev:
            rr = [r for r in rows if r["page_id"] == page]
            self.assertEqual(len(rr), 14)
            self.assertEqual(len({r["transcript_sha256"] for r in rr}), 1)
            self.assertEqual(len({r["device"] for r in rr}), 2)

    def test_every_report_study_has_external_inputs(self):
        self.assertEqual(
            sum(len(single_methods(i)) + 8 for i in jobs("main", "smartdoc", "eval")),
            936,
        )
        self.assertEqual(
            sum(
                sum(
                    len(selection.grid()[m])
                    for m in selection.operators(i["condition"])
                )
                for i in jobs("sweep", "smartdoc", "dev")
            ),
            2312,
        )
        self.assertEqual(len(jobs("pipeline-dev", "smartdoc", "dev")) * 8, 64)
        self.assertEqual(len(jobs("controls", "smartdoc", "eval")) * 3, 252)
        with self.assertRaises(ValueError):
            jobs("sweep", "smartdoc", "eval")


class DownloadIntegrity(unittest.TestCase):
    def test_extracts_pinned_member_and_rejects_hash_drift(self):
        content = "Official transcript: fi café.\n".encode()
        buf = BytesIO()
        with ZipFile(buf, "w", ZIP_DEFLATED) as z:
            z.writestr("dataset/page_1.txt", content)
        blob = buf.getvalue()
        with ZipFile(BytesIO(blob)) as z:
            info = z.infolist()[0]
        entry = dict(
            local_path="data/smartdoc/source/page_1.txt",
            header_offset=info.header_offset,
            compression=info.compress_type,
            compressed_size=info.compress_size,
            size=info.file_size,
            crc32=f"{info.CRC:08x}",
            sha256=hashlib.sha256(content).hexdigest(),
        )
        with TemporaryDirectory() as tmp, patch.object(
            smartdoc, "ROOT", Path(tmp)
        ), patch.object(
            smartdoc,
            "byte_range",
            side_effect=lambda url, start, length: blob[start : start + length],
        ):
            path = Path(tmp) / "configs/smartdoc.json"
            save(
                path,
                dict(source_url="https://example.invalid/frozen.zip", entries=[entry]),
            )
            smartdoc.fetch(1)
            self.assertEqual((Path(tmp) / entry["local_path"]).read_bytes(), content)
            entry["sha256"] = "0" * 64
            save(
                path,
                dict(source_url="https://example.invalid/frozen.zip", entries=[entry]),
            )
            with self.assertRaisesRegex(RuntimeError, "hash drift"):
                smartdoc.fetch(1)


if __name__ == "__main__":
    unittest.main()
