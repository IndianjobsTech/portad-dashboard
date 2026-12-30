"""Migration readiness and migration reports (review §4.7, Spec §13.2).

The compatibility report (``report.json``) is produced by
``portad.mapping.build_plan(...).to_report()`` — see the mapping engine.
"""

from .html import render_report_html
from .markdown import render_inline, render_markdown

__all__ = ["render_inline", "render_markdown", "render_report_html"]
