import assert from "node:assert/strict";
import { test } from "node:test";

import { countOpt, dateProblem, localToday, type Opt, type OptJob } from "./opt.ts";

const job = (start: string, end: string | null = null): OptJob => ({ id: start, employer: "Acme", start, end });
const opt = (extra: Partial<Opt> = {}): Opt => ({ start: "2026-06-01", end: null, stem: false, jobs: [], ...extra });

test("counts every day from the start date, weekends and today included", () => {
  const c = countOpt(opt(), "2026-06-10");
  assert.deepEqual([c.state, c.used, c.left, c.employed], ["counting", 10, 80, false]);
  assert.equal(c.reaches, "2026-08-29"); // June 30 + July 31 + 29 = 90 days
});

test("exactly 90 days is allowed, 91 is not", () => {
  const last = countOpt(opt(), "2026-08-29");
  assert.deepEqual([last.state, last.used, last.left], ["counting", 90, 0]);
  const over = countOpt(opt(), "2026-08-30");
  assert.deepEqual([over.state, over.used, over.left, over.reaches], ["over", 91, 0, null]);
});

test("days with a job don't count, first and last day included", () => {
  const c = countOpt(opt({ jobs: [job("2026-06-11", "2026-06-20")] }), "2026-06-25");
  assert.equal(c.used, 15); // June 1-10 and 21-25
});

test("a current job stops the count", () => {
  const c = countOpt(opt({ jobs: [job("2026-06-11")] }), "2026-12-16");
  assert.deepEqual([c.used, c.left, c.employed, c.reaches], [10, 80, true, null]);
});

test("overlapping jobs, and a job from before OPT, are not counted twice", () => {
  const jobs = [job("2026-05-01", "2026-06-05"), job("2026-06-03", "2026-06-08")];
  assert.equal(countOpt(opt({ jobs }), "2026-06-10").used, 2);
});

test("STEM OPT allows 150 in total", () => {
  const c = countOpt(opt({ stem: true }), "2026-08-30");
  assert.deepEqual([c.limit, c.used, c.left, c.state], [150, 91, 59, "counting"]);
});

test("looks ahead at planned jobs and job end dates", () => {
  assert.equal(countOpt(opt({ jobs: [job("2026-06-15")] }), "2026-06-10").reaches, null);
  // 10 days used, then a job until June 30: 80 more days from July 1
  assert.equal(countOpt(opt({ jobs: [job("2026-06-11", "2026-06-30")] }), "2026-06-15").reaches, "2026-09-18");
});

test("before OPT starts and after it ends", () => {
  const before = countOpt(opt(), "2026-05-20");
  assert.deepEqual([before.state, before.used, before.reaches], ["not_started", 0, "2026-08-29"]);
  const after = countOpt(opt({ end: "2026-06-30" }), "2026-12-16");
  assert.deepEqual([after.state, after.used, after.reaches], ["ended", 30, null]);
});

test("daylight saving time doesn't change the count", () => {
  assert.equal(countOpt(opt({ start: "2026-03-01" }), "2026-03-31").used, 31);
  assert.equal(countOpt(opt({ start: "2026-10-25" }), "2026-11-05").used, 12);
});

test("today is the student's own date, not UTC", () => {
  assert.equal(localToday(new Date(2026, 11, 5, 23, 59)), "2026-12-05");
});

test("date problems", () => {
  assert.equal(dateProblem("2026-06-01", null, "OPT"), null);
  assert.match(dateProblem("", null, "OPT")!, /Enter/);
  assert.match(dateProblem("2026-06-01", "2026-05-01", "OPT")!, /before/);
  assert.match(dateProblem("0026-06-01", null, "OPT")!, /year/);
});
