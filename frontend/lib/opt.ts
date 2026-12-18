/**
 * Counts OPT unemployment days the way SEVIS does: every day from the OPT start date without an employer,
 * weekends included. 90 days are allowed on OPT, 150 in total with the STEM extension.
 * https://studyinthestates.dhs.gov/sevis-help-hub/student-records/fm-student-employment/unemployment-counter
 */

/** Dates are "YYYY-MM-DD", as in <input type="date">. */
export type OptJob = { id: string; employer: string; start: string; end: string | null }; // end null = still working
export type Opt = { start: string; end: string | null; stem: boolean; jobs: OptJob[] };

export type OptCount = {
  state: "not_started" | "counting" | "over" | "ended"; // over = more days used than allowed
  limit: number;
  used: number; // today included
  left: number; // never below 0
  employed: boolean; // today
  reaches: string | null; // the day the last allowed day is used, if nothing changes
};

const DAY = 86_400_000;
// Days as whole numbers in UTC, so daylight saving time can't add or drop one.
const toDay = (date: string) => Math.round(Date.parse(`${date}T00:00:00Z`) / DAY);
const toDate = (day: number) => new Date(day * DAY).toISOString().slice(0, 10);

/** Today on the student's own calendar. */
export function localToday(now = new Date()): string {
  const two = (n: number) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${two(now.getMonth() + 1)}-${two(now.getDate())}`;
}

export const daysBetween = (from: string, to: string) => toDay(to) - toDay(from);

export function countOpt(opt: Opt, today: string): OptCount {
  const limit = opt.stem ? 150 : 90;
  const first = toDay(opt.start);
  const last = opt.end ? toDay(opt.end) : Infinity;
  const now = toDay(today);
  const jobs = opt.jobs.map((j) => [toDay(j.start), j.end ? toDay(j.end) : Infinity]);
  const worksOn = (day: number) => jobs.some(([from, to]) => day >= from && day <= to);

  let used = 0;
  for (let d = first; d <= Math.min(now, last); d++) if (!worksOn(d)) used++;

  let reaches: string | null = null;
  if (used < limit) {
    // Look ahead, because a job can be planned, or have an end date already. OPT and STEM OPT together last 3 years.
    let total = used;
    for (let d = Math.max(now + 1, first); d <= Math.min(last, Math.max(now, first) + 4 * 366); d++) {
      if (!worksOn(d) && ++total === limit) {
        reaches = toDate(d);
        break;
      }
    }
  }
  const state = used > limit ? "over" : now < first ? "not_started" : now > last ? "ended" : "counting";
  return { state, limit, used, left: Math.max(0, limit - used), employed: worksOn(now), reaches };
}

/** What's wrong with these dates, in plain words, or null. */
export function dateProblem(start: string, end: string | null, what: string): string | null {
  const ok = (d: string) => /^20\d\d-\d\d-\d\d$/.test(d) && !Number.isNaN(Date.parse(d));
  if (!start) return `Enter the ${what} start date.`;
  if (!ok(start) || (end && !ok(end))) return "Check the year in your dates.";
  if (end && end < start) return "The end date is before the start date.";
  return null;
}
