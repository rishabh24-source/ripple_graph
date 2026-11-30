import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";

import {
  Activity,
  ArrowUpRight,
  CheckCircle2,
  Code2,
  FileCode2,
  FolderGit2,
  GitBranch,
  LayoutDashboard,
  Loader2,
  Plus,
  ShieldCheck,
  UploadCloud,
  X,
} from "lucide-react";

import {
  getProjects,
  importGitRepository,
  uploadProject,
  type Project,
} from "./services/api";

import "./App.css";

function App() {
  const navigate = useNavigate();
  const [projects, setProjects] = useState<Project[]>([]);
  const [selectedTab, setSelectedTab] = useState("zip");
  const [gitUrl, setGitUrl] = useState("");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const fileInput = useRef<HTMLInputElement>(null);

  async function loadProjects() {
    try {
      const data = await getProjects();
      setProjects(data);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to load projects"
      );
    }
  }

  useEffect(() => {
    // oxlint-disable-next-line react/set-state-in-effect -- Fetch results synchronize local state with the API.
    loadProjects();
  }, []);

  async function handleUpload() {
    if (!selectedFile) {
      setError("Please select a ZIP file first.");
      return;
    }

    setLoading(true);
    setError("");
    setSuccess("");

    try {
      const project = await uploadProject(selectedFile);

      setProjects((previous) => [
        project,
        ...previous.filter((item) => item.id !== project.id),
      ]);

      setSelectedFile(null);
      setSuccess("Project imported successfully!");
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Project upload failed"
      );
    } finally {
      setLoading(false);
    }
  }

  async function handleGitImport() {
    if (!gitUrl.trim()) {
      setError("Enter a Git repository URL.");
      return;
    }

    setLoading(true);
    setError("");
    setSuccess("");

    try {
      const project = await importGitRepository(gitUrl);

      setProjects((previous) => [
        project,
        ...previous.filter((item) => item.id !== project.id),
      ]);

      setGitUrl("");
      setSuccess("Git repository imported successfully!");
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Git import failed"
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="app-shell">

      <aside className="sidebar">
        <div className="brand">
          <div className="brand-icon">
            <Activity size={23} />
          </div>

          <div>
            <h2>RippleGraph</h2>
            <span>Developer Intelligence</span>
          </div>
        </div>

        <div className="nav-section">
          <p className="nav-heading">WORKSPACE</p>

          <button className="nav-item active">
            <LayoutDashboard size={18} />
            Dashboard
          </button>

          <button
            className="nav-item"
            onClick={() =>
              document.getElementById("projects")?.scrollIntoView({
                behavior: "smooth",
              })
            }
          >
            <FolderGit2 size={18} />
            Projects
          </button>
        </div>

        <div className="sidebar-bottom">
          <div className="system-status">
            <span className="status-dot" />
            <span>Analysis engine ready</span>
          </div>

          <p>RippleGraph v1.0</p>
        </div>
      </aside>

      <main className="main-content">

        <header className="topbar">
          <div className="breadcrumb">
            Workspace <span>/</span> Dashboard
          </div>

          <div className="topbar-right">
            <button
              type="button"
              className="environment-label"
              onClick={() => navigate("/workflow")}
              style={{ cursor: "pointer" }}
            >
              MOBILE DEVOPS &amp; WATCHDOG
            </button>
            <span className="environment-label">
              PYTHON ENVIRONMENT
            </span>

            <div className="avatar">RG</div>
          </div>
        </header>

        <div className="page-content">

          <section className="welcome-section">
            <div>
              <p className="eyebrow">
                DEVELOPER WORKSPACE
              </p>

              <h1>Understand the impact of every change.</h1>

              <p className="welcome-description">
                Analyse your Python repository, identify
                dependencies and predict what could be
                affected before you merge.
              </p>
            </div>

            <div className="welcome-icon">
              <Activity size={65} strokeWidth={1.2} />
            </div>
          </section>

          <section className="import-section">

            <div className="section-heading">
              <div>
                <h2>Import a project</h2>
                <p>
                  Start by uploading a project or connecting
                  a Git repository.
                </p>
              </div>

              <span className="supported-label">
                <ShieldCheck size={15} />
                Python supported
              </span>
            </div>

            <div className="import-card">

              <div className="import-tabs">

                <button
                  className={
                    selectedTab === "zip" ? "tab active-tab" : "tab"
                  }
                  onClick={() => {
                    setSelectedTab("zip");
                    setError("");
                  }}
                >
                  <UploadCloud size={17} />
                  Upload ZIP
                </button>

                <button
                  className={
                    selectedTab === "git" ? "tab active-tab" : "tab"
                  }
                  onClick={() => {
                    setSelectedTab("git");
                    setError("");
                  }}
                >
                  <GitBranch size={17} />
                  Git Repository
                </button>

              </div>

              {selectedTab === "zip" ? (

                <div
                  className="upload-area"
                  onDragOver={(event) => event.preventDefault()}
                  onDrop={(event) => {
                    event.preventDefault();

                    const file = event.dataTransfer.files[0];

                    if (file?.name.toLowerCase().endsWith(".zip")) {
                      setSelectedFile(file);
                      setError("");
                    } else {
                      setError("Please upload a ZIP archive.");
                    }
                  }}
                  onClick={() => fileInput.current?.click()}
                >

                  <input
                    ref={fileInput}
                    type="file"
                    accept=".zip,application/zip"
                    hidden
                    onChange={(event) => {
                      setSelectedFile(
                        event.target.files?.[0] || null
                      );
                      setError("");
                    }}
                  />

                  <div className="upload-icon">
                    <UploadCloud size={27} />
                  </div>

                  <h3>
                    {selectedFile
                      ? selectedFile.name
                      : "Drop your project here"}
                  </h3>

                  <p>
                    {selectedFile
                      ? `${(selectedFile.size / 1024 / 1024).toFixed(2)} MB`
                      : "or click to browse your files"}
                  </p>

                  <span>ZIP files · Maximum 100 MB</span>

                </div>

              ) : (

                <div className="git-import-area">

                  <div className="git-icon">
                    <GitBranch size={25} />
                  </div>

                  <h3>Connect a Git repository</h3>

                  <p>
                    Import a public Python repository using its
                    HTTPS Git URL.
                  </p>

                  <div className="git-input-row">
                    <input
                      value={gitUrl}
                      onChange={(event) =>
                        setGitUrl(event.target.value)
                      }
                      placeholder="https://github.com/username/repository.git"
                    />

                    <button
                      className="primary-button"
                      onClick={handleGitImport}
                      disabled={loading}
                    >
                      {loading ? (
                        <Loader2 className="spin" size={17} />
                      ) : (
                        <Plus size={17} />
                      )}
                      Import
                    </button>
                  </div>

                </div>

              )}

              {error && (
                <div className="feedback error">
                  <X size={16} />
                  {error}
                </div>
              )}

              {success && (
                <div className="feedback success">
                  <CheckCircle2 size={16} />
                  {success}
                </div>
              )}

              {selectedTab === "zip" && (
                <div className="import-footer">
                  <span>
                    <ShieldCheck size={15} />
                    Source code is not executed during import.
                  </span>

                  <button
                    className="primary-button"
                    onClick={handleUpload}
                    disabled={loading || !selectedFile}
                  >
                    {loading ? (
                      <Loader2 className="spin" size={17} />
                    ) : (
                      <UploadCloud size={17} />
                    )}
                    Import Project
                  </button>
                </div>
              )}

            </div>
          </section>

          <section className="projects-section" id="projects">

            <div className="section-heading">
              <div>
                <h2>Your projects</h2>
                <p>
                  Repositories imported into RippleGraph.
                </p>
              </div>

              <button
                className="refresh-button"
                onClick={loadProjects}
              >
                Refresh
              </button>
            </div>

            {projects.length === 0 ? (

              <div className="empty-state">
                <div className="empty-icon">
                  <FolderGit2 size={27} />
                </div>

                <h3>No projects yet</h3>

                <p>
                  Import your first Python repository to
                  get started with RippleGraph.
                </p>
              </div>

            ) : (

              <div className="project-grid">

                {projects.map((project) => (

                  <article className="project-card" key={project.id}>

                    <div className="project-card-top">
                      <div className="project-icon">
                        <Code2 size={21} />
                      </div>

                      <span className="project-status">
                        <span className="status-dot" />
                        Imported
                      </span>
                    </div>

                    <h3>{project.name}</h3>

                    <p className="project-source">
                      {project.source === "git"
                        ? "Git repository"
                        : "Uploaded ZIP"}
                    </p>

                    <div className="project-stats">

                      <div>
                        <FileCode2 size={15} />
                        <strong>
                          {project.statistics.python_files_count}
                        </strong>
                        <span>Python files</span>
                      </div>

                      <div>
                        <FolderGit2 size={15} />
                        <strong>
                          {project.statistics.total_files}
                        </strong>
                        <span>Total files</span>
                      </div>

                    </div>

                    <button
                      className="project-action"
                      onClick={() => navigate(`/projects/${project.id}`)}
                    >
                      Open project
                      <ArrowUpRight size={17} />
                    </button>

                  </article>

                ))}

              </div>

            )}

          </section>

        </div>

      </main>
    </div>
  );
}

export default App;
