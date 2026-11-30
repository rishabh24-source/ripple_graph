"""RippleGraph command-line interface (`ripplegraph analyze`)."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

from app.config import settings
from app.impact.change_impact_service import analyze_directory_diff
from app.services.notification_service import format_github_pr_comment
from app.services.working_copy import run_git


def format_ascii_tree(
    result: dict[str, Any],
    threshold: float,
    overridden: bool = False,
) -> str:
    """Render a deterministic ASCII impact tree from an analysis result."""
    risk = result.get("risk", {})
    score = float(risk.get("score", 0.0))
    level = str(risk.get("level", "none")).upper()
    summary = result.get("impact_summary", {})
    changed_symbols = result.get("changed_symbols", [])
    impacts = result.get("impacts", [])
    affected_tests = risk.get("affected_tests", [])

    blocked = score >= threshold and not overridden
    gate_label = (
        "OVERRIDDEN (exit 0)"
        if score >= threshold and overridden
        else "BLOCKED (exit 1 — pass --override to allow)"
        if blocked
        else "SAFE (exit 0)"
    )

    lines = [
        f"RippleGraph Pre-Merge Analysis — {level} RISK ({score}/100)",
        f"Gate: {gate_label} | Threshold: {threshold:.1f}/100",
        (
            f"Blast Radius: {summary.get('affected_entities', 0)} symbol(s) "
            f"across {summary.get('affected_files', 0)} file(s)"
        ),
        "Note: Risk score measures static blast radius & test coverage, not a confirmed bug.",
        "",
        "Impact Tree:",
    ]

    if not changed_symbols:
        lines.append("└── (no changed Python symbols mapped from diff)")
    else:
        impacts_by_source: dict[str, list[dict[str, Any]]] = {}
        for imp in impacts:
            for src_id in imp.get("affected_by", []):
                impacts_by_source.setdefault(src_id, []).append(imp)

        for idx, sym in enumerate(changed_symbols):
            is_last_sym = idx == len(changed_symbols) - 1
            sym_prefix = "└── " if is_last_sym else "├── "
            child_indent = "    " if is_last_sym else "│   "
            sym_name = sym.get("qualified_name") or sym.get("name") or sym.get("symbol_id")
            lines.append(f"{sym_prefix}[CHANGED] {sym_name} ({sym.get('file')}:{sym.get('start_line')})")

            downstream = sorted(
                impacts_by_source.get(sym.get("symbol_id", ""), []),
                key=lambda item: (item.get("hop_distance", 1), item.get("qualified_name") or ""),
            )
            if not downstream:
                lines.append(f"{child_indent}└── (no downstream callers)")
            else:
                for d_idx, imp in enumerate(downstream):
                    is_last_imp = d_idx == len(downstream) - 1
                    imp_prefix = "└── " if is_last_imp else "├── "
                    hop = imp.get("hop_distance", 1)
                    imp_name = imp.get("qualified_name") or imp.get("name") or imp.get("symbol_id")
                    imp_score = imp.get("risk_score", 0)
                    lines.append(
                        f"{child_indent}{imp_prefix}[hop {hop} | risk {imp_score}] "
                        f"{imp_name} ({imp.get('file')}:{imp.get('line_start')})"
                    )

    lines.append("")
    if affected_tests:
        lines.append(f"Recommended Tests: {', '.join(affected_tests)}")
    else:
        lines.append("Recommended Tests: None detected")

    return "\n".join(lines)


def _read_diff_input(args: argparse.Namespace, repo_root: Path) -> str:
    if args.diff_file:
        return Path(args.diff_file).read_text(encoding="utf-8", errors="replace")
    if args.base:
        proc = run_git(["diff", args.base], cwd=repo_root)
        return proc.stdout
    if not sys.stdin.isatty():
        return sys.stdin.read()
    proc = run_git(["diff"], cwd=repo_root)
    return proc.stdout


def _default_threshold() -> float:
    raw = os.environ.get("RIPPLEGRAPH_BLOCK_THRESHOLD")
    if raw is not None and raw.strip():
        return float(raw)
    return float(settings.cli_block_threshold)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ripplegraph",
        description="RippleGraph pre-merge change impact analysis CLI",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    analyze_p = subparsers.add_parser(
        "analyze",
        help="Analyze a unified git diff and print impact tree + risk gate",
    )
    analyze_p.add_argument(
        "--repo",
        default=".",
        help="Path to the Python repository root (default: current directory)",
    )
    analyze_p.add_argument(
        "--diff-file",
        default=None,
        help="Read unified diff from a file instead of stdin",
    )
    analyze_p.add_argument(
        "--base",
        default=None,
        help="Compare working tree against a git ref (e.g. origin/main...HEAD)",
    )
    analyze_p.add_argument(
        "--max-depth",
        type=int,
        default=3,
        help="Maximum reverse call-graph traversal depth (1-10, default: 3)",
    )
    analyze_p.add_argument(
        "--threshold",
        type=float,
        default=_default_threshold(),
        help="Risk score threshold (0-100) at which to exit 1 (default: 45.0 or RIPPLEGRAPH_BLOCK_THRESHOLD)",
    )
    analyze_p.add_argument(
        "--override",
        "--allow-high-risk",
        action="store_true",
        dest="override",
        help="Allow high-risk changes to exit 0 after printing the impact report",
    )
    analyze_p.add_argument(
        "--format",
        choices=("ascii", "json", "github-comment"),
        default="ascii",
        help="Output format (default: ascii)",
    )
    analyze_p.add_argument(
        "--dashboard-url",
        default=None,
        help="Dashboard URL to link in github-comment output",
    )
    analyze_p.add_argument(
        "--out",
        default=None,
        help="Optional file path to write the formatted output",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "analyze":
        repo_root = Path(args.repo).resolve()
        if not repo_root.is_dir():
            print(f"Error: repository directory not found: {repo_root}", file=sys.stderr)
            return 2

        try:
            diff_text = _read_diff_input(args, repo_root)
            if not diff_text.strip():
                print("No diff changes detected. Safe (exit 0).")
                return 0
            result = analyze_directory_diff(
                repo_root=repo_root,
                diff_text=diff_text,
                max_depth=args.max_depth,
                project_id=repo_root.name,
            )
        except Exception as exc:
            print(f"Error running RippleGraph analysis: {exc}", file=sys.stderr)
            return 2

        score = float(result.get("risk", {}).get("score", 0.0))
        blocked = score >= args.threshold and not args.override

        if args.format == "json":
            payload = {
                **result,
                "gate": {
                    "threshold": args.threshold,
                    "overridden": bool(args.override),
                    "blocked": blocked,
                },
            }
            output = json.dumps(payload, indent=2)
        elif args.format == "github-comment":
            output = format_github_pr_comment(
                project_name=repo_root.name,
                analysis_result=result,
                dashboard_url=args.dashboard_url,
            )
        else:
            output = format_ascii_tree(result, threshold=args.threshold, overridden=bool(args.override))

        if args.out:
            Path(args.out).write_text(output, encoding="utf-8")
        print(output)
        return 1 if blocked else 0

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
