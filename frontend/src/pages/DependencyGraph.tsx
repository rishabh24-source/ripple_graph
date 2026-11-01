import { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";

import {
  Background,
  Controls,
  Handle,
  MarkerType,
  MiniMap,
  Panel,
  Position,
  ReactFlow,
  ReactFlowProvider,
  useEdgesState,
  useNodesState,
  useReactFlow,
  type Edge,
  type Node,
  type NodeTypes,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";

import {
  ArrowLeft,
  Code2,
  FileCode2,
  Filter,
  Loader2,
  Package,
  Search,
  Sparkles,
  X,
  ZoomIn,
  ZoomOut,
  Maximize2,
} from "lucide-react";

import {
  getGraphData,
  type GraphEdge,
  type GraphNode,
} from "../services/api";

import "./DependencyGraph.css";

// ─── Colour / label maps ──────────────────────────────────────────────────────

const SYMBOL_COLOR: Record<string, string> = {
  function:        "#3978ed",
  async_function:  "#5b9cf6",
  method:          "#7c6af7",
  async_method:    "#9d8df5",
  class:           "#f59e42",
  nested_function: "#38bdf8",
};

const SYMBOL_LABEL: Record<string, string> = {
  function:        "fn",
  async_function:  "async fn",
  method:          "method",
  async_method:    "async method",
  class:           "class",
  nested_function: "nested",
};

const EDGE_COLOR: Record<string, string> = {
  CALLS:   "#3978ed",
  IMPORTS: "#f59e42",
};

// ─── React Flow node type (data must extend Record<string,unknown>) ───────────

// We keep the data generic so we can re-cast it wherever we need the rich shape.
type RFNode = Node<Record<string, unknown>>;
type RFEdge = Edge;

// Helper: store a GraphNode inside RFNode.data
function gnToData(gn: GraphNode): Record<string, unknown> {
  return gn as unknown as Record<string, unknown>;
}

// Helper: pull GraphNode back out of RFNode.data
function dataToGn(d: Record<string, unknown>): GraphNode {
  return d as unknown as GraphNode;
}

// ─── Custom node renderers ────────────────────────────────────────────────────

function SymbolNodeComp({ data, selected }: { data: Record<string, unknown>; selected?: boolean }) {
  const gn = dataToGn(data);
  const color = SYMBOL_COLOR[gn.symbol_type ?? ""] ?? "#3978ed";
  const badge = SYMBOL_LABEL[gn.symbol_type ?? ""] ?? (gn.symbol_type ?? "fn");
  return (
    <div className={`gn-symbol${selected ? " gn-selected" : ""}`} style={{ borderColor: color }}>
      <Handle type="target" position={Position.Top}    className="gn-handle" />
      <div className="gn-sym-header">
        <span className="gn-sym-badge" style={{ background: color }}>{badge}</span>
        <span className="gn-sym-name">{gn.label}</span>
      </div>
      {gn.file && (
        <div className="gn-sym-file">
          <FileCode2 size={9} />
          {(gn.file as string).split("/").pop()}
        </div>
      )}
      <Handle type="source" position={Position.Bottom} className="gn-handle" />
    </div>
  );
}

function FileNodeComp({ data, selected }: { data: Record<string, unknown>; selected?: boolean }) {
  const gn = dataToGn(data);
  return (
    <div className={`gn-file${selected ? " gn-selected" : ""}`}>
      <Handle type="target" position={Position.Top}    className="gn-handle" />
      <div className="gn-file-inner">
        <FileCode2 size={13} className="gn-file-icon" />
        <span>{gn.label}</span>
      </div>
      <Handle type="source" position={Position.Bottom} className="gn-handle" />
    </div>
  );
}

function ModuleNodeComp({ data, selected }: { data: Record<string, unknown>; selected?: boolean }) {
  const gn = dataToGn(data);
  const short = (gn.label as string).split(".").pop() ?? gn.label;
  return (
    <div className={`gn-module${selected ? " gn-selected" : ""}`}>
      <Handle type="target" position={Position.Top}    className="gn-handle" />
      <div className="gn-module-inner">
        <Package size={12} className="gn-module-icon" />
        <span>{short}</span>
      </div>
      <Handle type="source" position={Position.Bottom} className="gn-handle" />
    </div>
  );
}

const nodeTypes: NodeTypes = {
  symbol: SymbolNodeComp as NodeTypes[string],
  file:   FileNodeComp   as NodeTypes[string],
  module: ModuleNodeComp as NodeTypes[string],
};

// ─── Layout ───────────────────────────────────────────────────────────────────

const FILE_W   = 240;
const FILE_HDR = 44;
const SYM_H    = 56;
const SYM_GAP  = 8;
const COL_GAP  = 52;
const ROW_GAP  = 80;

function computeLayout(
  rawNodes: GraphNode[],
  rawEdges: GraphEdge[],
  visibleTypes: Set<string>,
  visibleRelations: Set<string>
): { nodes: RFNode[]; edges: RFEdge[] } {

  const kept    = rawNodes.filter(n => visibleTypes.has(n.node_type));
  const keptSet = new Set(kept.map(n => n.id));
  const keptEdges = rawEdges.filter(
    e => visibleRelations.has(e.relation) && keptSet.has(e.source) && keptSet.has(e.target)
  );

  // Build symbol→file mapping from CONTAINS_SYMBOL edges
  const symFile: Record<string, string> = {};
  keptEdges.forEach(e => { if (e.relation === "CONTAINS_SYMBOL") symFile[e.target] = e.source; });

  const fileNodes: GraphNode[]                 = [];
  const moduleNodes: GraphNode[]               = [];
  const fileSymbols: Record<string, GraphNode[]> = {};

  kept.forEach(n => {
    if      (n.node_type === "file")   { fileNodes.push(n);   fileSymbols[n.id] = []; }
    else if (n.node_type === "module") { moduleNodes.push(n); }
  });

  const orphans: GraphNode[] = [];
  kept.forEach(n => {
    if (n.node_type !== "symbol") return;
    const fid = symFile[n.id];
    if (fid && fileSymbols[fid]) fileSymbols[fid].push(n);
    else orphans.push(n);
  });

  const COLS     = Math.max(1, Math.ceil(Math.sqrt(fileNodes.length)));
  const rowH: number[] = [];
  const nodes: RFNode[] = [];

  fileNodes.forEach((fNode, idx) => {
    const col  = idx % COLS;
    const row  = Math.floor(idx / COLS);
    const syms = fileSymbols[fNode.id] ?? [];
    const groupH = FILE_HDR + syms.length * (SYM_H + SYM_GAP) + 16;

    rowH[row] = Math.max(rowH[row] ?? 0, groupH);

    const x = col * (FILE_W + COL_GAP);
    const y = rowH.slice(0, row).reduce((s, h) => s + h + ROW_GAP, 0);

    nodes.push({
      id:       fNode.id,
      type:     "file",
      position: { x, y },
      data:     gnToData(fNode),
      style:    { width: FILE_W, height: groupH },
    } as RFNode);

    syms.forEach((sym, si) => {
      nodes.push({
        id:       sym.id,
        type:     "symbol",
        position: { x: 6, y: FILE_HDR + si * (SYM_H + SYM_GAP) + 6 },
        data:     gnToData(sym),
        parentId: fNode.id,
        extent:   "parent" as const,
        style:    { width: FILE_W - 12 },
      } as RFNode);
    });
  });

  moduleNodes.forEach((mod, idx) => {
    nodes.push({
      id:       mod.id,
      type:     "module",
      position: { x: -(FILE_W + COL_GAP), y: idx * 66 },
      data:     gnToData(mod),
      style:    { width: FILE_W },
    } as RFNode);
  });

  const rightX = COLS * (FILE_W + COL_GAP) + COL_GAP;
  orphans.forEach((sym, idx) => {
    nodes.push({
      id:       sym.id,
      type:     "symbol",
      position: { x: rightX, y: idx * (SYM_H + SYM_GAP) },
      data:     gnToData(sym),
      style:    { width: FILE_W },
    } as RFNode);
  });

  const edges: RFEdge[] = keptEdges
    .filter(e => e.relation === "CALLS" || e.relation === "IMPORTS")
    .map((e, i): RFEdge => ({
      id:       `e-${i}`,
      source:   e.source,
      target:   e.target,
      label:    e.relation === "CALLS" ? "calls" : "imports",
      animated: e.relation === "CALLS",
      type:     "smoothstep",
      style: {
        stroke:      EDGE_COLOR[e.relation] ?? "#3978ed",
        strokeWidth: e.relation === "CALLS" ? 1.5 : 1,
      },
      markerEnd: {
        type:   MarkerType.ArrowClosed,
        color:  EDGE_COLOR[e.relation] ?? "#3978ed",
        width:  14,
        height: 14,
      },
      labelStyle:   { fill: "#94a2b8", fontSize: 9, fontFamily: "monospace" },
      labelBgStyle: { fill: "#0d1421", fillOpacity: 0.85 },
    }));

  return { nodes, edges };
}

// ─── Detail panel ─────────────────────────────────────────────────────────────

function DetailPanel({ node, onClose }: { node: GraphNode | null; onClose: () => void }) {
  if (!node) return null;
  const color = SYMBOL_COLOR[node.symbol_type ?? ""] ?? "#64748b";
  const label = SYMBOL_LABEL[node.symbol_type ?? ""] ?? (node.symbol_type ?? node.node_type);
  return (
    <div className="gn-detail-panel">
      <div className="gn-detail-header">
        <div className="gn-detail-title">
          <span className="gn-detail-badge" style={{ background: color }}>{label}</span>
          <strong>{node.label}</strong>
        </div>
        <button className="gn-detail-close" onClick={onClose}><X size={14} /></button>
      </div>
      <div className="gn-detail-body">
        {node.qualified_name && (
          <div className="gn-detail-row">
            <span className="gn-detail-label">Qualified</span>
            <code>{node.qualified_name}</code>
          </div>
        )}
        {node.file && (
          <div className="gn-detail-row">
            <span className="gn-detail-label">File</span>
            <code>{node.file}</code>
          </div>
        )}
        {node.line_start != null && (
          <div className="gn-detail-row">
            <span className="gn-detail-label">Lines</span>
            <code>{node.line_start} – {node.line_end}</code>
          </div>
        )}
        {node.parameters && (
          <div className="gn-detail-row gn-detail-col">
            <span className="gn-detail-label">Parameters</span>
            <code className="gn-detail-code-block">{node.parameters}</code>
          </div>
        )}
        {node.return_annotation && (
          <div className="gn-detail-row">
            <span className="gn-detail-label">Returns</span>
            <code>{node.return_annotation}</code>
          </div>
        )}
        {node.bases && node.bases.length > 0 && (
          <div className="gn-detail-row">
            <span className="gn-detail-label">Bases</span>
            <code>{node.bases.join(", ")}</code>
          </div>
        )}
        {node.decorators && node.decorators.length > 0 && (
          <div className="gn-detail-row">
            <span className="gn-detail-label">Decorators</span>
            <code>{node.decorators.join(", ")}</code>
          </div>
        )}
        {node.docstring && (
          <div className="gn-detail-row gn-detail-col">
            <span className="gn-detail-label">Docstring</span>
            <p className="gn-detail-docstring">{node.docstring}</p>
          </div>
        )}
      </div>
    </div>
  );
}

// ─── Legend ───────────────────────────────────────────────────────────────────

function Legend() {
  return (
    <div className="gn-legend">
      <div className="gn-legend-title">Legend</div>
      <div className="gn-legend-section">
        <span className="gn-legend-sub">Symbols</span>
        {Object.entries(SYMBOL_LABEL).map(([type, lbl]) => (
          <div key={type} className="gn-legend-row">
            <span className="gn-legend-dot"  style={{ background: SYMBOL_COLOR[type] }} />
            <span>{lbl}</span>
          </div>
        ))}
        <div className="gn-legend-row">
          <span className="gn-legend-dot" style={{ background: "#64748b" }} />
          <span>file</span>
        </div>
      </div>
      <div className="gn-legend-section">
        <span className="gn-legend-sub">Edges</span>
        <div className="gn-legend-row">
          <span className="gn-legend-line" style={{ background: "#3978ed" }} />
          <span>calls (animated)</span>
        </div>
        <div className="gn-legend-row">
          <span className="gn-legend-line" style={{ background: "#f59e42" }} />
          <span>imports</span>
        </div>
      </div>
    </div>
  );
}

// ─── Canvas (needs ReactFlowProvider) ─────────────────────────────────────────

const EMPTY_NODES: RFNode[] = [];
const EMPTY_EDGES: RFEdge[] = [];

function GraphCanvas({
  rawNodes,
  rawEdges,
  totalSummary,
}: {
  rawNodes:     GraphNode[];
  rawEdges:     GraphEdge[];
  totalSummary: { nodes: number; edges: number };
}) {
  const [rfNodes, setRfNodes, onNodesChange] = useNodesState<RFNode>(EMPTY_NODES);
  const [rfEdges, setRfEdges, onEdgesChange] = useEdgesState<RFEdge>(EMPTY_EDGES);

  const [search,         setSearch]         = useState("");
  const [showFilter,     setShowFilter]     = useState(false);
  const [selectedNode,   setSelectedNode]   = useState<GraphNode | null>(null);
  const [visibleTypes,   setVisibleTypes]   = useState<Set<string>>(new Set(["file", "symbol"]));
  const [visibleRelations, setVisibleRelations] = useState<Set<string>>(
    new Set(["CALLS", "IMPORTS", "CONTAINS_SYMBOL"])
  );

  const { fitView, zoomIn, zoomOut } = useReactFlow();

  const searchedNodes = useMemo<GraphNode[]>(() => {
    if (!search.trim()) return rawNodes;
    const q = search.toLowerCase();
    return rawNodes.filter(
      n => n.label.toLowerCase().includes(q) ||
           n.file?.toLowerCase().includes(q) ||
           n.qualified_name?.toLowerCase().includes(q)
    );
  }, [rawNodes, search]);

  useEffect(() => {
    const { nodes, edges } = computeLayout(searchedNodes, rawEdges, visibleTypes, visibleRelations);
    setRfNodes(nodes);
    setRfEdges(edges);
    const t = setTimeout(() => fitView({ padding: 0.1, duration: 500 }), 120);
    return () => clearTimeout(t);
  }, [searchedNodes, rawEdges, visibleTypes, visibleRelations]);

  const onNodeClick = useCallback((_: unknown, node: RFNode) => {
    const raw = rawNodes.find(n => n.id === node.id) ?? null;
    setSelectedNode(raw);
  }, [rawNodes]);

  function toggleType(t: string) {
    setVisibleTypes(prev => { const s = new Set(prev); s.has(t) ? s.delete(t) : s.add(t); return s; });
  }
  function toggleRelation(r: string) {
    setVisibleRelations(prev => { const s = new Set(prev); s.has(r) ? s.delete(r) : s.add(r); return s; });
  }

  return (
    <div className="gn-flow-wrapper">

      {/* Toolbar */}
      <div className="gn-toolbar">
        <div className="gn-search-box">
          <Search size={13} />
          <input value={search} onChange={e => setSearch(e.target.value)} placeholder="Search symbols, files…" />
          {search && <button onClick={() => setSearch("")}><X size={12} /></button>}
        </div>

        <button className={`gn-toolbar-btn${showFilter ? " active" : ""}`} onClick={() => setShowFilter(v => !v)}>
          <Filter size={13} /> Filter
        </button>
        <button className="gn-toolbar-btn" onClick={() => zoomIn({ duration: 200 })}><ZoomIn size={13} /></button>
        <button className="gn-toolbar-btn" onClick={() => zoomOut({ duration: 200 })}><ZoomOut size={13} /></button>
        <button className="gn-toolbar-btn" onClick={() => fitView({ padding: 0.1, duration: 400 })}>
          <Maximize2 size={13} /> Fit
        </button>

        <div className="gn-stats">
          <span className="gn-stat"><Code2 size={11} />{rfNodes.length} / {totalSummary.nodes} nodes</span>
          <span className="gn-stat"><Sparkles size={11} />{rfEdges.length} / {totalSummary.edges} edges</span>
        </div>
      </div>

      {/* Filter drawer */}
      {showFilter && (
        <div className="gn-filter-drawer">
          <div className="gn-filter-section">
            <span className="gn-filter-title">Show nodes</span>
            {(["file", "symbol", "module"] as const).map(t => (
              <label key={t} className="gn-filter-check">
                <input type="checkbox" checked={visibleTypes.has(t)} onChange={() => toggleType(t)} />
                {t}
              </label>
            ))}
          </div>
          <div className="gn-filter-section">
            <span className="gn-filter-title">Show edges</span>
            {(["CALLS", "IMPORTS", "CONTAINS_SYMBOL", "CONTAINS_FILE"] as const).map(r => (
              <label key={r} className="gn-filter-check">
                <input type="checkbox" checked={visibleRelations.has(r)} onChange={() => toggleRelation(r)} />
                {r.toLowerCase().replace(/_/g, " ")}
              </label>
            ))}
          </div>
          <div className="gn-filter-section">
            <span className="gn-filter-title">Tip</span>
            <span className="gn-filter-tip">Click any node to inspect its details →</span>
          </div>
        </div>
      )}

      {/* Canvas */}
      <ReactFlow<RFNode, RFEdge>
        nodes={rfNodes}
        edges={rfEdges}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
        onNodeClick={onNodeClick}
        onPaneClick={() => setSelectedNode(null)}
        nodeTypes={nodeTypes}
        fitView
        fitViewOptions={{ padding: 0.1 }}
        minZoom={0.04}
        maxZoom={2.5}
        proOptions={{ hideAttribution: true }}
      >
        <Background color="#1a2535" gap={28} size={1} />

        <MiniMap<RFNode>
          nodeColor={n => {
            const gn = dataToGn(n.data);
            if (gn.symbol_type) return SYMBOL_COLOR[gn.symbol_type] ?? "#3978ed";
            if (n.type === "file")   return "#64748b";
            if (n.type === "module") return "#22d3a0";
            return "#3978ed";
          }}
          style={{ background: "#0d1421", border: "1px solid #263247", borderRadius: 8 }}
          maskColor="rgba(0,0,0,0.45)"
        />

        <Controls
          style={{ background: "#0d1421", border: "1px solid #263247", borderRadius: 8 }}
          showInteractive={false}
        />

        <Panel position="bottom-left"><Legend /></Panel>
      </ReactFlow>

      {/* Detail side panel */}
      <DetailPanel node={selectedNode} onClose={() => setSelectedNode(null)} />
    </div>
  );
}

// ─── Page ─────────────────────────────────────────────────────────────────────

export default function DependencyGraph() {
  const { projectId } = useParams<{ projectId: string }>();
  const navigate = useNavigate();

  const [loading,  setLoading]  = useState(true);
  const [error,    setError]    = useState("");
  const [rawNodes, setRawNodes] = useState<GraphNode[]>([]);
  const [rawEdges, setRawEdges] = useState<GraphEdge[]>([]);
  const [summary,  setSummary]  = useState({ nodes: 0, edges: 0 });

  useEffect(() => {
    if (!projectId) return;
    setLoading(true);
    setError("");
    getGraphData(projectId)
      .then(data => {
        setRawNodes(data.nodes);
        setRawEdges(data.edges);
        setSummary(data.summary);
      })
      .catch(err => {
        const msg: string = err.message ?? "Failed to load graph";
        setError(
          msg.toLowerCase().includes("not been built") || msg.toLowerCase().includes("not found")
            ? "Dependency graph not built yet — go back to the Project Explorer and click \"Index & Build Graph\" first."
            : msg
        );
      })
      .finally(() => setLoading(false));
  }, [projectId]);

  return (
    <div className="gn-shell">
      <header className="gn-topbar">
        <button className="gn-back" onClick={() => navigate(`/projects/${projectId}`)}>
          <ArrowLeft size={16} /> Explorer
        </button>

        <div className="gn-topbar-title">
          <Sparkles size={17} />
          <strong>Dependency Graph</strong>
          {!loading && !error && (
            <span className="gn-topbar-sub">
              {summary.nodes} symbols · {summary.edges} relations
            </span>
          )}
        </div>

        <button className="gn-nav-btn" onClick={() => navigate(`/projects/${projectId}/analyze`)}>
          Analyze Diff →
        </button>
      </header>

      {loading && (
        <div className="gn-center">
          <Loader2 size={36} className="spin" />
          <p>Loading dependency graph…</p>
        </div>
      )}

      {!loading && error && (
        <div className="gn-center">
          <p className="gn-error">{error}</p>
          <button className="gn-btn" onClick={() => navigate(`/projects/${projectId}`)}>
            Go to Explorer
          </button>
        </div>
      )}

      {!loading && !error && (
        <ReactFlowProvider>
          <GraphCanvas rawNodes={rawNodes} rawEdges={rawEdges} totalSummary={summary} />
        </ReactFlowProvider>
      )}
    </div>
  );
}
