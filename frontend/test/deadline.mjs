import assert from "node:assert/strict";
import { formatDeadline } from "../src/lib/opportunity.ts";

const localDay = (offset) => {
  const now = new Date();
  return new Date(Date.UTC(now.getFullYear(), now.getMonth(), now.getDate() + offset))
    .toISOString().slice(0, 10);
};

assert.equal(formatDeadline(localDay(-1)).tone, "expired");
assert.equal(formatDeadline(localDay(0)).tagText, "今天截止");
assert.equal(formatDeadline(localDay(1)).days, 1);
assert.equal(formatDeadline("滚动申请").tone, "rolling");
assert.equal(formatDeadline("Rolling admissions").tone, "rolling");
for (const value of [undefined, "见官网", "2027-02-29", "2027-03-01 或更早"]) {
  assert.equal(formatDeadline(value).tone, "unknown");
}
