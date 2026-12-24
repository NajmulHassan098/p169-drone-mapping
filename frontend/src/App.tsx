import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import { Layout } from "./components/Layout";
import { DownloadsPage } from "./pages/DownloadsPage";
import { NewProjectPage } from "./pages/NewProjectPage";
import { ProcessingStatusPage } from "./pages/ProcessingStatusPage";
import { ProjectsPage } from "./pages/ProjectsPage";
import { ResultsPage } from "./pages/ResultsPage";

export function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<ProjectsPage />} />
          <Route path="new" element={<NewProjectPage />} />
          <Route path="projects/:projectId/processing" element={<ProcessingStatusPage />} />
          <Route path="projects/:projectId/results" element={<ResultsPage />} />
          <Route path="projects/:projectId/downloads" element={<DownloadsPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
