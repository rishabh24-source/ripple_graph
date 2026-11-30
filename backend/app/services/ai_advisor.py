"""AI-powered pre-merge advisor using Google Gemini with deterministic fallbacks."""

from __future__ import annotations

from typing import Any

from app.indexing.indexing_service import load_index
from app.reporting.report_generator import build_fallback_briefing
from app.retrieval.candidate_retriever import retrieve_hidden_candidates
from app.services.llm_client import call_gemini_json
from app.services.project_service import get_project, get_working_copy
from app.services.working_copy import preview_file


def _read_snippet(project_id: str, file_path: str, start_line: int = 1, end_line: int = 120) -> str:
    """Safely read a bounded line range from the project's working copy."""
    project = get_project(project_id)
    if not project:
        return ""
    try:
        root = get_working_copy(project)
        content = preview_file(root, file_path)
    except (ValueError, OSError, UnicodeError):
        return ""
    lines = content.splitlines()
    lo = max(0, start_line - 1)
    hi = min(len(lines), end_line)
    numbered = [f"{idx + 1}: {lines[idx]}" for idx in range(lo, hi)]
    return "\n".join(numbered)


def generate_ai_briefing(
    project_id: str,
    diff_text: str,
    analysis_result: dict[str, Any],
) -> dict[str, Any]:
    """
    Generate an AI pre-merge briefing + semantic hidden-dependency analysis.
    Combines deterministic graph/retrieval evidence with Gemini reasoning.
    """
    changed_symbols = analysis_result.get("changed_symbols", [])
    impacts = analysis_result.get("impacts", [])
    static_ids = {i.get("symbol_id", "") for i in impacts if i.get("symbol_id")}

    try:
        index_data = load_index(project_id)
    except FileNotFoundError:
        index_data = {"symbols": []}

    hidden_candidates = retrieve_hidden_candidates(
        index_data=index_data,
        changed_symbols=changed_symbols,
        static_impact_ids=static_ids,
        diff_text=diff_text,
        top_k=5,
    )

    fallback = build_fallback_briefing(analysis_result, hidden_candidates)

    system_prompt = (
        "You are a senior Python code reviewer and release engineer. "
        "Given a Git diff, static call-graph impact results, and semantically similar symbols, "
        "return a concise, developer-friendly JSON object with keys:\n"
        '- "summary": string (2-3 clear sentences explaining what changed and what could break)\n'
        '- "key_risks": list of 2-4 concise strings\n'
        '- "review_checklist": list of 2-4 actionable verification steps\n'
        '- "recommendation": one of "Approve", "Review Carefully", "Block Until Tested"\n'
        '- "hidden_dependencies": list of objects {"symbol_id": str, "name": str, "file": str, "reason": str} '
        "filtered from the semantic candidates that could genuinely be coupled dynamically or logically (empty list if none)."
    )

    compact_impacts = [
        {
            "name": i.get("name"),
            "file": i.get("file"),
            "hop": i.get("hop_distance"),
            "risk_score": i.get("risk_score"),
            "evidence": i.get("evidence", [])[:2],
        }
        for i in impacts[:15]
    ]

    user_prompt = (
        f"DIFF:\n{diff_text[:4000]}\n\n"
        f"CHANGED SYMBOLS:\n{changed_symbols}\n\n"
        f"RISK SUMMARY:\n{analysis_result.get('risk')}\n\n"
        f"STATIC IMPACTS (top 15):\n{compact_impacts}\n\n"
        f"SEMANTIC CANDIDATES (not in static graph):\n{hidden_candidates}"
    )

    ai_response = call_gemini_json(system_prompt, user_prompt)
    if not ai_response:
        return fallback

    return {
        "provider": "gemini",
        "summary": str(ai_response.get("summary") or fallback["summary"]),
        "key_risks": list(ai_response.get("key_risks") or fallback["key_risks"]),
        "review_checklist": list(ai_response.get("review_checklist") or fallback["review_checklist"]),
        "recommendation": str(ai_response.get("recommendation") or fallback["recommendation"]),
        "hidden_dependencies": list(ai_response.get("hidden_dependencies") or []),
    }


