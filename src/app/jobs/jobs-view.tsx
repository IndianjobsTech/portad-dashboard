"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import {
  IconArrowRight,
  IconRefresh,
  IconShield,
  IconUpload,
} from "@/components/icons";
import Reveal from "@/components/reveal";
import { Section, SectionHeading } from "@/components/section";
import { useAuth } from "@/lib/auth";
import {
  cancelJob,
  downloadJobArtifact,
  fetchJobs,
  resumeJob,
  retryJob,
  type Job,
  type JobStatus,
} from "@/lib/jobs";

const MAX_ATTEMPTS = 3;
type JobAction = "cancel" | "retry" | "resume";

const FEATURES = [
  {
    icon: IconUpload,
    title: "Server-side package check",
    body: "Checks ZIP structure, manifest, and SHA-256 checksums, then renders the Huly workspace files",
  },
  {
    icon: IconRefresh,
    title: "Job history",
    body: "Recent jobs listed for your account with queued, running, and finished states",
  },
  {
    icon: IconShield,
    title: "Account required",
    body: "Uploads use your Firebase session and stay scoped to your personal workspace",
  },
];

const STATUS_STYLES: Record<JobStatus, string> = {
  queued:
    "border-amber-300 bg-amber-50 text-amber-700 dark:border-amber-400/30 dark:bg-amber-400/10 dark:text-amber-300",
  running:
    "border-brand-300 bg-brand-50 text-brand-700 dark:border-brand-400/30 dark:bg-brand-500/10 dark:text-brand-300",
  succeeded:
    "border-emerald-300 bg-emerald-50 text-emerald-700 dark:border-emerald-400/30 dark:bg-emerald-400/10 dark:text-emerald-300",
  failed:
    "border-red-300 bg-red-50 text-red-700 dark:border-red-400/30 dark:bg-red-400/10 dark:text-red-300",
};

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function formatDate(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString();
}

function statusLabel(status: JobStatus): string {
  return status.charAt(0).toUpperCase() + status.slice(1);
}

function canRetry(job: Job): boolean {
  return (
    (job.status === "failed" || job.status === "succeeded") &&
    job.stage !== "cancelled" &&
    !job.attempts_exhausted &&
    job.attempts < MAX_ATTEMPTS
  );
}

function canResume(job: Job): boolean {
  return (
    job.status === "failed" &&
    job.stage === "cancelled" &&
    !job.attempts_exhausted &&
    job.attempts < MAX_ATTEMPTS
  );
}

