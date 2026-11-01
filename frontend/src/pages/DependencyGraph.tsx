import { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";

import dagre from "@dagrejs/dagre";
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
  ChevronDown,
  FileCode2,
  Info,
  Loader2,
  Maximize2,
  Package2,
  Search,
  Sparkles,
  X,
} from "lucide-react";

import { getGraphData, type GraphEdge, type GraphNode } from "../services/api";
import "./DependencyGraph.css";

// ─── colour maps ──────────────────────────────────────────────────────────────
const SYM_COLOR: Record<string, string> = {
  function:        "#3978ed",
  async_function:  "#5b9cf6",
  method:          "#7c6af7",
  async_method:    "#9d8df5",
  class:           "#f59e42",
  nested_function: "#38bdf8",
};
const SYM_BADGE: Record<string, string> = {
  function:        "fn",
  async_function:  "async fn",
  method:          "method",
  async_method:    "async method",
  class:           "class",
  nested_function: "nested",
};
const FILE_PALETTE = [
  "#1e3a5f","#1e3f3f","#3d2b1f","#2b1f3d","#1f3d2b",
  "#3d1f2b","#2b3d1f","#1f2b3d","#3d3d1f","#1f3d3d",
];

// ─── RF types ─────────────────────────────────────────────────────────────────
type D = Record<string, unknown>;
type RFNode = Node<D>;
type RFEdge = Edge;

// ─── dagre layout helper ─────────────────────────────────────────────────────
function dagreLayout(
  nodes: RFNode[],
  edges: RFEdge[],
  opts: { rankdir?: "LR" | "TB"; nodeW?: number; nodeH?: number } = {}
): RFNode[] {
  const { rankdir = "LR", nodeW = 220, nodeH = 60 } = opts;
  const g = new dagre.graphlib.Graph();
  g.setDefaultEdgeLabel(() => ({}));
  g.setGraph({ rankdir, ranksep: 80, nodesep: 40, edgesep: 20 });
  nodes.forEach(n => g.setNode(n.id, { width: nodeW, height: n.style?.height as number || nodeH }));
  edges.forEach(e => g.setEdge(e.source, e.target));
  dagre.layout(g);
  return nodes.map(n => {
    const pos = g.node(n.id);
    return { ...n, position: { x: pos.x - nodeW / 2, y: pos.y - (n.style?.height as number || nodeH) / 2 } };
  });
}

// ─── NODE RENDERERS ───────────────────────────────────────────────────────────

/** FILE node — shown in the file-overview graph */
function FileNodeComp({ data, selected }: { data: D; selected?: boolean }) {
  const gn = data as unknown as GraphNode;
  const palette = FILE_PALETTE[(data._colorIdx as number) % FILE_PALETTE.length];
  const symCount = (data._symCount as number) || 0;
  const callIn   = (data._callIn  as number) || 0;
  const callOut  = (data._callOut as number) || 0;
  return (
    <div
      className={`gn-file-node${selected ? " gn-sel" : ""}`}
      style={{ borderColor: palette, background: palette + "33" }}
    >
      <Handle type="target" position={Position.Left}  className="gn-handle" />
      <div className="gn-fn-icon"><FileCode2 size={14} /></div>
      <div className="gn-fn-body">
        <span className="gn-fn-name">{(gn.label as string).split("/").pop()}</span>
        <span className="gn-fn-path">{gn.label}</span>
        <div className="gn-fn-stats">
          <span>{symCount} symbols</span>
          <span className="gn-fn-dot" />
          <span>{callIn}↓ {callOut}↑ calls</span>
        </div>
      </div>
      <Handle type="source" position={Position.Right} className="gn-handle" />
    </div>
  );
}

