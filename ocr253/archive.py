"""Verify and unpack the frozen photo archive without external unzip tools."""

from __future__ import annotations
import argparse
import hashlib
from pathlib import Path, PurePosixPath
from zipfile import ZipFile
from .io import ROOT, load, sha


def unpack(check_only=False):
    metadata = load(ROOT / "configs/photo_archive.json")
    path = ROOT / metadata["archive"]
    if not path.is_file():
        raise RuntimeError(
            "Missing data/pic.zip; install Git LFS and run git lfs pull."
        )
    with path.open("rb") as stream:
        if stream.read(64).startswith(b"version https://git-lfs.github.com/spec/v1"):
            raise RuntimeError(
                "data/pic.zip is an LFS pointer; run git lfs pull first."
            )
    if sha(path) != metadata["sha256"]:
        raise RuntimeError(
            "Photo archive hash mismatch; restore it using git lfs pull."
        )
    expected = {item["path"]: item for item in metadata["members"]}
    destination = ROOT / "data/photos/source"
    with ZipFile(path) as archive:
        members = [item for item in archive.infolist() if not item.is_dir()]
        if (
            len(members) != len(expected)
            or {item.filename for item in members} != expected.keys()
        ):
            raise RuntimeError("Photo archive member list mismatch")
        for item in members:
            relative = PurePosixPath(item.filename)
            if relative.is_absolute() or ".." in relative.parts:
                raise RuntimeError("Unsafe photo archive path")
            payload = archive.read(item)
            if hashlib.sha256(payload).hexdigest() != expected[item.filename]["sha256"]:
                raise RuntimeError(
                    "Photo archive member hash mismatch: " + item.filename
                )
            if not check_only:
                target = destination / Path(*relative.parts)
                if not target.resolve().is_relative_to(destination.resolve()):
                    raise RuntimeError("Photo extraction path escapes destination")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(payload)
    print(
        ("Verified" if check_only else "Verified and unpacked"),
        len(expected),
        "photographs",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-only", action="store_true")
    unpack(parser.parse_args().check_only)


if __name__ == "__main__":
    main()
