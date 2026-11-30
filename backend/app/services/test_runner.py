"""Isolated subprocess pytest runner for impacted tests."""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path, PurePosixPath
from typing import Any

from app.config import settings
from app.indexing.indexing_service import load_index
from app.services.project_service import get_project, get_working_copy

_UNSAFE_TARGET_RE = re.compile(r"[;&|`$\x00]")
_SAFE_ENV_KEYS = (
    "PATH",
    "SYSTEMROOT",
    "COMSPEC",
    "PATHEXT",
    "WINDIR",
    "TMP",
    "TEMP",
    "TMPDIR",
    "HOME",
    "USERPROFILE",
    "APPDATA",
    "LOCALAPPDATA",
    "VIRTUAL_ENV",
    "LANG",
    "LC_ALL",
)


def _sanitised_env(root: Path) -> dict[str, str]:
    """Build a minimal subprocess environment without leaking API secrets."""
    env = {key: os.environ[key] for key in _SAFE_ENV_KEYS if key in os.environ}
    existing_pp = os.environ.get("PYTHONPATH", "")
    env["PYTHONPATH"] = f"{root}{os.pathsep}{existing_pp}" if existing_pp else str(root)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def _module_prefix(rel_path: str) -> str:
    parts = list(PurePosixPath(rel_path).with_suffix("").parts)
    if parts[-1:] == ["__init__"]:
        parts.pop()
    return ".".join(parts)


def _symbol_to_node_id(symbol: dict[str, Any]) -> str:
    rel_path = str(symbol.get("file", "")).replace("\\", "/")
    qualified = str(symbol.get("qualified_name", ""))
    name = str(symbol.get("name", ""))
    mod = _module_prefix(rel_path)
    if mod and qualified.startswith(f"{mod}."):
        suffix = qualified[len(mod) + 1 :].replace(".", "::")
        return f"{rel_path}::{suffix}"
    return f"{rel_path}::{name}"


def _validate_target_syntax(target: str) -> str:
    cleaned = target.strip()
    if not cleaned:
        raise ValueError("Test target cannot be empty")
    if cleaned.startswith("-"):
        raise ValueError(f"Invalid test target: {cleaned}")
    if ".." in cleaned.split("/") or ".." in cleaned.split("\\"):
        raise ValueError(f"Path traversal is not allowed in test target: {cleaned}")
    if _UNSAFE_TARGET_RE.search(cleaned):
        raise ValueError(f"Unsafe characters in test target: {cleaned}")
    return cleaned


def resolve_test_targets(
    project_id: str,
    root: Path,
    requested_tests: list[str],
) -> list[dict[str, str]]:
    """Resolve requested test names or node IDs to validated pytest node IDs."""
    if not requested_tests:
        raise ValueError("At least one test target must be provided")

    root_resolved = root.resolve()
    index_data = load_index(project_id)
    symbols = index_data.get("symbols", [])

    by_name: dict[str, list[dict[str, Any]]] = {}
    for sym in symbols:
        name = sym.get("name") or ""
        if name.startswith("test_"):
            by_name.setdefault(name, []).append(sym)

    resolved: list[dict[str, str]] = []
    seen_nodes: set[str] = set()

    for raw in requested_tests:
        target = _validate_target_syntax(raw)
        if "::" in target:
            rel_file, node_suffix = target.split("::", 1)
            rel_file_norm = rel_file.replace("\\", "/")
            if not node_suffix or Path(rel_file_norm).is_absolute():
                raise ValueError(f"Invalid pytest node ID: {target}")
            candidate_path = (root_resolved / rel_file_norm).resolve()
            if not candidate_path.is_relative_to(root_resolved) or not candidate_path.is_file():
                raise ValueError(f"Test file not found in project: {rel_file_norm}")
            node_id = f"{rel_file_norm}::{node_suffix}"
            if node_id not in seen_nodes:
                seen_nodes.add(node_id)
                resolved.append(
                    {
                        "requested_name": target,
                        "node_id": node_id,
                        "name": node_suffix.split("::")[-1],
                        "file": rel_file_norm,
                    }
                )
        else:
            matches = sorted(
                by_name.get(target, []),
                key=lambda s: (str(s.get("file", "")), int(s.get("start_line", 0))),
            )
            if not matches:
                raise ValueError(f"Test symbol '{target}' was not found in the project index")
            for sym in matches:
                rel_file_norm = str(sym.get("file", "")).replace("\\", "/")
                candidate_path = (root_resolved / rel_file_norm).resolve()
                if not candidate_path.is_relative_to(root_resolved) or not candidate_path.is_file():
                    continue
                node_id = _symbol_to_node_id(sym)
                if node_id not in seen_nodes:
                    seen_nodes.add(node_id)
                    resolved.append(
                        {
                            "requested_name": target,
                            "node_id": node_id,
                            "name": target,
                            "file": rel_file_norm,
                        }
                    )

    if not resolved:
        raise ValueError("No valid test targets could be resolved in the project working copy")
    return resolved