/** SYMBOL node — shown in the detail (single-file) graph */
function SymbolNodeComp({ data, selected }: { data: D; selected?: boolean }) {
  const gn = data as unknown as GraphNode;
  const color = SYM_COLOR[gn.symbol_type ?? ""] ?? "#3978ed";
  const badge = SYM_BADGE[gn.symbol_type ?? ""] ?? (gn.symbol_type ?? "fn");
  return (
    <div className={`gn-sym-node${selected ? " gn-sel" : ""}`} style={{ borderColor: color }}>
      <Handle type="target" position={Position.Left}  className="gn-handle" />
      <span className="gn-sym-badge" style={{ background: color }}>{badge}</span>
      <div className="gn-sym-body">
        <span className="gn-sym-name">{gn.name ?? gn.label}</span>
        {gn.parameters && <span className="gn-sym-params">({gn.parameters as string})</span>}
      </div>
      <Handle type="source" position={Position.Right} className="gn-handle" />
    </div>
  );
}

/** GHOST node — a symbol from another file referenced by CALLS */
function GhostNodeComp({ data, selected }: { data: D; selected?: boolean }) {
  const gn = data as unknown as GraphNode;
  return (
    <div className={`gn-ghost-node${selected ? " gn-sel" : ""}`}>
      <Handle type="target" position={Position.Left}  className="gn-handle" />
      <FileCode2 size={11} className="gn-ghost-icon" />
      <div className="gn-ghost-body">
        <span className="gn-ghost-name">{gn.name ?? gn.label}</span>
        <span className="gn-ghost-file">{(gn.file as string ?? "").split("/").pop()}</span>
      </div>
      <Handle type="source" position={Position.Right} className="gn-handle" />
    </div>
  );
}

const nodeTypes: NodeTypes = {
  fileNode:   FileNodeComp   as NodeTypes[string],
  symbolNode: SymbolNodeComp as NodeTypes[string],
  ghostNode:  GhostNodeComp  as NodeTypes[string],
};

// ─── VIEW 1: file overview ─────────────────────────────────────────────────────
function buildFileGraph(
  rawNodes: GraphNode[],
  rawEdges: GraphEdge[]
): { nodes: RFNode[]; edges: RFEdge[] } {
  const fileNodes = rawNodes.filter(n => n.node_type === "file");
  const symNodes  = rawNodes.filter(n => n.node_type === "symbol");

  // symbol→file map
  const symFile: Record<string, string> = {};
  rawEdges.forEach(e => { if (e.relation === "CONTAINS_SYMBOL") symFile[e.target] = e.source; });

  // per-file symbol counts
  const symCount: Record<string, number> = {};
  symNodes.forEach(s => {
    const fid = symFile[s.id];
    if (fid) symCount[fid] = (symCount[fid] ?? 0) + 1;
  });

  // cross-file call counts (in / out per file)
  const callIn:  Record<string, number> = {};
  const callOut: Record<string, number> = {};
  rawEdges.forEach(e => {
    if (e.relation !== "CALLS") return;
    const sf = symFile[e.source];
    const tf = symFile[e.target];
    if (sf && tf && sf !== tf) {
      callOut[sf] = (callOut[sf] ?? 0) + 1;
      callIn[tf]  = (callIn[tf]  ?? 0) + 1;
    }
  });

  const rfNodes: RFNode[] = fileNodes.map((fn, i) => ({
    id:       fn.id,
    type:     "fileNode",
    position: { x: 0, y: 0 },
    data:     {
      ...(fn as unknown as D),
      _colorIdx: i,
      _symCount: symCount[fn.id] ?? 0,
      _callIn:   callIn[fn.id]   ?? 0,
      _callOut:  callOut[fn.id]  ?? 0,
    },
    style: { width: 260, height: 80 },
  }));

  // deduplicate cross-file CALLS into single file→file edges
  const fileEdgeSet = new Set<string>();
  const rfEdges: RFEdge[] = [];
  rawEdges.forEach((e, i) => {
    if (e.relation !== "CALLS" && e.relation !== "IMPORTS") return;
    const sf = e.relation === "CALLS" ? symFile[e.source] : `file:${e.source.replace("file:", "")}`;
    const tf = e.relation === "CALLS" ? symFile[e.target] : `file:${e.target.replace("file:", "")}`;
    if (!sf || !tf || sf === tf) return;
    const key = `${sf}→${tf}`;
    if (fileEdgeSet.has(key)) return;
    fileEdgeSet.add(key);
    rfEdges.push({
      id:        `fe-${i}`,
      source:    sf,
      target:    tf,
      type:      "smoothstep",
      animated:  e.relation === "CALLS",
      style: { stroke: e.relation === "CALLS" ? "#3978ed" : "#f59e42", strokeWidth: 1.5 },
      markerEnd: { type: MarkerType.ArrowClosed, color: e.relation === "CALLS" ? "#3978ed" : "#f59e42", width: 12, height: 12 },
    });
  });

  return { nodes: dagreLayout(rfNodes, rfEdges, { rankdir: "LR", nodeW: 260, nodeH: 80 }), edges: rfEdges };
}

