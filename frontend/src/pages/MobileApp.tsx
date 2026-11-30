import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Capacitor } from "@capacitor/core";
import { LocalNotifications } from "@capacitor/local-notifications";
import {
  Activity,
  Bell,
  BellRing,
  CheckCircle2,
  Clock,
  FlaskConical,
  GitBranch,
  GitCompare,
  Play,
  RefreshCw,
  Settings,
  ShieldAlert,
  ShieldCheck,
  Smartphone,
  Workflow,
  XCircle,
} from "lucide-react";

import {
  analyzeDiff,
  decideApproval,
  getChanges,
  getProjectApprovals,
  getProjects,
  getWatchdogStatus,
  getWorkingDiff,
  runImpactedTests,
  submitApprovalRequest,
  triggerWatchdogCheck,
  type ApprovalRecord,
  type Changes,
  type DiffAnalysisResult,
  type Project,
  type TestRunResult,
  type WatchdogStatus,
} from "../services/api";
import { getApiBase, SERVER_URL_STORAGE_KEY } from "../services/http";
import { useNotifications } from "../notifications";

import "./MobileApp.css";

type MobileTab = "gate" | "diff" | "watchdog";

interface LiveEvent {
  id: string;
  time: string;
  text: string;
  level: "info" | "warn" | "success" | "error";
}

async function sendDeviceNotification(title: string, body: string) {
  if (typeof navigator !== "undefined" && "vibrate" in navigator) {
    navigator.vibrate?.([180, 80, 180]);
  }
  if (Capacitor.isNativePlatform()) {
    try {
      const perm = await LocalNotifications.checkPermissions();
      if (perm.display !== "granted") {
        await LocalNotifications.requestPermissions();
      }
      await LocalNotifications.schedule({
        notifications: [
          {
            id: Math.floor(Date.now() % 2147483647),
            title,
            body,
            schedule: { at: new Date(Date.now() + 100) },
          },
        ],
      });
    } catch {
      // Ignore notification permission errors
    }
    return;
  }
  if (typeof Notification !== "undefined" && Notification.permission === "granted") {
    new Notification(title, { body });
  }
}