def _parse_junit_xml(
    junit_path: Path,
    targets: list[dict[str, str]],
) -> list[dict[str, Any]]:
    """Parse pytest JUnit XML output into deterministic per-test records."""
    if not junit_path.is_file():
        return [
            {
                "requested_name": t["requested_name"],
                "node_id": t["node_id"],
                "name": t["name"],
                "file": t["file"],
                "status": "error",
                "duration_seconds": 0.0,
                "message": "Pytest did not produce a test report",
            }
            for t in targets
        ]

    tree = ET.parse(junit_path)
    xml_root = tree.getroot()
    cases_by_name: dict[str, list[dict[str, Any]]] = {}

    for testcase in xml_root.iter("testcase"):
        tc_name = testcase.attrib.get("name", "")
        tc_base_name = tc_name.split("[", 1)[0]
        duration = float(testcase.attrib.get("time", "0") or 0.0)
        failure_el = testcase.find("failure")
        error_el = testcase.find("error")
        skipped_el = testcase.find("skipped")

        if failure_el is not None:
            status = "failed"
            message = (failure_el.attrib.get("message") or failure_el.text or "Assertion failed").strip()
        elif error_el is not None:
            status = "error"
            message = (error_el.attrib.get("message") or error_el.text or "Test setup/execution error").strip()
        elif skipped_el is not None:
            status = "skipped"
            message = (skipped_el.attrib.get("message") or skipped_el.text or "Skipped").strip()
        else:
            status = "passed"
            message = ""

        cases_by_name.setdefault(tc_base_name, []).append(
            {
                "testcase_name": tc_name,
                "classname": testcase.attrib.get("classname", ""),
                "status": status,
                "duration_seconds": round(duration, 4),
                "message": message[:1000],
            }
        )

    results: list[dict[str, Any]] = []
    for target in targets:
        matched = cases_by_name.get(target["name"], [])
        if not matched:
            results.append(
                {
                    "requested_name": target["requested_name"],
                    "node_id": target["node_id"],
                    "name": target["name"],
                    "file": target["file"],
                    "status": "error",
                    "duration_seconds": 0.0,
                    "message": "Test was not executed by pytest",
                }
            )
            continue

        # If parametrized, fail if any parameter case failed/errored.
        statuses = [m["status"] for m in matched]
        if "failed" in statuses:
            agg_status = "failed"
        elif "error" in statuses:
            agg_status = "error"
        elif all(s == "skipped" for s in statuses):
            agg_status = "skipped"
        else:
            agg_status = "passed"

        messages = [m["message"] for m in matched if m["message"]]
        results.append(
            {
                "requested_name": target["requested_name"],
                "node_id": target["node_id"],
                "name": target["name"],
                "file": target["file"],
                "status": agg_status,
                "duration_seconds": round(sum(m["duration_seconds"] for m in matched), 4),
                "message": "\n".join(messages)[:1000],
            }
        )
    return results


def run_impacted_tests(project_id: str, tests: list[str]) -> dict[str, Any]:
    """Run validated impacted pytest targets in an isolated subprocess."""
    if not settings.enable_test_runner:
        raise PermissionError("Test runner is disabled by configuration")

    project = get_project(project_id)
    if not project:
        raise FileNotFoundError(f"Project {project_id} not found")
    root = get_working_copy(project)
    targets = resolve_test_targets(project_id, root, tests)
    node_ids = [t["node_id"] for t in targets]

    started = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="ripplegraph-pytest-") as tmp_dir:
        junit_path = Path(tmp_dir) / "junit.xml"
        cmd = [
            sys.executable,
            "-m",
            "pytest",
            "-v",
            "--tb=short",
            f"--junitxml={junit_path}",
            *node_ids,
        ]
        try:
            proc = subprocess.run(
                cmd,
                cwd=root,
                env=_sanitised_env(root),
                capture_output=True,
                text=True,
                timeout=settings.runner_timeout_seconds,
                shell=False,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            elapsed = round(time.perf_counter() - started, 3)
            return {
                "project_id": project_id,
                "status": "timeout",
                "exit_code": -1,
                "duration_seconds": elapsed,
                "summary": {
                    "total": len(targets),
                    "passed": 0,
                    "failed": 0,
                    "error": len(targets),
                    "skipped": 0,
                },
                "tests": [
                    {
                        **t,
                        "status": "error",
                        "duration_seconds": elapsed,
                        "message": f"Timed out after {settings.runner_timeout_seconds}s",
                    }
                    for t in targets
                ],
                "output": (exc.stdout or "")[-4000:] + (exc.stderr or "")[-4000:],
            }

        elapsed = round(time.perf_counter() - started, 3)
        per_test = _parse_junit_xml(junit_path, targets)
        combined_output = "\n".join(part for part in (proc.stdout, proc.stderr) if part).strip()

    counts = {
        "total": len(per_test),
        "passed": sum(1 for item in per_test if item["status"] == "passed"),
        "failed": sum(1 for item in per_test if item["status"] == "failed"),
        "error": sum(1 for item in per_test if item["status"] == "error"),
        "skipped": sum(1 for item in per_test if item["status"] == "skipped"),
    }
    overall_status = "passed" if proc.returncode == 0 and counts["failed"] == 0 and counts["error"] == 0 else "failed"

    return {
        "project_id": project_id,
        "status": overall_status,
        "exit_code": proc.returncode,
        "duration_seconds": elapsed,
        "summary": counts,
        "tests": per_test,
        "output": combined_output[-8000:],
    }
