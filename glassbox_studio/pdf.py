"""
pdf.py — render certificate or violation report as PDF via WeasyPrint.
"""
from __future__ import annotations

import json
import os
from datetime import datetime

# WeasyPrint requires gobject/pango which on macOS live in /opt/homebrew/lib.
# Set DYLD_LIBRARY_PATH so cffi.dlopen() can find them before the first import.
os.environ.setdefault("DYLD_LIBRARY_PATH", "/opt/homebrew/lib")


def _format_ts(ts: str) -> str:
    try:
        return datetime.fromisoformat(ts).strftime("%Y-%m-%d %H:%M UTC")
    except Exception:
        return ts


def certificate_html(bundle: dict) -> str:
    agent = bundle.get("agent_sha256", "")[:16]
    policy = bundle.get("policy_sha256", "")[:16]
    ts = _format_ts(bundle.get("timestamp", ""))
    lean_ver = bundle.get("lean_version", "")
    pub_key = bundle.get("public_key", "")[:24]
    ops = bundle.get("ops_count", 0)

    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
  @import url('https://fonts.googleapis.com/css2?family=Fraunces:ital,opsz,wght@0,9..144,400;1,9..144,400&family=Inter:wght@400;500&display=swap');
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: 'Inter', sans-serif; background: #f9f8f6; padding: 48px; color: #1a1a1a; }}
  .cert {{ background: white; border: 2px solid #1a1a1a; border-radius: 4px; padding: 48px; max-width: 680px; margin: 0 auto; }}
  h1 {{ font-family: 'Fraunces', serif; font-size: 28px; font-weight: 400; letter-spacing: -0.5px; margin-bottom: 8px; }}
  .subtitle {{ color: #666; font-size: 13px; margin-bottom: 32px; }}
  .field {{ margin-bottom: 16px; }}
  .label {{ font-size: 11px; text-transform: uppercase; letter-spacing: 0.08em; color: #888; margin-bottom: 3px; }}
  .value {{ font-family: 'Courier New', monospace; font-size: 13px; color: #1a1a1a; }}
  .guarantees {{ margin: 32px 0; padding: 24px; background: #f4f4f0; border-radius: 4px; }}
  .guarantee {{ display: flex; align-items: center; gap: 10px; margin-bottom: 10px; font-size: 14px; }}
  .check {{ color: #2d6a4f; font-weight: bold; }}
  .disclaimer {{ margin-top: 32px; font-size: 11px; color: #888; line-height: 1.6; border-top: 1px solid #eee; padding-top: 16px; }}
</style>
</head>
<body>
<div class="cert">
  <h1>Certificate of Non-Exfiltration</h1>
  <p class="subtitle">Issued by Glassbox · Machine-checked proof via Lean 4</p>

  <div class="field">
    <div class="label">Agent SHA-256</div>
    <div class="value">{agent}…</div>
  </div>
  <div class="field">
    <div class="label">Policy SHA-256</div>
    <div class="value">{policy}…</div>
  </div>
  <div class="field">
    <div class="label">Lean Toolchain</div>
    <div class="value">{lean_ver}</div>
  </div>
  <div class="field">
    <div class="label">Issued At</div>
    <div class="value">{ts}</div>
  </div>
  <div class="field">
    <div class="label">Signing Key Fingerprint</div>
    <div class="value">{pub_key}…</div>
  </div>
  <div class="field">
    <div class="label">Operations Verified</div>
    <div class="value">{ops}</div>
  </div>

  <div class="guarantees">
    <div class="guarantee"><span class="check">✓</span> Data access bounds: all reads within declared policy</div>
    <div class="guarantee"><span class="check">✓</span> No exfiltration paths: all writes, fetches, calls within policy</div>
    <div class="guarantee"><span class="check">✓</span> Composition: union of capabilities within policy</div>
  </div>

  <div class="disclaimer">
    This certificate proves the agent's I/O is a subset of the declared policy, assuming the
    glassbox_sdk capability layer and the Python interpreter are sound. It does not prove
    prompt-injection resistance, termination, or correctness of the policy itself.
  </div>
</div>
</body>
</html>"""


def render_certificate_pdf(bundle: dict) -> bytes:
    """Return PDF bytes for the certificate."""
    from weasyprint import HTML  # type: ignore[import-untyped]
    html = certificate_html(bundle)
    return HTML(string=html).write_pdf()  # type: ignore[no-any-return]


def violations_html(violations: list[dict], agent_name: str) -> str:
    rows = ""
    for v in violations:
        sev = v.get("severity", "error")
        rows += f"""
    <div class="violation">
      <span class="badge badge-{sev}">{sev}</span>
      <div class="content">
        <div class="summary">{v.get("summary", "")}</div>
        <div class="location">{v.get("location", "")}</div>
        <div class="reason">{v.get("reason", "")}</div>
      </div>
    </div>"""

    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
  body {{ font-family: monospace; padding: 32px; color: #1a1a1a; }}
  h1 {{ font-size: 20px; margin-bottom: 4px; }}
  .agent {{ color: #666; font-size: 13px; margin-bottom: 24px; }}
  .violation {{ display: flex; gap: 12px; margin-bottom: 16px; padding: 12px; border: 1px solid #ddd; border-radius: 4px; }}
  .badge {{ padding: 2px 8px; border-radius: 3px; font-size: 11px; font-weight: bold; white-space: nowrap; height: fit-content; }}
  .badge-error {{ background: #fee2e2; color: #991b1b; }}
  .badge-rejected {{ background: #fef3c7; color: #92400e; }}
  .badge-proof-failed {{ background: #ede9fe; color: #5b21b6; }}
  .summary {{ font-weight: bold; font-size: 14px; margin-bottom: 4px; }}
  .location {{ color: #666; font-size: 12px; margin-bottom: 4px; }}
  .reason {{ font-size: 13px; }}
</style>
</head>
<body>
<h1>Glassbox Violation Report</h1>
<div class="agent">Agent: {agent_name}</div>
{rows}
</body>
</html>"""


def render_violations_pdf(violations: list[dict], agent_name: str) -> bytes:
    from weasyprint import HTML  # type: ignore[import-untyped]
    html = violations_html(violations, agent_name)
    return HTML(string=html).write_pdf()  # type: ignore[no-any-return]
