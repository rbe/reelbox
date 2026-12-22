import {
  Badge,
  type BadgeTone,
  Card,
  EmptyState,
  PageHead,
} from "@rbe/orgme-ui";
import { useCallback, useEffect } from "react";
import { type JobResult, type JobState, listJobs } from "../api";
import { useApiBase } from "../apiBase";
import type { Translate } from "../language";
import { Problem } from "../Problem";
import { useLoad } from "../useLoad";

/** While a job waits or runs, the page asks the local API again after this time. */
export const REFRESH_MS = 2000;

const TONE: Record<JobState["state"], BadgeTone> = {
  queued: "neutral",
  running: "accent",
  done: "ok",
  failed: "bad",
};

// The Jobs page: every job of the running reelbox, newest first.
export function JobsPage({ t }: { t: Translate }) {
  const apiBase = useApiBase();
  const load = useCallback(() => listJobs(apiBase), [apiBase]);
  const jobs = useLoad(load);
  const busy = (jobs.data ?? []).some(
    (job) => job.state === "queued" || job.state === "running",
  );
  const { reload } = jobs;
  useEffect(() => {
    if (!busy) return;
    const timer = window.setTimeout(reload, REFRESH_MS);
    return () => window.clearTimeout(timer);
  }, [busy, jobs.data, reload]);
  return (
    <>
      <PageHead title={t("jobsTitle")} sub={t("jobsIntro")} />
      {jobs.error !== undefined && (
        <Problem error={jobs.error} t={t} retry={jobs.reload} />
      )}
      {jobs.data === undefined && jobs.error === undefined && (
        <p role="status">{t("loadingJobs")}</p>
      )}
      {jobs.data?.length === 0 && <EmptyState>{t("noJobs")}</EmptyState>}
      {jobs.data?.map((job) => (
        <JobCard key={job.id} job={job} t={t} />
      ))}
    </>
  );
}

function JobCard({ job, t }: { job: JobState; t: Translate }) {
  const percent = job.progress === null ? null : Math.round(job.progress * 100);
  return (
    <Card>
      <div className="reelbox-row">
        <Badge>{t(`kind_${job.kind}`)}</Badge>
        <span className="reelbox-grow reelbox-title">{job.title}</span>
        <Badge tone={TONE[job.state]}>{t(`state_${job.state}`)}</Badge>
      </div>
      {job.state === "running" && percent !== null && (
        <progress
          max={100}
          value={percent}
          aria-label={t("progress", { percent })}
        >
          {t("progress", { percent })}
        </progress>
      )}
      {job.result?.new !== undefined && (
        <SyncCounts result={job.result} t={t} />
      )}
      {job.error && <p role="alert">{job.error}</p>}
      {job.log.length > 0 && (
        <details>
          <summary>{t("showLog")}</summary>
          <pre className="reelbox-log">{job.log.join("\n")}</pre>
        </details>
      )}
    </Card>
  );
}

// What a sync did: its new, skipped, and failed files.
function SyncCounts({ result, t }: { result: JobResult; t: Translate }) {
  return (
    <p>
      {t("syncCounts", {
        new: result.new ?? 0,
        skipped: result.skipped ?? 0,
        failed: result.failed ?? 0,
      })}{" "}
      {result.limit_reached && t("syncLimitReached")}
    </p>
  );
}