function JobCard({
  job,
  busy,
  downloading,
  onAction,
  onDownload,
}: {
  job: Job;
  busy: boolean;
  downloading: boolean;
  onAction: (job: Job, action: JobAction) => void;
  onDownload: (job: Job) => void;
}) {
  const actionButtonClass =
    "rounded-full border border-slate-300 bg-white px-4 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50 dark:border-white/15 dark:bg-transparent dark:text-frost-300 dark:hover:bg-white/[0.04]";

  return (
    <li
      data-testid="job-card"
      className="rounded-2xl border border-slate-200 bg-white/90 p-5 shadow-sm dark:border-white/10 dark:bg-space-850 dark:shadow-none"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="text-base font-semibold text-slate-900 dark:text-frost-50">
            {job.source} → {job.target}
          </h3>
          <p className="mt-1 break-all font-mono text-xs text-slate-500 dark:text-frost-500">
            {job.package_name} · {formatBytes(job.package_size)} · sha256{" "}
            {job.package_sha256.slice(0, 12)}
          </p>
        </div>
        <span
          className={
            "rounded-full border px-2.5 py-1 text-xs font-semibold " +
            STATUS_STYLES[job.status]
          }
        >
          {statusLabel(job.status)}
        </span>
      </div>

      <div className="mt-4">
        <div className="flex items-center justify-between text-xs text-slate-500 dark:text-frost-500">
          <span>{job.stage.replaceAll("_", " ")}</span>
          <span>{job.progress}%</span>
        </div>
        <div
          role="progressbar"
          aria-label={`Job progress ${job.progress}%`}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={job.progress}
          className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-slate-100 dark:bg-white/10"
        >
          <div
            className={
              "h-full rounded-full " +
              (job.status === "failed"
                ? "bg-red-500"
                : job.status === "succeeded"
                  ? "bg-emerald-500"
                  : "bg-gradient-to-r from-brand-500 to-ice-400")
            }
            style={{ width: `${job.progress}%` }}
          />
        </div>
      </div>

      {job.message && (
        <p className="mt-3 text-sm text-slate-600 dark:text-frost-400">
          {job.message}
        </p>
      )}

      {job.error && (
        <p
          role="alert"
          className="mt-3 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700 dark:border-red-500/30 dark:bg-red-950/30 dark:text-red-300"
        >
          {job.error}
        </p>
      )}

      {job.result && (
        <dl className="mt-3 grid gap-1 text-xs text-slate-600 dark:text-frost-400 sm:grid-cols-2">
          <div>
            <dt className="inline font-semibold">Format: </dt>
            <dd className="inline">
              {job.result.format ?? "portad"} {job.result.version ?? ""}
            </dd>
          </div>
          <div>
            <dt className="inline font-semibold">Verified files: </dt>
            <dd className="inline">{job.result.verified_files ?? 0}</dd>
          </div>
          {job.result.workspace_name && (
            <div>
              <dt className="inline font-semibold">Workspace: </dt>
              <dd className="inline">{job.result.workspace_name}</dd>
            </div>
          )}
          {job.result.source && (
            <div>
              <dt className="inline font-semibold">Source provider: </dt>
              <dd className="inline">{job.result.source}</dd>
            </div>
          )}
          {job.result.workspace_import && (
            <div>
              <dt className="inline font-semibold">Workspace files: </dt>
              <dd className="inline">
                {job.result.workspace_import.files_written}
              </dd>
            </div>
          )}
          {job.result.workspace_import && (
            <div>
              <dt className="inline font-semibold">Projects: </dt>
              <dd className="inline">
                {job.result.workspace_import.projects}
              </dd>
            </div>
          )}
        </dl>
      )}

      {job.artifact_name && (
        <div className="mt-3">
          <button
            type="button"
            disabled={downloading}
            onClick={() => onDownload(job)}
            className="btn-primary inline-flex items-center gap-2 rounded-lg px-4 py-2 text-xs font-semibold disabled:cursor-not-allowed disabled:opacity-50"
          >
            {downloading ? "Preparing download…" : "Download workspace"}
          </button>
          <span className="ml-2 break-all font-mono text-xs text-slate-500 dark:text-frost-600">
            {job.artifact_name}
            {job.artifact_size ? ` · ${formatBytes(job.artifact_size)}` : ""}
          </span>
        </div>
      )}

      <p className="mt-4 break-all text-xs text-slate-500 dark:text-frost-600">
        Job {job.id} · Attempt {Math.max(job.attempts, 1)} of {MAX_ATTEMPTS}
      </p>

      <p className="mt-1 text-xs text-slate-500 dark:text-frost-600">
        Created {formatDate(job.created_at)}
        {job.finished_at ? ` · Finished ${formatDate(job.finished_at)}` : ""}
      </p>

      {(job.status === "queued" ||
        job.status === "running" ||
        canRetry(job) ||
        canResume(job)) && (
        <div className="mt-4 flex flex-wrap gap-2">
          {(job.status === "queued" || job.status === "running") && (
            <button
              type="button"
              disabled={busy}
              onClick={() => onAction(job, "cancel")}
              className={actionButtonClass}
            >
              Cancel job
            </button>
          )}
          {canRetry(job) && (
            <button
              type="button"
              disabled={busy}
              onClick={() => onAction(job, "retry")}
              className={actionButtonClass}
            >
              Retry job
            </button>
          )}
          {canResume(job) && (
            <button
              type="button"
              disabled={busy}
              onClick={() => onAction(job, "resume")}
              className={actionButtonClass}
            >
              Resume job
            </button>
          )}
        </div>
      )}
    </li>
  );
}

