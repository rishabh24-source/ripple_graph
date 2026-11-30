import { useCallback, useEffect, useState, useRef } from "react";
import { useNavigate, useParams } from "react-router-dom";

import Editor, { type OnMount } from "@monaco-editor/react";

import {
  ArrowLeft,
  ChevronRight,
  Code2,
  FileCode2,
  Folder,
  FolderOpen,
  GitCompare,
  GitMerge,
  Loader2,
  RefreshCw,
  Search,
  Sparkles,
  Terminal,
} from "lucide-react";

import {
  getProject,
  getProjectTree,
  getFileContent,
  getProjectSymbols,
  indexProject,
  getIndexStatus,
  buildGraph,
  getGraphData,
  type IndexSummary,
  type Project,
  type ProjectTreeFile,
  type ProjectTreeNode,
  type Symbol,
  saveFile,
  deleteProjectFile,
  revertProjectFile,
  ApiError,
} from "../services/api";
import { ChangesPanel } from "./ChangesPanel";
import { useNotifications } from "../notifications";

import "./ProjectExplorer.css";

const statusLabels = { M: "Modified", A: "Added", D: "Deleted" };

async function sha256(content: string): Promise<string> {
  const bytes = new TextEncoder().encode(content);
  const digest = await crypto.subtle.digest("SHA-256", bytes);
  return [...new Uint8Array(digest)].map((value) => value.toString(16).padStart(2, "0")).join("");
}

function filterTree(nodes: ProjectTreeNode[], query: string): ProjectTreeNode[] {
  if (!query) return nodes;
  return nodes.flatMap((node): ProjectTreeNode[] => {
    if (node.path.toLowerCase().includes(query)) return [node];
    if (node.type === "file") return [];
    const children = filterTree(node.children, query);
    return children.length ? [{ ...node, children }] : [];
  });
}

function treeFiles(nodes: ProjectTreeNode[]): ProjectTreeFile[] {
  return nodes.flatMap((node) => node.type === "file" ? [node] : treeFiles(node.children));
}

interface FileTreeProps {
  nodes: ProjectTreeNode[];
  expanded: ReadonlySet<string>;
  searching: boolean;
  selectedPath: string | undefined;
  onToggle: (path: string) => void;
  onSelect: (file: ProjectTreeFile) => void;
}

function FileTree({ nodes, expanded, searching, selectedPath, onToggle, onSelect }: FileTreeProps) {
  return (
    <ul className="file-tree">
      {nodes.map((node) => {
        if (node.type === "directory") {
          const open = searching || expanded.has(node.path);
          return (
            <li key={`directory:${node.path}`}>
              <button
                className="file-item"
                aria-expanded={open}
                onClick={() => !searching && onToggle(node.path)}
                title={node.path}
              >
                <ChevronRight size={12} className={open ? "folder-chevron open" : "folder-chevron"} />
                {open ? <FolderOpen size={15} /> : <Folder size={15} />}
                <span className="file-name">{node.name}</span>
              </button>
              {open && (
                <FileTree
                  nodes={node.children}
                  expanded={expanded}
                  searching={searching}
                  selectedPath={selectedPath}
                  onToggle={onToggle}
                  onSelect={onSelect}
                />
              )}
            </li>
          );
        }

        return (
          <li key={`file:${node.path}`}>
            <button
              className={`file-item ${selectedPath === node.path ? "selected" : ""}`}
              aria-current={selectedPath === node.path ? "true" : undefined}
              onClick={() => onSelect(node)}
              title={node.size === null ? node.path : `${node.path} · ${node.size} bytes`}
            >
              <FileCode2 size={15} />
              <span className="file-name">{node.name}</span>
              {node.git_status && (
                <span
                  className={`git-status git-status-${node.git_status}`}
                  aria-label={statusLabels[node.git_status]}
                  title={statusLabels[node.git_status]}
                >
                  {node.git_status}
                </span>
              )}
            </button>
          </li>
        );
      })}
    </ul>
  );
}


