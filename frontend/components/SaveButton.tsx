"use client";

import { removeApplication, setApplicationStatus, type ApplicationStatus } from "@/lib/storage";

type Props = {
  job: { id: string; company: string; title: string; url: string };
  status: ApplicationStatus | undefined;
  onStatus: (status: ApplicationStatus | undefined) => void;
};

/** The heart. Gone once the student opens the company's page: the job is in Applications from then on. */
export function SaveButton({ job, status, onStatus }: Props) {
  if (status && status !== "later") return null;
  const saved = status === "later";

  function toggle() {
    if (saved) removeApplication(job.id);
    else setApplicationStatus({ job_id: job.id, company: job.company, title: job.title, url: job.url }, "later");
    onStatus(saved ? undefined : "later");
  }

  return (
    <button
      type="button"
      onClick={toggle}
      aria-pressed={saved}
      aria-label={`Save ${job.title} at ${job.company} for later`}
      title={saved ? "Saved for later" : "Save for later"}
      className={`heart press grid h-11 w-11 shrink-0 place-items-center rounded-full ${saved ? "bg-pink-soft text-pink" : "bg-lav-2 text-muted hover:text-pink"}`}
    >
      <svg width="20" height="20" viewBox="0 0 24 24" fill={saved ? "currentColor" : "none"} stroke="currentColor" strokeWidth="2.2" strokeLinejoin="round" aria-hidden="true">
        <path d="M12 20.5S3.5 15.5 3.5 9.2A4.7 4.7 0 0 1 12 6.4a4.7 4.7 0 0 1 8.5 2.8c0 6.3-8.5 11.3-8.5 11.3z" />
      </svg>
    </button>
  );
}