// ─── VIEW 2: single-file symbol graph ──────────────────────────────────────────
function buildSymbolGraph(
  fileId:   string,
  rawNodes: GraphNode[],
  rawEdges: GraphEdge[]
): { nodes: RFNode[]; edges: RFEdge[] } {
  const symFile: Record<string, string> = {};
  rawEdges.forEach(e => { if (e.relation === "CONTAINS_SYMBOL") symFile[e.target] = e.source; });

  // symbols that belong to this file
  const localSyms = rawNodes.filter(
    n => n.node_type === "symbol" && symFile[n.id] === fileId
  );
  const localIds = new Set(localSyms.map(n => n.id));

  // CALLS edges where at least one end is local
  const callEdges = rawEdges.filter(
    e => e.relation === "CALLS" && (localIds.has(e.source) || localIds.has(e.target))
  );

  // external symbols referenced by CALLS
  const externalIds = new Set<string>();
  callEdges.forEach(e => {
    if (!localIds.has(e.source)) externalIds.add(e.source);
    if (!localIds.has(e.target)) externalIds.add(e.target);
  });
  const externalSyms = rawNodes.filter(n => externalIds.has(n.id));

  const nodeMap: Record<string, GraphNode> = {};
  [...localSyms, ...externalSyms].forEach(n => { nodeMap[n.id] = n; });

  const rfNodes: RFNode[] = [
    ...localSyms.map(s => ({
      id:       s.id,
      type:     "symbolNode",
      position: { x: 0, y: 0 },
      data:     s as unknown as D,
      style:    { width: 240 },
    })),
    ...externalSyms.map(s => ({
      id:       s.id,
      type:     "ghostNode",
      position: { x: 0, y: 0 },
      data:     s as unknown as D,
      style:    { width: 200 },
    })),
  ];

  const rfEdges: RFEdge[] = callEdges.map((e, i) => ({
    id:        `se-${i}`,
    source:    e.source,
    target:    e.target,
    type:      "smoothstep",
    animated:  true,
    style:     { stroke: "#3978ed", strokeWidth: 1.5 },
    markerEnd: { type: MarkerType.ArrowClosed, color: "#3978ed", width: 12, height: 12 },
    label:     "calls",
    labelStyle:   { fill: "#94a2b8", fontSize: 9, fontFamily: "monospace" },
    labelBgStyle: { fill: "#0d1421", fillOpacity: 0.8 },
  }));

  return {
    nodes: dagreLayout(rfNodes, rfEdges, { rankdir: "LR", nodeW: 240, nodeH: 60 }),
    edges: rfEdges,
  };
}

