import type {
  AuthResponse,
  HealthResponse,
  Job,
  JobLog,
  OutputInfo,
  OutputRecord,
  OutputType,
  PointCloudSample,
  Project,
  ProjectSummary,
  UploadedFile,
  UploadSession,
  ValidationRun,
} from "./types";

const API_BASE = (import.meta.env.VITE_API_BASE_URL || "/api/v1").replace(/\/$/, "");
const DEFAULT_CHUNK_BYTES = 5 * 1024 * 1024; // 5 MB chunks for reliable uploads

interface ChunkedUploadOptions {
  chunkSize?: number;
  resumeSession?: UploadSession;
  onSessionUpdate?: (session: UploadSession) => void;
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const method = (init?.method || "GET").toUpperCase();
  let csrfHeader: Record<string, string> = {};
  if (method !== "GET" && method !== "HEAD") {
    const csrfCookie = document.cookie
      .split("; ")
      .find((item) => item.startsWith("p169_csrf="));
    if (csrfCookie) {
      csrfHeader = { "X-CSRF-Token": decodeURIComponent(csrfCookie.split("=").slice(1).join("=")) };
    }
  }
  const res = await fetch(`${API_BASE}${path}`, {
    credentials: "include",
    headers: {
      ...csrfHeader,
      ...(init?.body && !(init.body instanceof Blob) && !(init.body instanceof ArrayBuffer)
        ? { "Content-Type": "application/json" }
        : {}),
      ...(init?.headers || {}),
    },
    ...init,
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status}).`;
    try {
      const data = await res.json();
      if (typeof data?.detail === "string") {
        detail = data.detail;
      }
    } catch {
      // Keep fallback plain-English message.
    }
    throw new ApiError(detail, res.status);
  }

  if (res.status === 204) {
    return undefined as T;
  }
  return (await res.json()) as T;
}

export const api = {
  getCsrf: () => request<{ csrf_token: string }>("/auth/csrf"),
  getAuthMe: () => request<AuthResponse>("/auth/me"),
  signUp: (payload: {
    full_name: string;
    email: string;
    organisation: string;
    password: string;
    confirm_password: string;
  }) => request<AuthResponse>("/auth/signup", { method: "POST", body: JSON.stringify(payload) }),
  signIn: (payload: { email: string; password: string; remember_me: boolean }) =>
    request<AuthResponse>("/auth/signin", { method: "POST", body: JSON.stringify(payload) }),
  signOut: () => request<{ signed_out: boolean }>("/auth/signout", { method: "POST" }),
  forgotPassword: (email: string) =>
    request<{ message: string }>("/auth/forgot-password", {
      method: "POST",
      body: JSON.stringify({ email }),
    }),
  resetPassword: (payload: {
    token: string;
    password: string;
    confirm_password: string;
  }) =>
    request<{ message: string }>("/auth/reset-password", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getHealth: () => request<HealthResponse>("/health"),

  listProjects: () => request<ProjectSummary[]>("/projects"),
  getProject: (id: string) => request<Project>(`/projects/${id}`),
  projectReportDownloadUrl: (id: string) => `${API_BASE}/projects/${id}/report`,
  createProject: (payload: { name: string; location_label: string; requested_crs: string }) =>
    request<Project>("/projects", { method: "POST", body: JSON.stringify(payload) }),
  deleteProject: (id: string) => request<void>(`/projects/${id}`, { method: "DELETE" }),

  listFiles: (projectId: string) => request<UploadedFile[]>(`/projects/${projectId}/files`),
  deleteFile: (projectId: string, fileId: string) =>
    request<void>(`/projects/${projectId}/files/${fileId}`, { method: "DELETE" }),

  validateProject: (projectId: string) =>
    request<ValidationRun>(`/projects/${projectId}/validate`, { method: "POST" }),
  getValidation: (projectId: string) => request<ValidationRun>(`/projects/${projectId}/validation`),

  createJob: (
    projectId: string,
    payload: { requested_outputs: OutputType[]; engine_options?: Record<string, unknown> },
  ) => request<Job>(`/projects/${projectId}/jobs`, { method: "POST", body: JSON.stringify(payload) }),
  listProjectJobs: (projectId: string) => request<Job[]>(`/projects/${projectId}/jobs`),
  getJob: (jobId: string) => request<Job>(`/jobs/${jobId}`),
  getJobLogs: (jobId: string, afterId = 0) =>
    request<JobLog[]>(`/jobs/${jobId}/logs?after_id=${afterId}&limit=200`),
  cancelJob: (jobId: string) => request<Job>(`/jobs/${jobId}/cancel`, { method: "POST" }),
  retryJob: (jobId: string) => request<Job>(`/jobs/${jobId}/retry`, { method: "POST" }),

  listOutputs: (projectId: string) => request<OutputRecord[]>(`/projects/${projectId}/outputs`),
  getOutputInfo: (outputId: string) => request<OutputInfo>(`/outputs/${outputId}/info`),
  outputTileUrl: (outputId: string) => `${API_BASE}/outputs/${outputId}/tiles/{z}/{x}/{y}.png`,
  getOutputPoints: (outputId: string, maxPoints = 20000) =>
    request<PointCloudSample>(`/outputs/${outputId}/points?max_points=${maxPoints}`),
  outputDownloadUrl: (outputId: string) => `${API_BASE}/outputs/${outputId}/download`,

  async uploadFileChunked(
    projectId: string,
    file: File,
    onProgress?: (percent: number) => void,
    options: ChunkedUploadOptions = {},
  ): Promise<UploadedFile> {
    let session = options.resumeSession;
    if (!session) {
      session = await request<UploadSession>(`/projects/${projectId}/uploads/init`, {
        method: "POST",
        body: JSON.stringify({
          filename: file.name,
          total_size_bytes: file.size,
          chunk_size_bytes: options.chunkSize ?? DEFAULT_CHUNK_BYTES,
        }),
      });
      options.onSessionUpdate?.(session);
    }

    const receivedChunks = new Set(session.received_chunks);
    if (onProgress) {
      onProgress(Math.round((receivedChunks.size / session.total_chunks) * 100));
    }

    for (let idx = 0; idx < session.total_chunks; idx++) {
      if (receivedChunks.has(idx)) continue;

      const start = idx * session.chunk_size_bytes;
      const end = Math.min(file.size, start + session.chunk_size_bytes);
      const slice = file.slice(start, end);

      let lastErr: unknown = null;
      for (let attempt = 1; attempt <= 3; attempt++) {
        try {
          session = await request<UploadSession>(
            `/projects/${projectId}/uploads/${session.id}/chunks/${idx}`,
            { method: "PUT", body: slice },
          );
          options.onSessionUpdate?.(session);
          receivedChunks.add(idx);
          lastErr = null;
          break;
        } catch (err) {
          lastErr = err;
          if (err instanceof ApiError && err.status < 500) break;
        }
      }
      if (lastErr) {
        throw lastErr instanceof Error ? lastErr : new Error("Failed to upload file chunk.");
      }
      if (onProgress) {
        onProgress(Math.round((receivedChunks.size / session.total_chunks) * 100));
      }
    }

    return request<UploadedFile>(`/projects/${projectId}/uploads/${session.id}/complete`, {
      method: "POST",
    });
  },
};
