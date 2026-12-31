"""Migration checkpoints — resumable export/import (review §4.6, DoD §6.5).

State lives under ``.portad/checkpoints/``, never inside a package, so
checksums and the spec stay untouched. The store answers two questions after
a crash: *which run was this* (direction, provider, output, package) and *how
far did it get* (phases). What a resumed run may actually reuse is decided
from the artifacts on disk; the checkpoint only reports — it never
authorizes unverified data.
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

CHECKPOINT_ROOT = Path(".portad") / "checkpoints"


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class CheckpointStore:
    """Per-run state file under ``.portad/checkpoints/``."""

    def __init__(self, path: Path, payload: dict[str, Any], adopted: bool) -> None:
        self.path = path
        self._payload = payload
        self._adopted = adopted

    @classmethod
    def create(
        cls,
        direction: str,
        provider: str,
        output: Path | str,
        *,
        detail: Path | str | None = None,
        root: Path | None = None,
    ) -> CheckpointStore:
        """Open (or start) the checkpoint for one run of a migration.

        A previous file is only adopted when its identity matches exactly —
        same direction, provider, output and, for imports, source package —
        so a resumed run can never claim another run's work.
        """
        identity = "|".join(
            [
                direction,
                provider,
                str(Path(output).resolve()),
                str(Path(detail).resolve()) if detail is not None else "",
            ]
        )
        run_id = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:12]
        directory = Path(root) if root is not None else CHECKPOINT_ROOT
        path = directory / f"{direction}-{run_id}.json"

        payload: dict[str, Any] | None = None
        adopted = False
        if path.is_file():
            try:
                existing = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                existing = None
            if isinstance(existing, dict) and existing.get("identity") == identity:
                payload, adopted = existing, True
        if payload is None:
            payload = cls._fresh(identity, direction, provider, output)
        store = cls(path, payload, adopted)
        store._persist()
        return store

    @staticmethod
    def _fresh(
        identity: str, direction: str, provider: str, output: Path | str
    ) -> dict[str, Any]:
        return {
            "identity": identity,
            "direction": direction,
            "provider": provider,
            "output": str(output),
            "status": "running",
            "started_at": _now(),
            "updated_at": _now(),
            "phases": {},
            "summary": None,
        }

    @property
    def adopted(self) -> bool:
        """True when a matching checkpoint from an earlier run was found."""
        return self._adopted

    @property
    def status(self) -> str:
        return str(self._payload.get("status", "running"))

    @property
    def complete(self) -> bool:
        return self.status == "complete"

    @property
    def updated_at(self) -> str:
        return str(self._payload.get("updated_at", ""))

    @property
    def phases(self) -> list[str]:
        raw = self._payload.get("phases")
        return list(raw) if isinstance(raw, dict) else []

    @property
    def summary(self) -> dict[str, Any]:
        """What the completed run recorded (counts, warnings, …)."""
        raw = self._payload.get("summary")
        return dict(raw) if isinstance(raw, dict) else {}

    def phase(self, name: str) -> dict[str, Any] | None:
        raw = self._payload.get("phases")
        if isinstance(raw, dict) and isinstance(raw.get(name), dict):
            return dict(raw[name])
        return None

    def mark(self, name: str, **facts: Any) -> None:
        """Record that a phase finished, with its outcome."""
        phases = self._payload.setdefault("phases", {})
        phases[name] = {"at": _now(), **facts}
        self._payload["updated_at"] = _now()
        self._persist()

    def finish(self, **summary: Any) -> None:
        """Mark the run complete; ``summary`` is what the CLI will reprint."""
        self._payload["status"] = "complete"
        self._payload["summary"] = summary
        self._payload["updated_at"] = _now()
        self._persist()

    def reset(self) -> None:
        """Discard an adopted checkpoint: the caller is starting over.

        The file is removed rather than rewritten, so the fresh run leaves no
        trace until it actually completes a phase.
        """
        identity = str(self._payload.get("identity", ""))
        direction = str(self._payload.get("direction", ""))
        provider = str(self._payload.get("provider", ""))
        output = str(self._payload.get("output", ""))
        self._payload = self._fresh(identity, direction, provider, output)
        self._adopted = False
        self.clear()

    def clear(self) -> None:
        """Delete the checkpoint file (errors are not interesting here)."""
        try:
            self.path.unlink(missing_ok=True)
        except OSError:
            pass

    def _persist(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".part")
        tmp.write_text(
            json.dumps(self._payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        os.replace(tmp, self.path)
