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
  ArrowRight,
  ChevronRight,
  Code2,
  Compass,
  FileCode2,
  Filter,
  Focus,
  Layers,
  Loader2,
  Maximize2,
  Network,
  Package,
  Search,
  SlidersHorizontal,
  X,
  Zap,
} from "lucide-react";

import {
  getGraphData,
  getProject,
  type GraphEdge,
  type GraphNode,
  type Project,
} from "../services/api";
import "./DependencyGraph.css";

// ─── Theme & Color Config ───────────────────────────────────────────────────

const SYM_COLOR: Record<string, string> = {
  function:        "#3b82f6", // Blue
  async_function:  "#06b6d4", // Cyan
  method:          "#8b5cf6", // Purple
  async_method:    "#a855f7", // Light purple
  class:           "#f59e0b", // Amber
  nested_function: "#38bdf8", // Sky
  module:          "#10b981", // Emerald
  file:            "#64748b", // Slate
};

const SYM_BADGE: Record<string, string> = {
  function:        "fn",
  async_function:  "async fn",
  method:          "method",
  async_method:    "async method",
  class:           "class",
  nested_function: "nested",
  module:          "module",
  file:            "file",
};

type D = Record<string, unknown>;
type RFNode = Node<D>;
type RFEdge = Edge;

type GraphViewMode = "architecture" | "callgraph" | "fileDetail" | "neighborhood";
type DirectionMode = "LR" | "TB";

// ─── Dagre Layout Engine ────────────────────────────────────────────────────

function runDagreLayout(
  nodes: RFNode[],
  edges: RFEdge[],
  opts: { direction?: DirectionMode; nodeW?: number; nodeH?: number; rankSep?: number; nodeSep?: number } = {}
): RFNode[] {
  const { direction = "LR", nodeW = 240, nodeH = 70, rankSep = 70, nodeSep = 35 } = opts;
  const g = new dagre.graphlib.Graph();
  g.setDefaultEdgeLabel(() => ({}));
  g.setGraph({ rankdir: direction, ranksep: rankSep, nodesep: nodeSep, edgesep: 15 });

  nodes.forEach((n) => {
    const w = (n.style?.width as number) || nodeW;
    const h = (n.style?.height as number) || nodeH;
    g.setNode(n.id, { width: w, height: h });
  });

  edges.forEach((e) => {
    g.setEdge(e.source, e.target);
  });

  dagre.layout(g);

  return nodes.map((n) => {
    const pos = g.node(n.id);
    const w = (n.style?.width as number) || nodeW;
    const h = (n.style?.height as number) || nodeH;
    return {
      ...n,
      position: {
        x: pos ? pos.x - w / 2 : 0,
        y: pos ? pos.y - h / 2 : 0,
      },
    };
  });
}

// ─── Custom Node Components ─────────────────────────────────────────────────

function ArchitectureFileNode({ data, selected }: { data: D; selected?: boolean }) {
  const dir = (data._direction as DirectionMode) || "LR";
  const targetPos = dir === "LR" ? Position.Left : Position.Top;
  const sourcePos = dir === "LR" ? Position.Right : Position.Bottom;

  const fileName = (data.label as string).split("/").pop() || (data.label as string);
  const symCount = (data._symCount as number) || 0;
  const callIn = (data._callIn as number) || 0;
  const callOut = (data._callOut as number) || 0;
  const isDimmed = Boolean(data._isDimmed);
  const isHighlighted = Boolean(data._isHighlighted);

  return (
    <div
      className={`gn-card gn-file-card ${selected ? "is-selected" : ""} ${
        isHighlighted ? "is-highlighted" : ""
      } ${isDimmed ? "is-dimmed" : ""}`}
    >
      <Handle type="target" position={targetPos} className="gn-handle" />
      <div className="gn-card-top">
        <div className="gn-card-icon file-icon">
          <FileCode2 size={15} />
        </div>
        <div className="gn-card-title-group">
          <span className="gn-card-primary-title" title={data.label as string}>
            {fileName}
          </span>
          <span className="gn-card-sub-title" title={data.label as string}>
            {data.label as string}
          </span>
        </div>
      </div>

      <div className="gn-card-meta-row">
        <span className="gn-pill gn-pill-syms">
          <Code2 size={11} />
          {symCount} symbols
        </span>
        <div className="gn-call-stats">
          <span className="stat-in" title="Incoming calls">
            ↓{callIn}
          </span>
          <span className="stat-out" title="Outgoing calls">
            ↑{callOut}
          </span>
        </div>
      </div>

      <div className="gn-card-footer">
        <span className="gn-action-hint">Click to inspect / drill in</span>
        <ChevronRight size={12} className="gn-hint-icon" />
      </div>

      <Handle type="source" position={sourcePos} className="gn-handle" />
    </div>
  );
}

