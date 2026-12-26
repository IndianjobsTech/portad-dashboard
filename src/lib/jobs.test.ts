import { afterEach, describe, expect, it, vi } from "vitest";

import { getAuthToken } from "@/lib/auth";
import {
  cancelJob,
  createJob,
  downloadJobArtifact,
  fetchJobs,
  JobsApiError,
  resumeJob,
  retryJob,
} from "@/lib/jobs";

vi.mock("@/lib/auth", () => ({
  getAuthToken: vi.fn(),
}));

vi.mock("@/lib/config", () => ({
  API_URL: "https://api.test",
}));

const mockedGetAuthToken = vi.mocked(getAuthToken);

vi.spyOn(console, "warn").mockImplementation(() => {});

afterEach(() => {
  vi.clearAllMocks();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

describe("hosted jobs API client", () => {
  it("rejects when there is no auth token", async () => {
    mockedGetAuthToken.mockResolvedValue(null);

    await expect(fetchJobs()).rejects.toMatchObject({
      name: "JobsApiError",
      statusCode: 401,
      message: "Sign in to use hosted jobs.",
    });
  });

  it("sends the bearer token and returns parsed jobs", async () => {
    mockedGetAuthToken.mockResolvedValue("token-123");
    const jobs = [{ id: "job-1", status: "queued" }];
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify(jobs), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await expect(fetchJobs()).resolves.toEqual(jobs);
    expect(fetchMock).toHaveBeenCalledWith(
      "https://api.test/api/v1/jobs",
      expect.objectContaining({
        headers: expect.any(Headers),
      }),
    );
    const headers = fetchMock.mock.calls[0][1].headers as Headers;
    expect(headers.get("Authorization")).toBe("Bearer token-123");
  });

  it("uploads a job as multipart form data", async () => {
    mockedGetAuthToken.mockResolvedValue("token-456");
    const created = { id: "job-2", status: "queued" };
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify(created), {
        status: 201,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const file = new File(["payload"], "sample.portad", {
      type: "application/octet-stream",
    });

    await expect(
      createJob({ source: "notion", target: "huly", file }),
    ).resolves.toEqual(created);

    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("https://api.test/api/v1/jobs");
    expect(init.method).toBe("POST");
    expect(init.body).toBeInstanceOf(FormData);
    const body = init.body as FormData;
    expect(body.get("source")).toBe("notion");
    expect(body.get("target")).toBe("huly");
    expect(body.get("file")).toBe(file);
  });

  it("posts cancel, retry, and resume actions", async () => {
    mockedGetAuthToken.mockResolvedValue("token-abc");
    const fetchMock = vi.fn().mockImplementation(() =>
      Promise.resolve(
        new Response(JSON.stringify({ id: "job-1" }), {
          status: 202,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    await cancelJob("job-1");
    await retryJob("job-1");
    await resumeJob("job-1");

    expect(fetchMock.mock.calls.map(([url]) => url)).toEqual([
      "https://api.test/api/v1/jobs/job-1/cancel",
      "https://api.test/api/v1/jobs/job-1/retry",
      "https://api.test/api/v1/jobs/job-1/resume",
    ]);
    for (const [, init] of fetchMock.mock.calls) {
      expect(init.method).toBe("POST");
    }
  });

  it("downloads a job artifact with the bearer token", async () => {
    mockedGetAuthToken.mockResolvedValue("token-art");
    const blob = new Blob(["zip-bytes"], { type: "application/zip" });
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(blob, {
        status: 200,
        headers: { "Content-Type": "application/zip" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    const result = await downloadJobArtifact("job-1");

    expect(result.size).toBeGreaterThan(0);
    expect(result.type).toBe("application/zip");
    expect(fetchMock).toHaveBeenCalledWith(
      "https://api.test/api/v1/jobs/job-1/artifact",
      expect.objectContaining({ cache: "no-store" }),
    );
    const headers = fetchMock.mock.calls[0][1].headers as HeadersInit;
    expect(new Headers(headers).get("Authorization")).toBe("Bearer token-art");
  });

  it("maps backend errors to JobsApiError", async () => {
    mockedGetAuthToken.mockResolvedValue("token-789");
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(() =>
        Promise.resolve(
          new Response(
            JSON.stringify({
              error: {
                code: "PAYLOAD_TOO_LARGE",
                message: "Package is too large",
              },
            }),
            {
              status: 413,
              headers: { "Content-Type": "application/json" },
            },
          ),
        ),
      ),
    );

    const error = await createJob({
      source: "notion",
      target: "huly",
      file: new File(["payload"], "big.portad"),
    }).catch((err: unknown) => err);

    expect(error).toBeInstanceOf(JobsApiError);
    expect(error).toMatchObject({
      statusCode: 413,
      code: "PAYLOAD_TOO_LARGE",
      message: "Package is too large",
    });
  });
});

describe("network failure handling", () => {
  const hangingFetch = (_url: string, init?: RequestInit) =>
    new Promise<Response>((_resolve, reject) => {
      const abort = () =>
        reject(new DOMException("The operation was aborted.", "AbortError"));
      if (init?.signal?.aborted) {
        abort();
        return;
      }
      init?.signal?.addEventListener("abort", abort);
    });

  it("times out JSON requests after 15s and does not retry", async () => {
    vi.useFakeTimers();
    mockedGetAuthToken.mockResolvedValue("token-slow");
    const fetchMock = vi.fn(hangingFetch);
    vi.stubGlobal("fetch", fetchMock);

    const promise = fetchJobs();
    const assertion = expect(promise).rejects.toMatchObject({
      name: "JobsApiError",
      code: "TIMEOUT",
      network: true,
      message: "The backend took too long to respond — retry.",
    });
    await vi.advanceTimersByTimeAsync(15_000);
    await assertion;
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("times out JSON response bodies that stall after headers arrive", async () => {
    vi.useFakeTimers();
    mockedGetAuthToken.mockResolvedValue("token-slow-body");

    let requestSignal: AbortSignal | undefined;

    const fetchMock = vi.fn((_url: string, init?: RequestInit) => {
      requestSignal = init?.signal ?? undefined;

      return Promise.resolve(
        new Response(
          new ReadableStream<Uint8Array>({
            start(controller) {
              requestSignal?.addEventListener(
                "abort",
                () => {
                  controller.error(
                    new DOMException(
                      "The operation was aborted.",
                      "AbortError",
                    ),
                  );
                },
                { once: true },
              );
            },
          }),
          { status: 200 },
        ),
      );
    });

    vi.stubGlobal("fetch", fetchMock);

    const promise = fetchJobs();
    const assertion = expect(promise).rejects.toMatchObject({
      name: "JobsApiError",
      code: "TIMEOUT",
      network: true,
      message: "The backend took too long to respond — retry.",
    });

    await vi.advanceTimersByTimeAsync(15_000);
    await assertion;

    expect(requestSignal?.aborted).toBe(true);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("times out artifact response bodies that stall after headers arrive", async () => {
    vi.useFakeTimers();
    mockedGetAuthToken.mockResolvedValue("token-slow-artifact");

    let requestSignal: AbortSignal | undefined;

    const fetchMock = vi.fn((_url: string, init?: RequestInit) => {
      requestSignal = init?.signal ?? undefined;

      return Promise.resolve(
        new Response(
          new ReadableStream<Uint8Array>({
            start(controller) {
              requestSignal?.addEventListener(
                "abort",
                () => {
                  controller.error(
                    new DOMException(
                      "The operation was aborted.",
                      "AbortError",
                    ),
                  );
                },
                { once: true },
              );
            },
          }),
          { status: 200 },
        ),
      );
    });

    vi.stubGlobal("fetch", fetchMock);

    const promise = downloadJobArtifact("job-1");
    const assertion = expect(promise).rejects.toMatchObject({
      name: "JobsApiError",
      code: "TIMEOUT",
      network: true,
      message: "The backend took too long to respond — retry.",
    });

    await vi.advanceTimersByTimeAsync(60_000);
    await assertion;

    expect(requestSignal?.aborted).toBe(true);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("classifies a failed request as reachable when the health probe succeeds", async () => {
    mockedGetAuthToken.mockResolvedValue("token-reachable");
    const fetchMock = vi
      .fn()
      .mockRejectedValueOnce(new TypeError("Failed to fetch"))
      .mockResolvedValueOnce(new Response(null, { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);

    const error = await createJob({
      source: "notion",
      target: "huly",
      file: new File(["payload"], "sample.portad"),
    }).catch((err: unknown) => err);

    expect(error).toBeInstanceOf(JobsApiError);
    expect(error).toMatchObject({
      code: "NETWORK",
      network: true,
      message:
        "The API is reachable but the request failed — please retry. If this persists, the API may be blocking this site.",
    });
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(fetchMock.mock.calls[1][1]).toMatchObject({ mode: "no-cors" });
  });

  it("classifies a failed request as unreachable when the health probe fails", async () => {
    mockedGetAuthToken.mockResolvedValue("token-unreachable");
    const fetchMock = vi
      .fn()
      .mockRejectedValueOnce(new TypeError("Failed to fetch"))
      .mockRejectedValueOnce(new TypeError("Failed to fetch"));
    vi.stubGlobal("fetch", fetchMock);

    const error = await downloadJobArtifact("job-1").catch(
      (err: unknown) => err,
    );

    expect(error).toBeInstanceOf(JobsApiError);
    expect(error).toMatchObject({
      code: "NETWORK",
      network: true,
      message: "Could not reach the backend API. Check your connection and retry.",
    });
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("retries fetchJobs once after a transient network failure", async () => {
    mockedGetAuthToken.mockResolvedValue("token-retry");
    const jobs = [{ id: "job-1", status: "queued" }];
    const fetchMock = vi
      .fn()
      .mockRejectedValueOnce(new TypeError("Failed to fetch"))
      .mockResolvedValueOnce(new Response(null, { status: 200 }))
      .mockResolvedValueOnce(
        new Response(JSON.stringify(jobs), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      );
    vi.stubGlobal("fetch", fetchMock);

    await expect(fetchJobs()).resolves.toEqual(jobs);
    expect(fetchMock).toHaveBeenCalledTimes(3);
    expect(fetchMock.mock.calls[2][0]).toBe("https://api.test/api/v1/jobs");
  });

  it("does not retry non-network backend errors", async () => {
    mockedGetAuthToken.mockResolvedValue("token-500");
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({ error: { message: "Worker exploded" } }),
        { status: 500, headers: { "Content-Type": "application/json" } },
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    await expect(fetchJobs()).rejects.toMatchObject({
      statusCode: 500,
      message: "Worker exploded",
    });
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
});