// ─── Detail panel ─────────────────────────────────────────────────────────────
function DetailPanel({ node, onClose }: { node: GraphNode | null; onClose: () => void }) {
  if (!node) return null;
  const isFile = node.node_type === "file";
  const color  = SYM_COLOR[node.symbol_type ?? ""] ?? (isFile ? "#64748b" : "#3978ed");
  const badge  = SYM_BADGE[node.symbol_type ?? ""] ?? (isFile ? "file" : node.node_type);

  return (
    <div className="gn-detail">
      <div className="gn-detail-hdr">
        <span className="gn-detail-badge" style={{ background: color }}>{badge}</span>
        <strong className="gn-detail-name">{node.label}</strong>
        <button className="gn-detail-x" onClick={onClose}><X size={13} /></button>
      </div>
      <div className="gn-detail-rows">
        {node.qualified_name && <Row k="Qualified" v={node.qualified_name} />}
        {node.file            && <Row k="File"      v={node.file} />}
        {node.line_start != null && <Row k="Lines" v={`${node.line_start} – ${node.line_end}`} />}
        {node.parameters      && <Row k="Params"   v={node.parameters} block />}
        {node.return_annotation && <Row k="Returns" v={node.return_annotation} />}
        {node.bases?.length   && <Row k="Bases"    v={node.bases.join(", ")} />}
        {node.decorators?.length && <Row k="Decorators" v={node.decorators.join(", ")} />}
        {node.docstring && (
          <div className="gn-detail-row">
            <span className="gn-detail-k">Docstring</span>
            <p className="gn-detail-doc">{node.docstring}</p>
          </div>
        )}
      </div>
    </div>
  );
}
function Row({ k, v, block }: { k: string; v: string; block?: boolean }) {
  return (
    <div className={`gn-detail-row${block ? " gn-detail-row--block" : ""}`}>
      <span className="gn-detail-k">{k}</span>
      <code className="gn-detail-v">{v}</code>
    </div>
  );
}

// ─── Legend ───────────────────────────────────────────────────────────────────
function Legend({ view }: { view: "files" | "symbols" }) {
  return (
    <div className="gn-legend">
      {view === "files" ? (
        <>
          <div className="gn-leg-title">File overview</div>
          <div className="gn-leg-row"><span className="gn-leg-line" style={{ background: "#3978ed" }} /><span>calls (animated)</span></div>
          <div className="gn-leg-row"><span className="gn-leg-line" style={{ background: "#f59e42" }} /><span>imports</span></div>
          <div className="gn-leg-tip">Click a file node to drill in</div>
        </>
      ) : (
        <>
          <div className="gn-leg-title">Symbol detail</div>
          {Object.entries(SYM_BADGE).map(([t, lbl]) => (
            <div key={t} className="gn-leg-row">
              <span className="gn-leg-dot" style={{ background: SYM_COLOR[t] }} />
              <span>{lbl}</span>
            </div>
          ))}
          <div className="gn-leg-row" style={{ marginTop: 4 }}>
            <span className="gn-leg-dot" style={{ background: "#374151" }} />
            <span>external ref</span>
          </div>
          <div className="gn-leg-tip">Click a symbol for details</div>
        </>
      )}
    </div>
  );
}

// ─── Breadcrumb ───────────────────────────────────────────────────────────────
function Breadcrumb({
  file, onBack,
}: { file: string | null; onBack: () => void }) {
  return (
    <div className="gn-breadcrumb">
      <button className="gn-bc-btn" onClick={onBack}>All files</button>
      {file && (
        <>
          <ChevronDown size={11} className="gn-bc-sep" />
          <span className="gn-bc-active">{file.split("/").pop()}</span>
        </>
      )}
    </div>
  );
}

// ─── MAIN CANVAS ──────────────────────────────────────────────────────────────
const EMPTY_N: RFNode[] = [];
const EMPTY_E: RFEdge[] = [];

