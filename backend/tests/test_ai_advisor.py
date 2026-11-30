from unittest.mock import patch

from app.retrieval.candidate_retriever import retrieve_hidden_candidates
from app.services.ai_advisor import (
    generate_ai_briefing,
    generate_missing_tests,
    suggest_caller_fix,
)
from app.services.llm_client import redact_secrets


def test_redact_secrets_masks_keys():
    raw = 'api_key="AIzaSyDummySecretKey12345678901234567890" and token = "my-secret-token"'
    cleaned = redact_secrets(raw)
    assert "AIzaSyDummy" not in cleaned
    assert "my-secret-token" not in cleaned
    assert "[REDACTED]" in cleaned


def test_retrieve_hidden_candidates_excludes_static_impacts():
    index_data = {
        "symbols": [
            {
                "symbol_id": "s1",
                "name": "calculate_tax_total",
                "qualified_name": "pricing.calculate_tax_total",
                "file": "pricing.py",
                "docstring": "Compute total price with tax rate",
            },
            {
                "symbol_id": "s2",
                "name": "get_quote",
                "qualified_name": "checkout.get_quote",
                "file": "checkout.py",
                "docstring": "Quote price",
            },
            {
                "symbol_id": "s3",
                "name": "estimate_tax_total",
                "qualified_name": "invoices.estimate_tax_total",
                "file": "invoices.py",
                "docstring": "Estimate invoice total price with tax",
            },
        ]
    }
    changed = [index_data["symbols"][0]]
    candidates = retrieve_hidden_candidates(
        index_data=index_data,
        changed_symbols=changed,
        static_impact_ids={"s2"},
        diff_text="return amount * (1 + tax)",
        top_k=5,
    )
    ids = [c["symbol_id"] for c in candidates]
    assert "s3" in ids
    assert "s1" not in ids
    assert "s2" not in ids


def test_generate_ai_briefing_fallback():
    analysis = {
        "changed_symbols": [{"symbol_id": "s1", "name": "calculate_total", "file": "pricing.py"}],
        "impacts": [{"symbol_id": "s2", "name": "get_quote", "file": "checkout.py", "hop_distance": 1, "risk_score": 70}],
        "risk": {"score": 70, "level": "critical", "affected_tests": ["test_quote"]},
        "impact_summary": {"affected_entities": 1, "affected_files": 1},
        "change_summary": {"unmapped_changes": 0},
    }
    with patch("app.services.ai_advisor.load_index", return_value={"symbols": []}), patch(
        "app.services.ai_advisor.call_gemini_json", return_value=None
    ):
        res = generate_ai_briefing("proj-1", "diff --git a/pricing.py b/pricing.py", analysis)
    assert res["provider"] == "fallback"
    assert "calculate_total" in res["summary"]
    assert res["recommendation"] == "Block Until Tested"


def test_generate_ai_briefing_with_gemini():
    analysis = {
        "changed_symbols": [{"symbol_id": "s1", "name": "calculate_total", "file": "pricing.py"}],
        "impacts": [],
        "risk": {"score": 20, "level": "medium", "affected_tests": []},
        "impact_summary": {"affected_entities": 0, "affected_files": 0},
    }
    mock_gemini = {
        "summary": "Rounding added to calculate_total.",
        "key_risks": ["Float precision changed to 2 decimals."],
        "review_checklist": ["Check invoice callers."],
        "recommendation": "Review Carefully",
        "hidden_dependencies": [],
    }
    with patch("app.services.ai_advisor.load_index", return_value={"symbols": []}), patch(
        "app.services.ai_advisor.call_gemini_json", return_value=mock_gemini
    ):
        res = generate_ai_briefing("proj-1", "diff", analysis)
    assert res["provider"] == "gemini"
    assert res["summary"] == "Rounding added to calculate_total."


def test_suggest_caller_fix_with_gemini():
    mock_gemini = {
        "needs_change": True,
        "reason": "Caller must pass tax_rate explicitly.",
        "suggested_code": "def get_quote(amount):\n    return calculate_total(amount, tax_rate=0.1)",
    }
    with patch("app.services.ai_advisor._read_snippet", return_value="1: def get_quote(amount):\n2: return calculate_total(amount)"), patch(
        "app.services.ai_advisor.call_gemini_json", return_value=mock_gemini
    ):
        res = suggest_caller_fix("proj-1", "diff", "get_quote", "checkout.py", 1, 5)
    assert res["provider"] == "gemini"
    assert res["needs_change"] is True
    assert "tax_rate=0.1" in res["suggested_code"]


def test_generate_missing_tests_fallback_and_gemini():
    analysis = {
        "changed_symbols": [{"symbol_id": "s1", "name": "calculate_total", "file": "pricing.py"}],
        "risk": {"affected_tests": []},
    }
    with patch("app.services.ai_advisor._read_snippet", return_value="def calculate_total(a): return a"), patch(
        "app.services.ai_advisor.call_gemini_json", return_value=None
    ):
        fallback = generate_missing_tests("proj-1", "diff", analysis)
    assert fallback["provider"] == "fallback"
    assert "def test_calculate_total_after_change" in fallback["test_code"]

    mock_gemini = {
        "test_code": "def test_rounding():\n    assert calculate_total(10.123) == 11.14",
        "test_names": ["test_rounding"],
        "explanation": "Verifies 2-decimal rounding.",
    }
    with patch("app.services.ai_advisor._read_snippet", return_value="def calculate_total(a): return a"), patch(
        "app.services.ai_advisor.call_gemini_json", return_value=mock_gemini
    ):
        ai_res = generate_missing_tests("proj-1", "diff", analysis)
    assert ai_res["provider"] == "gemini"
    assert ai_res["test_names"] == ["test_rounding"]
