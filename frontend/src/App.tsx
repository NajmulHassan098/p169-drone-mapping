import { useEffect, useState } from "react";
import { BrowserRouter, Navigate, Outlet, Route, Routes, useLocation } from "react-router-dom";

import { Layout } from "./components/Layout";
import { DownloadsPage } from "./pages/DownloadsPage";
import { NewProjectPage } from "./pages/NewProjectPage";
import { ProcessingStatusPage } from "./pages/ProcessingStatusPage";
import { ProjectsPage } from "./pages/ProjectsPage";
import { ResultsPage } from "./pages/ResultsPage";
import { LandingPage } from "./pages/LandingPage";
import { ForgotPasswordPage, ResetPasswordPage, SignInPage, SignUpPage } from "./pages/AuthPages";
import { api } from "./api/client";
import { LoadingState } from "./components/StateViews";

function ProtectedApp() {
  const [status, setStatus] = useState<"loading" | "authed" | "signed-out">("loading");
  const location = useLocation();

  useEffect(() => {
    let active = true;
    api.getAuthMe()
      .then(() => {
        if (active) setStatus("authed");
      })
      .catch(() => {
        if (active) setStatus("signed-out");
      });
    return () => {
      active = false;
    };
  }, [location.pathname]);

  if (status === "loading") return <LoadingState message="Checking your session..." />;
  if (status === "signed-out") {
    return (
      <Navigate
        to="/signin"
        replace
        state={{ from: `${location.pathname}${location.search}${location.hash}` }}
      />
    );
  }
  return <Outlet />;
}

export function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<LandingPage />} />
        <Route path="/signup" element={<SignUpPage />} />
        <Route path="/signin" element={<SignInPage />} />
        <Route path="/forgot-password" element={<ForgotPasswordPage />} />
        <Route path="/reset-password" element={<ResetPasswordPage />} />
        <Route element={<ProtectedApp />}>
          <Route element={<Layout />}>
            <Route path="/projects" element={<ProjectsPage />} />
            <Route path="/new" element={<NewProjectPage />} />
            <Route path="/projects/:projectId/processing" element={<ProcessingStatusPage />} />
            <Route path="/projects/:projectId/results" element={<ResultsPage />} />
            <Route path="/projects/:projectId/downloads" element={<DownloadsPage />} />
            <Route path="*" element={<Navigate to="/projects" replace />} />
          </Route>
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
