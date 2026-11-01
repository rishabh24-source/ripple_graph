import { BrowserRouter, Routes, Route } from "react-router-dom";

import App from "./App";
import ProjectExplorer from "./pages/ProjectExplorer";

function AppRouter() {

    return (
        <BrowserRouter>
            <Routes>

                <Route path="/" element={<App />} />

                <Route
                    path="/projects/:projectId"
                    element={<ProjectExplorer />}
                />

            </Routes>
        </BrowserRouter>
    );
}

export default AppRouter;