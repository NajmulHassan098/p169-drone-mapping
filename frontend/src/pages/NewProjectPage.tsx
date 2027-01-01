import { useRef, useState } from "react";
import type { DragEvent } from "react";
import { useNavigate } from "react-router-dom";
import { ChevronDown, ChevronRight, FileImage, Trash2, UploadCloud } from "lucide-react";

import { api } from "../api/client";
import type { OutputType, Project, UploadedFile, UploadSession, ValidationRun } from "../api/types";
import { Alert, Button } from "../components/ui";
import { formatBytes, OUTPUT_LABELS } from "../utils/format";

interface PendingUpload {
  localId: string;
  file: File;
  name: string;
  size: number;
  progress: number;
  error: string | null;
  thumbnailUrl: string | null;
  uploadSession: UploadSession | null;
}

function uploadErrorMessage(error: unknown): string {
  if (error instanceof TypeError || (error instanceof Error && error.message === "Failed to fetch")) {
    return "Could not reach the mapping service. Check that the backend is running, then retry.";
  }
  if (error instanceof Error && /^\s*Request failed \(5\d\d\)\.\s*$/.test(error.message)) {
    return "The mapping service could not complete this request. Check that it is running, then retry.";
  }
  return error instanceof Error ? error.message : "The photo could not be uploaded. Please retry.";
}

const ALL_OUTPUTS: { key: OutputType; desc: string }[] = [
  { key: "orthomosaic", desc: "Stitched top-down map (GeoTIFF, requires GPS)" },
  { key: "dsm", desc: "Surface heights including buildings & trees (requires GPS)" },
  { key: "dtm", desc: "Bare-ground elevation model (requires GPS)" },
  { key: "pointcloud", desc: "3D points exported as LAZ/LAS" },
  { key: "mesh", desc: "Textured 3D surface model" },
];

