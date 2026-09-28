"""Declarative mapping engine (review §4.3)."""

from .engine import (
    IssueFields,
    MappingNotFound,
    MigrationPlan,
    ObjectOutcome,
    TargetMapping,
    build_plan,
    load_mapping,
    resolve_issue_fields,
)

__all__ = [
    "IssueFields",
    "MigrationPlan",
    "MappingNotFound",
    "ObjectOutcome",
    "TargetMapping",
    "build_plan",
    "load_mapping",
    "resolve_issue_fields",
]
