import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowUpRight, MapPin, Plus, Search, Trash2 } from "lucide-react";

import { ApiError, api } from "../api/client";
import type { HealthResponse, ProjectSummary } from "../api/types";
import { Alert, Button, Modal, ResponsiveTable } from "../components/ui";
import { EmptyState, ErrorState, LoadingState } from "../components/StateViews";
import { StatusBadge } from "../components/StatusBadge";
import { formatDate } from "../utils/format";

function projectLoadMessage(error: unknown): string {
  if (error instanceof ApiError && error.status >= 500) {
    return "The project service could not respond just now. Please try again.";
  }
  if (error instanceof ApiError && error.status === 404) {
    return "The project service could not find this page. Return to Projects and try again.";
  }
  if (error instanceof Error && error.name === "TypeError") {
    return "Could not connect to the project service. Check your connection and try again.";
  }
  return error instanceof Error
    ? error.message
    : "Could not load projects. Please try again.";
}

function projectOpenPath(project: ProjectSummary): string {
  return project.latest_job_state === "complete"
    ? `/projects/${project.id}/results`
    : `/projects/${project.id}/processing`;
}

export function ProjectsPage() {
  const [projects, setProjects] = useState<ProjectSummary[] | null>(null);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [deleteTarget, setDeleteTarget] = useState<ProjectSummary | null>(null);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [busyDelete, setBusyDelete] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [list, serviceHealth] = await Promise.all([
        api.listProjects(),
        api.getHealth().catch(() => null),
      ]);
      setProjects(list);
      setHealth(serviceHealth);
    } catch (err) {
      setError(projectLoadMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleDelete() {
    if (!deleteTarget) return;
    setBusyDelete(true);
    setDeleteError(null);
    try {
      await api.deleteProject(deleteTarget.id);
      setDeleteTarget(null);
      await load();
    } catch (err) {
      setDeleteError(projectLoadMessage(err));
    } finally {
      setBusyDelete(false);
    }
  }

  const columns = [
    {
      key: "project",
      label: "Project",
      render: (project: ProjectSummary) => (
        <div className="project-cell">
          <strong>{project.name}</strong>
          <span className="field-hint">
            {project.resolved_crs ? `Coordinate system: ${project.resolved_crs}` : "Coordinate system not detected"}
          </span>
        </div>
      ),
    },
    {
      key: "location",
      label: "Location",
      render: (project: ProjectSummary) => (
        <span className="project-location">
          <MapPin size={15} aria-hidden="true" />
          {project.location_label || "Location not provided"}
        </span>
      ),
    },
    {
      key: "images",
      label: "Photos",
      align: "right" as const,
      render: (project: ProjectSummary) => (
        <span className="project-image-count">
          {project.valid_file_count} valid <span aria-hidden="true">/</span> {project.file_count} total
        </span>
      ),
    },
    {
      key: "status",
      label: "Latest job",
      render: (project: ProjectSummary) => (
        <StatusBadge status={project.latest_job_state || project.status} />
      ),
    },
    {
      key: "created",
      label: "Created",
      render: (project: ProjectSummary) => formatDate(project.created_at),
    },
    {
      key: "actions",
      label: " ",
      render: (project: ProjectSummary) => (
        <div className="project-actions">
          <Link className="btn btn-secondary btn-sm" to={projectOpenPath(project)}>
            Open project <ArrowUpRight size={15} aria-hidden="true" />
          </Link>
          <Button
            size="small"
            aria-label={`Delete project ${project.name}`}
            title={`Delete project ${project.name}`}
            onClick={() => {
              setDeleteError(null);
              setDeleteTarget(project);
            }}
          >
            <Trash2 size={15} aria-hidden="true" />
          </Button>
        </div>
      ),
    },
  ];

  const filteredProjects =
    projects?.filter((project) => {
      const query = searchQuery.trim().toLowerCase();
      if (!query) return true;
      return [project.name, project.location_label, project.resolved_crs, project.status]
        .filter(Boolean)
        .some((value) => String(value).toLowerCase().includes(query));
    }) ?? [];

  const completedCount =
    projects?.filter((project) => project.latest_job_state === "complete").length ?? 0;
  const activeCount =
    projects?.filter(
      (project) =>
        project.latest_job_state === "queued" || project.latest_job_state === "running",
    ).length ?? 0;

  return (
    <div className="projects-page">
      <div className="page-header">
        <div>
          <p className="eyebrow">Workspace</p>
          <h1 className="page-title">Projects</h1>
          <p className="page-subtitle">
            Organize aerial photo surveys and open their latest mapping results.
          </p>
        </div>
        <Link to="/new" className="btn btn-primary">
          <Plus size={18} aria-hidden="true" />
          New Project
        </Link>
      </div>

      {health?.status === "degraded" && (
        <Alert tone="warning" className="service-notice">
          <strong>Processing is not fully available.</strong>{" "}
          {!health.engine.reachable
            ? "Projects and photo checks may still be available, but a working NodeODM service is needed to start a reconstruction."
            : "One or more background services are unavailable. You can still view your projects."}
        </Alert>
      )}

      {!loading && !error && projects && projects.length > 0 && (
        <div className="projects-overview">
          <div className="project-summary-grid" aria-label="Project summary">
            <div className="project-summary">
              <span>All projects</span>
              <strong>{projects.length}</strong>
            </div>
            <div className="project-summary">
              <span>Processing</span>
              <strong>{activeCount}</strong>
            </div>
            <div className="project-summary">
              <span>Complete</span>
              <strong>{completedCount}</strong>
            </div>
          </div>
        </div>
      )}

      {loading && <LoadingState message="Loading your mapping projects..." />}
      {!loading && error && (
        <ErrorState
          title="Projects did not load"
          message={error}
          onRetry={() => void load()}
        />
      )}

      {!loading && !error && projects?.length === 0 && (
        <EmptyState
          title="Start your first mapping project"
          message="Create a project, add overlapping aerial photos, and we’ll show the maps and 3D results that the data can support."
          action={
            <Link to="/new" className="btn btn-primary">
              <Plus size={18} aria-hidden="true" />
              Create First Project
            </Link>
          }
        />
      )}

      {!loading && !error && projects && projects.length > 0 && (
        <div className="projects-workspace">
          <div className="projects-toolbar">
            <div>
              <h2 className="section-title">Your mapping projects</h2>
              <p className="section-caption">
                {searchQuery
                  ? `${filteredProjects.length} matching ${filteredProjects.length === 1 ? "project" : "projects"}`
                  : `${projects.length} ${projects.length === 1 ? "project" : "projects"} in this workspace`}
              </p>
            </div>
            <label className="project-search">
              <span className="sr-only">Search projects</span>
              <Search size={18} aria-hidden="true" />
              <input
                type="search"
                value={searchQuery}
                onChange={(event) => setSearchQuery(event.target.value)}
                placeholder="Search projects"
              />
            </label>
          </div>
          {filteredProjects.length > 0 ? (
            <ResponsiveTable
              label="Mapping projects"
              columns={columns}
              rows={filteredProjects}
              getRowKey={(project) => project.id}
            />
          ) : (
            <div className="card search-empty">
              <h3>No matching projects</h3>
              <p>Try a different project name, location, status, or coordinate system.</p>
              <Button onClick={() => setSearchQuery("")}>Clear Search</Button>
            </div>
          )}
        </div>
      )}

      <Modal
        open={Boolean(deleteTarget)}
        title="Delete this project?"
        onClose={() => {
          if (!busyDelete) setDeleteTarget(null);
        }}
        footer={
          <>
            <Button disabled={busyDelete} onClick={() => setDeleteTarget(null)}>
              Keep project
            </Button>
            <Button
              variant="danger"
              disabled={busyDelete}
              onClick={() => void handleDelete()}
            >
              {busyDelete ? "Deleting…" : "Delete project"}
            </Button>
          </>
        }
      >
        <p>
          This will permanently remove{" "}
          <strong>{deleteTarget?.name ?? "this project"}</strong>, its uploaded photos, and its
          saved outputs. This cannot be undone.
        </p>
        {deleteError && <Alert tone="danger">{deleteError}</Alert>}
      </Modal>
    </div>
  );
}
