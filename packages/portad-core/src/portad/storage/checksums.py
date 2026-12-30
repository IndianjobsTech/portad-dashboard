"""``checksums.json`` — build and verify (Spec §12)."""

from __future__ import annotations

import hashlib
from collections.abc import Iterable
from pathlib import Path

from pydantic import BaseModel, Field, field_validator

DEFAULT_CHECKSUMS_FILE = "checksums.json"
IGNORE_FILE = ".portad-ignore"


class ChecksumEntry(BaseModel):
    path: str
    sha256: str
    bytes: int = Field(ge=0)

    @field_validator("path")
    @classmethod
    def _relative_posix(cls, value: str) -> str:
        if value.startswith("/") or "\\" in value or ".." in value.split("/"):
            raise ValueError("path must be a relative POSIX path without '..' (Spec §12.2)")
        return value

    @field_validator("sha256")
    @classmethod
    def _hex(cls, value: str) -> str:
        normalized = value.lower()
        if len(normalized) != 64 or any(c not in "0123456789abcdef" for c in normalized):
            raise ValueError("sha256 must be 64 lowercase hex characters")
        return normalized


class ChecksumsFile(BaseModel):
    algorithm: str = "sha256"
    entries: list[ChecksumEntry] = Field(default_factory=list)

    @field_validator("algorithm")
    @classmethod
    def _algorithm(cls, value: str) -> str:
        if value != "sha256":
            raise ValueError("algorithm must be 'sha256' in Spec v0.1 (§12.2)")
        return value

    @field_validator("entries")
    @classmethod
    def _sorted_unique(cls, value: list[ChecksumEntry]) -> list[ChecksumEntry]:
        paths = [entry.path for entry in value]
        if paths != sorted(paths):
            raise ValueError("entries MUST be sorted by path (Spec §12.2)")
        if len(paths) != len(set(paths)):
            raise ValueError("duplicate paths in entries")
        return value


def sha256_file(path: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


def _read_ignore(package_dir: Path) -> set[str]:
    ignore = package_dir / IGNORE_FILE
    if not ignore.is_file():
        return set()
    lines = ignore.read_text(encoding="utf-8").splitlines()
    return {line.strip() for line in lines if line.strip() and not line.startswith("#")}


def build_checksums(
    package_dir: Path,
    exclude: Iterable[str] = (DEFAULT_CHECKSUMS_FILE,),
) -> ChecksumsFile:
    """Hash every file in the package, sorted by relative path (Spec §12.2)."""
    excluded = set(exclude) | _read_ignore(package_dir)
    entries: list[ChecksumEntry] = []
    for path in sorted(package_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(package_dir).as_posix()
        if rel in excluded:
            continue
        digest, size = sha256_file(path)
        entries.append(ChecksumEntry(path=rel, sha256=digest, bytes=size))
    entries.sort(key=lambda entry: entry.path)
    return ChecksumsFile(entries=entries)


def verify_checksums(package_dir: Path, checksums: ChecksumsFile) -> tuple[list[str], list[str]]:
    """Return ``(errors, warnings)``: mismatches/missing vs. uncovered files (Spec §15.3)."""
    errors: list[str] = []
    warnings: list[str] = []
    excluded = {DEFAULT_CHECKSUMS_FILE} | _read_ignore(package_dir)
    listed: set[str] = set()

    for entry in checksums.entries:
        listed.add(entry.path)
        path = package_dir / entry.path
        if not path.is_file():
            errors.append(f"missing file listed in checksums: {entry.path}")
            continue
        digest, size = sha256_file(path)
        if digest != entry.sha256:
            errors.append(f"checksum mismatch: {entry.path}")
        elif size != entry.bytes:
            errors.append(f"size mismatch: {entry.path}")

    for path in sorted(package_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(package_dir).as_posix()
        if rel not in listed and rel not in excluded:
            warnings.append(f"file not covered by checksums: {rel}")

    return errors, warnings
