"""Checksum tests (Spec §12)."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from portad.storage import (
    DEFAULT_CHECKSUMS_FILE,
    ChecksumEntry,
    ChecksumsFile,
    PackageReader,
    build_checksums,
    verify_checksums,
)


def test_build_covers_all_files_sorted(package_dir: Path) -> None:
    checksums = build_checksums(package_dir)
    paths = [entry.path for entry in checksums.entries]
    assert paths == sorted(paths)
    assert "manifest.json" in paths
    assert "pages.json" in paths
    assert DEFAULT_CHECKSUMS_FILE not in paths


def test_verify_clean_package(package_dir: Path) -> None:
    checksums = build_checksums(package_dir)
    errors, warnings = verify_checksums(package_dir, checksums)
    assert errors == []
    assert warnings == []


def test_tampering_detected(tampered_package: Path) -> None:
    # checksums.json still holds the pre-tamper hashes written by PackageWriter.
    stored = PackageReader(tampered_package).load_checksums()
    errors, _ = verify_checksums(tampered_package, stored)
    assert any("checksum mismatch" in error and "pages.json" in error for error in errors)


def test_uncovered_file_warns(package_dir: Path) -> None:
    checksums = build_checksums(package_dir)
    (package_dir / "report.json").write_text("{}", encoding="utf-8")
    errors, warnings = verify_checksums(package_dir, checksums)
    assert errors == []
    assert any("report.json" in warning for warning in warnings)


def test_portad_ignore_suppresses_warning(package_dir: Path) -> None:
    (package_dir / ".portad-ignore").write_text("# transient\nreport.json\n", encoding="utf-8")
    checksums = build_checksums(package_dir)
    (package_dir / "report.json").write_text("{}", encoding="utf-8")
    errors, warnings = verify_checksums(package_dir, checksums)
    assert errors == []
    assert warnings == []


def test_unsorted_entries_rejected() -> None:
    with pytest.raises(ValidationError, match="sorted"):
        ChecksumsFile(
            entries=[
                ChecksumEntry(path="b.json", sha256="a" * 64, bytes=1),
                ChecksumEntry(path="a.json", sha256="b" * 64, bytes=1),
            ]
        )


def test_absolute_path_rejected() -> None:
    with pytest.raises(ValidationError, match="relative"):
        ChecksumEntry(path="/etc/passwd", sha256="a" * 64, bytes=1)


def test_bad_hash_rejected() -> None:
    with pytest.raises(ValidationError, match="sha256"):
        ChecksumEntry(path="a.json", sha256="xyz", bytes=1)
