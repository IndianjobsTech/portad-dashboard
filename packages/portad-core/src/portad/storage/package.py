"""Package reader/writer (Spec §2). Directory packages are normative."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from portad.model import Manifest

from .checksums import DEFAULT_CHECKSUMS_FILE, ChecksumsFile, build_checksums

PACKAGE_SUFFIX = ".portad"
MANIFEST_FILE = "manifest.json"
PARTIAL_SUFFIX = ".part"


def _atomic_write_text(target: Path, text: str) -> Path:
    """Write via a temp file + rename so an interrupted write never leaves a
    half-readable artifact behind (checkpoint/resume depends on this)."""
    tmp = target.with_name(target.name + PARTIAL_SUFFIX)
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, target)
    return target


def _atomic_write_bytes(target: Path, data: bytes) -> Path:
    tmp = target.with_name(target.name + PARTIAL_SUFFIX)
    tmp.write_bytes(data)
    os.replace(tmp, target)
    return target



class PackageError(Exception):
    """Raised when a package is missing, malformed, or unsupported."""


def is_package_dir(path: Path) -> bool:
    return path.is_dir() and (path / MANIFEST_FILE).is_file()


class PackageWriter:
    """Writes a ``.portad`` directory package (Spec §2, §3, §12)."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root)

    def create(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)

    def write_manifest(self, manifest: Manifest) -> Path:
        target = self.root / MANIFEST_FILE
        return _atomic_write_text(target, manifest.model_dump_json(indent=2) + "\n")

    def write_json(self, name: str, payload: Any) -> Path:
        target = self.root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        return _atomic_write_text(
            target, json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
        )

    def write_jsonl(self, name: str, entities: list[Any]) -> Path:
        """Write newline-delimited entities (Spec §2.2 for large datasets)."""
        target = self.root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        lines = [json.dumps(entity, ensure_ascii=False) for entity in entities]
        return _atomic_write_text(
            target, "\n".join(lines) + ("\n" if lines else "")
        )

    def write_bytes(self, name: str, data: bytes) -> Path:
        """Write a binary payload (attachment contents, Spec §9)."""
        target = self.root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        return _atomic_write_bytes(target, data)

    def write_checksums(
        self, exclude: tuple[str, ...] = (DEFAULT_CHECKSUMS_FILE,)
    ) -> ChecksumsFile:
        self.remove_partials()
        checksums = build_checksums(self.root, exclude=exclude)
        _atomic_write_text(
            self.root / DEFAULT_CHECKSUMS_FILE,
            checksums.model_dump_json(indent=2) + "\n",
        )
        return checksums

    def remove_partials(self) -> None:
        """Drop stale ``*.part`` files left by a crashed writer so they can
        never be swept into the checksum inventory."""
        for partial in self.root.rglob(f"*{PARTIAL_SUFFIX}"):
            try:
                partial.unlink()
            except OSError:
                pass


class PackageReader:
    """Reads a ``.portad`` directory package."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root)

    def _require(self, name: str) -> Path:
        path = self.root / name
        if not path.is_file():
            raise PackageError(f"missing {name} — not a PortaD package?")
        return path

    def load_manifest(self) -> Manifest:
        path = self._require(MANIFEST_FILE)
        try:
            return Manifest.model_validate_json(path.read_text(encoding="utf-8"))
        except ValueError as exc:
            raise PackageError(f"invalid manifest: {exc}") from exc

    def load_checksums(self) -> ChecksumsFile:
        path = self._require(DEFAULT_CHECKSUMS_FILE)
        try:
            return ChecksumsFile.model_validate_json(path.read_text(encoding="utf-8"))
        except ValueError as exc:
            raise PackageError(f"invalid checksums file: {exc}") from exc
