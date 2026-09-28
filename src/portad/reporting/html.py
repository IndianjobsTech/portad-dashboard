"""Self-contained HTML rendering of ``report.json`` (Spec §13.2, review §4.7).

The page has no external assets and no scripts, so it opens straight from a
``file://`` URL — which is what the Playwright E2E suite asserts against.
"""

from __future__ import annotations

from html import escape
from typing import Any

from portad.model import CompatibilityClass

#: Presentation order for compatibility columns/cards.
CLASS_ORDER: tuple[str, ...] = tuple(member.value for member in CompatibilityClass)

_CSS = """
:root {
  color-scheme: light dark;
  --bg: #ffffff; --fg: #14181f; --muted: #5b6472; --line: #e3e7ee;
  --preserved: #177245; --transformed: #1d4ed8; --unsupported: #b45309;
  --failed: #b91c1c;
}
@media (prefers-color-scheme: dark) {
  :root { --bg: #0f1319; --fg: #e8ecf3; --muted: #97a1b1; --line: #232a35; }
}
* { box-sizing: border-box; }
body {
  margin: 0; padding: 2.5rem 1.5rem 4rem; background: var(--bg); color: var(--fg);
  font: 16px/1.55 ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif;
}
main, header { max-width: 60rem; margin: 0 auto; }
.eyebrow { margin: 0; letter-spacing: .08em; text-transform: uppercase;
  font-size: .75rem; color: var(--muted); }
h1 { margin: .25rem 0 .35rem; font-size: 2rem; line-height: 1.2; }
h2 { font-size: 1.1rem; margin: 2.5rem 0 .75rem; }
.meta { margin: 0; color: var(--muted); }
.stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(9rem, 1fr));
  gap: .75rem; padding: 0; margin: 1.25rem 0 0; list-style: none; }
.stat { border: 1px solid var(--line); border-radius: .75rem; padding: 1rem;
  border-top: 4px solid var(--muted); }
.stat .count { display: block; font-size: 1.9rem; font-weight: 700;
  font-variant-numeric: tabular-nums; }
.stat .label { color: var(--muted); font-size: .85rem; }
.stat[data-class="preserved"] { border-top-color: var(--preserved); }
.stat[data-class="transformed"] { border-top-color: var(--transformed); }
.stat[data-class="unsupported"] { border-top-color: var(--unsupported); }
.stat[data-class="failed"] { border-top-color: var(--failed); }
table { border-collapse: collapse; width: 100%; font-variant-numeric: tabular-nums; }
th, td { text-align: left; padding: .55rem .7rem; border-bottom: 1px solid var(--line); }
thead th { font-size: .78rem; text-transform: uppercase; letter-spacing: .06em;
  color: var(--muted); }
tbody th { font-weight: 600; }
td { text-align: right; }
#warnings { margin: 0; padding-left: 1.2rem; }
#warnings li { margin: .3rem 0; }
#no-warnings { color: var(--muted); margin: 0; }
footer { max-width: 60rem; margin: 3rem auto 0; color: var(--muted); font-size: .85rem; }
"""


def _as_int(value: Any) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def _classes(data: dict[str, Any]) -> dict[str, int]:
    raw = data.get("classes") or {}
    return {name: _as_int(raw.get(name)) for name in CLASS_ORDER}


def _by_type(data: dict[str, Any]) -> dict[str, dict[str, int]]:
    raw = data.get("by_type") or {}
    grouped: dict[str, dict[str, int]] = {}
    for entity_type, counts in sorted(raw.items()):
        if not isinstance(counts, dict):
            continue
        grouped[str(entity_type)] = {name: _as_int(counts.get(name)) for name in CLASS_ORDER}
    return grouped


def render_report_html(data: dict[str, Any]) -> str:
    """Render a ``report.json`` payload as a standalone HTML document."""
    source = escape(str(data.get("source") or "unknown"))
    target = escape(str(data.get("target") or "unknown"))
    generated_at = escape(str(data.get("generated_at") or ""))
    objects_total = _as_int(data.get("objects_total"))
    classes = _classes(data)
    warnings = [str(item) for item in (data.get("warnings") or [])]

    cards = "\n".join(
        f'        <li class="stat" data-class="{name}">'
        f'<span class="count">{classes[name]}</span>'
        f'<span class="label">{name}</span></li>'
        for name in CLASS_ORDER
    )

    grouped = _by_type(data)
    body_rows = "\n".join(
        "          <tr>"
        f'<th scope="row">{escape(entity_type)}</th>'
        + "".join(f"<td>{counts[name]}</td>" for name in CLASS_ORDER)
        + "</tr>"
        for entity_type, counts in grouped.items()
    )
    if not body_rows:
        body_rows = '          <tr><td colspan="5">No classified objects.</td></tr>'

    if warnings:
        warning_items = "\n".join(f"        <li>{escape(text)}</li>" for text in warnings)
        warnings_body = f'      <ul id="warnings">\n{warning_items}\n      </ul>'
    else:
        warnings_body = '      <p id="no-warnings">No warnings.</p>'

    header_cells = "".join(f"<th>{name}</th>" for name in CLASS_ORDER)
    report_type = escape(str(data.get("report_type") or ""))

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>PortaD migration readiness — {source} &rarr; {target}</title>
  <style>{_CSS}</style>
</head>
<body>
  <header>
    <p class="eyebrow">PortaD migration readiness</p>
    <h1 id="route">{source} &rarr; {target}</h1>
    <p class="meta"><span id="generated-at">{generated_at}</span> &middot;
      <span id="objects-total">{objects_total}</span> objects</p>
  </header>
  <main>
    <section aria-labelledby="classes-heading">
      <h2 id="classes-heading">Compatibility classes</h2>
      <ul class="stats" id="classes">
{cards}
      </ul>
    </section>
    <section aria-labelledby="types-heading">
      <h2 id="types-heading">By entity type</h2>
      <table id="by-type">
        <thead>
          <tr><th scope="col">Entity type</th>{header_cells}</tr>
        </thead>
        <tbody>
{body_rows}
        </tbody>
      </table>
    </section>
    <section aria-labelledby="warnings-heading">
      <h2 id="warnings-heading">Warnings</h2>
{warnings_body}
    </section>
  </main>
  <footer>Generated by PortaD &middot; report type: {report_type}</footer>
</body>
</html>
"""