function SymbolNode({ data, selected }: { data: D; selected?: boolean }) {
  const dir = (data._direction as DirectionMode) || "LR";
  const targetPos = dir === "LR" ? Position.Left : Position.Top;
  const sourcePos = dir === "LR" ? Position.Right : Position.Bottom;

  const gn = data as unknown as GraphNode;
  const symType = gn.symbol_type || "function";
  const color = SYM_COLOR[symType] || "#3b82f6";
  const badge = SYM_BADGE[symType] || symType;
  const callIn = (data._callIn as number) || 0;
  const callOut = (data._callOut as number) || 0;
  const isDimmed = Boolean(data._isDimmed);
  const isHighlighted = Boolean(data._isHighlighted);

  return (
    <div
      className={`gn-card gn-sym-card ${selected ? "is-selected" : ""} ${
        isHighlighted ? "is-highlighted" : ""
      } ${isDimmed ? "is-dimmed" : ""}`}
      style={{ borderLeftColor: color }}
    >
      <Handle type="target" position={targetPos} className="gn-handle" />
      <div className="gn-sym-card-header">
        <span className="gn-sym-tag" style={{ backgroundColor: `${color}20`, color, borderColor: `${color}40` }}>
          {badge}
        </span>
        <span className="gn-sym-title" title={gn.name || gn.label}>
          {gn.name || gn.label}
        </span>
      </div>

      {gn.file && (
        <span className="gn-sym-file-tag" title={gn.file}>
          <FileCode2 size={10} />
          {gn.file.split("/").pop()}
        </span>
      )}

      {gn.parameters && (
        <span className="gn-sym-params-preview" title={gn.parameters}>
          ({gn.parameters})
        </span>
      )}

      {(callIn > 0 || callOut > 0) && (
        <div className="gn-sym-degrees">
          {callIn > 0 && <span className="degree-in">↓{callIn} callers</span>}
          {callOut > 0 && <span className="degree-out">↑{callOut} callees</span>}
        </div>
      )}

      <Handle type="source" position={sourcePos} className="gn-handle" />
    </div>
  );
}

function GhostSymbolNode({ data, selected }: { data: D; selected?: boolean }) {
  const dir = (data._direction as DirectionMode) || "LR";
  const targetPos = dir === "LR" ? Position.Left : Position.Top;
  const sourcePos = dir === "LR" ? Position.Right : Position.Bottom;

  const gn = data as unknown as GraphNode;
  const isDimmed = Boolean(data._isDimmed);
  const isHighlighted = Boolean(data._isHighlighted);

  return (
    <div
      className={`gn-card gn-ghost-card ${selected ? "is-selected" : ""} ${
        isHighlighted ? "is-highlighted" : ""
      } ${isDimmed ? "is-dimmed" : ""}`}
    >
      <Handle type="target" position={targetPos} className="gn-handle" />
      <div className="gn-ghost-header">
        <span className="gn-ghost-badge">external</span>
        <span className="gn-ghost-title" title={gn.name || gn.label}>
          {gn.name || gn.label}
        </span>
      </div>
      <span className="gn-ghost-file" title={gn.file}>
        {gn.file ? gn.file.split("/").pop() : "external"}
      </span>
      <Handle type="source" position={sourcePos} className="gn-handle" />
    </div>
  );
}

const nodeTypes: NodeTypes = {
  architectureFileNode: ArchitectureFileNode as NodeTypes[string],
  symbolNode: SymbolNode as NodeTypes[string],
  ghostNode: GhostSymbolNode as NodeTypes[string],
};

// ─── Detail & Inspector Panel ───────────────────────────────────────────────

