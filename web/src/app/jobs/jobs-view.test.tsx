import type { ReactNode } from "react";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import JobsView from "./jobs-view";
import { useAuth } from "@/lib/auth";
import { fetchJobs, type Job } from "@/lib/jobs";

vi.mock("@/lib/auth", () => ({
  useAuth: vi.fn(),
}));

vi.mock("@/lib/jobs", () => ({
  fetchJobs: vi.fn(),
}));

vi.mock("@/components/reveal", () => ({
  default: ({ children }: { children: ReactNode }) => <>{children}</>,
}));

const mockedUseAuth = vi.mocked(useAuth);
const mockedFetchJobs = vi.mocked(fetchJobs);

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
  message: "Package verified. Hosted import execution is not enabled yet.",
  error: null,
  result: {
    format: "portad",
    version: "0.1",
    source: "fixtures",
    workspace_name: "Test Workspace",
    verified_files: 2,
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
});
