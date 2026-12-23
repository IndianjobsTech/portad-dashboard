import { getAuthToken } from "@/lib/auth";
import { API_URL } from "@/lib/config";

export type JobStatus = "queued" | "running" | "succeeded" | "failed";

export interface Job {
  id: string;
  workspace_id: string;
  source: string;
  target: string;
  package_name: string;
  package_size: number;
  package_sha256: string;
  job_type: string;
  status: JobStatus;
  stage: string;
  progress: number;
  message: string | null;
  error: string | null;
  attempts: number;
  attempts_exhausted: boolean;
  artifact_name: string | null;
  artifact_size: number | null;
  artifact_sha256: string | null;
  result: {
    format?: string;
    version?: string;
    source?: string;
    workspace_name?: string;
    objects?: Record<string, unknown>;
    verified_files?: number;
    workspace_import?: {
      target: string;
      files_written: number;
      projects: number;
      reused_files: number;
      classes?: Record<string, number>;
      warnings?: string[];
      artifact?: { name: string; size: number; sha256: string };
    };
  } | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
}

export class JobsApiError extends Error {
  statusCode?: number;
  code?: string;

  constructor(message: string, statusCode?: number, code?: string) {
    super(message);
    this.name = "JobsApiError";
    this.statusCode = statusCode;
    this.code = code;
  }
}

type ErrorPayload = {
  error?: {
    code?: unknown;
    message?: unknown;
  };
};

async function authorizedFetch(
  path: string,
  init?: RequestInit,
): Promise<unknown> {
  const token = await getAuthToken();
  if (!token) {
    throw new JobsApiError(
      "Sign in to use hosted jobs.",
      401,
      "UNAUTHORIZED",
    );
  }

  const headers = new Headers(init?.headers);
  headers.set("Authorization", `Bearer ${token}`);

  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, { ...init, headers });
  } catch {
    throw new JobsApiError(
      "Could not reach the backend API. Check your connection and retry.",
    );
  }

  let payload: unknown = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }

  if (!response.ok) {
    const errorPayload = (payload as ErrorPayload | null)?.error;
    const message =
      typeof errorPayload?.message === "string" && errorPayload.message
        ? errorPayload.message
        : `Hosted job request failed with status ${response.status}.`;
    const code =
      typeof errorPayload?.code === "string" ? errorPayload.code : undefined;
    throw new JobsApiError(message, response.status, code);
  }

  return payload;
}

export async function fetchJobs(): Promise<Job[]> {
  const payload = await authorizedFetch("/api/v1/jobs", {
    cache: "no-store",
  });
  if (!Array.isArray(payload)) {
    throw new JobsApiError("The jobs API returned an unexpected response.");
  }
  return payload as Job[];
}

export async function createJob(input: {
  source: string;
  target: string;
  file: File;
}): Promise<Job> {
  const form = new FormData();
  form.set("source", input.source);
  form.set("target", input.target);
  form.set("file", input.file);
  return (await authorizedFetch("/api/v1/jobs", {
    method: "POST",
    body: form,
  })) as Job;
}

async function runJobAction(
  id: string,
  action: "cancel" | "retry" | "resume",
): Promise<Job> {
  return (await authorizedFetch(`/api/v1/jobs/${id}/${action}`, {
    method: "POST",
  })) as Job;
}

export function cancelJob(id: string): Promise<Job> {
  return runJobAction(id, "cancel");
}

export function retryJob(id: string): Promise<Job> {
  return runJobAction(id, "retry");
}

export function resumeJob(id: string): Promise<Job> {
  return runJobAction(id, "resume");
}

export async function downloadJobArtifact(id: string): Promise<Blob> {
  const token = await getAuthToken();
  if (!token) {
    throw new JobsApiError(
      "Sign in to use hosted jobs.",
      401,
      "UNAUTHORIZED",
    );
  }

  let response: Response;
  try {
    response = await fetch(`${API_URL}/api/v1/jobs/${id}/artifact`, {
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
    });
  } catch {
    throw new JobsApiError(
      "Could not reach the backend API. Check your connection and retry.",
    );
  }

  if (!response.ok) {
    let payload: unknown = null;
    try {
      payload = await response.json();
    } catch {
      payload = null;
    }
    const errorPayload = (payload as ErrorPayload | null)?.error;
    const message =
      typeof errorPayload?.message === "string" && errorPayload.message
        ? errorPayload.message
        : `Artifact download failed with status ${response.status}.`;
    const code =
      typeof errorPayload?.code === "string" ? errorPayload.code : undefined;
    throw new JobsApiError(message, response.status, code);
  }

  return response.blob();
}