def suggest_caller_fix(
    project_id: str,
    diff_text: str,
    caller_name: str,
    caller_file: str,
    line_start: int,
    line_end: int,
) -> dict[str, Any]:
    """Inspect a specific impacted caller and suggest a code fix if the diff breaks it."""
    caller_snippet = _read_snippet(project_id, caller_file, max(1, line_start - 2), line_end + 3)

    system_prompt = (
        "You are a senior Python engineer. A developer changed a callee function (shown in DIFF). "
        "Inspect the CALLER CODE and determine if the caller needs to be updated (e.g. signature mismatch, "
        "changed return type, rounding/formatting, or error handling).\n"
        "Return JSON with keys:\n"
        '- "needs_change": boolean\n'
        '- "reason": string (1-2 clear sentences for the developer)\n'
        '- "suggested_code": string (updated Python function if needs_change is true, else empty string)'
    )

    user_prompt = (
        f"DIFF:\n{diff_text[:4000]}\n\n"
        f"CALLER ({caller_name} in {caller_file}, lines {line_start}-{line_end}):\n"
        f"```python\n{caller_snippet}\n```"
    )

    ai_response = call_gemini_json(system_prompt, user_prompt)
    if ai_response:
        return {
            "provider": "gemini",
            "caller_name": caller_name,
            "caller_file": caller_file,
            "needs_change": bool(ai_response.get("needs_change", False)),
            "reason": str(ai_response.get("reason") or "Reviewed caller against diff."),
            "suggested_code": str(ai_response.get("suggested_code") or ""),
            "original_snippet": caller_snippet,
        }

    return {
        "provider": "fallback",
        "caller_name": caller_name,
        "caller_file": caller_file,
        "needs_change": False,
        "reason": (
            f"Verify `{caller_name}` in `{caller_file}` (lines {line_start}–{line_end}) "
            "still handles the updated return value and parameters from the diff."
        ),
        "suggested_code": "",
        "original_snippet": caller_snippet,
    }


def generate_missing_tests(
    project_id: str,
    diff_text: str,
    analysis_result: dict[str, Any],
) -> dict[str, Any]:
    """Generate runnable pytest unit tests covering the changed symbols and edge cases."""
    changed = analysis_result.get("changed_symbols", [])
    snippets = []
    for sym in changed[:3]:
        file_path = sym.get("file") or ""
        if file_path:
            code = _read_snippet(
                project_id,
                file_path,
                int(sym.get("start_line") or 1),
                int(sym.get("end_line") or 80),
            )
            if code:
                snippets.append(f"# {file_path} :: {sym.get('name')}\n{code}")

    source_context = "\n\n".join(snippets)

    system_prompt = (
        "You are a Python QA and testing expert. Write clean, runnable pytest unit tests "
        "for the changed code in DIFF and SOURCE CONTEXT. Cover normal behavior and edge cases.\n"
        "Return JSON with keys:\n"
        '- "test_code": string (valid Python pytest file content)\n'
        '- "test_names": list of strings (the test_* function names)\n'
        '- "explanation": string (1-2 sentences explaining what the generated tests cover)'
    )

    user_prompt = (
        f"DIFF:\n{diff_text[:3500]}\n\n"
        f"SOURCE CONTEXT:\n{source_context[:3500]}\n\n"
        f"EXISTING AFFECTED TESTS:\n{analysis_result.get('risk', {}).get('affected_tests', [])}"
    )

    ai_response = call_gemini_json(system_prompt, user_prompt)
    if ai_response and ai_response.get("test_code"):
        return {
            "provider": "gemini",
            "test_code": str(ai_response["test_code"]),
            "test_names": list(ai_response.get("test_names") or []),
            "explanation": str(ai_response.get("explanation") or "Generated pytest suite for the modified code."),
        }

    # Deterministic fallback test scaffold
    target_names = [s.get("name") or "target_fn" for s in changed[:2]] or ["changed_function"]
    target_file = (changed[0].get("file") if changed else "module.py") or "module.py"
    module_import = target_file.removesuffix(".py").replace("/", ".")
    test_fns = []
    test_names = []
    for name in target_names:
        tname = f"test_{name}_after_change"
        test_names.append(tname)
        test_fns.append(
            f"def {tname}():\n"
            f"    # TODO: pass representative arguments and assert expected behavior\n"
            f"    assert callable({name})\n"
        )
    scaffold = f"from {module_import} import {', '.join(target_names)}\n\n\n" + "\n\n".join(test_fns)
    return {
        "provider": "fallback",
        "test_code": scaffold,
        "test_names": test_names,
        "explanation": "Generated starter pytest template (set LLM_API_KEY in backend/.env for full Gemini-generated assertions).",
    }