function GraphCanvas({
  rawNodes,
  rawEdges,
}: {
  rawNodes: GraphNode[];
  rawEdges: GraphEdge[];
  totalSummary: { nodes: number; edges: number };
}) {
  const [rfNodes, setRfNodes, onNodesChange] = useNodesState<RFNode>(EMPTY_N);
  const [rfEdges, setRfEdges, onEdgesChange] = useEdgesState<RFEdge>(EMPTY_E);

  const [view,         setView]         = useState<"files" | "symbols">("files");
  const [focusFile,    setFocusFile]    = useState<GraphNode | null>(null);
  const [selectedNode, setSelectedNode] = useState<GraphNode | null>(null);
  const [search,       setSearch]       = useState("");
  const [showHelp,     setShowHelp]     = useState(false);

  const { fitView } = useReactFlow();

  const nodeMap = useMemo(() => {
    const m: Record<string, GraphNode> = {};
    rawNodes.forEach(n => { m[n.id] = n; });
    return m;
  }, [rawNodes]);

  // Filtered file nodes for search in file view
  const filteredRawNodes = useMemo(() => {
    if (view !== "files" || !search.trim()) return rawNodes;
    const q = search.toLowerCase();
    // Keep all nodes but mark file nodes that don't match
    return rawNodes.filter(n =>
      n.node_type !== "file" || n.label.toLowerCase().includes(q)
    );
  }, [rawNodes, search, view]);

  // Filtered symbol nodes for search in symbol view
  const filteredSymbols = useMemo(() => {
    if (view !== "symbols" || !search.trim()) return rawNodes;
    const q = search.toLowerCase();
    return rawNodes.filter(n =>
      n.node_type !== "symbol" ||
      n.label.toLowerCase().includes(q) ||
      n.name?.toLowerCase().includes(q) ||
      n.qualified_name?.toLowerCase().includes(q)
    );
  }, [rawNodes, search, view]);

  // Build & layout whenever view or focus changes
  useEffect(() => {
    let nodes: RFNode[], edges: RFEdge[];
    if (view === "files") {
      ({ nodes, edges } = buildFileGraph(filteredRawNodes, rawEdges));
    } else {
      if (!focusFile) return;
      ({ nodes, edges } = buildSymbolGraph(focusFile.id, filteredSymbols, rawEdges));
    }
    setRfNodes(nodes);
    setRfEdges(edges);
    const t = setTimeout(() => fitView({ padding: 0.12, duration: 500 }), 120);
    return () => clearTimeout(t);
  }, [view, focusFile, filteredRawNodes, filteredSymbols, rawEdges]);

  const onNodeClick = useCallback((_: unknown, node: RFNode) => {
    const gn = nodeMap[node.id];
    if (!gn) return;
    if (gn.node_type === "file") {
      // Drill into file
      setFocusFile(gn);
      setView("symbols");
      setSelectedNode(null);
      setSearch("");
    } else {
      setSelectedNode(gn);
    }
  }, [nodeMap]);

  function goBack() {
    setView("files");
    setFocusFile(null);
    setSelectedNode(null);
    setSearch("");
  }

  const stats = view === "files"
    ? `${rfNodes.length} files · ${rfEdges.length} cross-file edges`
    : `${rfNodes.length} symbols · ${rfEdges.length} call edges`;

  return (
    <div className="gn-canvas-wrapper">
      {/* ── Toolbar ── */}
      <div className="gn-toolbar">
        {view === "symbols" && focusFile && (
          <Breadcrumb file={focusFile.label} onBack={goBack} />
        )}
        {view === "files" && (
          <div className="gn-search">
            <Search size={12} />
            <input
              value={search}
              onChange={e => setSearch(e.target.value)}
              placeholder="Search files…"
            />
            {search && <button onClick={() => setSearch("")}><X size={11} /></button>}
          </div>
        )}
        {view === "symbols" && (
          <div className="gn-search">
            <Search size={12} />
            <input
              value={search}
              onChange={e => setSearch(e.target.value)}
              placeholder="Search symbols…"
            />
            {search && <button onClick={() => setSearch("")}><X size={11} /></button>}
          </div>
        )}

        <button
          className="gn-tb-btn"
          onClick={() => fitView({ padding: 0.12, duration: 400 })}
        >
          <Maximize2 size={12} /> Fit
        </button>

        <button
          className={`gn-tb-btn${showHelp ? " gn-tb-active" : ""}`}
          onClick={() => setShowHelp(v => !v)}
        >
          <Info size={12} /> Help
        </button>

        <span className="gn-stats-pill">{stats}</span>
      </div>

      {/* ── Help banner ── */}
      {showHelp && (
        <div className="gn-help-bar">
          {view === "files"
            ? "📁 File overview — each box is a .py file. Arrows show cross-file calls (blue, animated) and imports (orange). Click a file to drill into its symbols."
            : "🔍 Symbol detail — solid-border nodes are from this file, dashed are external references. Arrows show call direction. Click any node for details."}
        </div>
      )}

      {/* ── Canvas ── */}
      <ReactFlow<RFNode, RFEdge>
        nodes={rfNodes}
        edges={rfEdges}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
        onNodeClick={onNodeClick}
        onPaneClick={() => setSelectedNode(null)}
        nodeTypes={nodeTypes}
        fitView
        fitViewOptions={{ padding: 0.12 }}
        minZoom={0.05}
        maxZoom={3}
        proOptions={{ hideAttribution: true }}
        defaultEdgeOptions={{ type: "smoothstep" }}
      >
        <Background color="#192231" gap={32} size={1} />

        <MiniMap<RFNode>
          style={{ background: "#0d1421", border: "1px solid #263247", borderRadius: 8 }}
          nodeColor={n => {
            if (n.type === "fileNode")   return FILE_PALETTE[(n.data._colorIdx as number) % FILE_PALETTE.length];
            if (n.type === "ghostNode")  return "#374151";
            const gn = n.data as unknown as GraphNode;
            return SYM_COLOR[gn.symbol_type ?? ""] ?? "#3978ed";
          }}
          maskColor="rgba(0,0,0,0.5)"
        />

        <Controls
          style={{ background: "#0d1421", border: "1px solid #263247", borderRadius: 8 }}
          showInteractive={false}
        />

        <Panel position="bottom-left">
          <Legend view={view} />
        </Panel>
      </ReactFlow>

      {/* ── Detail panel ── */}
      <DetailPanel
        node={selectedNode}
        onClose={() => setSelectedNode(null)}
      />
    </div>
  );
}

