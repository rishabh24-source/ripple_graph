import { useEffect, useState, useRef } from "react";
import { useNavigate, useParams } from "react-router-dom";

import Editor from "@monaco-editor/react";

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
  getProjectFiles,
  getFileContent,
  getProjectSymbols,
  indexProject,
  getIndexStatus,
  buildGraph,
  type Project,
  type ProjectFile,
  type Symbol,
} from "../services/api";

import "./ProjectExplorer.css";


function ProjectExplorer() {

  const { projectId } = useParams();
  const navigate = useNavigate();

  const [project, setProject] = useState<Project | null>(null);
  const [files, setFiles] = useState<ProjectFile[]>([]);
  const [symbols, setSymbols] = useState<Symbol[]>([]);

  const [selectedFile, setSelectedFile] = useState("");
  const [selectedContent, setSelectedContent] = useState("");

  const [indexStatus, setIndexStatus] = useState("pending");
  const [indexSummary, setIndexSummary] = useState<any>(null);

  const [graphBuilt, setGraphBuilt] = useState(false);
  const [indexStep, setIndexStep] = useState(""); // "indexing" | "building" | ""

  const [loading, setLoading] = useState(true);
  const [indexing, setIndexing] = useState(false);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");

  const editorRef = useRef<any>(null);

  async function loadProject() {

    if (!projectId) return;

    setLoading(true);
    setError("");

    try {

      const [projectData, fileData, statusData] =
        await Promise.all([
          getProject(projectId),
          getProjectFiles(projectId),
          getIndexStatus(projectId),
        ]);

      setProject(projectData);
      setFiles(fileData.files);

      setIndexStatus(statusData.indexing_status);
      setIndexSummary(statusData.summary);

      // Check whether a dependency graph has already been built
      try {
        const graphResp = await fetch(
          `http://localhost:8000/api/v1/projects/${projectId}/graph`
        );
        if (graphResp.ok) setGraphBuilt(true);
      } catch {
        // no graph yet — that's fine
      }

      if (fileData.files.length > 0) {
        await selectFile(fileData.files[0].path);
      }

    } catch (err) {

      setError(
        err instanceof Error
          ? err.message
          : "Unable to load project"
      );

    } finally {
      setLoading(false);
    }
  }

  async function selectFile(path: string) {

  if (!projectId) return;

  setSelectedFile(path);
  setError("");
  setSymbols([]);

  try {

    const fileData = await getFileContent(projectId, path);

    setSelectedContent(fileData.content);

    try {
      const symbolData = await getProjectSymbols(
        projectId,
        path
      );

      setSymbols(symbolData.symbols);

    } catch {
      // Repository may not have been indexed yet.
      setSymbols([]);
    }

  } catch (err) {

    setError(
      err instanceof Error
        ? err.message
        : "Unable to open file"
    );
  }
}

  async function runIndexing() {

    if (!projectId) return;

    setIndexing(true);
    setIndexStep("indexing");
    setError("");

    try {

      const result = await indexProject(projectId);

      setIndexStatus(result.status);
      setIndexSummary(result.summary);

      // Auto-build dependency graph right after indexing
      setIndexStep("building");
      await buildGraph(projectId);
      setGraphBuilt(true);

      if (selectedFile) {
        const symbolData = await getProjectSymbols(
          projectId,
          selectedFile
        );

        setSymbols(symbolData.symbols);
      }

    } catch (err) {

      setError(
        err instanceof Error
          ? err.message
          : "Indexing failed"
      );

    } finally {
      setIndexing(false);
      setIndexStep("");
    }
  }

  useEffect(() => {
    loadProject();
  }, [projectId]);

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

  const filteredFiles = files.filter((file) =>
    file.path.toLowerCase().includes(search.toLowerCase())
  );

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
          <span>{selectedFile || "Repository"}</span>
        </div>

        <div className="explorer-top-actions">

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
                ? "Building graph…"
                : "Indexing…"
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
            <FolderOpen size={15} />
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
            />
          </div>

          <div className="file-list">

            {filteredFiles.map((file) => (

              <button
                key={file.path}
                className={
                  selectedFile === file.path
                    ? "file-item selected"
                    : "file-item"
                }
                onClick={() => selectFile(file.path)}
                title={file.path}
              >

                <FileCode2 size={15} />
                <span>{file.path}</span>

              </button>

            ))}

            {filteredFiles.length === 0 && (
              <p className="no-files">No matching files</p>
            )}

          </div>

          <div className="sidebar-file-count">
            {files.length} Python files
          </div>

        </aside>

        {/* Code editor */}

        <main className="code-workspace">

          <div className="editor-tab">
            <FileCode2 size={15} />
            {selectedFile || "Select a file"}
          </div>

          {selectedFile ? (

            <Editor
              height="100%"
              language="python"
              theme="vs-dark"
              value={selectedContent}
              onMount={(editor) => {
                editorRef.current = editor;
              }}
              options={{
                readOnly: true,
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
              <p>Select a Python file to view its source.</p>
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