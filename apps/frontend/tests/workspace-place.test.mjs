import assert from "node:assert/strict";
import test from "node:test";
import { readPlace, startTab } from "../src/matching/place.js";
import { MIN_JD_WORDS, countWords } from "../src/jobs/jdLength.js";

const storage = (value) => ({ getItem: () => value });

test("a reload returns to the last tab and JD", () => {
  const place = readPlace("k", storage(JSON.stringify({ tab: "results", jobId: "j1" })));
  assert.deepEqual(place, { tab: "results", jobId: "j1" });
  assert.equal(startTab("", place), "results");
});

test("damaged or unknown places fall back to the overview", () => {
  for (const value of [null, "{", JSON.stringify({ tab: "admin" })]) {
    assert.equal(startTab("", readPlace("k", storage(value))), "overview");
  }
  const blocked = { getItem() { throw new Error("blocked"); } };
  assert.equal(readPlace("k", blocked), null);
});

test("a landing link wins over the saved tab", () => {
  assert.equal(startTab("#jd", { tab: "results" }), "jd");
  assert.equal(startTab("#review", null), "results");
});

test("JD length counts words the way the backend does", () => {
  assert.equal(countWords("  Lập trình\n Java  "), 3);
  assert.equal(countWords("   "), 0);
  assert.equal(MIN_JD_WORDS, 100);
});