export default function JobsView() {
  const { ready, session } = useAuth();
  const [jobs, setJobs] = useState<Job[]>([]);
  const [loadedKey, setLoadedKey] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [busyJobId, setBusyJobId] = useState<string | null>(null);
  const [downloadingJobId, setDownloadingJobId] = useState<string | null>(null);
  const sessionKey = session
    ? `${session.uid ?? session.email}:${session.since}`
    : null;

  useEffect(() => {
    if (!ready || !sessionKey) return;
    let mounted = true;
    fetchJobs()
      .then((data) => {
        if (!mounted) return;
        setJobs(data);
        setError(null);
      })
      .catch((err: unknown) => {
        if (!mounted) return;
        setError(err instanceof Error ? err.message : "Could not load jobs.");
      })
      .finally(() => {
        if (mounted) setLoadedKey(sessionKey);
      });
    return () => {
      mounted = false;
    };
  }, [ready, sessionKey]);

  const refreshJobs = useCallback(() => {
    if (!sessionKey) return;
    fetchJobs()
      .then((data) => {
        setJobs(data);
        setError(null);
      })
      .catch((err: unknown) => {
        setError(err instanceof Error ? err.message : "Could not load jobs.");
      });
  }, [sessionKey]);

  const handleAction = useCallback(
    (job: Job, action: JobAction) => {
      setBusyJobId(job.id);
      setActionError(null);
      const run =
        action === "cancel"
          ? cancelJob
          : action === "retry"
            ? retryJob
            : resumeJob;
      run(job.id)
        .then(() => {
          refreshJobs();
        })
        .catch((err: unknown) => {
          setActionError(
            err instanceof Error ? err.message : "Could not update the job.",
          );
        })
        .finally(() => {
          setBusyJobId(null);
        });
    },
    [refreshJobs],
  );

  const handleDownload = useCallback((job: Job) => {
    setDownloadingJobId(job.id);
    setActionError(null);
    downloadJobArtifact(job.id)
      .then((blob) => {
        const url = URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.href = url;
        link.download = job.artifact_name ?? "workspace.zip";
        document.body.appendChild(link);
        link.click();
        link.remove();
        URL.revokeObjectURL(url);
      })
      .catch((err: unknown) => {
        setActionError(
          err instanceof Error ? err.message : "Could not download the artifact.",
        );
      })
      .finally(() => {
        setDownloadingJobId(null);
      });
  }, []);

  useEffect(() => {
    if (!sessionKey || loadedKey !== sessionKey) return;
    const hasActive = jobs.some(
      (job) => job.status === "queued" || job.status === "running",
    );
    if (!hasActive) return;
    const timer = window.setInterval(refreshJobs, 3000);
    return () => window.clearInterval(timer);
  }, [sessionKey, loadedKey, jobs, refreshJobs]);

  const showLoading = !ready || (Boolean(session) && loadedKey !== sessionKey);

  return (
    <Section>
      <SectionHeading
        eyebrow="Jobs"
        title="Hosted jobs"
        sub="Run a package check from the migration wizard, then follow its progress here."
      />

      <Reveal delay={0.1}>
        <div className="mx-auto mt-12 max-w-3xl">
          {showLoading && (
            <div
              role="status"
              className="rounded-3xl border border-slate-200 bg-white/90 p-10 text-center text-sm text-slate-600 dark:border-white/10 dark:bg-space-850 dark:text-frost-400"
            >
              Loading jobs…
            </div>
          )}

          {!showLoading && !session && (
            <div className="rounded-3xl border border-slate-200 bg-white/90 p-6 text-center shadow-sm dark:border-white/10 dark:bg-space-850 dark:shadow-none sm:p-10">
              <h2 className="text-xl font-semibold text-slate-900 dark:text-frost-50">
                Sign in to see hosted jobs
              </h2>
              <p className="mx-auto mt-2 max-w-md text-sm leading-6 text-slate-600 dark:text-frost-400">
                Hosted jobs are tied to your account. Sign in to upload a
                package check and see its status.
              </p>
              <div className="mt-7 flex flex-wrap items-center justify-center gap-3">
                <Link
                  href="/account"
                  className="btn-primary inline-flex items-center gap-2 rounded-lg px-5 py-2.5 text-sm font-medium"
                >
                  Sign in
                  <IconArrowRight className="h-4 w-4" />
                </Link>
                <Link
                  href="/migrate"
                  className="rounded-full border border-slate-300 bg-white px-5 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50 dark:border-white/15 dark:bg-transparent dark:text-frost-300 dark:hover:bg-white/[0.04]"
                >
                  Open migration wizard
                </Link>
              </div>
            </div>
          )}

          {!showLoading && session && error && (
            <div
              role="alert"
              className="rounded-3xl border border-red-200 bg-red-50 p-6 text-center dark:border-red-500/30 dark:bg-red-950/30"
            >
              <p className="text-sm font-medium text-red-700 dark:text-red-300">
                {error}
              </p>
              <button
                type="button"
                onClick={() => {
                  setError(null);
                  refreshJobs();
                }}
                className="mt-4 rounded-full border border-red-300 bg-white px-4 py-2 text-xs font-semibold text-red-700 hover:bg-red-50 dark:border-red-500/30 dark:bg-transparent dark:text-red-300"
              >
                Retry
              </button>
            </div>
          )}

          {!showLoading && session && !error && jobs.length === 0 && (
            <div className="relative overflow-hidden rounded-3xl border border-slate-200 bg-white/90 p-6 text-center shadow-sm dark:border-white/10 dark:bg-space-850 dark:shadow-none sm:p-10">
              <h2 className="text-xl font-semibold text-slate-900 dark:text-frost-50">
                No jobs yet
              </h2>
              <p className="mx-auto mt-2 max-w-md text-sm leading-6 text-slate-600 dark:text-frost-400">
                Start a migration to queue your first hosted package check. You
                can also run the full pipeline locally with the CLI.
              </p>
              <div className="mt-7 flex flex-wrap items-center justify-center gap-3">
                <Link
                  href="/migrate"
                  className="btn-primary group inline-flex items-center gap-2 rounded-lg px-5 py-2.5 text-sm font-medium"
                >
                  Start a migration
                  <IconArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
                </Link>
                <span className="font-mono text-xs text-slate-500 dark:text-frost-600">
                  portad jobs list
                </span>
              </div>
            </div>
          )}

          {!showLoading && session && !error && jobs.length > 0 && (
            <>
              {actionError && (
                <p
                  role="alert"
                  className="mb-4 rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 dark:border-red-500/30 dark:bg-red-950/30 dark:text-red-300"
                >
                  {actionError}
                </p>
              )}
              <ul className="grid gap-4">
                {jobs.map((job) => (
                  <JobCard
                    key={job.id}
                    job={job}
                    busy={busyJobId === job.id}
                    downloading={downloadingJobId === job.id}
                    onAction={handleAction}
                    onDownload={handleDownload}
                  />
                ))}
              </ul>
            </>
          )}
        </div>
      </Reveal>

      <div className="mx-auto mt-12 grid max-w-3xl gap-4 sm:grid-cols-3">
        {FEATURES.map((item, i) => {
          const Icon = item.icon;
          return (
            <Reveal key={item.title} delay={0.15 + i * 0.08}>
              <div className="glass h-full rounded-2xl p-5">
                <span className="grid h-9 w-9 place-items-center rounded-lg bg-brand-50 text-brand-600 ring-1 ring-brand-200 dark:bg-brand-500/15 dark:text-brand-300 dark:ring-brand-400/25">
                  <Icon className="h-4 w-4" />
                </span>
                <h3 className="mt-3.5 text-sm font-semibold text-slate-900 dark:text-frost-100">
                  {item.title}
                </h3>
                <p className="mt-1 text-xs leading-5 text-slate-600 dark:text-frost-500">
                  {item.body}
                </p>
              </div>
            </Reveal>
          );
        })}
      </div>

      <p className="mt-10 text-center text-xs text-slate-500 dark:text-frost-600">
        Jobs are stored in Postgres. The backend worker validates the package,
        renders the Huly workspace files, and keeps them for download.
      </p>
    </Section>
  );
}