function ProjectExplorer() {
  const { projectId } = useParams();
  return projectId ? <ProjectWorkspace key={projectId} projectId={projectId} /> : null;
}

function ProjectWorkspace({ projectId }: { projectId: string }) {
  const navigate = useNavigate();
  const { notify, update } = useNotifications();

  const [project, setProject] = useState<Project | null>(null);
  const [tree, setTree] = useState<ProjectTreeNode[]>([]);
  const [expanded, setExpanded] = useState<Set<string>>(new Set());
  const [symbols, setSymbols] = useState<Symbol[]>([]);

  const [selectedFile, setSelectedFile] = useState<ProjectTreeFile | null>(null);
  const [selectedContent, setSelectedContent] = useState<string | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [refreshingTree, setRefreshingTree] = useState(false);

  const [indexStatus, setIndexStatus] = useState("pending");
  const [indexSummary, setIndexSummary] = useState<IndexSummary | null>(null);

  const [graphBuilt, setGraphBuilt] = useState(false);
  const [indexStep, setIndexStep] = useState("");
  const [jobProgress, setJobProgress] = useState(0);

  const [loading, setLoading] = useState(true);
  const [indexing, setIndexing] = useState(false);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const [baseSha, setBaseSha] = useState<string | null>(null);
  const [dirty, setDirty] = useState(false);
  const [changesRefresh, setChangesRefresh] = useState(0);

  const editorRef = useRef<Parameters<OnMount>[0] | null>(null);
  const fileRequest = useRef(0);

  const selectFile = useCallback(async (file: ProjectTreeFile) => {
    const request = ++fileRequest.current;
    setSelectedFile(file);
    setSelectedContent(null);
    setSymbols([]);
    setError("");
    setPreviewLoading(file.git_status !== "D");
    if (file.git_status === "D") return;

    try {
      const [preview, structure] = await Promise.all([
        getFileContent(projectId, file.path),
        file.language === "python"
          ? getProjectSymbols(projectId, file.path).catch(() => null)
          : null,
      ]);
      if (request === fileRequest.current) {
        setSelectedContent(preview.content);
        setBaseSha(await sha256(preview.content));
        setDirty(false);
        setSymbols(structure?.symbols ?? []);
      }
    } catch (err) {
      if (request === fileRequest.current) {
        setError(err instanceof Error ? err.message : "Unable to open file");
      }
    } finally {
      if (request === fileRequest.current) setPreviewLoading(false);
    }
  }, [projectId]);

  async function persist(overwrite = false) {
    if (!selectedFile || selectedContent === null || selectedFile.git_status === "D") return;
    try {
      const outcome = await saveFile(projectId, selectedFile.path, selectedContent, overwrite ? null : baseSha);
      setBaseSha(outcome.sha256 ?? await sha256(selectedContent)); setDirty(false); setChangesRefresh((value) => value + 1); void refreshTree();
    } catch (reason) {
      if (reason instanceof ApiError && reason.status === 409) {
        const choice = window.confirm("This file changed elsewhere. OK overwrites it; Cancel reloads it.");
        if (choice) return persist(true);
        return selectFile(selectedFile);
      }
      setError(reason instanceof Error ? reason.message : "Unable to save file");
    }
  }

  useEffect(() => {
    const shortcut = (event: KeyboardEvent) => { if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "s") { event.preventDefault(); void persist(); } };
    window.addEventListener("keydown", shortcut); return () => window.removeEventListener("keydown", shortcut);
  });

  useEffect(() => {
    const guard = (event: BeforeUnloadEvent) => { if (dirty) { event.preventDefault(); event.returnValue = ""; } };
    window.addEventListener("beforeunload", guard); return () => window.removeEventListener("beforeunload", guard);
  }, [dirty]);

  async function refreshTree() {
    const request = fileRequest.current;
    setRefreshingTree(true);
    setError("");
    try {
      const { tree: updated } = await getProjectTree(projectId);
      setTree(updated);
      if (selectedFile && request === fileRequest.current) {
        const selected = treeFiles(updated).find((file) => file.path === selectedFile.path);
        if (selected) {
          await selectFile(selected);
        } else {
          setSelectedFile(null);
          setSelectedContent(null);
          setSymbols([]);
        }
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to refresh the tree");
    } finally {
      setRefreshingTree(false);
    }
  }

  async function runIndexing() {

    const request = fileRequest.current;
    setIndexing(true);
    setIndexStep("indexing");
    setError("");

    const nid = notify({ type: "loading", title: "Indexing repository…", message: "Discovering Python symbols.", progress: 0, duration: 0 });

    try {

      const result = await indexProject(projectId, (job) => {
        setJobProgress(job.progress);
        update(nid, { progress: job.progress, message: `Indexing… ${job.progress}%` });
      });

      setIndexStatus("completed");
      setIndexSummary(result.result_ref?.summary as IndexSummary);

      // Auto-build dependency graph right after indexing
      setIndexStep("building");
      setJobProgress(0);
      update(nid, { title: "Building dependency graph…", message: "Constructing call & import graph.", progress: 0 });

      await buildGraph(projectId, (job) => {
        setJobProgress(job.progress);
        update(nid, { progress: job.progress, message: `Graph build… ${job.progress}%` });
      });
      setGraphBuilt(true);

      update(nid, { type: "success", title: "Ready!", message: "Index and graph built. You can now analyze diffs." });

      if (selectedFile?.language === "python" && selectedFile.git_status !== "D") {
        const symbolData = await getProjectSymbols(projectId, selectedFile.path);
        if (request === fileRequest.current) setSymbols(symbolData.symbols);
      }

    } catch (err) {
      const msg = err instanceof Error ? err.message : "Indexing failed";
      setError(msg);
      update(nid, { type: "error", title: "Indexing failed", message: msg });

    } finally {
      setIndexing(false);
      setIndexStep("");
      setJobProgress(0);
    }
  }

  useEffect(() => {
    let active = true;

    async function loadProject() {
      try {
        const [projectData, { tree: projectTree }, statusData, hasGraph] = await Promise.all([
          getProject(projectId),
          getProjectTree(projectId),
          getIndexStatus(projectId),
          getGraphData(projectId).then(() => true, () => false),
        ]);
        if (!active) return;

        setProject(projectData);
        setTree(projectTree);
        setIndexStatus(statusData.indexing_status);
        setIndexSummary(statusData.summary);
        setGraphBuilt(hasGraph);

        const first = treeFiles(projectTree).find(
          (file) => file.language === "python" && file.git_status !== "D"
        );
        if (first) {
          const parents = first.path.split("/").slice(0, -1);
          setExpanded(new Set(parents.map((_, index) => parents.slice(0, index + 1).join("/"))));
          void selectFile(first);
        }
      } catch (err) {
        if (active) setError(err instanceof Error ? err.message : "Unable to load project");
      } finally {
        if (active) setLoading(false);
      }
    }

    void loadProject();
    return () => {
      active = false;
    };
  }, [projectId, selectFile]);

  function jumpToSymbol(symbol: Symbol) {

    editorRef.current?.revealLineInCenter(
      symbol.start_line
    );

    editorRef.current?.setPosition({
      lineNumber: symbol.start_line,
      column: 1,
    });

    editorRef.current?.focus();
  }

  function toggleFolder(path: string) {
    setExpanded((previous) => {
      const next = new Set(previous);
      if (next.has(path)) next.delete(path);
      else next.add(path);
      return next;
    });
  }

  const query = search.trim().toLowerCase();
  const filteredTree = filterTree(tree, query);
  const fileCount = treeFiles(tree).length;

  if (loading) {

    return (
      <div className="explorer-loading">
        <Loader2 className="spin" size={30} />
        Loading repository...
      </div>
    );
  }

  if (!project) {

    return (
      <div className="explorer-loading">
        {error || "Project not found"}
        <button onClick={() => navigate("/")}>
          Return to dashboard
        </button>
      </div>
    );
  }

  return (

    <div className="explorer-shell">

      {/* Top navigation */}

      <header className="explorer-topbar">

        <button
          className="back-button"
          onClick={() => navigate("/")}
        >
          <ArrowLeft size={17} />
          Dashboard
        </button>

        <div className="explorer-project-title">
          <Code2 size={18} />
          <strong>{project.name}</strong>
          <span>/</span>
          <span>{selectedFile?.path || "Repository"}</span>
        </div>

        <div className="explorer-top-actions">

          <button
            className="analyze-diff-btn"
            onClick={() => navigate(`/projects/${projectId}/workflow`)}
            title="Open mobile-friendly Dev+Ops Workflow, Watchdog, and Manager Approvals"
          >
            Mobile DevOps
          </button>

          <button
            className="analyze-diff-btn"
            onClick={() => navigate(`/projects/${projectId}/analyze`)}
            disabled={!graphBuilt}
            title={
              !graphBuilt
                ? "Index & build the graph first before analyzing a diff"
                : "Analyze a Git diff for change impact"
            }
          >
            <GitCompare size={14} />
            Analyze Diff
          </button>

          <button
            className="analyze-diff-btn"
            onClick={() => navigate(`/projects/${projectId}/graph`)}
            disabled={!graphBuilt}
            title={
              !graphBuilt
                ? "Index & build the graph first to view it"
                : "View the dependency graph"
            }
          >
            <GitMerge size={14} />
            View Graph
          </button>

          <span className={`index-badge ${indexStatus}`}>
            {indexStatus}
          </span>

          <span className={`index-badge ${graphBuilt ? "completed" : "pending"}`}>
            {graphBuilt ? "graph ✓" : "no graph"}
          </span>

          <button
            className="index-button"
            onClick={runIndexing}
            disabled={indexing}
          >
            {indexing ? (
              <Loader2 size={15} className="spin" />
            ) : (
              <Sparkles size={15} />
            )}

            {indexing
              ? indexStep === "building"
                ? `Building graph… ${jobProgress}%`
                : `Indexing… ${jobProgress}%`
              : "Index & Build Graph"}
          </button>

        </div>

      </header>

      {/* Workspace */}

      <div className="explorer-workspace">

        {/* File explorer */}

        <aside className="file-sidebar">

          <div className="panel-heading">
            <span>EXPLORER</span>
            <button
              className="tree-refresh"
              aria-label="Refresh file tree"
              title="Refresh file tree"
              onClick={refreshTree}
              disabled={refreshingTree}
            >
              <RefreshCw size={15} className={refreshingTree ? "spin" : undefined} />
            </button>
          </div>

          <div className="repository-info">
            <Folder size={16} />
            <strong>{project.name}</strong>
          </div>

          <div className="file-search">
            <Search size={14} />

            <input
              value={search}
              onChange={(event) =>
                setSearch(event.target.value)
              }
              placeholder="Search files..."
              aria-label="Search files"
            />
          </div>

          <div className="file-list">

            {filteredTree.length ? (
              <FileTree
                nodes={filteredTree}
                expanded={expanded}
                searching={Boolean(query)}
                selectedPath={selectedFile?.path}
                onToggle={toggleFolder}
                onSelect={selectFile}
              />
            ) : (
              <p className="no-files">{query ? "No matching files" : "No files"}</p>
            )}

          </div>

          <div className="sidebar-file-count">
            {fileCount} {fileCount === 1 ? "file" : "files"}
          </div>

        </aside>

        {/* Code editor */}

        <main className="code-workspace">

          <div className="editor-tab">
            <FileCode2 size={15} />
            <span>{selectedFile?.path || "Select a file"}</span>
            {selectedFile && selectedFile.size !== null && (
              <small>{selectedFile.size.toLocaleString()} bytes</small>
            )}
            {dirty && <small>Unsaved</small>}
            {selectedFile && selectedFile.git_status !== "D" && <button onClick={() => void persist()} aria-label="Save file">Save</button>}
            {selectedFile && <button onClick={() => void revertProjectFile(projectId, selectedFile.path).then(() => { setChangesRefresh((value) => value + 1); return refreshTree(); })} aria-label="Revert file">Revert</button>}
            {selectedFile && <button onClick={() => void deleteProjectFile(projectId, selectedFile.path).then(() => { setChangesRefresh((value) => value + 1); return refreshTree(); })} aria-label="Delete file">Delete</button>}
          </div>

          {selectedFile && selectedContent !== null ? (

            <Editor
              height="100%"
              language={selectedFile.language}
              theme="vs-dark"
              value={selectedContent}
              onMount={(editor) => {
                editorRef.current = editor;
              }}
              onChange={(value) => { setSelectedContent(value ?? ""); setDirty(true); }}
              options={{
                readOnly: false,
                minimap: { enabled: false },
                fontSize: 13,
                lineNumbers: "on",
                scrollBeyondLastLine: false,
                automaticLayout: true,
                wordWrap: "on",
                padding: {
                  top: 18,
                  bottom: 18,
                },
              }}
            />

          ) : (

            <div className="editor-empty">
              <Code2 size={35} />
              <p>{previewLoading
                ? "Loading file…"
                : selectedFile?.git_status === "D"
                  ? "This file was deleted from the working copy."
                  : selectedFile
                    ? "Preview unavailable."
                    : "Select a file to view its contents."}</p>
            </div>

          )}

          {error && (
            <div className="explorer-error">
              {error}
            </div>
          )}

        </main>

        {/* Symbol panel */}

        <aside className="symbol-sidebar">
          <ChangesPanel projectId={projectId} refreshKey={changesRefresh} onOpen={(path) => { const file = treeFiles(tree).find((item) => item.path === path); if (file) void selectFile(file); }} />

          <div className="panel-heading">
            <span>CODE STRUCTURE</span>
            <Terminal size={15} />
          </div>

          {indexStatus !== "completed" &&
            indexStatus !== "partial" ? (

            <div className="symbol-empty">
              <Sparkles size={25} />

              <h3>Index your repository</h3>

              <p>
                RippleGraph will identify functions,
                classes, imports and calls.
              </p>

              <button
                className="index-button"
                onClick={runIndexing}
                disabled={indexing}
              >
                {indexing ? "Indexing..." : "Start indexing"}
              </button>
            </div>

          ) : (

            <div className="symbol-list">

              <div className="symbol-summary">
                {symbols.length} symbols in this file
              </div>

              {symbols.map((symbol) => (

                <button
                  key={symbol.symbol_id}
                  className="symbol-item"
                  onClick={() => jumpToSymbol(symbol)}
                >

                  <Code2 size={15} />

                  <div>
                    <strong>{symbol.name}</strong>

                    <span>
                      {symbol.type} · Line {symbol.start_line}
                    </span>
                  </div>

                  <ChevronRight size={13} />

                </button>

              ))}

              {symbols.length === 0 && (
                <div className="no-symbols">
                  No functions or classes found in this file.
                </div>
              )}

            </div>

          )}

          {indexSummary && (
            <div className="index-summary">

              <div className="panel-heading">
                <span>INDEX SUMMARY</span>
                <RefreshCw size={14} />
              </div>

              <div className="summary-row">
                <span>Indexed files</span>
                <strong>{indexSummary.indexed_files}</strong>
              </div>

              <div className="summary-row">
                <span>Functions & classes</span>
                <strong>{indexSummary.total_symbols}</strong>
              </div>

              <div className="summary-row">
                <span>Imports</span>
                <strong>{indexSummary.total_imports}</strong>
              </div>

              <div className="summary-row">
                <span>Function calls</span>
                <strong>{indexSummary.total_calls}</strong>
              </div>

              <div className="summary-row">
                <span>Parsing errors</span>
                <strong>{indexSummary.failed_files}</strong>
              </div>

            </div>
          )}

        </aside>

      </div>

    </div>
  );
}

export default ProjectExplorer;
