import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { RefreshCw, StopCircle } from "lucide-react";

import { api } from "../api/client";
import type { Job, JobLog, Project } from "../api/types";
import { EmptyState, ErrorState, LoadingState } from "../components/StateViews";
import { StatusBadge } from "../components/StatusBadge";
import { formatDate, formatDuration } from "../utils/format";

export function ProcessingStatusPage() {
  const { projectId = "" } = useParams<{ projectId: string }>();
  const [searchParams] = useSearchParams();
  const preferredJobId = searchParams.get("job");

  const [project, setProject] = useState<Project | null>(null);
  const [job, setJob] = useState<Job | null>(null);
  const [logs, setLogs] = useState<JobLog[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [reconnecting, setReconnecting] = useState(false);

  const lastLogIdRef = useRef(0);

  const loadOnce = useCallback(async () => {
    try {
      const [proj, jobs] = await Promise.all([
        api.getProject(projectId),
        api.listProjectJobs(projectId),
      ]);
      setProject(proj);
      const selected =
        (preferredJobId && jobs.find((j) => j.id === preferredJobId)) || jobs[0] || null;
      setJob(selected);
      setReconnecting(false);
      setError(null);

      if (selected) {
        const fresh = await api.getJobLogs(selected.id, lastLogIdRef.current);
        if (fresh.length > 0) {
          lastLogIdRef.current = fresh[fresh.length - 1].id;
          setLogs((prev) => [...prev, ...fresh]);
        }
      }
    } catch (err) {
      if (job) {
        setReconnecting(true);
      } else {
        setError(err instanceof Error ? err.message : "Could not load processing status.");
      }
    } finally {
      setLoading(false);
    }
  }, [projectId, preferredJobId, job]);

  useEffect(() => {
    lastLogIdRef.current = 0;
    setLogs([]);
    setLoading(true);
    void loadOnce();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId, preferredJobId]);

  useEffect(() => {
    if (!job || (job.state !== "queued" && job.state !== "running")) return;
    const timer = window.setInterval(() => {
      void loadOnce();
    }, 3000);
    return () => window.clearInterval(timer);
  }, [job, loadOnce]);

  async function handleCancel() {
    if (!job) return;
    setActionError(null);
    try {
      const updated = await api.cancelJob(job.id);
      setJob(updated);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Could not cancel job.");
    }
  }

  async function handleRetry() {
    if (!job) return;
    setActionError(null);
    try {
      const retried = await api.retryJob(job.id);
      lastLogIdRef.current = 0;
      setLogs([]);
      setJob(retried);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Could not retry job.");
    }
  }

  if (loading) return <LoadingState message="Loading processing status..." />;
  if (error) return <ErrorState message={error} onRetry={() => void loadOnce()} />;
  if (!job) {
    return (
      <EmptyState
        title="No processing jobs yet"
        message="This project has not been submitted to the reconstruction engine yet."
        action={
          <Link to="/new" className="btn btn-primary">
            Start a New Project
          </Link>
        }
      />
    );
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Processing Status</h1>
          <p className="page-subtitle">
            {project?.name || "Project"} · Attempt #{job.attempt_number}
          </p>
        </div>
        <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
          {(job.state === "queued" || job.state === "running") && (
            <button className="btn btn-danger" onClick={() => void handleCancel()}>
              <StopCircle size={16} /> Cancel Job
            </button>
          )}
          {(job.state === "failed" || job.state === "cancelled") && (
            <button className="btn btn-primary" onClick={() => void handleRetry()}>
              <RefreshCw size={16} /> Retry Job
            </button>
          )}
          {job.state === "complete" && (
            <Link to={`/projects/${projectId}/results`} className="btn btn-primary">
              View Results
            </Link>
          )}
        </div>
      </div>

      {reconnecting && (
        <div className="banner banner-warning">
          Reconnecting to processing service... Progress will update automatically once reachable.
        </div>
      )}
      {actionError && <div className="banner banner-danger">{actionError}</div>}
      {job.error_message && (
        <div className="banner banner-danger">
          <strong>Error:</strong> {job.error_message}
        </div>
      )}

      <div className="processing-state-tracker" aria-label="Job state">
        {(["queued", "running", "complete", "failed", "cancelled"] as const).map((state) => (
          <div
            key={state}
            className={`processing-state-step ${job.state === state ? "current" : ""} ${job.state === state ? `state-${state}` : ""}`}
            aria-current={job.state === state ? "step" : undefined}
          >
            <span className="processing-state-dot" aria-hidden="true" />
            <strong>{state.charAt(0).toUpperCase() + state.slice(1)}</strong>
            {job.state === state && <span className="processing-state-current">Current</span>}
          </div>
        ))}
      </div>

      <div className="card">
        <div className="processing-progress-header">
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <strong>State:</strong>
            <StatusBadge status={job.state} />
          </div>
          <strong>{job.progress_pct}%</strong>
        </div>
        <div className="progress-track">
          <div className="progress-fill" style={{ width: `${job.progress_pct}%` }} />
        </div>

        <div className="processing-metrics" style={{ marginTop: 18 }}>
          <div className="processing-metric">
            <div className="field-hint">Started</div>
            <strong>{formatDate(job.started_at)}</strong>
          </div>
          <div className="processing-metric">
            <div className="field-hint">Elapsed Time</div>
            <strong>{formatDuration(job.started_at, job.ended_at)}</strong>
          </div>
          <div className="processing-metric">
            <div className="field-hint">Images (Registered / Input)</div>
            <strong>
              {job.registered_image_count !== null ? job.registered_image_count : "—"} /{" "}
              {job.input_image_count}
            </strong>
          </div>
          <div className="processing-metric">
            <div className="field-hint">Engine</div>
            <strong>{job.engine_name}</strong>
          </div>
          <div className="processing-metric">
            <div className="field-hint">Disk Used</div>
            <strong>{job.disk_used_mb !== null ? `${job.disk_used_mb} MB` : "—"}</strong>
          </div>
          <div className="processing-metric">
            <div className="field-hint">Peak Worker RAM</div>
            <strong>{job.peak_ram_mb !== null ? `${job.peak_ram_mb} MB` : "—"}</strong>
          </div>
        </div>
      </div>

      <details className="card processing-logs">
        <summary>
          <span>Processing logs</span>
          <span className="upload-file-count">{logs.length} lines</span>
        </summary>
        {logs.length === 0 ? (
          <p className="field-hint" style={{ margin: 0 }}>
            No log lines reported yet.
          </p>
        ) : (
          <div className="log-box">
            {logs.map((line, index) => (
              <div key={`${line.id}-${line.created_at}-${index}`}>
                [{line.source}] {line.level.toUpperCase()}: {line.message}
              </div>
            ))}
          </div>
        )}
      </details>
    </div>
  );
}
