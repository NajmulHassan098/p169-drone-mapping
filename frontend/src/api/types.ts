export type OutputType = "orthomosaic" | "dsm" | "dtm" | "pointcloud" | "mesh";

export type JobState = "queued" | "running" | "complete" | "failed" | "cancelled";

export interface HealthResponse {
  status: "ok" | "degraded";
  job_runner_mode: "rq" | "local_thread" | string;
  database: { reachable: boolean; error: string | null };
  redis: { reachable: boolean; required?: boolean; error: string | null };
  engine: { reachable: boolean; engine: string; host?: string; port?: number; version?: string; error?: string };
}

export interface Project {
  id: string;
  name: string;
  location_label: string;
  requested_crs: string;
  resolved_crs: string | null;
  scale_known: boolean;
  footprint_geojson: GeoJSON.Polygon | null;
  status: string;
  created_at: string;
  updated_at: string;
}

export interface ProjectSummary extends Project {
  file_count: number;
  valid_file_count: number;
  latest_job_state: JobState | null;
}

export interface UploadSession {
  id: string;
  project_id: string;
  original_filename: string;
  sanitised_filename: string;
  total_size_bytes: number;
  total_chunks: number;
  chunk_size_bytes: number;
  received_chunks: number[];
  status: string;
}

export interface UploadedFile {
  id: string;
  project_id: string;
  original_name: string;
  stored_name: string;
  sha256: string;
  mime_detected: string;
  size_bytes: number;
  width_px: number | null;
  height_px: number | null;
  gps_lat: number | null;
  gps_lon: number | null;
  gps_alt: number | null;
  camera_make_model: string | null;
  is_valid: boolean;
  is_duplicate: boolean;
  validation_error: string | null;
  uploaded_at: string;
}

export interface ValidationIssue {
  file_id: string | null;
  filename: string | null;
  severity: "error" | "warning";
  code: string;
  message: string;
}

export interface ValidationRun {
  id: string;
  project_id: string;
  total_files: number;
  valid_images: number;
  corrupt_count: number;
  duplicate_count: number;
  gps_present_count: number;
  detected_epsg: string | null;
  can_process: boolean;
  issues_summary: ValidationIssue[];
  created_at: string;
}

export interface Job {
  id: string;
  project_id: string;
  engine_name: string;
  engine_task_id: string | null;
  state: JobState;
  cancel_requested: boolean;
  progress_pct: number;
  requested_outputs: OutputType[];
  engine_options: Record<string, unknown>;
  started_at: string | null;
  ended_at: string | null;
  input_image_count: number;
  registered_image_count: number | null;
  peak_ram_mb: number | null;
  disk_used_mb: number | null;
  error_message: string | null;
  attempt_number: number;
  created_at: string;
}

export interface JobLog {
  id: number;
  job_id: string;
  level: "info" | "warn" | "error";
  source: string;
  message: string;
  created_at: string;
}

export interface OutputRecord {
  id: string;
  project_id: string;
  job_id: string;
  output_type: OutputType;
  format: string;
  size_bytes: number | null;
  crs: string | null;
  metadata_json: Record<string, unknown>;
  available: boolean;
  unavailable_reason: string | null;
  created_at: string;
}

export interface LegendStop {
  value: number;
  color: string;
}

export interface OutputInfo {
  output_id: string;
  output_type: OutputType;
  format: string;
  crs: string | null;
  size_bytes: number | null;
  min_value?: number | null;
  max_value?: number | null;
  legend_stops: LegendStop[];
  wgs84_extent?: GeoJSON.Polygon | null;
}

export interface PointCloudSample {
  total_points: number;
  sampled_points: number;
  center?: { x: number; y: number; z: number };
  bounds: { min_z: number; max_z: number } | null;
  positions: number[];
  colors: number[];
}

export interface AuthUser {
  id: string;
  full_name: string;
  email: string;
  organisation: string;
}

export interface AuthResponse {
  user: AuthUser;
  csrf_token: string;
}

declare global {
  namespace GeoJSON {
    interface Polygon {
      type: "Polygon";
      coordinates: number[][][];
    }
  }
}
