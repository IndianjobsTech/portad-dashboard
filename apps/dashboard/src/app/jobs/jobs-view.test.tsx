import type { ReactNode } from "react";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import JobsView from "./jobs-view";
import { useAuth } from "@/lib/auth";
import {
  cancelJob,
  downloadJobArtifact,
  fetchJobs,
  resumeJob,
  retryJob,
  type Job,
} from "@/lib/jobs";

vi.mock("@/lib/auth", () => ({
  useAuth: vi.fn(),
}));

vi.mock("@/lib/jobs", () => ({
  fetchJobs: vi.fn(),
  cancelJob: vi.fn(),
  retryJob: vi.fn(),
  resumeJob: vi.fn(),
  downloadJobArtifact: vi.fn(),
}));

vi.mock("@/components/reveal", () => ({
  default: ({ children }: { children: ReactNode }) => <>{children}</>,
}));

const mockedUseAuth = vi.mocked(useAuth);
const mockedFetchJobs = vi.mocked(fetchJobs);
const mockedCancelJob = vi.mocked(cancelJob);
const mockedRetryJob = vi.mocked(retryJob);
const mockedResumeJob = vi.mocked(resumeJob);
const mockedDownloadJobArtifact = vi.mocked(downloadJobArtifact);

const session = {
  email: "job@example.com",
  uid: "firebase-job-user",
  provider: "password",
  mode: "firebase" as const,
  since: "2026-12-22T00:00:00Z",
  expiresAt: null,
  token: "token",
};

const job: Job = {
  id: "job-1",
  workspace_id: "workspace-1",
  source: "fixtures",
  target: "huly",
  package_name: "minimal.portad",
  package_size: 2048,
  package_sha256: "a".repeat(64),
  job_type: "package_validation",
  status: "succeeded",
  stage: "validated",
  progress: 100,
  message: "Workspace import complete. Download the generated workspace artifact.",
  error: null,
  attempts: 1,
  attempts_exhausted: false,
  artifact_name: "huly-workspace.zip",
  artifact_size: 2048,
  artifact_sha256: "b".repeat(64),
  result: {
    format: "portad",
    version: "0.1",
    source: "fixtures",
    workspace_name: "Test Workspace",
    verified_files: 2,
    workspace_import: {
      target: "huly",
      files_written: 2,
      projects: 0,
      reused_files: 0,
      artifact: {
        name: "huly-workspace.zip",
        size: 2048,
        sha256: "b".repeat(64),
      },
    },
  },
  created_at: "2026-12-22T00:00:00Z",
  started_at: "2026-12-22T00:00:01Z",
  finished_at: "2026-12-22T00:00:02Z",
};

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe("JobsView", () => {
  it("asks signed-out visitors to sign in and does not fetch jobs", () => {
    mockedUseAuth.mockReturnValue({ ready: true, session: null });

    render(<JobsView />);

    expect(
      screen.getByRole("heading", { name: "Sign in to see hosted jobs" }),
    ).toBeInTheDocument();
    expect(mockedFetchJobs).not.toHaveBeenCalled();
  });

  it("shows the empty state when the signed-in user has no jobs", async () => {
    mockedUseAuth.mockReturnValue({ ready: true, session });
    mockedFetchJobs.mockResolvedValue([]);

    render(<JobsView />);

    expect(
      await screen.findByRole("heading", { name: "No jobs yet" }),
    ).toBeInTheDocument();
    expect(screen.getByText("portad jobs list")).toBeInTheDocument();
  });

  it("renders job cards with status and validation result", async () => {
    mockedUseAuth.mockReturnValue({ ready: true, session });
    mockedFetchJobs.mockResolvedValue([job]);

    render(<JobsView />);

    const card = await screen.findByTestId("job-card");
    expect(card).toHaveTextContent("fixtures → huly");
    expect(card).toHaveTextContent("minimal.portad");
    expect(card).toHaveTextContent("Succeeded");
    expect(card).toHaveTextContent("Test Workspace");
    expect(card).toHaveTextContent("Verified files: 2");
    expect(card).toHaveTextContent("Workspace files: 2");
    expect(
      screen.getByRole("button", { name: "Download workspace" }),
    ).toBeInTheDocument();
    expect(screen.getByText(/huly-workspace\.zip/)).toBeInTheDocument();
    expect(mockedDownloadJobArtifact).not.toHaveBeenCalled();
    expect(
      screen.getByRole("button", { name: "Retry job" }),
    ).toBeInTheDocument();
  });

  it("shows an error with retry when the jobs API fails", async () => {
    mockedUseAuth.mockReturnValue({ ready: true, session });
    mockedFetchJobs
      .mockRejectedValueOnce(new Error("Backend unavailable"))
      .mockResolvedValueOnce([]);

    render(<JobsView />);

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Backend unavailable",
    );
    screen.getByRole("button", { name: "Retry" }).click();
    expect(
      await screen.findByRole("heading", { name: "No jobs yet" }),
    ).toBeInTheDocument();
    expect(mockedFetchJobs).toHaveBeenCalledTimes(2);
  });

  it("cancels a queued job", async () => {
    mockedUseAuth.mockReturnValue({ ready: true, session });
    const queuedJob: Job = {
      ...job,
      status: "queued",
      stage: "queued",
      progress: 0,
      attempts: 0,
      result: null,
    };
    mockedFetchJobs.mockResolvedValue([queuedJob]);
    mockedCancelJob.mockResolvedValue({ ...queuedJob, status: "failed" });

    render(<JobsView />);

    fireEvent.click(await screen.findByRole("button", { name: "Cancel job" }));

    expect(mockedCancelJob).toHaveBeenCalledWith("job-1");
  });

  it("retries a failed job and resumes a cancelled job", async () => {
    mockedUseAuth.mockReturnValue({ ready: true, session });
    const failedJob: Job = {
      ...job,
      status: "failed",
      stage: "validation_failed",
      progress: 100,
      error: "Package is not a valid ZIP archive.",
      attempts: 1,
      artifact_name: null,
      artifact_size: null,
      artifact_sha256: null,
      result: null,
    };
    const cancelledJob: Job = {
      ...failedJob,
      id: "job-2",
      stage: "cancelled",
      error: "Cancelled by the user",
    };
    mockedFetchJobs.mockResolvedValue([failedJob, cancelledJob]);
    mockedRetryJob.mockResolvedValue({ ...failedJob, status: "queued" });
    mockedResumeJob.mockResolvedValue({ ...cancelledJob, status: "queued" });

    render(<JobsView />);

    fireEvent.click(await screen.findByRole("button", { name: "Retry job" }));
    expect(mockedRetryJob).toHaveBeenCalledWith("job-1");

    fireEvent.click(screen.getByRole("button", { name: "Resume job" }));
    expect(mockedResumeJob).toHaveBeenCalledWith("job-2");
  });

  it("hides retry when attempts are exhausted", async () => {
    mockedUseAuth.mockReturnValue({ ready: true, session });
    mockedFetchJobs.mockResolvedValue([
      {
        ...job,
        status: "failed",
        stage: "validation_failed",
        progress: 100,
        attempts: 3,
        attempts_exhausted: true,
        error: "Package failed",
        artifact_name: null,
        artifact_size: null,
        artifact_sha256: null,
        result: null,
      },
    ]);

    render(<JobsView />);

    const card = await screen.findByTestId("job-card");
    expect(card).toHaveTextContent("Attempt 3 of 3");
    expect(
      screen.queryByRole("button", { name: "Retry job" }),
    ).not.toBeInTheDocument();
  });
});