// ─── Page ─────────────────────────────────────────────────────────────────────
export default function DependencyGraph() {
  const { projectId } = useParams<{ projectId: string }>();
  const navigate      = useNavigate();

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
      .then(data => { setRawNodes(data.nodes); setRawEdges(data.edges); setSummary(data.summary); })
      .catch(err => {
        const msg: string = err.message ?? "Failed to load graph";
        setError(
          msg.toLowerCase().includes("not been built") || msg.toLowerCase().includes("not found")
            ? 'Dependency graph not built yet — go to the Project Explorer and click "Index & Build Graph" first.'
            : msg
        );
      })
      .finally(() => setLoading(false));
  }, [projectId]);

  return (
    <div className="gn-shell">
      <header className="gn-topbar">
        <button className="gn-back" onClick={() => navigate(`/projects/${projectId}`)}>
          <ArrowLeft size={15} /> Explorer
        </button>
        <div className="gn-topbar-center">
          <Sparkles size={16} />
          <strong>Dependency Graph</strong>
          {!loading && !error && (
            <span className="gn-topbar-sub">
              {summary.nodes} symbols · {summary.edges} relations
            </span>
          )}
        </div>
        <button className="gn-topbar-action" onClick={() => navigate(`/projects/${projectId}/analyze`)}>
          Analyze Diff →
        </button>
      </header>

      {loading && (
        <div className="gn-center">
          <Loader2 size={34} className="spin" />
          <p>Loading dependency graph…</p>
        </div>
      )}

      {!loading && error && (
        <div className="gn-center">
          <Package2 size={40} className="gn-center-icon" />
          <p className="gn-error-msg">{error}</p>
          <button className="gn-go-btn" onClick={() => navigate(`/projects/${projectId}`)}>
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
