"""Checkpoint/resume (review §4.6, DoD §6.5): interrupted migrations continue."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import httpx
import pytest

from portad.adapters.huly import HulyAdapter
from portad.adapters.notion import NotionAdapter
from portad.core import CheckpointStore
from portad.storage import PackageWriter, is_package_dir
from portad.validation import validate_package
from tests.conftest import (
    FIXED_BINARY,
    make_manifest,
    make_notion_client,
    mock_notion_media_dns,
    notion_handler,
)

# --- checkpoint store -------------------------------------------------------


def _store(tmp_path: Path, output: Path, detail: Path | None = None) -> CheckpointStore:
    return CheckpointStore.create(
        "export", "notion", output, detail=detail, root=tmp_path / "state"
    )


def test_store_persists_phases_and_summary(tmp_path: Path) -> None:
    output = tmp_path / "out.portad"
    store = _store(tmp_path, output)
    assert not store.adopted and not store.complete

    store.mark("fetched", pages=2)
    store.finish(objects={"page": 2})

    reopened = _store(tmp_path, output)
    assert reopened.adopted and reopened.complete
    assert reopened.phases == ["fetched"]
    assert reopened.phase("fetched")["pages"] == 2
    assert reopened.summary == {"objects": {"page": 2}}
    assert reopened.path.is_file()


def test_store_only_adopts_an_identical_run(tmp_path: Path) -> None:
    first = _store(tmp_path, tmp_path / "out.portad")
    first.mark("fetched")
    first.finish()

    other_output = _store(tmp_path, tmp_path / "other.portad")
    assert other_output.adopted is False

    other_detail = _store(tmp_path, tmp_path / "out.portad", detail=tmp_path / "src.portad")
    assert other_detail.adopted is False


def test_store_reset_starts_over(tmp_path: Path) -> None:
    output = tmp_path / "out.portad"
    store = _store(tmp_path, output)
    store.mark("fetched")
    store.finish(objects={"page": 1})

    fresh = _store(tmp_path, output)
    assert fresh.adopted and fresh.complete
    fresh.reset()
    assert fresh.adopted is False
    assert not fresh.complete and fresh.phases == []
    assert _store(tmp_path, output).adopted is False  # reset rewrote the file


# --- export resume ----------------------------------------------------------


def _counting_client(counter: dict[str, int], monkeypatch: pytest.MonkeyPatch):
    mock_notion_media_dns(monkeypatch)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "prod-files-secure.s3.us-west-2.amazonaws.com":
            counter["downloads"] += 1
            return httpx.Response(200, content=FIXED_BINARY)
        return notion_handler(request)

    return make_notion_client(handler=handler)


def _crash_on_manifest() -> None:
    raise RuntimeError("simulated crash before the manifest was written")


def test_interrupted_export_resumes_without_downloading_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    counter = {"downloads": 0}
    client = _counting_client(counter, monkeypatch)
    package = tmp_path / "out.portad"
    store = _store(tmp_path, package)
    adapter = NotionAdapter(client)

    writer = PackageWriter(package)
    writer.create()
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(PackageWriter, "write_manifest", lambda *args: _crash_on_manifest())
        with pytest.raises(RuntimeError, match="simulated crash"):
            adapter.export(
                {"attachments": True, "resume": False, "checkpoint": store}, writer
            )

    # the expensive part finished before the crash and is on disk
    assert counter["downloads"] == 1
    assert (package / "manifest.json").is_file() is False
    assert store.phase("attachments") is not None
    assert not store.complete

    resumed = _store(tmp_path, package)
    assert resumed.adopted

    result = adapter.export(
        {"attachments": True, "resume": True, "checkpoint": resumed},
        PackageWriter(package),
    )

    assert counter["downloads"] == 1, "resume must not download anything again"
    assert result["reused_attachments"] == 1
    report = validate_package(package)
    assert report.ok, [issue.message for issue in report.errors]

    blobs = list((package / "attachments").iterdir())
    assert len(blobs) == 1
    entity = json.loads((package / "attachments.json").read_text(encoding="utf-8"))[0]
    assert entity["sha256"] == hashlib.sha256(blobs[0].read_bytes()).hexdigest()
    assert blobs[0].read_bytes() == FIXED_BINARY

    resumed.finish(objects=result["objects"])
    assert _store(tmp_path, package).complete


def test_fresh_export_still_downloads_everything(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    counter = {"downloads": 0}
    adapter = NotionAdapter(_counting_client(counter, monkeypatch))
    package = tmp_path / "out.portad"
    store = _store(tmp_path, package)

    for _ in range(2):
        writer = PackageWriter(package)
        writer.create()
        adapter.export({"attachments": True, "checkpoint": store}, writer)

    assert counter["downloads"] == 2, "without resume, nothing is reused"
    assert validate_package(package).ok


# --- import resume ----------------------------------------------------------


def _export_fixture(notion_client, tmp_path: Path) -> Path:
    root = tmp_path / "src.portad"
    writer = PackageWriter(root)
    writer.create()
    NotionAdapter(notion_client).export({"attachments": True}, writer)
    return root


def _files(root: Path) -> list[str]:
    return sorted(path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file())


def test_import_resume_reuses_files_instead_of_duplicating_them(
    notion_client, tmp_path: Path
) -> None:
    package = _export_fixture(notion_client, tmp_path)
    output = tmp_path / "huly-workspace"
    first = HulyAdapter().import_data(package, output)
    files_after_first = _files(output)

    store = CheckpointStore.create(
        "import", "huly", output, detail=package, root=tmp_path / "state"
    )
    second = HulyAdapter().import_data(
        package, output, config={"resume": True, "checkpoint": store}
    )

    assert _files(output) == files_after_first, "resume must not add files"
    assert second["files_written"] == first["files_written"]
    assert second["reused_files"] == second["files_written"] - 1  # report is always fresh
    assert not any(" (2)" in name for name in files_after_first)

    store.finish(files_written=second["files_written"])
    assert CheckpointStore.create(
        "import", "huly", output, detail=package, root=tmp_path / "state"
    ).complete


def test_import_without_resume_keeps_duplicating_files(notion_client, tmp_path: Path) -> None:
    package = _export_fixture(notion_client, tmp_path)
    output = tmp_path / "huly-workspace"
    HulyAdapter().import_data(package, output)
    second = HulyAdapter().import_data(package, output)

    assert second["reused_files"] == 0
    assert second["files_written"] > 0
    assert any(" (2)" in name for name in _files(output))


# --- atomic package writes --------------------------------------------------


def test_package_writes_leave_no_partial_files(tmp_path: Path) -> None:
    package = tmp_path / "out.portad"
    writer = PackageWriter(package)
    writer.create()
    writer.write_json("pages.json", [])
    writer.write_bytes("attachments/blob.bin", b"payload")
    writer.write_manifest(make_manifest())

    assert not list(package.rglob("*.part"))


def test_stale_partial_files_are_swept_before_checksums(package_dir: Path) -> None:
    stale = package_dir / "pages.json.part"
    stale.write_text("half a write", encoding="utf-8")

    PackageWriter(package_dir).write_checksums()

    assert not stale.exists()
    assert is_package_dir(package_dir)
