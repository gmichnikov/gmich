const assert = require("assert");
const path = require("path");
const progress = require(path.join(
    __dirname,
    "..",
    "..",
    "app",
    "projects",
    "year_2027",
    "static",
    "year_2027.js"
));

const HOUR_MS = 60 * 60 * 1000;

assert.strictEqual(progress.HOURS_IN_YEAR, 8760);
assert.strictEqual(progress.DURATION_MS, 8760 * HOUR_MS);

const before = progress.getProgress(Date.parse("2026-12-31T23:59:59-05:00"));
assert.deepStrictEqual(before, {
    percent: "0.000",
    completedHours: 0,
    currentHour: -1,
});

const start = progress.getProgress(progress.YEAR_START_MS);
assert.deepStrictEqual(start, {
    percent: "0.000",
    completedHours: 0,
    currentHour: 0,
});

const beforeTenth = progress.getProgress(progress.YEAR_START_MS + 315359);
assert.strictEqual(beforeTenth.percent, "0.000");

const tenth = progress.getProgress(progress.YEAR_START_MS + 315360);
assert.strictEqual(tenth.percent, "0.001");

const stillFirstHour = progress.getProgress(progress.YEAR_START_MS + HOUR_MS - 1);
assert.strictEqual(stillFirstHour.completedHours, 0);
assert.strictEqual(stillFirstHour.currentHour, 0);

const secondHour = progress.getProgress(progress.YEAR_START_MS + HOUR_MS);
assert.strictEqual(secondHour.completedHours, 1);
assert.strictEqual(secondHour.currentHour, 1);

const lastInstant = progress.getProgress(progress.YEAR_END_MS - 1);
assert.strictEqual(lastInstant.percent, "99.999");
assert.strictEqual(lastInstant.completedHours, 8759);
assert.strictEqual(lastInstant.currentHour, 8759);

const after = progress.getProgress(progress.YEAR_END_MS);
assert.deepStrictEqual(after, {
    percent: "100.000",
    completedHours: 8760,
    currentHour: -1,
});

console.log("year_2027 progress tests passed");
