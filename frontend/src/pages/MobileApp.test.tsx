import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { NotificationProvider } from "../notifications";
import * as api from "../services/api";
import MobileApp from "./MobileApp";

vi.mock("../services/api", async () => {
  const actual = await vi.importActual<typeof import("../services/api")>("../services/api");
  return {
    ...actual,
    getProjects: vi.fn().mockResolvedValue([
      {
        id: "proj-1",
        name: "demo-commerce",
        source: "zip",
        language: "python",
        project_type: "library",
        status: "ready",
        indexing_status: "completed",
        created_at: "2026-11-30T10:00:00Z",
        statistics: { total_files: 18, python_files_count: 17, total_size_bytes: 12000, python_files: [] },
      },
    ]),
    getChanges: vi.fn().mockResolvedValue({
      summary: { total: 1, modified: 1, untracked: 0, deleted: 0, added: 1, deleted_lines: 1 },
      files: [{ path: "commerce/pricing.py", status: "M", added: 1, deleted: 1 }],
    }),
    getWorkingDiff: vi.fn().mockResolvedValue({
      has_changes: true,
      diff: '--- a/commerce/pricing.py\n+++ b/commerce/pricing.py\n-    region: str = "US",\n+    region: str = "IND",',
    }),
    analyzeDiff: vi.fn().mockResolvedValue({
      project_id: "proj-1",
      status: "ok",
      change_summary: { files_changed: 1, added_lines: 1, deleted_lines: 1, changed_symbols: 1, unmapped_changes: 0 },
      changed_files: ["commerce/pricing.py"],
      changed_symbols: [],
      impact_summary: { max_depth: 3, affected_entities: 4, direct_dependencies: 2, transitive_dependencies: 2, affected_files: 3 },
      risk: { score: 78, level: "high", merge_decision: "review", affected_tests: ["tests/test_checkout.py::test_quote"] },
      affected_files: ["commerce/pricing.py", "commerce/checkout.py", "tests/test_checkout.py"],
      impacts: [],
      unmapped_changes: [],
    }),
    getWatchdogStatus: vi.fn().mockResolvedValue({
      service: "ripplegraph-watchdog",
      status: "healthy",
      checked_at: "2026-11-30T10:00:00Z",
      checks: [{ name: "database", status: "healthy", detail: "PostgreSQL responsive" }],
      alerts: [],
      telemetry: { counters: {}, histograms: {}, recent_spans: [{ name: "diff_analyze", duration_ms: 420, status: "ok" }] },
    }),
    getProjectApprovals: vi.fn().mockResolvedValue({
      project_id: "proj-1",
      approvals: [
        {
          id: "apr-1",
          project_id: "proj-1",
          project_name: "demo-commerce",
          requester_name: "Developer",
          manager_name: "Senior Engineering Manager",
          summary: "pricing.py changed — requesting sign-off",
          risk_score: 78,
          risk_level: "high",
          affected_files: ["commerce/pricing.py"],
          affected_tests: ["tests/test_checkout.py::test_quote"],
          status: "pending",
          created_at: "2026-11-30T10:00:00Z",
          reviewer_note: "",
        },
      ],
    }),
    decideApproval: vi.fn().mockResolvedValue({
      id: "apr-1",
      project_id: "proj-1",
      project_name: "demo-commerce",
      requester_name: "Developer",
      manager_name: "Senior Engineering Manager",
      summary: "pricing.py changed — requesting sign-off",
      risk_score: 78,
      risk_level: "high",
      affected_files: ["commerce/pricing.py"],
      affected_tests: ["tests/test_checkout.py::test_quote"],
      status: "approved",
      created_at: "2026-11-30T10:00:00Z",
      decided_at: "2026-11-30T10:01:00Z",
      reviewer_note: "Approved from RippleGraph Mobile",
    }),
  };
});

describe("MobileApp", () => {
  it("renders alert, blast radius, tests, and approves pending merge", async () => {
    render(
      <MemoryRouter>
        <NotificationProvider>
          <MobileApp />
        </NotificationProvider>
      </MemoryRouter>
    );

    expect(await screen.findByText(/HIGH Risk PR \(78\/100\)/i)).toBeInTheDocument();
    expect(screen.getAllByText(/4 symbols/i).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/Live CI\/CD Pipeline Steps/i)).toBeInTheDocument();
    expect(screen.getByText(/tests\/test_checkout.py::test_quote/i)).toBeInTheDocument();

    const approveBtn = screen.getByRole("button", { name: /Approve Merge/i });
    fireEvent.click(approveBtn);

    await waitFor(() => {
      expect(api.decideApproval).toHaveBeenCalledWith(
        "proj-1",
        "apr-1",
        "approved",
        "Approved from RippleGraph Mobile"
      );
    });
  });
});
