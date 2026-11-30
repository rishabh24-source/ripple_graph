import { lazy, Suspense, Component, type ReactNode } from "react";
import { BrowserRouter, Routes, Route } from "react-router-dom";
import App from "./App";
const ProjectExplorer = lazy(() => import("./pages/ProjectExplorer"));
const ChangeAnalysis = lazy(() => import("./pages/ChangeAnalysis"));
const DependencyGraph = lazy(() => import("./pages/DependencyGraph"));
class AppErrorBoundary extends Component<{ children: ReactNode }, { error: boolean }> {
  state = { error: false };
  static getDerivedStateFromError() { return { error: true }; }
  render() { return this.state.error ? <main role="alert">The application could not load. Refresh to try again.</main> : this.props.children; }
}

function AppRouter() {
  return (
    <AppErrorBoundary><BrowserRouter>
      <Routes>
        <Route path="/" element={<App />} />
        <Route path="/projects/:projectId" element={<Suspense fallback={<p>Loading workspace…</p>}><ProjectExplorer /></Suspense>} />
        <Route path="/projects/:projectId/graph" element={<Suspense fallback={<p>Loading graph…</p>}><DependencyGraph /></Suspense>} />
        <Route path="/projects/:projectId/analyze" element={<Suspense fallback={<p>Loading analysis…</p>}><ChangeAnalysis /></Suspense>} />
      </Routes>
    </BrowserRouter></AppErrorBoundary>
  );
}

export default AppRouter;