export default function MobileApp() {
  const { projectId: routeProjectId } = useParams<{ projectId?: string }>();
  const navigate = useNavigate();
  const { notify } = useNotifications();

  const [tab, setTab] = useState<MobileTab>("gate");
  const [projects, setProjects] = useState<Project[]>([]);
  const [selectedProjectId, setSelectedProjectId] = useState<string>(routeProjectId || "");
  const [changes, setChanges] = useState<Changes | null>(null);
  const [workingDiff, setWorkingDiff] = useState<string>("");
  const [analysis, setAnalysis] = useState<DiffAnalysisResult | null>(null);
  const [testRun, setTestRun] = useState<TestRunResult | null>(null);
  const [runningTests, setRunningTests] = useState(false);
  const [watchdog, setWatchdog] = useState<WatchdogStatus | null>(null);
  const [approvals, setApprovals] = useState<ApprovalRecord[]>([]);
  const [liveEvents, setLiveEvents] = useState<LiveEvent[]>([]);
  const [refreshing, setRefreshing] = useState(false);
  const [decidingId, setDecidingId] = useState<string | null>(null);
  const [showServerConfig, setShowServerConfig] = useState(false);
  const [serverInput, setServerInput] = useState(() => getApiBase().replace(/\/api\/v1$/, ""));
  const [alertsEnabled, setAlertsEnabled] = useState<boolean>(
    Capacitor.isNativePlatform() ||
      (typeof Notification !== "undefined" && Notification.permission === "granted")
  );

  const prevSnapshotRef = useRef<{
    diffHash: string;
    watchdogStatus: string;
    approvalStates: Record<string, string>;
    initialized: boolean;
  }>({
    diffHash: "",
    watchdogStatus: "",
    approvalStates: {},
    initialized: false,
  });

  const pushEvent = useCallback((text: string, level: LiveEvent["level"] = "info") => {
    const time = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
    setLiveEvents((prev) => [{ id: `${Date.now()}-${Math.random()}`, time, text, level }, ...prev].slice(0, 8));
  }, []);

  const loadAll = useCallback(
    async (projectId: string, runWatchdogSweep = false) => {
      if (!projectId) return;
      setRefreshing(true);
      try {
        const [changesRes, diffRes, approvalsRes, watchdogRes] = await Promise.all([
          getChanges(projectId).catch(() => null),
          getWorkingDiff(projectId).catch(() => ({ diff: "", has_changes: false })),
          getProjectApprovals(projectId).catch(() => ({ project_id: projectId, approvals: [] })),
          (runWatchdogSweep ? triggerWatchdogCheck() : getWatchdogStatus()).catch(() => null),
        ]);

        setChanges(changesRes);
        const diffText = diffRes?.diff || "";
        setWorkingDiff(diffText);
        if (watchdogRes) setWatchdog(watchdogRes);

        const nextApprovals = approvalsRes?.approvals ?? [];
        setApprovals(nextApprovals);

        let impactResult: DiffAnalysisResult | null = null;
        if (diffText.trim()) {
          impactResult = await analyzeDiff(projectId, diffText, 3).catch(() => null);
          setAnalysis(impactResult);
        } else {
          setAnalysis(null);
        }

        // Detect live changes across diff, approvals, and watchdog
        const prev = prevSnapshotRef.current;
        const nextApprovalStates: Record<string, string> = {};
        for (const a of nextApprovals) {
          nextApprovalStates[a.id] = a.status;
        }

        if (prev.initialized) {
          if (diffText !== prev.diffHash) {
            const changedFile = impactResult?.changed_files?.[0] ?? changesRes?.files?.[0]?.path ?? "workspace";
            const msg = diffText
              ? `Code changed in ${changedFile} (+${changesRes?.summary.added ?? 0}/-${changesRes?.summary.deleted ?? 0})`
              : "Workspace diff cleared";
            pushEvent(msg, diffText ? "warn" : "info");
            notify({ type: "info", title: "Live Code Change", message: msg });
            void sendDeviceNotification("RippleGraph: Code Changed", msg);
          }

          if (watchdogRes && watchdogRes.status !== prev.watchdogStatus) {
            const msg = `Watchdog status changed: ${watchdogRes.status.toUpperCase()}`;
            pushEvent(msg, watchdogRes.status === "healthy" ? "success" : "error");
            void sendDeviceNotification("RippleGraph Watchdog", msg);
          }

          for (const a of nextApprovals) {
            const oldStatus = prev.approvalStates[a.id];
            if (!oldStatus && a.status === "pending") {
              const msg = `Approval needed (${Math.round(a.risk_score)}/100): ${a.summary}`;
              pushEvent(msg, "warn");
              notify({ type: "warning", title: "New Approval Request", message: msg });
              void sendDeviceNotification(
                `🚨 High Risk PR (${Math.round(a.risk_score)}/100)`,
                a.summary
              );
            } else if (oldStatus && oldStatus !== a.status) {
              const msg = `Approval ${a.status.toUpperCase()} by ${a.manager_name}`;
              pushEvent(msg, a.status === "approved" ? "success" : "error");
              void sendDeviceNotification("RippleGraph Gate Update", msg);
            }
          }
        }

        prevSnapshotRef.current = {
          diffHash: diffText,
          watchdogStatus: watchdogRes?.status ?? prev.watchdogStatus,
          approvalStates: nextApprovalStates,
          initialized: true,
        };
      } finally {
        setRefreshing(false);
      }
    },
    [notify, pushEvent]
  );

  useEffect(() => {
    getProjects()
      .then((list) => {
        setProjects(list);
        if (!routeProjectId && list.length > 0) {
          setSelectedProjectId((prev) => prev || list[0].id);
        }
      })
      .catch(() => {});
  }, [routeProjectId]);

  useEffect(() => {
    if (!selectedProjectId) return;
    const initialTimer = window.setTimeout(() => {
      void loadAll(selectedProjectId, false);
    }, 0);
    const timer = window.setInterval(() => {
      void loadAll(selectedProjectId, false);
    }, 5000);
    return () => {
      window.clearTimeout(initialTimer);
      window.clearInterval(timer);
    };
  }, [selectedProjectId, loadAll]);

  async function enablePhoneAlerts() {
    if (Capacitor.isNativePlatform()) {
      const perm = await LocalNotifications.requestPermissions();
      const granted = perm.display === "granted";
      setAlertsEnabled(granted);
      notify({
        type: granted ? "success" : "info",
        title: granted ? "Native Alerts Enabled" : "Permission Required",
        message: granted ? "Android push alerts active for all live changes." : "Enable notifications in Android Settings.",
      });
      return;
    }
    if (typeof Notification === "undefined") {
      notify({ type: "info", title: "In-App Alerts Active", message: "Live 5s polling is active." });
      return;
    }
    const perm = await Notification.requestPermission();
    setAlertsEnabled(perm === "granted");
    notify({
      type: perm === "granted" ? "success" : "info",
      title: perm === "granted" ? "Phone Alerts Enabled" : "Permission Not Granted",
      message:
        perm === "granted"
          ? "You will receive alerts whenever code, tests, or approvals change."
          : "In-app alert banners remain active.",
    });
  }

  function saveServerUrl(e: React.FormEvent) {
    e.preventDefault();
    const cleaned = serverInput.trim().replace(/\/+$/, "");
    if (cleaned) {
      window.localStorage.setItem(SERVER_URL_STORAGE_KEY, cleaned);
    } else {
      window.localStorage.removeItem(SERVER_URL_STORAGE_KEY);
    }
    setShowServerConfig(false);
    notify({ type: "success", title: "Server Updated", message: cleaned || "Using default API URL" });
    getProjects().then((list) => {
      setProjects(list);
      if (list.length > 0) {
        setSelectedProjectId(list[0].id);
        void loadAll(list[0].id, false);
      }
    }).catch(() => {});
  }

  async function handleRunImpactedTests() {
    if (!selectedProjectId) return;
    const tests = analysis?.risk.affected_tests ?? pendingApproval?.affected_tests ?? [];
    if (tests.length === 0) return;
    setRunningTests(true);
    pushEvent(`Running ${tests.length} impacted test(s)...`, "info");
    try {
      const result = await runImpactedTests(selectedProjectId, tests);
      setTestRun(result);
      const msg = `Tests ${result.status.toUpperCase()}: ${result.summary.passed} passed, ${result.summary.failed} failed`;
      pushEvent(msg, result.status === "passed" ? "success" : "error");
      notify({
        type: result.status === "passed" ? "success" : "error",
        title: `Tests ${result.status.toUpperCase()}`,
        message: `${result.summary.passed} passed, ${result.summary.failed} failed`,
      });
      void sendDeviceNotification("RippleGraph Test Runner", msg);
    } catch (err) {
      notify({
        type: "error",
        title: "Test Run Failed",
        message: err instanceof Error ? err.message : "Could not run impacted tests",
      });
    } finally {
      setRunningTests(false);
    }
  }

  async function handleRequestApproval() {
    if (!selectedProjectId) return;
    const changedFiles = analysis?.changed_files ?? changes?.files.map((f) => f.path) ?? [];
    const primaryFile = changedFiles[0] || "working-copy";
    const score = analysis?.risk.score ?? (changedFiles.length > 0 ? 78 : 25);
    const level = analysis?.risk.level ?? (score >= 70 ? "high" : "medium");
    try {
      const created = await submitApprovalRequest(selectedProjectId, {
        requester_name: "Developer",
        manager_name: "Senior Engineering Manager",
        summary: `${primaryFile} changed — requesting Senior Manager pre-merge sign-off.`,
        risk_score: score,
        risk_level: level,
        affected_files: analysis?.affected_files ?? changedFiles,
        affected_tests: analysis?.risk.affected_tests ?? [],
      });
      setApprovals((prev) => [created, ...prev]);
      pushEvent(`Sent Senior Manager approval request (${Math.round(score)}/100)`, "warn");
      notify({ type: "success", title: "Alert Sent", message: "Pending Senior Manager approval." });
    } catch (err) {
      notify({
        type: "error",
        title: "Request Failed",
        message: err instanceof Error ? err.message : "Could not create approval",
      });
    }
  }

  async function handleDecision(approvalId: string, decision: "approved" | "rejected") {
    if (!selectedProjectId) return;
    setDecidingId(approvalId);
    try {
      const updated = await decideApproval(
        selectedProjectId,
        approvalId,
        decision,
        decision === "approved" ? "Approved from RippleGraph Mobile" : "Blocked from RippleGraph Mobile"
      );
      setApprovals((prev) => prev.map((a) => (a.id === updated.id ? updated : a)));
      pushEvent(`Merge ${decision.toUpperCase()} by ${updated.manager_name}`, decision === "approved" ? "success" : "error");
      notify({
        type: decision === "approved" ? "success" : "warning",
        title: decision === "approved" ? "Merge Approved" : "Merge Blocked",
        message: `${updated.manager_name} marked request as ${decision}.`,
      });
    } catch (err) {
      notify({
        type: "error",
        title: "Action Failed",
        message: err instanceof Error ? err.message : "Failed to submit decision",
      });
    } finally {
      setDecidingId(null);
    }
  }

  const activeProject = projects.find((p) => p.id === selectedProjectId);
  const pendingApproval = approvals.find((a) => a.status === "pending") ?? null;

  const riskScore = pendingApproval?.risk_score ?? analysis?.risk.score ?? 0;
  const riskLevel = (pendingApproval?.risk_level ?? analysis?.risk.level ?? "low").toUpperCase();
  const impactedSymbols = analysis?.impact_summary.affected_entities ?? 0;
  const impactedFiles =
    analysis?.impact_summary.affected_files ?? pendingApproval?.affected_files.length ?? changes?.files.length ?? 0;
  const impactedTests = useMemo(() => {
    const fromAnalysis = analysis?.risk.affected_tests ?? [];
    if (fromAnalysis.length > 0) return fromAnalysis;
    return pendingApproval?.affected_tests ?? [];
  }, [analysis, pendingApproval]);

  const totalPipelineMs = useMemo(() => {
    const spans = watchdog?.telemetry?.recent_spans ?? [];
    if (spans.length === 0) return null;
    const sum = spans.slice(-5).reduce((acc, s) => acc + s.duration_ms, 0);
    return sum >= 1000 ? `${(sum / 1000).toFixed(2)}s` : `${Math.round(sum)}ms`;
  }, [watchdog]);

  const primaryChangedFile =
    analysis?.changed_files?.[0] ?? changes?.files?.[0]?.path ?? pendingApproval?.affected_files?.[0] ?? "repository";

  const liveCiSteps = [
    {
      name: "1. Code Change",
      status: (changes?.files.length ?? 0) > 0 ? "DONE" : "WAITING",
      detail: (changes?.files.length ?? 0) > 0 ? `${changes?.files.length} file(s)` : "No edits",
    },
    {
      name: "2. AST & Call Graph",
      status: activeProject?.indexing_status === "completed" ? "DONE" : "READY",
      detail: `${activeProject?.statistics.python_files_count ?? 0} py files`,
    },
    {
      name: "3. Blast Radius",
      status: analysis ? "DONE" : "READY",
      detail: `${impactedSymbols} symbols · ${Math.round(riskScore)}/100`,
    },
    {
      name: "4. Impacted Tests",
      status: runningTests ? "RUNNING" : testRun ? testRun.status.toUpperCase() : "READY",
      detail: testRun ? `${testRun.summary.passed}P / ${testRun.summary.failed}F` : `${impactedTests.length} targeted`,
    },
    {
      name: "5. Manager Gate",
      status: approvals[0] ? approvals[0].status.toUpperCase() : "WAITING",
      detail: approvals[0]?.manager_name ?? "Pre-merge sign-off",
    },
    {
      name: "6. CI/CD & K8s HPA",
      status: watchdog?.status === "healthy" ? "LIVE" : (watchdog?.status ?? "LIVE").toUpperCase(),
      detail: "PR Bot + 2–10 pods",
    },
  ];

  return (
    <div className="ma-shell">
      {/* Top App Bar */}
      <header className="ma-topbar">
        <div className="ma-brand">
          <Smartphone size={18} />
          <div>
            <strong>RippleGraph</strong>
            <span>Mobile Gate · Live</span>
          </div>
        </div>
        <div className="ma-topbar-actions">
          <button
            type="button"
            className="ma-icon-btn"
            onClick={() => setShowServerConfig((v) => !v)}
            title="Configure backend server URL"
            aria-label="Configure server URL"
          >
            <Settings size={16} />
          </button>
          <button
            type="button"
            className={`ma-icon-btn ${alertsEnabled ? "ma-icon-active" : ""}`}
            onClick={enablePhoneAlerts}
            title="Enable phone notifications"
            aria-label="Enable phone notifications"
          >
            {alertsEnabled ? <BellRing size={16} /> : <Bell size={16} />}
          </button>
          <button
            type="button"
            className="ma-icon-btn"
            onClick={() => loadAll(selectedProjectId, true)}
            disabled={refreshing}
            title="Refresh telemetry"
            aria-label="Refresh telemetry"
          >
            <RefreshCw size={16} className={refreshing ? "ma-spin" : ""} />
          </button>
        </div>
      </header>

      {/* Server URL Configuration Drawer (for APK connecting to LAN/Cloud) */}
      {showServerConfig && (
        <form className="ma-server-box" onSubmit={saveServerUrl}>
          <label htmlFor="ma-server-input">Backend Server URL (e.g. http://10.7.30.13:8000)</label>
          <div className="ma-server-row">
            <input
              id="ma-server-input"
              type="url"
              value={serverInput}
              onChange={(e) => setServerInput(e.target.value)}
              placeholder="http://10.7.30.13:8000"
            />
            <button type="submit">Save</button>
          </div>
        </form>
      )}

      {/* Project Selector */}
      {projects.length > 0 && (
        <div className="ma-project-bar">
          <select
            value={selectedProjectId}
            onChange={(e) => setSelectedProjectId(e.target.value)}
            aria-label="Active project"
          >
            {projects.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
          <button
            type="button"
            className="ma-desktop-link"
            onClick={() => navigate(selectedProjectId ? `/projects/${selectedProjectId}/workflow` : "/workflow")}
          >
            Full Console
          </button>
        </div>
      )}

      {/* Main Scrollable Content */}
      <main className="ma-content">
        {/* Alert Banner */}
        <section className={`ma-alert-card ma-risk-${riskLevel.toLowerCase()}`}>
          <div className="ma-alert-head">
            <ShieldAlert size={18} />
            <strong>
              {pendingApproval
                ? `${riskLevel} Risk PR (${Math.round(riskScore)}/100)`
                : changes?.files.length
                ? `Unmerged Changes (${Math.round(riskScore)}/100)`
                : "Pre-Merge Gate Clear"}
            </strong>
          </div>
          <p className="ma-alert-sub">
            {pendingApproval
              ? pendingApproval.summary
              : changes?.files.length
              ? `${primaryChangedFile} modified — ready for Senior Manager gate.`
              : "Live monitoring active. Any code edit, test run, or PR triggers an alert."}
          </p>
          {!pendingApproval && selectedProjectId && (
            <button type="button" className="ma-btn-trigger" onClick={handleRequestApproval}>
              Send Approval Alert to Phone
            </button>
          )}
        </section>

        {tab === "gate" && (
          <>
            {/* Blast Radius & Pipeline Timing */}
            <section className="ma-metrics-row">
              <div className="ma-metric-card">
                <div className="ma-metric-label">
                  <GitBranch size={14} /> Blast Radius
                </div>
                <div className="ma-metric-value">{impactedSymbols} symbols</div>
                <div className="ma-metric-sub">{impactedFiles} file(s) impacted</div>
              </div>

              <div className="ma-metric-card">
                <div className="ma-metric-label">
                  <Clock size={14} /> Pipeline Timing
                </div>
                <div className="ma-metric-value">{totalPipelineMs ?? "Ready"}</div>
                <div className="ma-metric-sub">
                  Watchdog: {(watchdog?.status ?? "checking").toUpperCase()}
                </div>
              </div>
            </section>

            {/* Live CI/CD & DevOps Steps */}
            <section className="ma-card">
              <div className="ma-card-head">
                <div className="ma-card-title">
                  <Workflow size={16} />
                  <h2>Live CI/CD Pipeline Steps</h2>
                </div>
                <span className="ma-live-badge">LIVE 5s</span>
              </div>
              <div className="ma-steps-list">
                {liveCiSteps.map((step) => (
                  <div key={step.name} className="ma-step-row">
                    <div>
                      <strong>{step.name}</strong>
                      <div className="ma-muted-sm">{step.detail}</div>
                    </div>
                    <span className={`ma-pill ma-pill-${step.status.toLowerCase()}`}>{step.status}</span>
                  </div>
                ))}
              </div>
            </section>

            {/* Impacted Tests */}
            <section className="ma-card">
              <div className="ma-card-head">
                <div className="ma-card-title">
                  <FlaskConical size={16} />
                  <h2>Impacted Tests</h2>
                </div>
                {impactedTests.length > 0 && (
                  <button
                    type="button"
                    className="ma-btn-sm"
                    onClick={handleRunImpactedTests}
                    disabled={runningTests}
                  >
                    <Play size={12} /> {runningTests ? "Running..." : "Run Tests"}
                  </button>
                )}
              </div>

              {impactedTests.length === 0 ? (
                <p className="ma-muted">No impacted tests detected for current diff.</p>
              ) : (
                <div className="ma-test-list">
                  {impactedTests.map((t) => {
                    const testCase = testRun?.tests.find((item) => t.includes(item.name) || item.node_id.includes(t));
                    const badge = testCase ? testCase.status.toUpperCase() : testRun ? testRun.status.toUpperCase() : "READY";
                    return (
                      <div key={t} className="ma-test-row">
                        <code>{t}</code>
                        <span className={`ma-pill ma-pill-${badge.toLowerCase()}`}>{badge}</span>
                      </div>
                    );
                  })}
                </div>
              )}
            </section>

            {/* Live Event Stream */}
            {liveEvents.length > 0 && (
              <section className="ma-card">
                <div className="ma-card-head">
                  <div className="ma-card-title">
                    <BellRing size={16} />
                    <h2>Live Change Feed</h2>
                  </div>
                </div>
                <div className="ma-history-list">
                  {liveEvents.map((ev) => (
                    <div key={ev.id} className="ma-event-row">
                      <span className="ma-event-time">{ev.time}</span>
                      <span>{ev.text}</span>
                    </div>
                  ))}
                </div>
              </section>
            )}
          </>
        )}

        {tab === "diff" && (
          <section className="ma-card">
            <div className="ma-card-head">
              <div className="ma-card-title">
                <GitCompare size={16} />
                <h2>Code Diff Review</h2>
              </div>
              <span className="ma-muted-sm">
                +{changes?.summary.added ?? 0} / -{changes?.summary.deleted ?? 0}
              </span>
            </div>

            {changes && changes.files.length > 0 ? (
              <>
                <div className="ma-file-chips">
                  {changes.files.map((f) => (
                    <span key={f.path} className="ma-file-chip">
                      {f.path} (+{f.added}/-{f.deleted})
                    </span>
                  ))}
                </div>
                <pre className="ma-diff-box">
                  {(workingDiff || "No unified diff available.")
                    .split("\n")
                    .slice(0, 80)
                    .map((line, idx) => {
                      const cls =
                        line.startsWith("+") && !line.startsWith("+++")
                          ? "ma-diff-add"
                          : line.startsWith("-") && !line.startsWith("---")
                          ? "ma-diff-del"
                          : "";
                      return (
                        <div key={idx} className={cls}>
                          {line}
                        </div>
                      );
                    })}
                </pre>
              </>
            ) : (
              <p className="ma-muted">No pending file changes in this workspace.</p>
            )}
          </section>
        )}

        {tab === "watchdog" && (
          <section className="ma-card">
            <div className="ma-card-head">
              <div className="ma-card-title">
                <Activity size={16} />
                <h2>Watchdog & K8s Autoscale</h2>
              </div>
              <span className={`ma-pill ma-pill-${watchdog?.status ?? "healthy"}`}>
                {(watchdog?.status ?? "checking").toUpperCase()}
              </span>
            </div>

            <div className="ma-watchdog-list">
              {(watchdog?.checks ?? []).map((chk) => (
                <div key={chk.name} className="ma-watchdog-row">
                  <span className={`ma-dot ma-dot-${chk.status}`} />
                  <div>
                    <strong>{chk.name}</strong>
                    <div className="ma-muted-sm">{chk.detail}</div>
                  </div>
                </div>
              ))}
            </div>

            <div className="ma-k8s-box">
              <strong>Kubernetes HPA (k8s/hpa.yaml)</strong>
              <div className="ma-muted-sm">Backend: 2–10 pods (70% CPU) · Worker: 1–8 pods</div>
            </div>
          </section>
        )}
      </main>

      {/* Sticky One-Tap Action Bar for Pending Approval */}
      {pendingApproval && (
        <div className="ma-action-bar">
          <button
            type="button"
            className="ma-btn-approve"
            disabled={decidingId === pendingApproval.id}
            onClick={() => handleDecision(pendingApproval.id, "approved")}
          >
            <CheckCircle2 size={18} /> Approve Merge
          </button>
          <button
            type="button"
            className="ma-btn-reject"
            disabled={decidingId === pendingApproval.id}
            onClick={() => handleDecision(pendingApproval.id, "rejected")}
          >
            <XCircle size={18} /> Reject & Block
          </button>
        </div>
      )}

      {/* Bottom Tab Navigation */}
      <nav className="ma-bottom-nav" aria-label="Mobile navigation">
        <button
          type="button"
          className={tab === "gate" ? "ma-tab-active" : ""}
          onClick={() => setTab("gate")}
        >
          <ShieldCheck size={18} />
          <span>Gate</span>
        </button>
        <button
          type="button"
          className={tab === "diff" ? "ma-tab-active" : ""}
          onClick={() => setTab("diff")}
        >
          <GitCompare size={18} />
          <span>Diff</span>
        </button>
        <button
          type="button"
          className={tab === "watchdog" ? "ma-tab-active" : ""}
          onClick={() => setTab("watchdog")}
        >
          <Activity size={18} />
          <span>Watchdog</span>
        </button>
      </nav>
    </div>
  );
}
