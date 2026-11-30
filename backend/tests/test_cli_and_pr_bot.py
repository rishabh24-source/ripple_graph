"""Tests for ripplegraph CLI (`ripplegraph analyze`) and GitHub PR Bot formatting."""

from __future__ import annotations

import io
import json
from pathlib import Path

from app.cli import main
from app.services.notification_service import format_github_pr_comment


def _make_sample_repo(repo_dir: Path) -> str:
    (repo_dir / "pricing.py").write_text(
        "def quote(x: int) -> int:\n    return x * 2\n",
        encoding="utf-8",
    )
    (repo_dir / "orders.py").write_text(
        "from pricing import quote\n\n"
        "def create_order(qty: int) -> int:\n"
        "    return quote(qty)\n",
        encoding="utf-8",
    )
    (repo_dir / "test_orders.py").write_text(
        "from orders import create_order\n\n"
        "def test_create_order():\n"
        "    assert create_order(2) == 4\n",
        encoding="utf-8",
    )
    return (
        "diff --git a/pricing.py b/pricing.py\n"
        "--- a/pricing.py\n"
        "+++ b/pricing.py\n"
        "@@ -1,2 +1,2 @@\n"
        " def quote(x: int) -> int:\n"
        "-    return x * 2\n"
        "+    return x * 3\n"
    )


def test_cli_ascii_tree_threshold_and_override(tmp_path: Path, monkeypatch, capsys):
    diff_text = _make_sample_repo(tmp_path)

    # 1. Pipe diff via stdin with low threshold -> exit 1 (blocked)
    monkeypatch.setattr("sys.stdin", io.StringIO(diff_text))
    monkeypatch.setattr("sys.stdin.isatty", lambda: False, raising=False)
    code_blocked = main(["analyze", "--repo", str(tmp_path), "--threshold", "20"])
    captured = capsys.readouterr()
    assert code_blocked == 1
    assert "Impact Tree:" in captured.out
    assert "[CHANGED] pricing.quote" in captured.out
    assert "orders.create_order" in captured.out
    assert "Recommended Tests: test_create_order" in captured.out
    assert "not a confirmed bug" in captured.out

    # 2. Same diff with --override -> exit 0
    monkeypatch.setattr("sys.stdin", io.StringIO(diff_text))
    code_overridden = main(["analyze", "--repo", str(tmp_path), "--threshold", "20", "--override"])
    captured_override = capsys.readouterr()
    assert code_overridden == 0
    assert "OVERRIDDEN (exit 0)" in captured_override.out

    # 3. Same diff with high threshold -> exit 0 (safe)
    monkeypatch.setattr("sys.stdin", io.StringIO(diff_text))
    code_safe = main(["analyze", "--repo", str(tmp_path), "--threshold", "99"])
    assert code_safe == 0


def test_cli_json_and_github_comment_formats(tmp_path: Path, monkeypatch, capsys):
    diff_text = _make_sample_repo(tmp_path)
    diff_file = tmp_path / "change.diff"
    diff_file.write_text(diff_text, encoding="utf-8")

    out_json = tmp_path / "report.json"
    code = main([
        "analyze",
        "--repo",
        str(tmp_path),
        "--diff-file",
        str(diff_file),
        "--format",
        "json",
        "--threshold",
        "95",
        "--out",
        str(out_json),
    ])
    assert code == 0
    payload = json.loads(out_json.read_text(encoding="utf-8"))
    assert payload["gate"]["blocked"] is False
    assert payload["risk"]["affected_tests"] == ["test_create_order"]

    code_gh = main([
        "analyze",
        "--repo",
        str(tmp_path),
        "--diff-file",
        str(diff_file),
        "--format",
        "github-comment",
        "--dashboard-url",
        "https://ripplegraph.example.com",
        "--override",
    ])
    assert code_gh == 0
    gh_out = capsys.readouterr().out
    assert "<!-- ripplegraph-pr-comment -->" in gh_out
    assert "RippleGraph Pre-Merge Gate:" in gh_out
    assert "Blast Radius:" in gh_out
    assert "Recommended Tests: test_create_order" in gh_out
    assert "https://ripplegraph.example.com" in gh_out


def test_format_github_pr_comment_critical():
    body = format_github_pr_comment(
        "demo-shop",
        {
            "risk": {
                "score": 70,
                "level": "critical",
                "merge_decision": "no-go",
                "affected_tests": ["test_quote", "test_create_order"],
            },
            "impact_summary": {"affected_entities": 4, "affected_files": 3},
        },
        dashboard_url="https://dash.local",
    )
    assert "🛑 **RippleGraph Pre-Merge Gate: CRITICAL RISK (70/100)**" in body
    assert "Blast Radius: 4 symbols across 3 files." in body
    assert "Recommended Tests: test_quote, test_create_order" in body
    assert "https://dash.local" in body