function InspectorPanel({
  node,
  allNodes,
  allEdges,
  onClose,
  onDrillIntoFile,
  onFocusSymbol,
}: {
  node: GraphNode | null;
  allNodes: GraphNode[];
  allEdges: GraphEdge[];
  onClose: () => void;
  onDrillIntoFile: (fileNode: GraphNode) => void;
  onFocusSymbol: (symNode: GraphNode) => void;
}) {
  const isFile = node?.node_type === "file";
  const symbolType = node?.symbol_type || "";
  const color = SYM_COLOR[symbolType] || (isFile ? "#64748b" : "#3b82f6");
  const badge = isFile ? "file" : SYM_BADGE[symbolType] || symbolType;

  // Compute incoming & outgoing callers
  const nodeMap = useMemo(() => new Map(allNodes.map((n) => [n.id, n])), [allNodes]);

  const incomingCallers = useMemo(() => {
    if (!node) return [];
    return allEdges
      .filter((e) => e.target === node.id && (e.relation === "CALLS" || e.relation === "IMPORTS"))
      .map((e) => ({ edge: e, node: nodeMap.get(e.source) }))
      .filter((x): x is { edge: GraphEdge; node: GraphNode } => Boolean(x.node));
  }, [allEdges, node, nodeMap]);

  const outgoingCallees = useMemo(() => {
    if (!node) return [];
    return allEdges
      .filter((e) => e.source === node.id && (e.relation === "CALLS" || e.relation === "IMPORTS"))
      .map((e) => ({ edge: e, node: nodeMap.get(e.target) }))
      .filter((x): x is { edge: GraphEdge; node: GraphNode } => Boolean(x.node));
  }, [allEdges, node, nodeMap]);

  if (!node) return null;

  return (
    <aside className="gn-inspector">
      <div className="gn-inspector-header">
        <div className="gn-inspector-title-row">
          <span className="gn-inspector-badge" style={{ backgroundColor: color }}>
            {badge}
          </span>
          <span className="gn-inspector-title" title={node.label}>
            {node.name || node.label}
          </span>
        </div>
        <button className="gn-icon-btn" onClick={onClose} title="Close inspector">
          <X size={14} />
        </button>
      </div>

      <div className="gn-inspector-actions">
        {isFile ? (
          <button className="gn-action-btn primary" onClick={() => onDrillIntoFile(node)}>
            <Compass size={13} /> Drill into file symbols
          </button>
        ) : (
          <button className="gn-action-btn primary" onClick={() => onFocusSymbol(node)}>
            <Focus size={13} /> Focus neighborhood
          </button>
        )}
      </div>

      <div className="gn-inspector-body">
        {/* Properties Section */}
        <div className="gn-inspector-section">
          <span className="gn-sec-title">Properties</span>
          <div className="gn-kv-list">
            {node.qualified_name && (
              <div className="gn-kv-row">
                <span className="gn-k">Qualified</span>
                <code className="gn-v">{node.qualified_name}</code>
              </div>
            )}
            {node.file && (
              <div className="gn-kv-row">
                <span className="gn-k">File</span>
                <code className="gn-v">{node.file}</code>
              </div>
            )}
            {node.line_start != null && (
              <div className="gn-kv-row">
                <span className="gn-k">Lines</span>
                <span className="gn-v">
                  {node.line_start} – {node.line_end}
                </span>
              </div>
            )}
            {node.return_annotation && (
              <div className="gn-kv-row">
                <span className="gn-k">Returns</span>
                <code className="gn-v">{node.return_annotation}</code>
              </div>
            )}
          </div>
        </div>

        {/* Parameters Section */}
        {node.parameters && (
          <div className="gn-inspector-section">
            <span className="gn-sec-title">Parameters</span>
            <div className="gn-code-box">
              <code>{node.parameters}</code>
            </div>
          </div>
        )}

        {/* Docstring Section */}
        {node.docstring && (
          <div className="gn-inspector-section">
            <span className="gn-sec-title">Docstring</span>
            <div className="gn-doc-box">
              <p>{node.docstring}</p>
            </div>
          </div>
        )}

        {/* Incoming dependencies (Who calls this?) */}
        <div className="gn-inspector-section">
          <div className="gn-sec-header">
            <span className="gn-sec-title">Called By ({incomingCallers.length})</span>
            <span className="gn-sec-sub">Upstream dependencies</span>
          </div>
          {incomingCallers.length === 0 ? (
            <p className="gn-empty-hint">No callers detected in the indexed repo</p>
          ) : (
            <div className="gn-relation-list">
              {incomingCallers.slice(0, 15).map(({ node: caller, edge }) => (
                <button
                  key={`${caller.id}-${edge.relation}`}
                  className="gn-relation-item"
                  onClick={() => onFocusSymbol(caller)}
                >
                  <span className="rel-tag">{edge.relation.toLowerCase()}</span>
                  <div className="rel-info">
                    <span className="rel-name">{caller.name || caller.label}</span>
                    <span className="rel-file">{caller.file?.split("/").pop()}</span>
                  </div>
                  <ArrowRight size={12} className="rel-arr" />
                </button>
              ))}
              {incomingCallers.length > 15 && (
                <span className="gn-more-hint">+ {incomingCallers.length - 15} more callers</span>
              )}
            </div>
          )}
        </div>

        {/* Outgoing dependencies (What does this call?) */}
        <div className="gn-inspector-section">
          <div className="gn-sec-header">
            <span className="gn-sec-title">Calls ({outgoingCallees.length})</span>
            <span className="gn-sec-sub">Downstream dependencies</span>
          </div>
          {outgoingCallees.length === 0 ? (
            <p className="gn-empty-hint">No downstream calls from this symbol</p>
          ) : (
            <div className="gn-relation-list">
              {outgoingCallees.slice(0, 15).map(({ node: callee, edge }) => (
                <button
                  key={`${callee.id}-${edge.relation}`}
                  className="gn-relation-item"
                  onClick={() => onFocusSymbol(callee)}
                >
                  <span className="rel-tag">{edge.relation.toLowerCase()}</span>
                  <div className="rel-info">
                    <span className="rel-name">{callee.name || callee.label}</span>
                    <span className="rel-file">{callee.file?.split("/").pop()}</span>
                  </div>
                  <ArrowRight size={12} className="rel-arr" />
                </button>
              ))}
              {outgoingCallees.length > 15 && (
                <span className="gn-more-hint">+ {outgoingCallees.length - 15} more callees</span>
              )}
            </div>
          )}
        </div>
      </div>
    </aside>
  );
}

// ─── Main Graph Canvas Component ────────────────────────────────────────────

const INIT_NODES: RFNode[] = [];
const INIT_EDGES: RFEdge[] = [];

