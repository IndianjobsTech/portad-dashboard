"""Package integrity and malformed-input regression tests (Issue #7, Spec §12, §15).

Verifies that corrupted, incomplete, malformed, or hostile packages fail safely,
with structured errors that do not crash the engine or leak sensitive credentials.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from portad.model import Manifest, ManifestOrigin, Producer, new_id
from portad.storage import MANIFEST_FILE, PackageWriter
from portad.validation import validate_package


def _create_minimal_package(
    root: Path,
    *,
    files: dict[str, list[dict] | str] | None = None,
    objects: dict[str, int] | None = None,
    spec_version: str = "0.1",
    include_manifest: bool = True,
    include_checksums: bool = True,
) -> Path:
    """Helper to assemble a valid or deliberately broken test package."""
    root.mkdir(parents=True, exist_ok=True)

    if files:
        for name, content in files.items():
            dest = root / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(content, str):
                dest.write_text(content, encoding="utf-8")
            elif isinstance(content, bytes):
                dest.write_bytes(content)
            else:
                dest.write_text(json.dumps(content, indent=2), encoding="utf-8")

    if include_manifest:
        manifest = Manifest(
            version=spec_version,
            created_at=datetime(2026, 9, 28, tzinfo=UTC),
            producer=Producer(tool="portad", version="0.1.0"),
            source=ManifestOrigin(provider="notion", adapter="notion@0.1.0"),
            objects=objects or {},
        )
        (root / MANIFEST_FILE).write_text(manifest.model_dump_json(indent=2), encoding="utf-8")

    if include_checksums:
        writer = PackageWriter(root)
        writer.write_checksums()

    return root


def test_missing_manifest_fails_safely(tmp_path: Path) -> None:
    pkg = _create_minimal_package(tmp_path / "nomanifest.portad", include_manifest=False)
    report = validate_package(pkg)
    assert not report.ok
    assert any(issue.code == "MISSING_MANIFEST" for issue in report.errors)


def test_malformed_json_manifest_fails_safely(tmp_path: Path) -> None:
    pkg = tmp_path / "broken_manifest.portad"
    pkg.mkdir(parents=True, exist_ok=True)
    (pkg / MANIFEST_FILE).write_text("{not-valid-json", encoding="utf-8")
    report = validate_package(pkg)
    assert not report.ok
    assert any(issue.code == "INVALID_MANIFEST" for issue in report.errors)


def test_missing_checksums_file_fails_safely(tmp_path: Path) -> None:
    pkg = _create_minimal_package(
        tmp_path / "nochecksums.portad",
        files={"pages.json": [{"id": new_id("page"), "type": "page", "title": "P"}]},
        objects={"page": 1},
        include_checksums=False,
    )
    report = validate_package(pkg)
    assert not report.ok
    assert any(issue.code == "MISSING_CHECKSUMS" for issue in report.errors)


def test_malformed_json_entity_file_fails_safely(tmp_path: Path) -> None:
    pkg = _create_minimal_package(
        tmp_path / "corrupt_json.portad",
        files={"pages.json": "[\n  {\"id\": \"page_01\",\n  BROKEN\n]"},
        objects={"page": 1},
    )
    report = validate_package(pkg)
    assert not report.ok
    assert any(issue.code == "MALFORMED_FILE" for issue in report.errors)


def test_malformed_jsonl_record_fails_safely(tmp_path: Path) -> None:
    pkg = _create_minimal_package(
        tmp_path / "corrupt_jsonl.portad",
        files={"records.jsonl": '{"id": "rec_1", "type": "database_record"}\n{not-json}\n'},
        objects={"database_record": 1},
    )
    report = validate_package(pkg)
    assert not report.ok
    assert any(
        issue.code == "MALFORMED_FILE" and "records.jsonl:2" in issue.message
        for issue in report.errors
    )


def test_bad_utf8_encoding_fails_safely(tmp_path: Path) -> None:
    pkg = tmp_path / "bad_encoding.portad"
    pkg.mkdir(parents=True, exist_ok=True)
    (pkg / "pages.json").write_bytes(b"\xff\xfe\x00\x00")
    manifest = Manifest(
        version="0.1",
        created_at=datetime(2026, 9, 28, tzinfo=UTC),
        producer=Producer(tool="portad", version="0.1.0"),
        source=ManifestOrigin(provider="notion", adapter="notion@0.1.0"),
        objects={"page": 1},
    )
    (pkg / MANIFEST_FILE).write_text(manifest.model_dump_json(indent=2), encoding="utf-8")
    writer = PackageWriter(pkg)
    writer.write_checksums()

    report = validate_package(pkg)
    assert not report.ok
    assert any(issue.code == "BAD_ENCODING" for issue in report.errors)


def test_non_dict_entity_item_fails_safely(tmp_path: Path) -> None:
    pkg = _create_minimal_package(
        tmp_path / "non_dict.portad",
        files={"pages.json": ["just-a-string-not-an-object", 12345]},
        objects={"page": 2},
    )
    report = validate_package(pkg)
    assert not report.ok
    assert any(issue.code == "MALFORMED_ENTITY" for issue in report.errors)


def test_missing_required_entity_fields_reported(tmp_path: Path) -> None:
    pkg = _create_minimal_package(
        tmp_path / "missing_fields.portad",
        files={"pages.json": [{"id": new_id("page")}]},  # missing 'type', 'created_at', 'source'
        objects={"page": 1},
    )
    report = validate_package(pkg)
    assert not report.ok
    assert any(issue.code == "INVALID_ENTITY" for issue in report.errors)


def test_zip_file_validation_gives_clear_guidance(tmp_path: Path) -> None:
    archive = tmp_path / "package.zip"
    archive.write_bytes(b"PK\x05\x06" + b"\x00" * 18)
    report = validate_package(archive)
    assert not report.ok
    assert any(issue.code == "UNSUPPORTED_ARCHIVE" for issue in report.errors)


def test_non_existent_package_fails_safely(tmp_path: Path) -> None:
    report = validate_package(tmp_path / "does_not_exist.portad")
    assert not report.ok
    assert any(issue.code == "NOT_FOUND" for issue in report.errors)


def test_validation_errors_redact_or_omit_secrets(tmp_path: Path) -> None:
    """Verifies that untrusted tokens in payloads are omitted from error messages."""
    secret_token = "secret_notion_api_token_xyz987654321"
    pkg = _create_minimal_package(
        tmp_path / "secret_exposure.portad",
        files={
            "pages.json": [
                {
                    "id": new_id("page"),
                    "type": "page",
                    "title": "Secret Page",
                    "created_at": "invalid-timestamp",
                    "source": {"provider": "notion", "source_id": "abc"},
                    "token": secret_token,
                }
            ]
        },
        objects={"page": 1},
    )
    report = validate_package(pkg)
    assert not report.ok
    combined_messages = " ".join(issue.message for issue in report.errors)
    assert secret_token not in combined_messages
