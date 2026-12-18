import assert from "node:assert/strict";
import { test } from "node:test";

import { countThisWeek } from "./goal.ts";

const at = (day: number, hour = 12) => new Date(2026, 11, day, hour).toISOString(); // December 2026, the 14th is a Monday

test("the week starts on Monday at midnight", () => {
  const friday = new Date(2026, 11, 18, 9);
  assert.equal(countThisWeek([at(13, 23), at(14, 0), at(18, 8)], friday), 2);
});

test("Sunday still belongs to the week that began on Monday", () => {
  assert.equal(countThisWeek([at(14), at(20)], new Date(2026, 11, 20, 22)), 2);
  assert.equal(countThisWeek([at(14), at(20)], new Date(2026, 11, 21, 1)), 0);
});