function GraphExplorerCanvas({
  rawNodes,
  rawEdges,
  projectName,
  projectId,
}: {
  rawNodes: GraphNode[];
  rawEdges: GraphEdge[];
  projectName: string;
  projectId: string;
}) {
  const navigate = useNavigate();

  // Mode and view states
  const [viewMode, setViewMode] = useState<GraphViewMode>("architecture");
  const [direction, setDirection] = useState<DirectionMode>("LR");
  const [selectedNode, setSelectedNode] = useState<GraphNode | null>(null);
  const [hoveredNodeId, setHoveredNodeId] = useState<string | null>(null);

  // Focus targets
  const [drillFile, setDrillFile] = useState<GraphNode | null>(null);
  const [focusedSymbol, setFocusedSymbol] = useState<GraphNode | null>(null);

  // Filters
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedFileFilter, setSelectedFileFilter] = useState<string>("all");
  const [hideIsolated, setHideIsolated] = useState(true);
  const [showMinimap, setShowMinimap] = useState(true);
  const [showSidebar, setShowSidebar] = useState(true);

  // Type filters
  const [enabledTypes, setEnabledTypes] = useState<Record<string, boolean>>({
    function: true,
    async_function: true,
    class: true,
    method: true,
  });

  const { fitView, zoomIn, zoomOut } = useReactFlow();

  const [rfNodes, setRfNodes, onNodesChange] = useNodesState<RFNode>(INIT_NODES);
  const [rfEdges, setRfEdges, onEdgesChange] = useEdgesState<RFEdge>(INIT_EDGES);

  // Quick lookup maps
  const nodeMap = useMemo(() => new Map(rawNodes.map((n) => [n.id, n])), [rawNodes]);

  const symToFileMap = useMemo(() => {
    const map = new Map<string, string>();
    rawEdges.forEach((e) => {
      if (e.relation === "CONTAINS_SYMBOL") {
        map.set(e.target, e.source);
      }
    });
    return map;
  }, [rawEdges]);

  // List of all python files
  const fileList = useMemo(() => {
    return rawNodes.filter((n) => n.node_type === "file").sort((a, b) => a.label.localeCompare(b.label));
  }, [rawNodes]);

  // Top files by connectivity
  const fileStats = useMemo(() => {
    const symCount: Record<string, number> = {};
    const callIn: Record<string, number> = {};
    const callOut: Record<string, number> = {};

    rawNodes.forEach((n) => {
      if (n.node_type === "symbol") {
        const f = symToFileMap.get(n.id);
        if (f) symCount[f] = (symCount[f] || 0) + 1;
      }
    });

    rawEdges.forEach((e) => {
      if (e.relation === "CALLS") {
        const sf = symToFileMap.get(e.source);
        const tf = symToFileMap.get(e.target);
        if (sf && tf && sf !== tf) {
          callOut[sf] = (callOut[sf] || 0) + 1;
          callIn[tf] = (callIn[tf] || 0) + 1;
        }
      }
    });

    return { symCount, callIn, callOut };
  }, [rawNodes, rawEdges, symToFileMap]);

  // Connected nodes map for hover highlighting
  const connectedNeighborhood = useMemo(() => {
    if (!hoveredNodeId && !selectedNode) return null;
    const targetId = hoveredNodeId || selectedNode?.id;
    if (!targetId) return null;

    const connectedNodeIds = new Set<string>([targetId]);
    const connectedEdgeIds = new Set<string>();

    rawEdges.forEach((e, idx) => {
      if (e.source === targetId || e.target === targetId) {
        connectedNodeIds.add(e.source);
        connectedNodeIds.add(e.target);
        connectedEdgeIds.add(`e-${idx}`);
        connectedEdgeIds.add(`fe-${idx}`);
        connectedEdgeIds.add(`se-${idx}`);
        connectedEdgeIds.add(`ne-${idx}`);
      }
    });

    return { connectedNodeIds, connectedEdgeIds };
  }, [hoveredNodeId, selectedNode, rawEdges]);

  // ─── Graph Builder Engine ─────────────────────────────────────────────────

  const buildGraphModel = useCallback(() => {
    let outputNodes: RFNode[] = [];
    let outputEdges: RFEdge[] = [];

    const isConnectedHover = (nodeId: string) => {
      if (!connectedNeighborhood) return { isDimmed: false, isHighlighted: false };
      const isHighlighted = connectedNeighborhood.connectedNodeIds.has(nodeId);
      return { isHighlighted, isDimmed: !isHighlighted };
    };

    // 1. Architecture View (Files & Inter-file Connections)
    if (viewMode === "architecture") {
      let files = fileList;
      if (searchQuery.trim()) {
        const q = searchQuery.toLowerCase();
        files = files.filter((f) => f.label.toLowerCase().includes(q));
      }

      // Filter isolated files if requested
      if (hideIsolated) {
        files = files.filter((f) => {
          const cIn = fileStats.callIn[f.id] || 0;
          const cOut = fileStats.callOut[f.id] || 0;
          return cIn > 0 || cOut > 0;
        });
      }

      const fileIdSet = new Set(files.map((f) => f.id));

      outputNodes = files.map((f) => {
        const { isDimmed, isHighlighted } = isConnectedHover(f.id);
        return {
          id: f.id,
          type: "architectureFileNode",
          position: { x: 0, y: 0 },
          data: {
            ...f,
            _direction: direction,
            _symCount: fileStats.symCount[f.id] || 0,
            _callIn: fileStats.callIn[f.id] || 0,
            _callOut: fileStats.callOut[f.id] || 0,
            _isDimmed: isDimmed,
            _isHighlighted: isHighlighted,
          },
          style: { width: 260, height: 110 },
        };
      });

      // Deduplicate file-to-file calls
      const edgeTracker = new Map<string, number>();

      rawEdges.forEach((e) => {
        if (e.relation !== "CALLS" && e.relation !== "IMPORTS") return;
        const sf = e.relation === "CALLS" ? symToFileMap.get(e.source) : `file:${e.source.replace("file:", "")}`;
        const tf = e.relation === "CALLS" ? symToFileMap.get(e.target) : `file:${e.target.replace("file:", "")}`;

        if (!sf || !tf || sf === tf) return;
        if (!fileIdSet.has(sf) || !fileIdSet.has(tf)) return;

        const key = `${sf}->${tf}`;
        edgeTracker.set(key, (edgeTracker.get(key) || 0) + 1);
      });

      let edgeIdx = 0;
      edgeTracker.forEach((count, key) => {
        const [source, target] = key.split("->");
        const isHovered =
          connectedNeighborhood?.connectedNodeIds.has(source) &&
          connectedNeighborhood?.connectedNodeIds.has(target);

        outputEdges.push({
          id: `fe-${edgeIdx++}`,
          source,
          target,
          type: "smoothstep",
          animated: true,
          label: `${count} call${count > 1 ? "s" : ""}`,
          style: {
            stroke: isHovered ? "#38bdf8" : "#3b82f6",
            strokeWidth: isHovered ? 2.5 : Math.min(1 + count * 0.4, 4),
            opacity: connectedNeighborhood && !isHovered ? 0.2 : 0.85,
          },
          markerEnd: {
            type: MarkerType.ArrowClosed,
            color: isHovered ? "#38bdf8" : "#3b82f6",
            width: 14,
            height: 14,
          },
          labelStyle: { fill: "#94a3b8", fontSize: 10, fontWeight: 600, fontFamily: "monospace" },
          labelBgStyle: { fill: "#0b1220", fillOpacity: 0.9 },
        });
      });
    }

    // 2. File Detail View (Single File drill-down)
    else if (viewMode === "fileDetail" && drillFile) {
      const localSyms = rawNodes.filter(
        (n) =>
          n.node_type === "symbol" &&
          symToFileMap.get(n.id) === drillFile.id &&
          enabledTypes[n.symbol_type || "function"] !== false
      );
      const localIds = new Set(localSyms.map((n) => n.id));

      const callEdges = rawEdges.filter(
        (e) => e.relation === "CALLS" && (localIds.has(e.source) || localIds.has(e.target))
      );

      const externalIds = new Set<string>();
      callEdges.forEach((e) => {
        if (!localIds.has(e.source)) externalIds.add(e.source);
        if (!localIds.has(e.target)) externalIds.add(e.target);
      });

      const externalSyms = rawNodes.filter((n) => externalIds.has(n.id));

      outputNodes = [
        ...localSyms.map((s) => {
          const { isDimmed, isHighlighted } = isConnectedHover(s.id);
          return {
            id: s.id,
            type: "symbolNode",
            position: { x: 0, y: 0 },
            data: {
              ...s,
              _direction: direction,
              _isDimmed: isDimmed,
              _isHighlighted: isHighlighted,
            },
            style: { width: 250, height: 85 },
          };
        }),
        ...externalSyms.map((s) => {
          const { isDimmed, isHighlighted } = isConnectedHover(s.id);
          return {
            id: s.id,
            type: "ghostNode",
            position: { x: 0, y: 0 },
            data: {
              ...s,
              _direction: direction,
              _isDimmed: isDimmed,
              _isHighlighted: isHighlighted,
            },
            style: { width: 220, height: 65 },
          };
        }),
      ];

      outputEdges = callEdges.map((e, idx) => {
        const isHovered =
          connectedNeighborhood?.connectedNodeIds.has(e.source) &&
          connectedNeighborhood?.connectedNodeIds.has(e.target);

        return {
          id: `se-${idx}`,
          source: e.source,
          target: e.target,
          type: "smoothstep",
          animated: true,
          label: "calls",
          style: {
            stroke: isHovered ? "#38bdf8" : "#6366f1",
            strokeWidth: isHovered ? 2.5 : 1.5,
            opacity: connectedNeighborhood && !isHovered ? 0.2 : 0.85,
          },
          markerEnd: {
            type: MarkerType.ArrowClosed,
            color: isHovered ? "#38bdf8" : "#6366f1",
            width: 14,
            height: 14,
          },
          labelStyle: { fill: "#94a3b8", fontSize: 9, fontFamily: "monospace" },
          labelBgStyle: { fill: "#0b1220", fillOpacity: 0.85 },
        };
      });
    }

    // 3. Neighborhood / Blast Radius View (1-2 hops around a chosen symbol)
    else if (viewMode === "neighborhood" && focusedSymbol) {
      const targetId = focusedSymbol.id;
      const hop1Nodes = new Set<string>([targetId]);

      rawEdges.forEach((e) => {
        if (e.relation === "CALLS" || e.relation === "IMPORTS") {
          if (e.source === targetId) hop1Nodes.add(e.target);
          if (e.target === targetId) hop1Nodes.add(e.source);
        }
      });

      const relevantNodes = rawNodes.filter((n) => hop1Nodes.has(n.id));
      const relevantEdges = rawEdges.filter(
        (e) => (e.relation === "CALLS" || e.relation === "IMPORTS") && hop1Nodes.has(e.source) && hop1Nodes.has(e.target)
      );

      outputNodes = relevantNodes.map((s) => {
        const isTarget = s.id === targetId;
        const { isDimmed, isHighlighted } = isConnectedHover(s.id);

        return {
          id: s.id,
          type: "symbolNode",
          position: { x: 0, y: 0 },
          data: {
            ...s,
            _direction: direction,
            _isDimmed: isDimmed,
            _isHighlighted: isTarget || isHighlighted,
          },
          style: {
            width: isTarget ? 270 : 240,
            height: isTarget ? 95 : 80,
          },
        };
      });

      outputEdges = relevantEdges.map((e, idx) => {
        const isCall = e.relation === "CALLS";
        return {
          id: `ne-${idx}`,
          source: e.source,
          target: e.target,
          type: "smoothstep",
          animated: isCall,
          label: isCall ? "calls" : "imports",
          style: {
            stroke: isCall ? "#38bdf8" : "#f59e0b",
            strokeWidth: 2,
          },
          markerEnd: {
            type: MarkerType.ArrowClosed,
            color: isCall ? "#38bdf8" : "#f59e0b",
            width: 14,
            height: 14,
          },
          labelStyle: { fill: "#cbd5e1", fontSize: 9, fontFamily: "monospace" },
          labelBgStyle: { fill: "#0b1220", fillOpacity: 0.9 },
        };
      });
    }

    // 4. Global Call Graph (Filtered by file or search)
    else if (viewMode === "callgraph") {
      let syms = rawNodes.filter(
        (n) => n.node_type === "symbol" && enabledTypes[n.symbol_type || "function"] !== false
      );

      if (selectedFileFilter !== "all") {
        syms = syms.filter((s) => symToFileMap.get(s.id) === selectedFileFilter);
      }

      if (searchQuery.trim()) {
        const q = searchQuery.toLowerCase();
        syms = syms.filter((s) => s.label.toLowerCase().includes(q) || s.name?.toLowerCase().includes(q));
      }

      const symIdSet = new Set(syms.map((s) => s.id));
      const edges = rawEdges.filter((e) => e.relation === "CALLS" && symIdSet.has(e.source) && symIdSet.has(e.target));

      if (hideIsolated) {
        const connectedIds = new Set<string>();
        edges.forEach((e) => {
          connectedIds.add(e.source);
          connectedIds.add(e.target);
        });
        syms = syms.filter((s) => connectedIds.has(s.id));
      }

      outputNodes = syms.map((s) => {
        const { isDimmed, isHighlighted } = isConnectedHover(s.id);
        return {
          id: s.id,
          type: "symbolNode",
          position: { x: 0, y: 0 },
          data: {
            ...s,
            _direction: direction,
            _isDimmed: isDimmed,
            _isHighlighted: isHighlighted,
          },
          style: { width: 240, height: 80 },
        };
      });

      outputEdges = edges.map((e, idx) => ({
        id: `cge-${idx}`,
        source: e.source,
        target: e.target,
        type: "smoothstep",
        animated: true,
        style: { stroke: "#6366f1", strokeWidth: 1.5 },
        markerEnd: { type: MarkerType.ArrowClosed, color: "#6366f1", width: 14, height: 14 },
      }));
    }

    // Run Dagre Layout
    const laidOutNodes = runDagreLayout(outputNodes, outputEdges, {
      direction,
      nodeW: 250,
      nodeH: 80,
      rankSep: direction === "LR" ? 80 : 60,
      nodeSep: 40,
    });

    return { nodes: laidOutNodes, edges: outputEdges };
  }, [
    viewMode,
    drillFile,
    focusedSymbol,
    direction,
    searchQuery,
    selectedFileFilter,
    hideIsolated,
    enabledTypes,
    fileList,
    rawNodes,
    rawEdges,
    fileStats,
    symToFileMap,
    connectedNeighborhood,
  ]);

  // Update layout when dependencies change
  useEffect(() => {
    const { nodes, edges } = buildGraphModel();
    setRfNodes(nodes);
    setRfEdges(edges);
    const timer = setTimeout(() => fitView({ padding: 0.15, duration: 400 }), 100);
    return () => clearTimeout(timer);
  }, [buildGraphModel, fitView, setRfEdges, setRfNodes]);

  // Node clicks
  const handleNodeClick = useCallback(
    (_: unknown, rfNode: RFNode) => {
      const raw = nodeMap.get(rfNode.id);
      if (!raw) return;

      setSelectedNode(raw);

      // If user clicks a file node while in architecture view, allow easy inspection
      if (raw.node_type === "file" && viewMode === "architecture") {
        // Can inspect or drill
      }
    },
    [nodeMap, viewMode]
  );

  const handleDrillIntoFile = (fileNode: GraphNode) => {
    setDrillFile(fileNode);
    setViewMode("fileDetail");
    setSelectedNode(fileNode);
  };

  const handleFocusSymbol = (symNode: GraphNode) => {
    setFocusedSymbol(symNode);
    setViewMode("neighborhood");
    setSelectedNode(symNode);
  };

  const resetToArchitecture = () => {
    setViewMode("architecture");
    setDrillFile(null);
    setFocusedSymbol(null);
    setSelectedNode(null);
  };

  return (
    <div className="gn-explorer-root">
      {/* ── Top Header Navigation Bar ── */}
      <header className="gn-header">
        <div className="gn-header-left">
          <button className="gn-nav-back" onClick={() => navigate(`/projects/${projectId}`)}>
            <ArrowLeft size={15} /> Explorer
          </button>
          <div className="gn-header-divider" />
          <div className="gn-header-project">
            <Layers size={16} className="gn-proj-icon" />
            <span className="gn-proj-name">{projectName || "Repository"}</span>
          </div>
        </div>

        {/* View Switcher Pills */}
        <div className="gn-view-pills">
          <button
            className={`gn-pill-btn ${viewMode === "architecture" ? "active" : ""}`}
            onClick={resetToArchitecture}
          >
            <Layers size={13} /> Architecture
          </button>
          <button
            className={`gn-pill-btn ${viewMode === "callgraph" ? "active" : ""}`}
            onClick={() => {
              setViewMode("callgraph");
              setSelectedNode(null);
            }}
          >
            <Network size={13} /> Call Graph
          </button>
          {drillFile && (
            <button
              className={`gn-pill-btn ${viewMode === "fileDetail" ? "active" : ""}`}
              onClick={() => setViewMode("fileDetail")}
            >
              <FileCode2 size={13} /> {drillFile.label.split("/").pop()}
            </button>
          )}
          {focusedSymbol && (
            <button
              className={`gn-pill-btn ${viewMode === "neighborhood" ? "active" : ""}`}
              onClick={() => setViewMode("neighborhood")}
            >
              <Focus size={13} /> Blast Radius ({focusedSymbol.name || focusedSymbol.label})
            </button>
          )}
        </div>

        <div className="gn-header-right">
          <button
            className="gn-action-btn secondary"
            onClick={() => setDirection((d) => (d === "LR" ? "TB" : "LR"))}
            title="Toggle layout direction (Horizontal / Vertical)"
          >
            <SlidersHorizontal size={13} /> {direction === "LR" ? "Horizontal" : "Vertical"}
          </button>
          <button
            className="gn-action-btn primary-glow"
            onClick={() => navigate(`/projects/${projectId}/analyze`)}
          >
            <Zap size={14} /> Analyze Diff
          </button>
        </div>
      </header>

      {/* ── Sub-header / Breadcrumb Bar ── */}
      <div className="gn-sub-bar">
        <div className="gn-sub-breadcrumbs">
          <button className="gn-crumb-link" onClick={resetToArchitecture}>
            All Architecture
          </button>
          {viewMode === "fileDetail" && drillFile && (
            <>
              <ChevronRight size={13} className="gn-crumb-sep" />
              <span className="gn-crumb-current">{drillFile.label}</span>
            </>
          )}
          {viewMode === "neighborhood" && focusedSymbol && (
            <>
              <ChevronRight size={13} className="gn-crumb-sep" />
              <span className="gn-crumb-current">Focus: {focusedSymbol.qualified_name || focusedSymbol.label}</span>
            </>
          )}
          {viewMode === "callgraph" && (
            <>
              <ChevronRight size={13} className="gn-crumb-sep" />
              <span className="gn-crumb-current">Repository Call Graph</span>
            </>
          )}
        </div>

        <div className="gn-sub-stats">
          <span className="gn-count-tag">
            <strong>{rfNodes.length}</strong> nodes visible
          </span>
          <span className="gn-count-tag">
            <strong>{rfEdges.length}</strong> connections
          </span>
        </div>
      </div>

      {/* ── Main Workspace Body ── */}
      <div className="gn-body">
        {/* ── Left Quick Navigation & Filter Sidebar ── */}
        {showSidebar && (
          <aside className="gn-left-sidebar">
            <div className="gn-sidebar-section">
              <div className="gn-search-input-box">
                <Search size={13} />
                <input
                  type="text"
                  placeholder="Search symbols or files…"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                />
                {searchQuery && (
                  <button onClick={() => setSearchQuery("")}>
                    <X size={12} />
                  </button>
                )}
              </div>
            </div>

            {/* Quick File Switcher */}
            <div className="gn-sidebar-section gn-sidebar-flex">
              <div className="gn-section-header">
                <span className="gn-sec-title">Repository Files ({fileList.length})</span>
                <span className="gn-sec-count">in graph</span>
              </div>
              <div className="gn-file-scroll-list">
                {fileList.map((f) => {
                  const syms = fileStats.symCount[f.id] || 0;
                  const cIn = fileStats.callIn[f.id] || 0;
                  const cOut = fileStats.callOut[f.id] || 0;
                  const isCurrent = drillFile?.id === f.id;

                  return (
                    <button
                      key={f.id}
                      className={`gn-sidebar-file-item ${isCurrent ? "is-active" : ""}`}
                      onClick={() => handleDrillIntoFile(f)}
                    >
                      <FileCode2 size={13} className="file-item-icon" />
                      <div className="file-item-info">
                        <span className="file-item-name">{f.label.split("/").pop()}</span>
                        <span className="file-item-stats">
                          {syms} syms · {cIn}↓ {cOut}↑
                        </span>
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Filters Section */}
            <div className="gn-sidebar-section">
              <div className="gn-section-header">
                <span className="gn-sec-title">Symbol Types</span>
              </div>
              <div className="gn-options-list">
                {(["function", "async_function", "class", "method"] as const).map((t) => (
                  <label key={t} className="gn-checkbox-row">
                    <input
                      type="checkbox"
                      checked={enabledTypes[t] !== false}
                      onChange={(e) =>
                        setEnabledTypes((prev) => ({
                          ...prev,
                          [t]: e.target.checked,
                        }))
                      }
                    />
                    <span style={{ color: SYM_COLOR[t] }}>{SYM_BADGE[t]}</span>
                    <span>{t.replace("_", " ")}</span>
                  </label>
                ))}
              </div>
            </div>

            {viewMode === "callgraph" && (
              <div className="gn-sidebar-section">
                <div className="gn-section-header">
                  <span className="gn-sec-title">Filter by File</span>
                </div>
                <select
                  className="gn-select-box"
                  value={selectedFileFilter}
                  onChange={(e) => setSelectedFileFilter(e.target.value)}
                >
                  <option value="all">All Files</option>
                  {fileList.map((f) => (
                    <option key={f.id} value={f.id}>
                      {f.label.split("/").pop()}
                    </option>
                  ))}
                </select>
              </div>
            )}

            <div className="gn-sidebar-section">
              <div className="gn-section-header">
                <span className="gn-sec-title">Graph Display</span>
              </div>
              <div className="gn-options-list">
                <label className="gn-checkbox-row">
                  <input
                    type="checkbox"
                    checked={hideIsolated}
                    onChange={(e) => setHideIsolated(e.target.checked)}
                  />
                  <span>Hide disconnected nodes</span>
                </label>
                <label className="gn-checkbox-row">
                  <input
                    type="checkbox"
                    checked={showMinimap}
                    onChange={(e) => setShowMinimap(e.target.checked)}
                  />
                  <span>Show MiniMap overview</span>
                </label>
              </div>
            </div>
          </aside>
        )}

        {/* ── React Flow Interactive Canvas ── */}
        <main className="gn-canvas-container">
          {/* Floating Canvas Controls Overlay */}
          <div className="gn-canvas-controls">
            <button
              className="gn-ctrl-btn"
              onClick={() => setShowSidebar((v) => !v)}
              title={showSidebar ? "Hide sidebar" : "Show sidebar"}
            >
              <Filter size={13} />
            </button>
            <div className="gn-ctrl-divider" />
            <button className="gn-ctrl-btn" onClick={() => zoomIn({ duration: 200 })} title="Zoom In">
              +
            </button>
            <button className="gn-ctrl-btn" onClick={() => zoomOut({ duration: 200 })} title="Zoom Out">
              −
            </button>
            <button
              className="gn-ctrl-btn"
              onClick={() => fitView({ padding: 0.15, duration: 400 })}
              title="Fit to Screen"
            >
              <Maximize2 size={13} />
            </button>
          </div>

          <ReactFlow<RFNode, RFEdge>
            nodes={rfNodes}
            edges={rfEdges}
            onNodesChange={onNodesChange}
            onEdgesChange={onEdgesChange}
            onNodeClick={handleNodeClick}
            onNodeMouseEnter={(_, n) => setHoveredNodeId(n.id)}
            onNodeMouseLeave={() => setHoveredNodeId(null)}
            onPaneClick={() => setSelectedNode(null)}
            nodeTypes={nodeTypes}
            fitView
            fitViewOptions={{ padding: 0.15 }}
            minZoom={0.05}
            maxZoom={2.8}
            proOptions={{ hideAttribution: true }}
            defaultEdgeOptions={{ type: "smoothstep" }}
          >
            <Background color="#162234" gap={26} size={1} />

            {showMinimap && (
              <MiniMap<RFNode>
                style={{
                  background: "#080e1a",
                  border: "1px solid #1e2d44",
                  borderRadius: 10,
                  boxShadow: "0 8px 24px rgba(0,0,0,0.5)",
                }}
                nodeColor={(n) => {
                  if (n.type === "architectureFileNode") return "#3b82f6";
                  if (n.type === "ghostNode") return "#475569";
                  const gn = n.data as unknown as GraphNode;
                  return SYM_COLOR[gn.symbol_type || ""] || "#3b82f6";
                }}
                maskColor="rgba(8, 14, 26, 0.65)"
              />
            )}

            <Controls
              style={{
                background: "#0d1524",
                border: "1px solid #1e2d44",
                borderRadius: 8,
              }}
              showInteractive={false}
            />

            {/* Floating Legend */}
            <Panel position="bottom-left">
              <div className="gn-floating-legend">
                <span className="gn-leg-header">Legend</span>
                {viewMode === "architecture" ? (
                  <div className="gn-leg-items">
                    <div className="gn-leg-item">
                      <span className="gn-color-dot" style={{ backgroundColor: "#3b82f6" }} />
                      <span>Python File Card</span>
                    </div>
                    <div className="gn-leg-item">
                      <span className="gn-color-line" style={{ backgroundColor: "#3b82f6" }} />
                      <span>Calls between files</span>
                    </div>
                  </div>
                ) : (
                  <div className="gn-leg-items">
                    <div className="gn-leg-item">
                      <span className="gn-color-dot" style={{ backgroundColor: "#3b82f6" }} />
                      <span>function</span>
                    </div>
                    <div className="gn-leg-item">
                      <span className="gn-color-dot" style={{ backgroundColor: "#8b5cf6" }} />
                      <span>method</span>
                    </div>
                    <div className="gn-leg-item">
                      <span className="gn-color-dot" style={{ backgroundColor: "#f59e0b" }} />
                      <span>class</span>
                    </div>
                    <div className="gn-leg-item">
                      <span className="gn-color-dot" style={{ backgroundColor: "#475569" }} />
                      <span>external ghost</span>
                    </div>
                  </div>
                )}
              </div>
            </Panel>
          </ReactFlow>

          {/* ── Slide-in Inspector Panel ── */}
          <InspectorPanel
            node={selectedNode}
            allNodes={rawNodes}
            allEdges={rawEdges}
            onClose={() => setSelectedNode(null)}
            onDrillIntoFile={handleDrillIntoFile}
            onFocusSymbol={handleFocusSymbol}
          />
        </main>
      </div>
    </div>
  );
}

// ─── Top-level Page Wrapper ─────────────────────────────────────────────────

export default function DependencyGraph() {
  const { projectId } = useParams<{ projectId: string }>();
  const navigate = useNavigate();

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [project, setProject] = useState<Project | null>(null);
  const [rawNodes, setRawNodes] = useState<GraphNode[]>([]);
  const [rawEdges, setRawEdges] = useState<GraphEdge[]>([]);

  useEffect(() => {
    if (!projectId) return;
    // oxlint-disable-next-line react/set-state-in-effect -- A route change starts a new asynchronous request.
    setLoading(true);
    setError("");

    Promise.all([getProject(projectId), getGraphData(projectId)])
      .then(([projData, graphData]) => {
        setProject(projData);
        setRawNodes(graphData.nodes);
        setRawEdges(graphData.edges);
      })
      .catch((err) => {
        const msg = err.message || "Failed to load dependency graph";
        setError(
          msg.toLowerCase().includes("not been built") || msg.toLowerCase().includes("not found")
            ? 'Dependency graph not built yet. Go back to Project Explorer and click "Index & Build Graph" first.'
            : msg
        );
      })
      .finally(() => setLoading(false));
  }, [projectId]);

  if (loading) {
    return (
      <div className="gn-shell-loading">
        <Loader2 size={36} className="spin" />
        <p>Analyzing codebase & building dependency graph…</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="gn-shell-error">
        <Package size={44} className="err-icon" />
        <p className="err-msg">{error}</p>
        <button className="gn-action-btn primary" onClick={() => navigate(`/projects/${projectId}`)}>
          Return to Explorer
        </button>
      </div>
    );
  }

  return (
    <ReactFlowProvider>
      <GraphExplorerCanvas
        rawNodes={rawNodes}
        rawEdges={rawEdges}
        projectName={project?.name || "Repository"}
        projectId={projectId!}
      />
    </ReactFlowProvider>
  );
}
