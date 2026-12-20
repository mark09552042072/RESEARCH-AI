"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const { STORAGE_KEY, emptyState, readState, writeState } = require("../planner.js");

function memoryStorage(initial = null) {
  let value = initial;
  return {
    getItem(key) {
      assert.equal(key, STORAGE_KEY);
      return value;
    },
    setItem(key, next) {
      assert.equal(key, STORAGE_KEY);
      value = next;
    },
    get value() {
      return value;
    },
  };
}

test("assignment and timetable data persist and reload from local storage", () => {
  const storage = memoryStorage();
  const state = {
    assignments: [{ id: "a1", title: "Read a chapter", due: "2026-12-22" }],
    schedule: [{ id: "c1", subject: "Biology", day: 1 }],
    savedArticles: [{ id: "r1", assignmentId: "a1", title: "A source" }],
  };

  assert.equal(writeState(state, storage), true);
  assert.deepEqual(readState(storage), state);
});

test("invalid or absent local data yields an empty planner", () => {
  assert.deepEqual(readState(memoryStorage()), emptyState());
  assert.deepEqual(readState(memoryStorage("{invalid")), emptyState());
  assert.deepEqual(readState(memoryStorage(JSON.stringify({ assignments: "not-an-array" }))), emptyState());
  assert.deepEqual(readState(memoryStorage(JSON.stringify({
    assignments: [null, "bad", { id: "a1", title: "Keep me" }],
    schedule: [null, 3, { id: "c1", day: 1 }],
    savedArticles: [null, { id: "r1", assignmentId: "" }],
  }))), {
    assignments: [{ id: "a1", title: "Keep me" }],
    schedule: [{ id: "c1", day: 1 }],
    savedArticles: [{ id: "r1", assignmentId: "" }],
  });
});

test("storage failures are handled without throwing", () => {
  const blocked = {
    getItem() { throw new Error("blocked"); },
    setItem() { throw new Error("blocked"); },
  };
  assert.deepEqual(readState(blocked), emptyState());
  assert.equal(writeState(emptyState(), blocked), false);
});
