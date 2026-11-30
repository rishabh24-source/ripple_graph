import { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import {
  AlertTriangle,
  ArrowLeft,
  BellRing,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Code2,
  Copy,
  FileCode2,
  GitCompare,
  Loader2,
  Network,
  Play,
  Send,
  ShieldAlert,
  ShieldCheck,
  ShieldX,
  Sparkles,
  TestTube2,
  Wand2,
  X,
  XCircle,
  Zap,
} from "lucide-react";

import {
  Background,
  Controls,
  MarkerType,
  MiniMap,
  ReactFlowProvider,
  useEdgesState,
  useNodesState,
  ReactFlow,
  type Edge,
  type Node,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import dagre from "@dagrejs/dagre";

import {
  analyzeDiff,
  dispatchProjectAlert,
  fetchAiBriefing,
  fetchCallerFix,
  fetchGeneratedTests,
  getWorkingDiff,
  runImpactedTests,
  type AiBriefingResponse,
  type DiffAnalysisResult,
  type GenerateTestsResponse,
  type ImpactEntry,
  type ChangedSymbol,
  type SuggestFixResponse,
  type TestRunResult,
} from "../services/api";
import { useNotifications } from "../notifications";

import "./ChangeAnalysis.css";

// ─── Risk Gate ──────────────────────────────────────────────────────────────

const RISK_CONFIG = {
  none:     { color: "#10b981", bg: "#052e16", border: "#10b981", label: "No Impact",       Icon: ShieldCheck, decision: "✅ SAFE TO MERGE",     desc: "No callers detected. This change is isolated." },
  low:      { color: "#22c55e", bg: "#052e16", border: "#22c55e", label: "Low Risk",        Icon: ShieldCheck, decision: "✅ SAFE TO MERGE",     desc: "Minimal downstream impact. Standard code review is sufficient." },
  medium:   { color: "#f59e0b", bg: "#1c1300", border: "#f59e0b", label: "Medium Risk",     Icon: ShieldAlert, decision: "⚠️ REVIEW CAREFULLY",   desc: "Moderate blast radius. Run affected tests before merging." },
  high:     { color: "#ef4444", bg: "#1c0505", border: "#ef4444", label: "High Risk",       Icon: ShieldX,     decision: "🚫 DO NOT MERGE YET",   desc: "Wide impact detected. Thorough testing and review required." },
  critical: { color: "#dc2626", bg: "#1c0000", border: "#dc2626", label: "Critical Risk",   Icon: ShieldX,     decision: "🚫 DO NOT MERGE YET",   desc: "Critical blast radius. This may break many modules and tests." },
};

function RiskGate({
  projectId,
  risk,
  onAlertClick,
}: {
  projectId: string;
  risk: DiffAnalysisResult["risk"];
  onAlertClick: () => void;
}) {
  const { notify } = useNotifications();
  const [runningTests, setRunningTests] = useState(false);
  const [testRunResult, setTestRunResult] = useState<TestRunResult | null>(null);
  const [testRunError, setTestRunError] = useState<string | null>(null);
  const [showOutput, setShowOutput] = useState(false);

  async function handleRunImpactedTests() {
    if (!projectId || risk.affected_tests.length === 0) return;
    setRunningTests(true);
    setTestRunError(null);
    setTestRunResult(null);
    try {
      const res = await runImpactedTests(projectId, risk.affected_tests);
      setTestRunResult(res);
      if (res.status === "passed") {
        notify({
          type: "success",
          title: "Impacted tests passed",
          message: `${res.summary.passed}/${res.summary.total} passed in ${res.duration_seconds}s`,
        });
      } else {
        setShowOutput(true);
        notify({
          type: "error",
          title: "Impacted tests failed",
          message: `${res.summary.failed + res.summary.error} failed out of ${res.summary.total}`,
        });
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to run tests";
      setTestRunError(msg);
      notify({ type: "error", title: "Test runner error", message: msg });
    } finally {
      setRunningTests(false);
    }
  }

  const testStatusByName = useMemo(() => {
    const map: Record<string, TestRunResult["tests"][number]> = {};
    if (!testRunResult) return map;
    for (const tc of testRunResult.tests) {
      map[tc.requested_name] = tc;
      map[tc.name] = tc;
    }
    return map;
  }, [testRunResult]);

  const cfg = RISK_CONFIG[risk.level] ?? RISK_CONFIG.low;
  const { Icon } = cfg;
  return (
    <div className="risk-gate" style={{ borderColor: cfg.border, background: cfg.bg }}>
      <div className="risk-gate-left">
        <Icon size={36} style={{ color: cfg.color }} />
        <div>
          <div className="risk-decision" style={{ color: cfg.color }}>{cfg.decision}</div>
          <div className="risk-desc">{cfg.desc}</div>
        </div>
      </div>
      <div className="risk-gate-actions">
        <button className="alert-team-btn" onClick={onAlertClick}>
          <BellRing size={14} />
          Alert Team (Slack / Discord / Email)
        </button>
      </div>
      <div className="risk-gate-right">
        <div className="risk-score-ring" style={{ borderColor: cfg.color }}>
          <span className="risk-score-num" style={{ color: cfg.color }}>{risk.score}</span>
          <span className="risk-score-label">/ 100</span>
        </div>
        <div className="risk-label" style={{ color: cfg.color }}>{cfg.label}</div>
      </div>
      {risk.affected_tests.length > 0 && (
        <div className="risk-tests">
          <TestTube2 size={13} />
          <strong>Run these tests:</strong>
          {risk.affected_tests.map((t) => {
            const caseResult = testStatusByName[t];
            const statusClass = runningTests
              ? "test-pill-running"
              : caseResult
                ? caseResult.status === "passed"
                  ? "test-pill-passed"
                  : caseResult.status === "skipped"
                    ? "test-pill-skipped"
                    : "test-pill-failed"
                : "";
            return (
              <code
                key={t}
                className={`test-pill ${statusClass}`}
                title={caseResult?.message || caseResult?.node_id || t}
              >
                {runningTests && <Loader2 size={11} className="spin" />}
                {!runningTests && caseResult?.status === "passed" && <CheckCircle2 size={11} />}
                {!runningTests && caseResult && caseResult.status !== "passed" && caseResult.status !== "skipped" && (
                  <XCircle size={11} />
                )}
                <span>{t}</span>
              </code>
            );
          })}
          <button
            type="button"
            className="run-tests-btn"
            onClick={handleRunImpactedTests}
            disabled={runningTests}
          >
            {runningTests ? <Loader2 size={12} className="spin" /> : <Play size={12} />}
            {runningTests ? "Running..." : "▶ Run Impacted Tests"}
          </button>
          {testRunResult && (
            <button
              type="button"
              className="test-summary-pill"
              onClick={() => setShowOutput((v) => !v)}
              data-status={testRunResult.status}
            >
              {testRunResult.summary.passed}/{testRunResult.summary.total} passed ({testRunResult.duration_seconds}s)
            </button>
          )}
          {testRunError && <span className="test-run-error">{testRunError}</span>}
          {showOutput && testRunResult?.output && (
            <pre className="test-run-output">{testRunResult.output}</pre>
          )}
        </div>
      )}
    </div>
  );
}

// ─── Alert Dispatch Modal ────────────────────────────────────────────────────

function AlertModal({
  projectId,
  result,
  onClose,
}: {
  projectId: string;
  result: DiffAnalysisResult;
  onClose: () => void;
}) {
  const { notify } = useNotifications();
  const [slackUrl, setSlackUrl] = useState(() => localStorage.getItem("rg_slack") || "");
  const [discordUrl, setDiscordUrl] = useState(() => localStorage.getItem("rg_discord") || "");
  const [emails, setEmails] = useState(() => localStorage.getItem("rg_emails") || "");
  const [webhookUrl, setWebhookUrl] = useState(() => localStorage.getItem("rg_webhook") || "");
  const [sending, setSending] = useState(false);
  const [outcomes, setOutcomes] = useState<Record<string, { status: string; error?: string }> | null>(null);

  async function handleSend() {
    setSending(true);
    setOutcomes(null);
    localStorage.setItem("rg_slack", slackUrl.trim());
    localStorage.setItem("rg_discord", discordUrl.trim());
    localStorage.setItem("rg_emails", emails.trim());
    localStorage.setItem("rg_webhook", webhookUrl.trim());

    const emailList = emails
      .split(",")
      .map((e) => e.trim())
      .filter(Boolean);

    try {
      const resp = await dispatchProjectAlert(projectId, {
        analysis_result: result as unknown as Record<string, unknown>,
        slack_webhook_url: slackUrl.trim() || undefined,
        discord_webhook_url: discordUrl.trim() || undefined,
        email_recipients: emailList.length > 0 ? emailList : undefined,
        generic_webhook_url: webhookUrl.trim() || undefined,
      });

      setOutcomes(resp.dispatched_channels);
      const count = Object.keys(resp.dispatched_channels).length;
      if (count === 0) {
        notify({ type: "warning", title: "No channels provided", message: "Enter a Slack, Discord, Email, or Webhook target." });
      } else {
        notify({ type: "success", title: "Alerts dispatched", message: `Processed ${count} notification channel(s).` });
      }
    } catch (err: unknown) {
      notify({
        type: "error",
        title: "Alert dispatch failed",
        message: err instanceof Error ? err.message : "Failed to send notifications",
      });
    } finally {
      setSending(false);
    }
  }

  return (
    <div className="alert-modal-backdrop" onClick={onClose}>
      <div className="alert-modal" onClick={(e) => e.stopPropagation()}>
        <div className="alert-modal-header">
          <div className="alert-modal-title">
            <BellRing size={18} />
            <strong>Alert Team (Slack / Discord / Email)</strong>
          </div>
          <button className="notif-close" onClick={onClose} aria-label="Close">
            <X size={18} />
          </button>
        </div>

        <p className="alert-modal-sub">
          Broadcast this <strong>{result.risk.level.toUpperCase()} ({result.risk.score}/100)</strong> impact report to your team channels. Leave blank to use server defaults if configured.
        </p>

        <div className="alert-form">
          <label className="alert-field">
            <span>Slack Webhook URL</span>
            <input
              type="url"
              value={slackUrl}
              onChange={(e) => setSlackUrl(e.target.value)}
              placeholder="https://hooks.slack.com/services/..."
            />
          </label>
          <label className="alert-field">
            <span>Discord Webhook URL</span>
            <input
              type="url"
              value={discordUrl}
              onChange={(e) => setDiscordUrl(e.target.value)}
              placeholder="https://discord.com/api/webhooks/..."
            />
          </label>
          <label className="alert-field">
            <span>Email Recipients (comma-separated)</span>
            <input
              type="text"
              value={emails}
              onChange={(e) => setEmails(e.target.value)}
              placeholder="dev@company.com, lead@company.com"
            />
          </label>
          <label className="alert-field">
            <span>Generic Webhook URL (optional)</span>
            <input
              type="url"
              value={webhookUrl}
              onChange={(e) => setWebhookUrl(e.target.value)}
              placeholder="https://webhook.site/..."
            />
          </label>
        </div>

        {outcomes && (
          <div className="alert-outcomes">
            {Object.entries(outcomes).map(([ch, info]) => (
              <div key={ch} className={`outcome-badge outcome-${info.status}`}>
                <strong>{ch.toUpperCase()}:</strong> {info.status}
                {info.error ? ` (${info.error})` : ""}
              </div>
            ))}
          </div>
        )}

        <div className="alert-modal-footer">
          <button className="dir-tab" onClick={onClose}>Close</button>
          <button className="analyze-btn" style={{ width: "auto", padding: "8px 18px" }} onClick={handleSend} disabled={sending}>
            {sending ? <><Loader2 size={14} className="spin" /> Sending...</> : <><Send size={14} /> Send Alerts Now</>}
          </button>
        </div>
      </div>
    </div>
  );
}

// ─── Helpers ────────────────────────────────────────────────────────────────

function Badge({ type }: { type: string }) {
  const map: Record<string, string> = {
    function: "badge-fn", async_function: "badge-fn", method: "badge-method",
    async_method: "badge-method", class: "badge-class", nested_function: "badge-nested",
  };
  const label: Record<string, string> = {
    function: "fn", async_function: "async fn", method: "method",
    async_method: "async method", class: "class", nested_function: "nested fn",
  };
  return <span className={`sym-badge ${map[type] ?? "badge-fn"}`}>{label[type] ?? type}</span>;
}

function ImpactRow({
  impact,
  projectId,
  diff,
}: {
  impact: ImpactEntry & { risk_score?: number };
  projectId: string;
  diff: string;
}) {
  const [open, setOpen] = useState(false);
  const [fixLoading, setFixLoading] = useState(false);
  const [fixResult, setFixResult] = useState<SuggestFixResponse | null>(null);
  const riskScore = impact.risk_score ?? 0;
  const riskColor = riskScore >= 70 ? "#ef4444" : riskScore >= 45 ? "#f59e0b" : riskScore >= 20 ? "#3b82f6" : "#10b981";

  async function handleSuggestFix() {
    setFixLoading(true);
    try {
      const res = await fetchCallerFix(projectId, {
        diff,
        caller_name: impact.name,
        caller_file: impact.file,
        line_start: impact.line_start || 1,
        line_end: impact.line_end || 80,
      });
      setFixResult(res);
    } finally {
      setFixLoading(false);
    }
  }

  return (
    <div className={`impact-row ${impact.impact_type}`}>
      <button className="impact-row-header" onClick={() => setOpen(!open)}>
        <span className={`hop-pill hop-${impact.hop_distance}`}>
          {impact.impact_type === "direct" ? "Direct" : `Hop ${impact.hop_distance}`}
        </span>
        <Code2 size={14} className="impact-icon" />
        <span className="impact-name">{impact.name}</span>
        <span className="impact-file">{impact.file}</span>
        {impact.evidence.length > 0 && (
          <span className="evidence-count">{impact.evidence.length} call{impact.evidence.length !== 1 ? "s" : ""}</span>
        )}
        {riskScore > 0 && (
          <span className="risk-score-pill" style={{ color: riskColor, borderColor: riskColor }}>
            ⚡ {riskScore}
          </span>
        )}
        {open ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
      </button>
      {open && (
        <div className="impact-detail">
          {impact.qualified_name && (
            <div className="detail-row">
              <span className="detail-label">Qualified name</span>
              <code>{impact.qualified_name}</code>
            </div>
          )}
          <div className="detail-row">
            <span className="detail-label">Lines</span>
            <code>{impact.line_start}–{impact.line_end}</code>
          </div>
          {impact.affected_by?.length > 0 && (
            <div className="detail-row">
              <span className="detail-label">Triggered by</span>
              <div className="tag-list">
                {impact.affected_by.map((s) => <code key={s} className="trigger-tag">{s}</code>)}
              </div>
            </div>
          )}
          {impact.evidence.length > 0 && (
            <div className="evidence-list">
              <span className="detail-label">Call sites</span>
              {impact.evidence.map((ev, i) => (
                <div key={i} className="evidence-item">
                  <FileCode2 size={12} />
                  <span>{ev.file}:{ev.line}</span>
                  <code>{ev.expression}</code>
                </div>
              ))}
            </div>
          )}
          <div className="ai-fix-actions">
            <button className="ai-action-btn" onClick={handleSuggestFix} disabled={fixLoading}>
              {fixLoading ? <><Loader2 size={12} className="spin" /> Inspecting caller...</> : <><Wand2 size={12} /> Suggest Fix (AI)</>}
            </button>
          </div>
          {fixResult && (
            <div className={`ai-fix-box ${fixResult.needs_change ? "needs-change" : ""}`}>
              <div className="ai-fix-header">
                <Sparkles size={13} />
                <strong>{fixResult.needs_change ? "Suggested Caller Update" : "Caller Check"}</strong>
                <span className="ai-provider-pill">{fixResult.provider}</span>
              </div>
              <p className="ai-fix-reason">{fixResult.reason}</p>
              {fixResult.suggested_code && (
                <pre className="ai-code-block"><code>{fixResult.suggested_code}</code></pre>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

// ─── Impact Tree (React Flow) ─────────────────────────────────────────────

function buildImpactTree(
  changedSymbols: ChangedSymbol[],
  impacts: (ImpactEntry & { risk_score?: number })[],
  direction: "LR" | "TB"
): { nodes: Node[]; edges: Edge[] } {
  const nodes: Node[] = [];
  const edges: Edge[] = [];
  const addedEdges = new Set<string>();

  // Root nodes: changed symbols
  for (const sym of changedSymbols) {
    nodes.push({
      id: `changed:${sym.symbol_id}`,
      position: { x: 0, y: 0 },
      type: "default",
      data: { label: sym.name || sym.symbol_id },
      style: {
        background: "#7f1d1d", border: "2px solid #ef4444", color: "#fca5a5",
        borderRadius: 8, fontSize: 12, fontFamily: "monospace", padding: "6px 10px",
        minWidth: 160,
      },
    });
  }

  // Impact nodes
  const riskColor = (s: number) => s >= 70 ? "#ef4444" : s >= 45 ? "#f59e0b" : s >= 20 ? "#6366f1" : "#10b981";
  for (const imp of impacts) {
    if (!imp.node_id) continue;
    const rScore = imp.risk_score ?? 0;
    const color = riskColor(rScore);
    const isTest = (imp.name || "").startsWith("test_");
    nodes.push({
      id: imp.node_id,
      position: { x: 0, y: 0 },
      type: "default",
      data: {
        label: `${imp.name || imp.node_id}${rScore > 0 ? ` ⚡${rScore}` : ""}`,
      },
      style: {
        background: isTest ? "#1e1b4b" : "#0f172a",
        border: `2px solid ${color}`,
        color: isTest ? "#a5b4fc" : "#e2e8f0",
        borderRadius: isTest ? 20 : 8,
        fontSize: 11, fontFamily: "monospace", padding: "5px 10px",
        minWidth: 150,
      },
    });

    // Edges: hop 1 connects from changed symbol; hop > 1 connects from hop - 1 parent(s)
    if (imp.hop_distance === 1) {
      for (const affectedBy of (imp.affected_by ?? [])) {
        const srcId = `changed:${affectedBy}`;
        const edgeKey = `${srcId}->${imp.node_id}`;
        if (!addedEdges.has(edgeKey)) {
          addedEdges.add(edgeKey);
          edges.push({
            id: edgeKey, source: srcId, target: imp.node_id,
            type: "smoothstep", animated: true,
            style: { stroke: color, strokeWidth: 1.5 },
            markerEnd: { type: MarkerType.ArrowClosed, color },
            label: "direct",
            labelStyle: { fill: "#94a3b8", fontSize: 9, fontFamily: "monospace" },
            labelBgStyle: { fill: "#0b1220", fillOpacity: 0.9 },
          });
        }
      }
    } else {
      const parents = impacts.filter(
        (p) => p.hop_distance === imp.hop_distance - 1 && (
          imp.affected_by?.some((ab) => p.affected_by?.includes(ab)) ?? true
        )
      );
      // Prefer connecting from a non-test parent at hop - 1
      const nonTestParents = parents.filter((p) => !(p.name || "").startsWith("test_"));
      const chosenParents = nonTestParents.length > 0 ? nonTestParents : parents;
      for (const parent of chosenParents.slice(0, 1)) {
        if (!parent.node_id) continue;
        const edgeKey2 = `${parent.node_id}->${imp.node_id}`;
        if (!addedEdges.has(edgeKey2)) {
          addedEdges.add(edgeKey2);
          edges.push({
            id: edgeKey2, source: parent.node_id, target: imp.node_id,
            type: "smoothstep", animated: true,
            style: { stroke: color, strokeWidth: 1.5 },
            markerEnd: { type: MarkerType.ArrowClosed, color },
            label: `hop ${imp.hop_distance}`,
            labelStyle: { fill: "#94a3b8", fontSize: 9, fontFamily: "monospace" },
            labelBgStyle: { fill: "#0b1220", fillOpacity: 0.9 },
          });
        }
      }
    }
  }

  // Run Dagre layout
  const g = new dagre.graphlib.Graph();
  g.setDefaultEdgeLabel(() => ({}));
  g.setGraph({ rankdir: direction, ranksep: 80, nodesep: 40 });
  nodes.forEach((n) => g.setNode(n.id, { width: 180, height: 50 }));
  edges.forEach((e) => g.setEdge(e.source, e.target));
  dagre.layout(g);

  const laidOut = nodes.map((n) => {
    const pos = g.node(n.id);
    return { ...n, position: { x: pos ? pos.x - 90 : 0, y: pos ? pos.y - 25 : 0 } };
  });

  return { nodes: laidOut, edges };
}

function ImpactTreeCanvas({
  changedSymbols,
  impacts,
}: {
  changedSymbols: ChangedSymbol[];
  impacts: (ImpactEntry & { risk_score?: number })[];
}) {
  const [direction, setDirection] = useState<"LR" | "TB">("LR");
  const { nodes: layoutNodes, edges: layoutEdges } = useMemo(
    () => buildImpactTree(changedSymbols, impacts, direction),
    [changedSymbols, impacts, direction]
  );
  const [nodes, setNodes, onNodesChange] = useNodesState(layoutNodes);
  const [edges, setEdges, onEdgesChange] = useEdgesState(layoutEdges);

  useEffect(() => {
    setNodes(layoutNodes);
    setEdges(layoutEdges);
  }, [layoutNodes, layoutEdges, setNodes, setEdges]);

  const rebuild = useCallback((dir: "LR" | "TB") => {
    setDirection(dir);
  }, []);

  return (
    <div className="impact-tree-wrap">
      <div className="impact-tree-toolbar">
        <Network size={14} />
        <span>Impact Tree</span>
        <div className="direction-tabs">
          {(["LR", "TB"] as const).map((d) => (
            <button
              key={d}
              className={`dir-tab ${direction === d ? "active" : ""}`}
              onClick={() => rebuild(d)}
            >
              {d === "LR" ? "→ Horizontal" : "↓ Vertical"}
            </button>
          ))}
        </div>
        <div className="legend">
          <span className="legend-item"><span className="legend-dot" style={{ background: "#ef4444" }} />Changed</span>
          <span className="legend-item"><span className="legend-dot" style={{ background: "#6366f1" }} />Impacted</span>
          <span className="legend-item"><span className="legend-dot" style={{ background: "#a5b4fc" }} />Test</span>
        </div>
      </div>
      <div style={{ height: 420, background: "#060d1a", borderRadius: "0 0 8px 8px" }}>
        <ReactFlow
          nodes={nodes}
          edges={edges}
          onNodesChange={onNodesChange}
          onEdgesChange={onEdgesChange}
          fitView
          fitViewOptions={{ padding: 0.25 }}
          proOptions={{ hideAttribution: true }}
        >
          <Background color="#1e293b" gap={18} />
          <Controls />
          <MiniMap nodeColor={() => "#1e293b"} maskColor="rgba(0,0,0,0.6)" />
        </ReactFlow>
      </div>
    </div>
  );
}

// ─── Main Component ──────────────────────────────────────────────────────────

export default function ChangeAnalysis() {
  const { projectId } = useParams<{ projectId: string }>();
  const navigate = useNavigate();
  const { notify, update } = useNotifications();

  const [diff, setDiff] = useState("");
  const [maxDepth, setMaxDepth] = useState(3);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<DiffAnalysisResult | null>(null);
  const [view, setView] = useState<"tree" | "list">("tree");
  const [filter, setFilter] = useState<"all" | "direct" | "transitive">("all");
  const [showAlertModal, setShowAlertModal] = useState(false);

  const [aiBriefing, setAiBriefing] = useState<AiBriefingResponse | null>(null);
  const [aiLoading, setAiLoading] = useState(false);
  const [generatedTests, setGeneratedTests] = useState<GenerateTestsResponse | null>(null);
  const [testsLoading, setTestsLoading] = useState(false);
  const [loadingWorkingDiff, setLoadingWorkingDiff] = useState(false);

  const loadWorkingCopyDiff = useCallback(async () => {
    if (!projectId) return;
    setLoadingWorkingDiff(true);
    try {
      const res = await getWorkingDiff(projectId);
      if (res.has_changes && res.diff.trim()) {
        setDiff(res.diff);
      } else {
        notify({ type: "info", title: "No working-copy changes", message: "Edit a file in Project Explorer or paste a diff manually." });
      }
    } catch {
      // Ignore if baseline/working copy is unavailable
    } finally {
      setLoadingWorkingDiff(false);
    }
  }, [projectId, notify]);

  useEffect(() => {
    if (!projectId) return;
    let active = true;
    getWorkingDiff(projectId)
      .then((res) => {
        if (active && res.has_changes && res.diff.trim()) {
          setDiff((prev) => (prev.trim() ? prev : res.diff));
        }
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [projectId]);

  async function handleAnalyze() {
    if (!projectId || !diff.trim()) return;
    setLoading(true);
    setError("");
    setResult(null);
    setAiBriefing(null);
    setGeneratedTests(null);
    const nid = notify({ type: "loading", title: "Analyzing diff…", message: "Tracing call chains through the dependency graph.", duration: 0 });
    try {
      const data = await analyzeDiff(projectId, diff, maxDepth);
      setResult(data);
      const level = data.risk?.level ?? "low";
      const decision = data.risk?.merge_decision ?? "review";
      update(nid, {
        type: decision === "go" ? "success" : decision === "no-go" ? "error" : "warning",
        title: `Analysis complete — ${level.toUpperCase()} risk`,
        message: `${data.impact_summary.affected_entities} entities impacted across ${data.impact_summary.affected_files} files.`,
      });

      // Trigger AI Briefing & Hidden-Dependency Analysis in parallel
      setAiLoading(true);
      fetchAiBriefing(projectId, diff, data)
        .then((briefing) => setAiBriefing(briefing))
        .catch(() => setAiBriefing(null))
        .finally(() => setAiLoading(false));
    } catch (err: unknown) {
      const raw: string = err instanceof Error ? err.message : "Analysis failed";
      if (raw.toLowerCase().includes("not found") || raw.toLowerCase().includes("graph") || raw.toLowerCase().includes("no such file")) {
        setError("Dependency graph not found. Go back to the Project Explorer and click \"Index & Build Graph\" first.");
        update(nid, { type: "error", title: "Graph not built", message: "Index & Build Graph first from the Explorer." });
      } else {
        setError(raw);
        update(nid, { type: "error", title: "Analysis failed", message: raw });
      }
    } finally {
      setLoading(false);
    }
  }

  const filteredImpacts = result?.impacts.filter((imp) =>
    filter === "all" ? true : imp.impact_type === filter
  ) ?? [];

  return (
    <div className="ca-shell">
      {/* Top bar */}
      <header className="ca-topbar">
        <button className="ca-back" onClick={() => navigate(`/projects/${projectId}`)}>
          <ArrowLeft size={16} />
          Back to Explorer
        </button>
        <div className="ca-title">
          <GitCompare size={18} />
          <strong>Change Impact Analysis</strong>
        </div>
        <div className="ca-depth-control">
          <label>Max depth</label>
          <select value={maxDepth} onChange={(e) => setMaxDepth(Number(e.target.value))}>
            {[1, 2, 3, 4, 5].map((d) => <option key={d} value={d}>{d}</option>)}
          </select>
        </div>
      </header>

      <div className="ca-body">
        {/* Input panel */}
        <aside className="ca-input-panel">
          <div className="panel-label" style={{ justifyContent: "space-between" }}>
            <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
              <GitCompare size={14} />
              GIT DIFF INPUT
            </span>
            <button
              type="button"
              onClick={loadWorkingCopyDiff}
              disabled={loadingWorkingDiff}
              style={{
                fontSize: 11,
                padding: "2px 8px",
                borderRadius: 5,
                border: "1px solid #334155",
                background: "#0f172a",
                color: "#93c5fd",
                cursor: "pointer",
              }}
            >
              {loadingWorkingDiff ? "Loading..." : "Load Edited Changes"}
            </button>
          </div>
          <textarea
            className="diff-textarea"
            value={diff}
            onChange={(e) => setDiff(e.target.value)}
            placeholder={`Paste a unified Git diff here, e.g.:\n\ndiff --git a/src/billing.py b/src/billing.py\nindex abc..def 100644\n--- a/src/billing.py\n+++ b/src/billing.py\n@@ -10,7 +10,8 @@\n def calculate_total(price, quantity):\n-    return price * quantity\n+    discount = get_discount()\n+    return price * quantity * (1 - discount)`}
            spellCheck={false}
          />
          <button
            className="analyze-btn"
            onClick={handleAnalyze}
            disabled={loading || !diff.trim()}
          >
            {loading ? <><Loader2 size={15} className="spin" /> Analyzing...</> : <><Zap size={15} /> Analyze Impact</>}
          </button>
          {error && (
            <div className="ca-error">
              <AlertTriangle size={14} />
              {error}
            </div>
          )}
        </aside>

        {/* Results panel */}
        <main className="ca-results">
          {!result && !loading && (
            <div className="ca-empty">
              <GitCompare size={48} />
              <h2>Paste a Git diff to analyse its impact</h2>
              <p>
                RippleGraph will parse the changed lines, map them to indexed Python symbols,
                and trace every caller up to <strong>{maxDepth}</strong> hops deep.
              </p>
            </div>
          )}

          {loading && (
            <div className="ca-empty">
              <Loader2 size={40} className="spin" />
              <h2>Analysing changes...</h2>
              <p>Tracing call chains through the dependency graph.</p>
            </div>
          )}

          {result && (
            <>
              {/* ── Go / No-Go Gate ── */}
              {result.risk && (
                <RiskGate key={result.risk.affected_tests.join(",")} projectId={projectId!} risk={result.risk} onAlertClick={() => setShowAlertModal(true)} />
              )}
              {showAlertModal && projectId && (
                <AlertModal
                  projectId={projectId}
                  result={result}
                  onClose={() => setShowAlertModal(false)}
                />
              )}

              {/* ── AI Risk Briefing & Copilot ── */}
              <section className="ai-briefing-card">
                <div className="ai-briefing-header">
                  <div className="ai-briefing-title">
                    <Sparkles size={16} />
                    <strong>AI Reviewer Briefing</strong>
                    {aiBriefing && (
                      <span className="ai-provider-pill">
                        {aiBriefing.provider === "gemini" ? "Gemini" : "Fallback"}
                      </span>
                    )}
                  </div>
                  <button
                    className="ai-action-btn"
                    disabled={testsLoading || !projectId}
                    onClick={async () => {
                      if (!projectId) return;
                      setTestsLoading(true);
                      try {
                        const res = await fetchGeneratedTests(projectId, diff, result);
                        setGeneratedTests(res);
                        notify({ type: "success", title: "Tests generated", message: `Generated ${res.test_names.length} pytest case(s).` });
                      } catch {
                        notify({ type: "error", title: "Test generation failed", message: "Could not generate tests." });
                      } finally {
                        setTestsLoading(false);
                      }
                    }}
                  >
                    {testsLoading ? <><Loader2 size={13} className="spin" /> Generating...</> : <><TestTube2 size={13} /> Generate Missing Tests</>}
                  </button>
                </div>

                {aiLoading && (
                  <div className="ai-loading-row">
                    <Loader2 size={14} className="spin" />
                    <span>Gemini is reviewing the diff, call graph, and semantic neighbors…</span>
                  </div>
                )}

                {aiBriefing && !aiLoading && (
                  <div className="ai-briefing-body">
                    <p className="ai-summary-text">{aiBriefing.summary}</p>
                    <div className="ai-columns">
                      <div>
                        <span className="ai-sub-label">Key Risks</span>
                        <ul className="ai-list">
                          {aiBriefing.key_risks.map((r, i) => <li key={i}>{r}</li>)}
                        </ul>
                      </div>
                      <div>
                        <span className="ai-sub-label">Review Checklist</span>
                        <ul className="ai-list">
                          {aiBriefing.review_checklist.map((c, i) => <li key={i}>{c}</li>)}
                        </ul>
                      </div>
                    </div>

                    {aiBriefing.hidden_dependencies.length > 0 && (
                      <div className="hidden-deps-box">
                        <span className="ai-sub-label">Potential Hidden / Dynamic Dependencies (Semantic Retrieval)</span>
                        <div className="hidden-deps-list">
                          {aiBriefing.hidden_dependencies.map((hd, idx) => (
                            <div key={idx} className="hidden-dep-item">
                              <code>{hd.name || hd.symbol_id}</code>
                              <span className="hidden-dep-file">{hd.file}</span>
                              <span className="hidden-dep-reason">{hd.reason}</span>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                )}

                {generatedTests && (
                  <div className="generated-tests-box">
                    <div className="ai-fix-header">
                      <TestTube2 size={14} />
                      <strong>Generated Pytest Suite</strong>
                      <span className="ai-provider-pill">{generatedTests.provider}</span>
                      <button
                        className="dir-tab"
                        style={{ marginLeft: "auto", display: "inline-flex", alignItems: "center", gap: 4 }}
                        onClick={() => {
                          void navigator.clipboard.writeText(generatedTests.test_code);
                          notify({ type: "info", title: "Copied", message: "Pytest code copied to clipboard." });
                        }}
                      >
                        <Copy size={11} /> Copy
                      </button>
                    </div>
                    <p className="ai-fix-reason">{generatedTests.explanation}</p>
                    <pre className="ai-code-block"><code>{generatedTests.test_code}</code></pre>
                  </div>
                )}
              </section>

              {/* ── Summary cards ── */}
              <div className="summary-grid">
                <div className="summary-card">
                  <span className="sc-label">Files changed</span>
                  <strong className="sc-value">{result.change_summary.files_changed}</strong>
                </div>
                <div className="summary-card">
                  <span className="sc-label">Symbols changed</span>
                  <strong className="sc-value">{result.change_summary.changed_symbols}</strong>
                </div>
                <div className="summary-card highlight-direct">
                  <span className="sc-label">Direct impacts</span>
                  <strong className="sc-value">{result.impact_summary.direct_dependencies}</strong>
                </div>
                <div className="summary-card highlight-transitive">
                  <span className="sc-label">Transitive impacts</span>
                  <strong className="sc-value">{result.impact_summary.transitive_dependencies}</strong>
                </div>
                <div className="summary-card">
                  <span className="sc-label">Files affected</span>
                  <strong className="sc-value">{result.impact_summary.affected_files}</strong>
                </div>
                <div className="summary-card">
                  <span className="sc-label">Lines +/-</span>
                  <strong className="sc-value">
                    <span className="added">+{result.change_summary.added_lines}</span>
                    {" / "}
                    <span className="deleted">-{result.change_summary.deleted_lines}</span>
                  </strong>
                </div>
              </div>

              {/* ── Changed symbols ── */}
              {result.changed_symbols.length > 0 && (
                <section className="result-section">
                  <div className="section-heading">
                    <CheckCircle2 size={15} />
                    Changed Symbols ({result.changed_symbols.length})
                  </div>
                  <div className="changed-list">
                    {result.changed_symbols.map((sym) => (
                      <div key={sym.symbol_id} className="changed-symbol-row">
                        <Badge type={sym.type} />
                        <code className="sym-name">{sym.name}</code>
                        <span className="sym-file">{sym.file}</span>
                        <span className="sym-lines">lines {sym.start_line}–{sym.end_line}</span>
                        <span className="changed-lines-pill">
                          {sym.changed_lines.length} line{sym.changed_lines.length !== 1 ? "s" : ""} changed
                        </span>
                      </div>
                    ))}
                  </div>
                </section>
              )}

              {/* ── Affected files ── */}
              {result.affected_files.length > 0 && (
                <section className="result-section">
                  <div className="section-heading">
                    <FileCode2 size={15} />
                    Affected Files ({result.affected_files.length})
                  </div>
                  <div className="file-chips">
                    {result.affected_files.map((f) => (
                      <span key={f} className="file-chip"><FileCode2 size={12} />{f}</span>
                    ))}
                  </div>
                </section>
              )}

              {/* ── Impact view selector ── */}
              {result.impacts.length > 0 && (
                <section className="result-section">
                  <div className="section-heading">
                    <Zap size={15} />
                    Impact Chain ({result.impacts.length} entities)
                    <div className="filter-tabs">
                      <button
                        className={`filter-tab ${view === "tree" ? "active" : ""}`}
                        onClick={() => setView("tree")}
                      >
                        <Network size={12} /> Tree
                      </button>
                      <button
                        className={`filter-tab ${view === "list" ? "active" : ""}`}
                        onClick={() => setView("list")}
                      >
                        List
                      </button>
                    </div>
                    {view === "list" && (
                      <div className="filter-tabs" style={{ marginLeft: 8 }}>
                        {(["all", "direct", "transitive"] as const).map((f) => (
                          <button
                            key={f}
                            className={`filter-tab ${filter === f ? "active" : ""}`}
                            onClick={() => setFilter(f)}
                          >
                            {f}
                          </button>
                        ))}
                      </div>
                    )}
                  </div>

                  {/* ── Tree view ── */}
                  {view === "tree" && (
                    <ReactFlowProvider>
                      <ImpactTreeCanvas
                        changedSymbols={result.changed_symbols}
                        impacts={result.impacts}
                      />
                    </ReactFlowProvider>
                  )}

                  {/* ── List view ── */}
                  {view === "list" && (
                    <div className="impact-list">
                      {filteredImpacts.map((imp) => (
                        <ImpactRow key={imp.node_id} impact={imp} projectId={projectId || ""} diff={diff} />
                      ))}
                      {filteredImpacts.length === 0 && (
                        <div className="no-impacts">No impacts match this filter.</div>
                      )}
                    </div>
                  )}
                </section>
              )}

              {result.impacts.length === 0 && (
                <div className="ca-empty ca-empty-small">
                  <CheckCircle2 size={36} />
                  <h2>No callers detected</h2>
                  <p>
                    The changed symbols have no known callers in the indexed codebase up to depth {maxDepth}.
                    Make sure you've built the dependency graph first.
                  </p>
                </div>
              )}

              {/* ── Unmapped changes ── */}
              {result.unmapped_changes.length > 0 && (
                <section className="result-section">
                  <div className="section-heading warning-heading">
                    <AlertTriangle size={15} />
                    Unmapped Changes ({result.unmapped_changes.length})
                  </div>
                  <div className="unmapped-list">
                    {result.unmapped_changes.map((u, i) => (
                      <div key={i} className="unmapped-item">
                        <span className="um-type">{u.change_type}</span>
                        <span className="um-file">{u.file}:{u.line}</span>
                        <span className="um-reason">{u.reason}</span>
                      </div>
                    ))}
                  </div>
                </section>
              )}
            </>
          )}
        </main>
      </div>
    </div>
  );
}
