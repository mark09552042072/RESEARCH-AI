(function (root) {
  "use strict";

  const STORAGE_KEY = "dayboard-data-v1";

  function emptyState() {
    return { assignments: [], schedule: [], savedArticles: [] };
  }

  function isRecord(value) {
    return value !== null && typeof value === "object" && !Array.isArray(value);
  }

  function readState(storage) {
    try {
      const store = storage || root.localStorage;
      const raw = store.getItem(STORAGE_KEY);
      if (!raw) return emptyState();
      const parsed = JSON.parse(raw);
      if (!isRecord(parsed)) return emptyState();
      return {
        assignments: Array.isArray(parsed.assignments)
          ? parsed.assignments.filter((item) => isRecord(item) && typeof item.id === "string" && typeof item.title === "string")
          : [],
        schedule: Array.isArray(parsed.schedule)
          ? parsed.schedule.filter((item) => isRecord(item) && typeof item.id === "string" && Number.isInteger(item.day))
          : [],
        savedArticles: Array.isArray(parsed.savedArticles)
          ? parsed.savedArticles.filter((item) => isRecord(item) && typeof item.id === "string" && typeof item.assignmentId === "string")
          : [],
      };
    } catch {
      return emptyState();
    }
  }

  function writeState(state, storage) {
    try {
      const store = storage || root.localStorage;
      store.setItem(STORAGE_KEY, JSON.stringify({
        assignments: Array.isArray(state.assignments) ? state.assignments : [],
        schedule: Array.isArray(state.schedule) ? state.schedule : [],
        savedArticles: Array.isArray(state.savedArticles) ? state.savedArticles : [],
      }));
      return true;
    } catch {
      return false;
    }
  }

  const api = { STORAGE_KEY, emptyState, readState, writeState };
  root.DayboardStore = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})(globalThis);
