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

const JSON_TIMEOUT_MS = 15_000;
const TRANSFER_TIMEOUT_MS = 60_000;
const PROBE_TIMEOUT_MS = 5_000;
const RETRY_DELAY_MS = 300;

const UNREACHABLE_MESSAGE =
  "Could not reach the backend API. Check your connection and retry.";
const REACHABLE_MESSAGE =
  "The API is reachable but the request failed — please retry. If this persists, the API may be blocking this site.";
const TIMEOUT_MESSAGE = "The backend took too long to respond — retry.";

export class JobsApiError extends Error {
  statusCode?: number;
  code?: string;
  network?: boolean;

  constructor(
    message: string,
    statusCode?: number,
    code?: string,
    network?: boolean,
  ) {
    super(message);
    this.name = "JobsApiError";
    this.statusCode = statusCode;
    this.code = code;
    this.network = network;
  }
}

type ErrorPayload = {
  error?: {
    code?: unknown;
    message?: unknown;
  };
};

class TimeoutError extends Error {
  constructor(timeoutMs: number) {
    super(`Request timed out after ${timeoutMs}ms`);
    this.name = "TimeoutError";
  }
}

async function withTimeout<T>(
  timeoutMs: number,
  run: (signal: AbortSignal) => Promise<T>,
): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await run(controller.signal);
  } catch (err) {
    if (controller.signal.aborted) {
      throw new TimeoutError(timeoutMs);
    }
    throw err;
  } finally {
    clearTimeout(timer);
  }
}

function delay(ms: number): Promise<void> {
  return new Promise((resolve) => {
    setTimeout(resolve, ms);
  });
}

async function probeBackend(): Promise<boolean> {
  try {
    await withTimeout(PROBE_TIMEOUT_MS, (signal) =>
      fetch(`${API_URL}/healthz`, {
        mode: "no-cors",
        signal,
        cache: "no-store",
      }),
    );
    return true;
  } catch {
    return false;
  }
}

async function networkFailureError(
  label: string,
  err: unknown,
): Promise<JobsApiError> {
  if (err instanceof TimeoutError) {
    console.warn(`[jobs] ${label}: ${err.message}`);
    return new JobsApiError(TIMEOUT_MESSAGE, undefined, "TIMEOUT", true);
  }
  const reachable = await probeBackend();
  console.warn(
    `[jobs] ${label} failed (${reachable ? "backend reachable" : "backend unreachable"}):`,
    err,
  );
  if (reachable) {
    return new JobsApiError(REACHABLE_MESSAGE, undefined, "NETWORK", true);
  }
  return new JobsApiError(UNREACHABLE_MESSAGE, undefined, "NETWORK", true);
}

function isRetryableNetworkError(err: unknown): boolean {
  return (
    err instanceof JobsApiError &&
    err.network === true &&
    err.code !== "TIMEOUT"
  );
}

async function authorizedFetch(
  path: string,
  init?: RequestInit,
  timeoutMs: number = JSON_TIMEOUT_MS,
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
  const label = `${init?.method ?? "GET"} ${path}`;

  try {
    return await withTimeout(timeoutMs, async (signal) => {
      const response = await fetch(`${API_URL}${path}`, {
        ...init,
        headers,
        signal,
      });

      let payload: unknown = null;

      try {
        payload = await response.json();
      } catch (err) {
        if (signal.aborted) {
          throw err;
        }
        payload = null;
      }

      if (!response.ok) {
        const errorPayload = (payload as ErrorPayload | null)?.error;
        const message =
          typeof errorPayload?.message === "string" && errorPayload.message
            ? errorPayload.message
            : `Hosted job request failed with status ${response.status}.`;

        const code =
          typeof errorPayload?.code === "string"
            ? errorPayload.code
            : undefined;

        throw new JobsApiError(message, response.status, code);
      }

      return payload;
    });
  } catch (err) {
    if (err instanceof JobsApiError) {
      throw err;
    }

    throw await networkFailureError(label, err);
  }
}

export async function fetchJobs(): Promise<Job[]> {
  let payload: unknown;
  try {
    payload = await authorizedFetch("/api/v1/jobs", { cache: "no-store" });
  } catch (err) {
    if (!isRetryableNetworkError(err)) throw err;
    console.warn("[jobs] retrying GET /api/v1/jobs after a network failure");
    await delay(RETRY_DELAY_MS);
    payload = await authorizedFetch("/api/v1/jobs", { cache: "no-store" });
  }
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
  return (await authorizedFetch(
    "/api/v1/jobs",
    { method: "POST", body: form },
    TRANSFER_TIMEOUT_MS,
  )) as Job;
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

  const label = `GET /api/v1/jobs/${id}/artifact`;

  try {
    return await withTimeout(TRANSFER_TIMEOUT_MS, async (signal) => {
      const response = await fetch(
        `${API_URL}/api/v1/jobs/${id}/artifact`,
        {
          headers: { Authorization: `Bearer ${token}` },
          cache: "no-store",
          signal,
        },
      );

      if (!response.ok) {
        let payload: unknown = null;

        try {
          payload = await response.json();
        } catch (err) {
          if (signal.aborted) {
            throw err;
          }
          payload = null;
        }

        const errorPayload = (payload as ErrorPayload | null)?.error;
        const message =
          typeof errorPayload?.message === "string" &&
          errorPayload.message
            ? errorPayload.message
            : `Artifact download failed with status ${response.status}.`;

        const code =
          typeof errorPayload?.code === "string"
            ? errorPayload.code
            : undefined;

        throw new JobsApiError(message, response.status, code);
      }

      return await response.blob();
    });
  } catch (err) {
    if (err instanceof JobsApiError) {
      throw err;
    }

    throw await networkFailureError(label, err);
  }
}