export function NewProjectPage() {
  const navigate = useNavigate();
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [name, setName] = useState("");
  const [locationLabel, setLocationLabel] = useState("");
  const [requestedCrs, setRequestedCrs] = useState("auto");
  const [project, setProject] = useState<Project | null>(null);

  const [files, setFiles] = useState<UploadedFile[]>([]);
  const [pending, setPending] = useState<PendingUpload[]>([]);
  const [validation, setValidation] = useState<ValidationRun | null>(null);

  const [selectedOutputs, setSelectedOutputs] = useState<OutputType[]>([
    "orthomosaic",
    "dsm",
    "dtm",
    "pointcloud",
  ]);
  const [advancedOpen, setAdvancedOpen] = useState(false);
  const [advancedJson, setAdvancedJson] = useState("{}");

  const [dragging, setDragging] = useState(false);
  const [busyStart, setBusyStart] = useState(false);
  const [busyUpload, setBusyUpload] = useState(false);
  const [busyRetry, setBusyRetry] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function ensureProject(): Promise<Project> {
    if (project) return project;
    if (!name.trim()) {
      throw new Error("Please enter a project name before uploading photos.");
    }
    const created = await api.createProject({
      name: name.trim(),
      location_label: locationLabel.trim(),
      requested_crs: requestedCrs.trim() || "auto",
    });
    setProject(created);
    return created;
  }

  async function refreshProjectState(projectId: string) {
    const [latestFiles, latestVal] = await Promise.all([
      api.listFiles(projectId),
      api.validateProject(projectId),
    ]);
    setFiles(latestFiles);
    setValidation(latestVal);
  }

  async function uploadPendingFile(activeProject: Project, upload: PendingUpload): Promise<boolean> {
    const initialProgress = upload.uploadSession
      ? Math.round(
          (upload.uploadSession.received_chunks.length / upload.uploadSession.total_chunks) * 100,
        )
      : 0;
    setPending((prev) =>
      prev.map((item) =>
        item.localId === upload.localId
          ? { ...item, progress: initialProgress, error: null }
          : item,
      ),
    );
    try {
      await api.uploadFileChunked(
        activeProject.id,
        upload.file,
        (percent) => {
          setPending((prev) =>
            prev.map((item) =>
              item.localId === upload.localId ? { ...item, progress: percent } : item,
            ),
          );
        },
        {
          resumeSession: upload.uploadSession ?? undefined,
          onSessionUpdate: (session) => {
            setPending((prev) =>
              prev.map((item) =>
                item.localId === upload.localId ? { ...item, uploadSession: session } : item,
              ),
            );
          },
        },
      );
      if (upload.thumbnailUrl) URL.revokeObjectURL(upload.thumbnailUrl);
      setPending((prev) => prev.filter((item) => item.localId !== upload.localId));
      return true;
    } catch (err) {
      const message = uploadErrorMessage(err);
      setError(message);
      setPending((prev) =>
        prev.map((item) =>
          item.localId === upload.localId ? { ...item, error: message } : item,
        ),
      );
      return false;
    }
  }

  async function handleIncomingFiles(fileList: FileList | File[]) {
    setError(null);
    const items = Array.from(fileList);
    if (items.length === 0 || busyUpload || busyRetry) return;

    const newUploads = items.map((file) => ({
      localId: `${file.name}-${Date.now()}-${Math.random()}`,
      file,
      name: file.name,
      size: file.size,
      progress: 0,
      error: null,
      thumbnailUrl: file.type.startsWith("image/") ? URL.createObjectURL(file) : null,
      uploadSession: null,
    }));
    setPending((prev) => [...prev, ...newUploads]);
    setBusyUpload(true);

    try {
      let activeProject: Project;
      try {
        activeProject = await ensureProject();
      } catch (err) {
        const message = uploadErrorMessage(err);
        const failedIds = new Set(newUploads.map((upload) => upload.localId));
        setError(message);
        setPending((prev) =>
          prev.map((upload) =>
            failedIds.has(upload.localId) ? { ...upload, error: message } : upload,
          ),
        );
        return;
      }

      for (const upload of newUploads) {
        await uploadPendingFile(activeProject, upload);
      }

      try {
        await refreshProjectState(activeProject.id);
      } catch (err) {
        setError(uploadErrorMessage(err));
      }
    } finally {
      setBusyUpload(false);
    }
  }

  async function handleRetryUploads(localId?: string) {
    if (busyUpload || busyRetry) return;
    const failedUploads = pending.filter(
      (upload) => upload.error && (!localId || upload.localId === localId),
    );
    if (failedUploads.length === 0) return;

    setError(null);
    setBusyRetry(true);
    try {
      const activeProject = await ensureProject();
      let allSucceeded = true;
      for (const upload of failedUploads) {
        if (!(await uploadPendingFile(activeProject, upload))) allSucceeded = false;
      }
      if (allSucceeded) {
        await refreshProjectState(activeProject.id);
        setError(null);
      }
    } catch (err) {
      const message = uploadErrorMessage(err);
      const failedIds = new Set(failedUploads.map((upload) => upload.localId));
      setError(message);
      setPending((prev) =>
        prev.map((upload) =>
          failedIds.has(upload.localId) ? { ...upload, error: message } : upload,
        ),
      );
    } finally {
      setBusyRetry(false);
    }
  }

  function handleDrop(ev: DragEvent<HTMLDivElement>) {
    ev.preventDefault();
    setDragging(false);
    if (!busyUpload && !busyRetry && ev.dataTransfer.files?.length) {
      void handleIncomingFiles(ev.dataTransfer.files);
    }
  }

  async function handleRemoveFile(fileId: string) {
    if (!project) return;
    setError(null);
    try {
      await api.deleteFile(project.id, fileId);
      await refreshProjectState(project.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not remove file.");
    }
  }

  function toggleOutput(key: OutputType) {
    setSelectedOutputs((prev) =>
      prev.includes(key) ? prev.filter((x) => x !== key) : [...prev, key],
    );
  }

  async function handleStartProcessing() {
    setError(null);
    if (!project || !validation?.can_process) {
      setError("Upload and validate at least 3 valid overlapping photos before starting.");
      return;
    }
    if (selectedOutputs.length === 0) {
      setError("Select at least one output to generate.");
      return;
    }

    let extraOptions: Record<string, unknown> = {};
    if (advancedJson.trim()) {
      try {
        const parsed = JSON.parse(advancedJson);
        if (typeof parsed !== "object" || parsed === null || Array.isArray(parsed)) {
          throw new Error("Advanced options must be a JSON object.");
        }
        extraOptions = parsed as Record<string, unknown>;
      } catch {
        setError("Advanced settings JSON is invalid. Leave it as {} if you are unsure.");
        return;
      }
    }

    setBusyStart(true);
    try {
      const job = await api.createJob(project.id, {
        requested_outputs: selectedOutputs,
        engine_options: extraOptions,
      });
      navigate(`/projects/${project.id}/processing?job=${job.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start processing job.");
    } finally {
      setBusyStart(false);
    }
  }

  const blockingReason = busyUpload || busyRetry
    ? "Wait for the current photo upload to finish."
    : pending.some((u) => u.error)
      ? "Retry failed photo uploads before starting."
      : !project
    ? "Enter a project name and upload photos first."
    : pending.length > 0
      ? "Wait for current uploads to finish."
      : !validation?.can_process
        ? `At least 3 valid unique photos are required (currently ${validation?.valid_images ?? 0}).`
        : selectedOutputs.length === 0
          ? "Select at least one output checkbox."
          : null;

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">New Project</h1>
          <p className="page-subtitle">
            Describe the site, drop your aerial photos, pick your outputs, and start processing.
          </p>
        </div>
      </div>

      <div className="project-stepper" aria-label="New project steps">
        <div className="project-step active">
          <span>1</span>
          <strong>Project details</strong>
        </div>
        <div className={`project-step ${project ? "active" : ""}`}>
          <span>2</span>
          <strong>Add photos</strong>
        </div>
        <div className={`project-step ${validation?.can_process ? "active" : ""}`}>
          <span>3</span>
          <strong>Process</strong>
        </div>
      </div>

      {error && (
        <Alert tone="danger" className="upload-error">
          <span>{error}</span>
          {pending.some((upload) => upload.error) && (
            <Button
              disabled={busyUpload || busyRetry}
              onClick={() => void handleRetryUploads()}
            >
              {busyRetry ? "Retrying…" : "Retry failed uploads"}
            </Button>
          )}
        </Alert>
      )}

      <div className="card">
        <div className="new-project-section-heading">
          <div>
            <p className="eyebrow">Step 1</p>
            <h2 className="card-title">Project details</h2>
          </div>
        </div>
        <div className="grid-3">
          <div className="field">
            <label htmlFor="project-name">Project Name</label>
            <input
              id="project-name"
              placeholder="e.g. Canal Road Drainage Survey"
              value={name}
              disabled={Boolean(project)}
              onChange={(e) => setName(e.target.value)}
            />
          </div>
          <div className="field">
            <label htmlFor="project-location">Location</label>
            <input
              id="project-location"
              placeholder="e.g. Taxila, Ward 4"
              value={locationLabel}
              disabled={Boolean(project)}
              onChange={(e) => setLocationLabel(e.target.value)}
            />
          </div>
          <div className="field">
            <label htmlFor="project-crs">Coordinate System</label>
            <select
              id="project-crs"
              value={requestedCrs}
              disabled={Boolean(project)}
              onChange={(e) => setRequestedCrs(e.target.value)}
            >
              <option value="auto">Auto from photo GPS (recommended)</option>
              <option value="EPSG:32643">UTM Zone 43N (EPSG:32643)</option>
              <option value="EPSG:32642">UTM Zone 42N (EPSG:32642)</option>
            </select>
            <div className="field-hint">
              Measurements always use a projected coordinate system, never raw degrees.
            </div>
          </div>
        </div>
      </div>

      <div className="card">
        <div className="new-project-section-heading">
          <div>
            <p className="eyebrow">Step 2</p>
            <h2 className="card-title">Upload aerial photos</h2>
          </div>
          <span className="upload-file-count">
            {files.length + pending.length} {files.length + pending.length === 1 ? "file" : "files"}
          </span>
        </div>
        <div
          className={`dropzone ${dragging ? "dragging" : ""}`}
          aria-disabled={busyUpload || busyRetry}
          onDragOver={(e) => {
            e.preventDefault();
            if (!busyUpload && !busyRetry) setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={handleDrop}
          onClick={() => {
            if (!busyUpload && !busyRetry) fileInputRef.current?.click();
          }}
          role="button"
          tabIndex={0}
          onKeyDown={(e) => {
            if (!busyUpload && !busyRetry && (e.key === "Enter" || e.key === " ")) {
              fileInputRef.current?.click();
            }
          }}
        >
          <UploadCloud size={32} color="#1a56a8" />
          <p style={{ margin: "10px 0 4px", fontWeight: 600 }}>
            {busyUpload || busyRetry
              ? "Please wait for the current photo uploads to finish."
              : "Drag and drop JPG or TIFF photos here, or click to choose files"}
          </p>
          <p className="field-hint" style={{ margin: 0 }}>
            Large photos upload in chunks automatically. Files are checked by content, not only filename.
          </p>
          <input
            ref={fileInputRef}
            type="file"
            multiple
            accept=".jpg,.jpeg,.tif,.tiff,image/jpeg,image/tiff"
            style={{ display: "none" }}
            disabled={busyUpload || busyRetry}
            onChange={(e) => {
              if (e.target.files) {
                void handleIncomingFiles(e.target.files);
                e.target.value = "";
              }
            }}
          />
        </div>

        {pending.length > 0 && (
          <div className="pending-photo-grid" style={{ marginTop: 14 }}>
            {pending.map((u) => (
              <div className="pending-photo" key={u.localId}>
                <div className="pending-photo-preview">
                  {u.thumbnailUrl ? (
                    <img src={u.thumbnailUrl} alt="" />
                  ) : (
                    <FileImage size={28} aria-hidden="true" />
                  )}
                </div>
                <div className="pending-photo-body">
                  <div className="pending-photo-meta">
                    <span title={u.name}>{u.name}</span>
                    <strong>{u.error ? "Needs retry" : `${u.progress}%`}</strong>
                  </div>
                  <div className="field-hint" style={{ marginTop: 2 }}>
                    {formatBytes(u.size)}
                  </div>
                  <div className="progress-track" style={{ marginTop: 8 }}>
                    <div className="progress-fill" style={{ width: `${u.progress}%` }} />
                  </div>
                  {u.error && (
                    <div className="upload-row-error">
                      <p className="field-error">{u.error}</p>
                      <Button
                        size="small"
                        disabled={busyUpload || busyRetry}
                        onClick={() => void handleRetryUploads(u.localId)}
                      >
                        Retry upload
                      </Button>
                    </div>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}

        {validation && (
          <div
            className={`banner ${validation.can_process ? "banner-info" : "banner-warning"}`}
            style={{ marginTop: 16 }}
          >
            <strong>Validation summary:</strong> {validation.valid_images} valid photo(s),{" "}
            {validation.corrupt_count} invalid/corrupt, {validation.duplicate_count} duplicate(s),{" "}
            {validation.gps_present_count} with EXIF GPS.{" "}
            {validation.detected_epsg
              ? `Detected CRS: ${validation.detected_epsg}.`
              : "No projected CRS detected yet."}
          </div>
        )}

        {files.length > 0 && (
          <div style={{ overflowX: "auto", marginTop: 10 }}>
            <table>
              <thead>
                <tr>
                  <th>Filename</th>
                  <th>Size / Resolution</th>
                  <th>GPS</th>
                  <th>Check</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {files.map((f) => (
                  <tr key={f.id}>
                    <td>{f.original_name}</td>
                    <td>
                      {formatBytes(f.size_bytes)}
                      {f.width_px && f.height_px ? ` · ${f.width_px}×${f.height_px}` : ""}
                    </td>
                    <td>
                      {f.gps_lat !== null && f.gps_lon !== null
                        ? `${f.gps_lat.toFixed(5)}, ${f.gps_lon.toFixed(5)}`
                        : "Missing"}
                    </td>
                    <td>
                      {f.is_valid ? (
                        <span className="badge badge-success">Valid</span>
                      ) : f.is_duplicate ? (
                        <span className="badge badge-warning">Duplicate</span>
                      ) : (
                        <span className="badge badge-danger">Problem</span>
                      )}
                      {f.validation_error && (
                        <div className="field-hint" style={{ color: "#b42318" }}>
                          {f.validation_error}
                        </div>
                      )}
                    </td>
                    <td>
                      <button
                        className="btn btn-secondary btn-sm"
                        onClick={() => void handleRemoveFile(f.id)}
                      >
                        <Trash2 size={14} /> Remove
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="card">
        <div className="new-project-section-heading">
          <div>
            <p className="eyebrow">Step 3</p>
            <h2 className="card-title">Choose outputs</h2>
          </div>
        </div>
        <div className="checkbox-grid">
          {ALL_OUTPUTS.map((item) => (
            <label key={item.key} className="checkbox-item">
              <input
                type="checkbox"
                checked={selectedOutputs.includes(item.key)}
                onChange={() => toggleOutput(item.key)}
              />
              <span>
                <strong>{OUTPUT_LABELS[item.key]}</strong>
                <div className="field-hint" style={{ marginTop: 2 }}>
                  {item.desc}
                </div>
              </span>
            </label>
          ))}
        </div>

        <div style={{ marginTop: 18 }}>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => setAdvancedOpen((prev) => !prev)}
          >
            {advancedOpen ? <ChevronDown size={15} /> : <ChevronRight size={15} />}
            Advanced Settings
          </button>
          {advancedOpen && (
            <div className="field" style={{ marginTop: 10 }}>
              <label htmlFor="advanced-json">Extra Engine Options (JSON)</label>
              <input
                id="advanced-json"
                value={advancedJson}
                onChange={(e) => setAdvancedJson(e.target.value)}
                placeholder='e.g. {"orthophoto-resolution": 5}'
              />
              <div className="field-hint">
                Options are verified directly against the running NodeODM server before starting.
              </div>
            </div>
          )}
        </div>
      </div>

      <div className="new-project-action-bar">
        <button
          className="btn btn-primary"
          disabled={Boolean(blockingReason) || busyStart}
          onClick={() => void handleStartProcessing()}
        >
          {busyStart ? "Starting..." : "Start Processing"}
        </button>
        {blockingReason && <span className="field-hint" style={{ margin: 0 }}>{blockingReason}</span>}
      </div>
    </div>
  );
}
