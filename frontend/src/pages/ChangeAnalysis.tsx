import { useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Code2,
  FileCode2,
  GitCompare,
  Loader2,
  Zap,
} from "lucide-react";

import {
  analyzeDiff,
  type DiffAnalysisResult,
  type ImpactEntry,
} from "../services/api";

import "./ChangeAnalysis.css";

// ─── Helpers ────────────────────────────────────────────────────────────────

function Badge({ type }: { type: string }) {
  const map: Record<string, string> = {
    function: "badge-fn",
    async_function: "badge-fn",
    method: "badge-method",
    async_method: "badge-method",
    class: "badge-class",
    nested_function: "badge-nested",
  };
  const label: Record<string, string> = {
    function: "fn",
    async_function: "async fn",
    method: "method",
    async_method: "async method",
    class: "class",
    nested_function: "nested fn",
  };
  return (
    <span className={`sym-badge ${map[type] ?? "badge-fn"}`}>
      {label[type] ?? type}
    </span>
  );
}

function ImpactRow({ impact }: { impact: ImpactEntry }) {
  const [open, setOpen] = useState(false);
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
                {impact.affected_by.map((s) => (
                  <code key={s} className="trigger-tag">{s}</code>
                ))}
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
        </div>
      )}
    </div>
  );
}

// ─── Main Component ─────────────────────────────────────────────────────────

export default function ChangeAnalysis() {
  const { projectId } = useParams<{ projectId: string }>();
  const navigate = useNavigate();

  const [diff, setDiff] = useState("");
  const [maxDepth, setMaxDepth] = useState(3);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<DiffAnalysisResult | null>(null);

  const [filter, setFilter] = useState<"all" | "direct" | "transitive">("all");

  async function handleAnalyze() {
    if (!projectId || !diff.trim()) return;
    setLoading(true);
    setError("");
    setResult(null);
    try {
      const data = await analyzeDiff(projectId, diff, maxDepth);
      setResult(data);
    } catch (err: any) {
      const raw: string = err.message ?? "Analysis failed";
      // Provide a friendly hint when the dependency graph hasn't been built yet
      if (
        raw.toLowerCase().includes("not found") ||
        raw.toLowerCase().includes("graph") ||
        raw.toLowerCase().includes("no such file")
      ) {
        setError(
          "Dependency graph not found. Go back to the Project Explorer and click \"Index & Build Graph\" first."
        );
      } else {
        setError(raw);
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
      {/* ── Top bar ── */}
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
            {[1, 2, 3, 4, 5].map((d) => (
              <option key={d} value={d}>{d}</option>
            ))}
          </select>
        </div>
      </header>

      <div className="ca-body">
        {/* ── Input panel ── */}
        <aside className="ca-input-panel">
          <div className="panel-label">
            <GitCompare size={14} />
            GIT DIFF INPUT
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
            {loading ? (
              <><Loader2 size={15} className="spin" /> Analyzing...</>
            ) : (
              <><Zap size={15} /> Analyze Impact</>
            )}
          </button>
          {error && (
            <div className="ca-error">
              <AlertTriangle size={14} />
              {error}
            </div>
          )}
        </aside>

        {/* ── Results panel ── */}
        <main className="ca-results">
          {!result && !loading && (
            <div className="ca-empty">
              <GitCompare size={48} />
              <h2>Paste a Git diff to analyse its impact</h2>
              <p>
                RippleGraph will parse the changed lines, map them to indexed
                Python symbols, and trace every caller up to <strong>{maxDepth}</strong> hops deep.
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
              {/* Summary cards */}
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
                  <span className="sc-label">Lines added / removed</span>
                  <strong className="sc-value">
                    <span className="added">+{result.change_summary.added_lines}</span>
                    {" / "}
                    <span className="deleted">-{result.change_summary.deleted_lines}</span>
                  </strong>
                </div>
              </div>

              {/* Changed symbols */}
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
                        <span className="sym-lines">
                          lines {sym.start_line}–{sym.end_line}
                        </span>
                        <span className="changed-lines-pill">
                          {sym.changed_lines.length} line{sym.changed_lines.length !== 1 ? "s" : ""} changed
                        </span>
                      </div>
                    ))}
                  </div>
                </section>
              )}

              {/* Affected files */}
              {result.affected_files.length > 0 && (
                <section className="result-section">
                  <div className="section-heading">
                    <FileCode2 size={15} />
                    Affected Files ({result.affected_files.length})
                  </div>
                  <div className="file-chips">
                    {result.affected_files.map((f) => (
                      <span key={f} className="file-chip">
                        <FileCode2 size={12} />
                        {f}
                      </span>
                    ))}
                  </div>
                </section>
              )}

              {/* Impact chain */}
              {result.impacts.length > 0 && (
                <section className="result-section">
                  <div className="section-heading">
                    <Zap size={15} />
                    Impact Chain ({result.impacts.length} entities)
                    <div className="filter-tabs">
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
                  </div>
                  <div className="impact-list">
                    {filteredImpacts.map((imp) => (
                      <ImpactRow key={imp.node_id} impact={imp} />
                    ))}
                    {filteredImpacts.length === 0 && (
                      <div className="no-impacts">No impacts match this filter.</div>
                    )}
                  </div>
                </section>
              )}

              {result.impacts.length === 0 && (
                <div className="ca-empty ca-empty-small">
                  <CheckCircle2 size={36} />
                  <h2>No callers detected</h2>
                  <p>
                    The changed symbols have no known callers in the indexed
                    codebase up to depth {maxDepth}. Make sure you've built the
                    dependency graph first.
                  </p>
                </div>
              )}

              {/* Unmapped changes */}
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
