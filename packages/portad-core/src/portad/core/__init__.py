"""Core orchestration: export/import pipelines, checkpointing, diff (review §4.5)."""

from .checkpoint import CheckpointStore
from .diff import MATCH_MODES, DiffResult, diff_packages

__all__ = ["MATCH_MODES", "CheckpointStore", "DiffResult", "diff_packages"]
