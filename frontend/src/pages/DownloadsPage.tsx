import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Download } from "lucide-react";

import { api } from "../api/client";
import type { OutputRecord, Project } from "../api/types";
import { EmptyState, ErrorState, LoadingState } from "../components/StateViews";
import { formatBytes, formatDate, OUTPUT_LABELS } from "../utils/format";

export function DownloadsPage() {
  const { projectId = "" } = useParams<{ projectId: string }>();

  const [project, setProject] = useState<Project | null>(null);
  const [outputs, setOutputs] = useState<OutputRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [proj, outs] = await Promise.all([
        api.getProject(projectId),
        api.listOutputs(projectId),
      ]);
      setProject(proj);
      setOutputs(outs);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load downloadable outputs.");
    } finally {
      setLoading(false);
    }
  }, [projectId]);

  useEffect(() => {
    void load();
  }, [load]);

  if (loading) return <LoadingState message="Loading downloads..." />;
  if (error) return <ErrorState message={error} onRetry={() => void load()} />;

  const availableCount = outputs.filter((output) => output.available).length;
  const unavailableCount = outputs.filter((output) => !output.available).length;

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Downloads</h1>
          <p className="page-subtitle">
            {project?.name} · Export real outputs produced by the reconstruction engine.
          </p>
        </div>
        <a
          className="btn btn-secondary"
          href={api.projectReportDownloadUrl(projectId)}
          download={`project-report-${projectId}.pdf`}
        >
          <Download size={16} /> Download PDF project report
        </a>
      </div>

      {outputs.length > 0 && (
        <div className="downloads-summary" aria-label="Download summary">
          <div>
            <span>Available</span>
            <strong>{availableCount}</strong>
          </div>
          <div>
            <span>Unavailable</span>
            <strong>{unavailableCount}</strong>
          </div>
          <div>
            <span>Total records</span>
            <strong>{outputs.length}</strong>
          </div>
        </div>
      )}

      {outputs.length === 0 ? (
        <EmptyState
          title="Nothing to download yet"
          message="No reconstruction outputs have been saved for this project."
          action={
            <Link to={`/projects/${projectId}/processing`} className="btn btn-primary">
              View Processing Status
            </Link>
          }
        />
      ) : (
        <div className="card" style={{ padding: 0, overflowX: "auto" }}>
          <table>
            <thead>
              <tr>
                <th>Output</th>
                <th>Format</th>
                <th>CRS</th>
                <th>Size</th>
                <th>Created</th>
                <th>Status / Action</th>
              </tr>
            </thead>
            <tbody>
              {outputs.map((o) => (
                <tr key={o.id}>
                  <td>
                    <strong>{OUTPUT_LABELS[o.output_type] || o.output_type}</strong>
                    {!o.available && o.unavailable_reason && (
                      <div className="field-hint">{o.unavailable_reason}</div>
                    )}
                  </td>
                  <td>{o.available ? o.format.toUpperCase() : "—"}</td>
                  <td>{o.crs || "Not georeferenced"}</td>
                  <td>{formatBytes(o.size_bytes)}</td>
                  <td>{formatDate(o.created_at)}</td>
                  <td>
                    {o.available ? (
                      <a
                        className="btn btn-primary btn-sm"
                        href={api.outputDownloadUrl(o.id)}
                      >
                        <Download size={14} /> Download
                      </a>
                    ) : (
                      <span className="badge badge-warning">Unavailable</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
