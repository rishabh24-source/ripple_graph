"""Markdown and structured impact report helpers."""

from __future__ import annotations

from typing import Any


def build_fallback_briefing(analysis_result: dict[str, Any], hidden_candidates: list[dict[str, Any]]) -> dict[str, Any]:
    """Deterministic developer-friendly briefing when no LLM key is configured or API fails."""
    changed = analysis_result.get("changed_symbols", [])
    impacts = analysis_result.get("impacts", [])
    risk = analysis_result.get("risk", {})
    summary_stats = analysis_result.get("impact_summary", {})

    changed_names = [c.get("name") or c.get("symbol_id") for c in changed] or ["module-level code"]
    level = risk.get("level", "low")
    score = risk.get("score", 0)
    affected_tests = risk.get("affected_tests", [])

    direct_callers = [i.get("name") for i in impacts if i.get("hop_distance") == 1 and i.get("name")]

    summary = (
        f"This change modifies {', '.join(changed_names[:3])}. "
        f"Static graph analysis found {summary_stats.get('affected_entities', 0)} impacted symbol(s) "
        f"across {summary_stats.get('affected_files', 0)} file(s), with a {level.upper()} risk score of {score}/100."
    )

    key_risks: list[str] = []
    if direct_callers:
        key_risks.append(f"Direct callers that invoke the changed code: {', '.join(direct_callers[:5])}.")
    if affected_tests:
        key_risks.append(f"Existing tests reaching this change: {', '.join(affected_tests[:5])}.")
    else:
        key_risks.append("No existing unit tests were found in the call path — verify behavior manually or add tests.")
    if analysis_result.get("change_summary", {}).get("unmapped_changes", 0) > 0:
        key_risks.append("Some changed/deleted lines could not be mapped to a function body; inspect module-level edits.")

    checklist = [
        "Verify parameter signatures and return types match all direct callers.",
        f"Run recommended tests: {', '.join(affected_tests)}" if affected_tests else "Write and run unit tests for the modified function(s).",
    ]
    if hidden_candidates:
        checklist.append("Review semantically related symbols below for possible dynamic or duplicated logic.")

    recommendation = (
        "Approve" if level in ("none", "low")
        else "Review Carefully" if level == "medium"
        else "Block Until Tested"
    )

    return {
        "provider": "fallback",
        "summary": summary,
        "key_risks": key_risks,
        "review_checklist": checklist,
        "recommendation": recommendation,
        "hidden_dependencies": [
            {
                "symbol_id": c.get("symbol_id"),
                "name": c.get("name"),
                "file": c.get("file"),
                "similarity": c.get("similarity", 0),
                "reason": "Shares identifier/domain vocabulary with the changed symbol (static call not detected).",
            }
            for c in hidden_candidates
        ],
    }
