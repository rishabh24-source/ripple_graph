import { BrowserRouter, Routes, Route } from "react-router-dom";
import App from "./App";
import ProjectExplorer from "./pages/ProjectExplorer";
import ChangeAnalysis from "./pages/ChangeAnalysis";
import DependencyGraph from "./pages/DependencyGraph";

function AppRouter() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<App />} />
        <Route path="/projects/:projectId" element={<ProjectExplorer />} />
        <Route path="/projects/:projectId/graph" element={<DependencyGraph />} />
        <Route path="/projects/:projectId/analyze" element={<ChangeAnalysis />} />
      </Routes>
    </BrowserRouter>
  );
}

export default AppRouter;
