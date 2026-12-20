"use strict";

const $ = (id) => document.getElementById(id);
const store = window.DayboardStore;
let state = store.readState();
let activeView = "today";
let toastTimer;

const weekdays = [
  { index: 1, name: "Monday", short: "Mon" },
  { index: 2, name: "Tuesday", short: "Tue" },
  { index: 3, name: "Wednesday", short: "Wed" },
  { index: 4, name: "Thursday", short: "Thu" },
  { index: 5, name: "Friday", short: "Fri" },
  { index: 6, name: "Saturday", short: "Sat" },
  { index: 0, name: "Sunday", short: "Sun" },
];

function node(tag, className, value) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (value !== undefined && value !== null) element.textContent = String(value);
  return element;
}

function localDateKey(date = new Date()) {
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
}

function dateFromKey(key) {
  const [year, month, day] = String(key || "").split("-").map(Number);
  if (!year || !month || !day) return null;
  const result = new Date(year, month - 1, day);
  return Number.isNaN(result.getTime()) ? null : result;
}

function dayDistance(key) {
  const target = dateFromKey(key);
  if (!target) return null;
  const today = dateFromKey(localDateKey());
  return Math.round((target.getTime() - today.getTime()) / 86_400_000);
}

function shortDate(key) {
  const date = dateFromKey(key);
  return date ? new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric" }).format(date) : "Date not set";
}

function friendlyDue(key) {
  const distance = dayDistance(key);
  if (distance === 0) return "Today";
  if (distance === 1) return "Tomorrow";
  if (distance === -1) return "1 day late";
  if (distance !== null && distance < -1) return `${Math.abs(distance)} days late`;
  return shortDate(key);
}

function persist(message = "Saved on this device.") {
  if (store.writeState(state)) {
    if (message) showToast(message);
    return true;
  }
  showToast("Browser storage is unavailable. Your changes may not be saved.");
  return false;
}

function showToast(message) {
  const toast = $("toast");
  toast.textContent = message;
  toast.classList.add("is-visible");
  window.clearTimeout(toastTimer);
  toastTimer = window.setTimeout(() => toast.classList.remove("is-visible"), 2600);
}

function createId() {
  return window.crypto?.randomUUID?.() || `db-${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

function setView(view) {
  activeView = view === "articles" ? "articles" : "today";
  $("today-view").hidden = activeView !== "today";
  $("articles-view").hidden = activeView !== "articles";
  document.querySelectorAll(".nav-link").forEach((button) => {
    const selected = button.dataset.view === activeView;
    button.classList.toggle("is-active", selected);
    if (selected) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  });
  if (activeView === "articles") $("search-query").focus({ preventScroll: true });
}

function openAssignment(item = null) {
  const form = $("assignment-form");
  form.reset();
  $("assignment-id").value = item?.id || "";
  $("assignment-title").value = item?.title || "";
  $("assignment-subject").value = item?.subject || "";
  $("assignment-type").value = item?.type || "assignment";
  $("assignment-due").value = item?.due || localDateKey();
  $("assignment-notes").value = item?.notes || "";
  $("assignment-dialog-title").textContent = item ? "Edit assignment" : "Add an assignment";
  $("assignment-dialog").showModal();
  $("assignment-title").focus();
}

function renderDashboard() {
  const today = new Date();
  $("today-date").textContent = new Intl.DateTimeFormat(undefined, {
    weekday: "long", month: "long", day: "numeric",
  }).format(today).toUpperCase();
  const openAssignments = state.assignments
    .filter((item) => item && !item.completed)
    .sort((a, b) => String(a.due || "").localeCompare(String(b.due || "")));
  const next = openAssignments.find((item) => dayDistance(item.due) !== null);
  $("next-deadline").textContent = next?.title || "Nothing due yet";
  $("deadline-detail").textContent = next
    ? `${next.subject || "No subject"} · ${friendlyDue(next.due)}`
    : "Add an assignment to get started";

  const countdown = openAssignments
    .filter((item) => {
      const distance = dayDistance(item.due);
      return ["exam", "study"].includes(item.type) && distance !== null && distance >= 0;
    })
    .sort((a, b) => String(a.due).localeCompare(String(b.due)))[0];
  if (countdown) {
    const distance = dayDistance(countdown.due);
    $("next-countdown").textContent = distance === 0 ? "Today is the day" : `${distance} ${distance === 1 ? "day" : "days"}`;
    $("countdown-detail").textContent = `${countdown.type === "exam" ? "Exam" : "Study session"} · ${countdown.title}`;
  } else {
    $("next-countdown").textContent = "Your pace, your plan";
    $("countdown-detail").textContent = "Study and exam dates show up here";
  }
  const completedToday = state.assignments.filter((item) =>
    item && item.completed && item.completedAt === localDateKey()
  ).length;
  $("completed-count").textContent = `${completedToday} done today`;
  renderAssignments(openAssignments);
  renderTimetable();
}

function renderAssignments(openAssignments) {
  const list = $("assignment-list");
  list.replaceChildren();
  if (!state.assignments.length) {
    const empty = node("div", "empty-state");
    empty.append(node("span", "empty-illustration", "✳"));
    empty.append(node("strong", "", "Start with one small thing"));
    empty.append(node("p", "", "Add an assignment, study block or exam. You can adjust the plan any time."));
    const add = node("button", "text-button", "＋ Add an assignment");
    add.type = "button";
    add.addEventListener("click", () => openAssignment());
    empty.append(add);
    list.append(empty);
    return;
  }

  const unfinished = openAssignments.slice(0, 7);
  const completed = state.assignments
    .filter((item) => item && item.completed)
    .sort((a, b) => String(b.completedAt || "").localeCompare(String(a.completedAt || "")))
    .slice(0, Math.max(0, 7 - unfinished.length));
  [...unfinished, ...completed].forEach((item) => {
    const row = node("article", `assignment-item${item.completed ? " is-complete" : ""}`);
    const toggle = node("button", "assignment-check", item.completed ? "✓" : "");
    toggle.type = "button";
    toggle.setAttribute("aria-label", item.completed ? `Mark ${item.title} incomplete` : `Mark ${item.title} complete`);
    toggle.addEventListener("click", () => {
      item.completed = !item.completed;
      item.completedAt = item.completed ? localDateKey() : "";
      persist(item.completed ? "Nice work. That’s one done." : "Assignment moved back to your list.");
      renderDashboard();
    });

    const copy = node("div", "assignment-copy");
    copy.append(node("span", "assignment-title", item.title || "Untitled assignment"));
    const meta = node("span", "assignment-meta");
    meta.append(node("span", "subject-dot"));
    meta.append(node("span", "", item.subject || "No subject"));
    const typeLabels = { assignment: "Assignment", exam: "Exam", study: "Study" };
    meta.append(node("span", "kind-pill", typeLabels[item.type] || "Assignment"));
    copy.append(meta);
    if (item.notes) copy.append(node("span", "assignment-note", item.notes));

    const actions = node("div", "item-actions");
    const edit = node("button", "mini-action", "✎");
    edit.type = "button";
    edit.setAttribute("aria-label", `Edit ${item.title}`);
    edit.addEventListener("click", () => openAssignment(item));
    const remove = node("button", "mini-action", "×");
    remove.type = "button";
    remove.setAttribute("aria-label", `Delete ${item.title}`);
    remove.addEventListener("click", () => deleteAssignment(item));
    actions.append(edit, remove);

    const due = node("span", `assignment-date${dayDistance(item.due) < 0 && !item.completed ? " is-late" : ""}`, item.completed ? "Done" : friendlyDue(item.due));
    row.append(toggle, copy, due, actions);
    list.append(row);
  });
}

function deleteAssignment(item) {
  if (!window.confirm(`Delete “${item.title}”?`)) return;
  state.assignments = state.assignments.filter((assignment) => assignment.id !== item.id);
  state.savedArticles = state.savedArticles.map((article) =>
    article.assignmentId === item.id ? { ...article, assignmentId: "" } : article
  );
  persist("Assignment deleted.");
  renderDashboard();
  renderSavedArticles();
}

function renderTimetable() {
  const container = $("timetable");
  container.replaceChildren();
  if (!state.schedule.length) {
    const empty = node("div", "timetable-empty", "Your week is open. Add a class or study block.");
    container.append(empty);
    return;
  }
  const table = node("table", "timetable");
  const head = node("thead");
  const heading = node("tr");
  heading.append(node("th", "", "Day"));
  heading.append(node("th", "", "Time"));
  heading.append(node("th", "", "Class"));
  heading.append(node("th", ""));
  head.append(heading);
  const body = node("tbody");
  const ordered = [...state.schedule].sort((a, b) =>
    Number(a.day) - Number(b.day) || String(a.start).localeCompare(String(b.start))
  );
  ordered.forEach((entry) => {
    const row = node("tr");
    const day = weekdays.find((candidate) => candidate.index === Number(entry.day));
    row.append(node("td", "", day?.short || "—"));
    row.append(node("td", "", `${entry.start || ""}–${entry.end || ""}`));
    const subjectCell = node("td");
    const chip = node("span", "class-chip", entry.subject || "Class");
    chip.title = entry.room ? `${entry.subject} · ${entry.room}` : entry.subject || "";
    subjectCell.append(chip);
    row.append(subjectCell);
    const actionCell = node("td");
    const remove = node("button", "mini-action", "×");
    remove.type = "button";
    remove.setAttribute("aria-label", `Remove ${entry.subject || "class"} from timetable`);
    remove.addEventListener("click", () => {
      state.schedule = state.schedule.filter((classItem) => classItem.id !== entry.id);
      persist("Class removed.");
      renderTimetable();
    });
    actionCell.append(remove);
    row.append(actionCell);
    body.append(row);
  });
  table.append(head, body);
  container.append(table);
}

function safeHttpUrl(value) {
  try {
    const url = new URL(String(value || ""));
    if (!["http:", "https:"].includes(url.protocol) || url.username || url.password) return "";
    return url.href;
  } catch {
    return "";
  }
}

function articleCard(paper, { saved = false } = {}) {
  const card = node("article", "article-card");
  const sourceLine = node("div", "article-source");
  sourceLine.append(node("span", "source-bullet"));
  sourceLine.append(document.createTextNode(paper.source || "Source unavailable"));
  card.append(sourceLine);

  const title = node("h3", "article-title");
  const url = safeHttpUrl(paper.url);
  if (url) {
    const link = node("a", "", paper.title || "Title not supplied in source record");
    link.href = url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    title.append(link);
  } else {
    title.textContent = paper.title || "Title not supplied in source record";
  }
  card.append(title);
  const authors = Array.isArray(paper.authors) ? paper.authors.filter((author) => typeof author === "string" && author.trim()) : [];
  card.append(node("p", "article-authors", authors.length ? authors.join(", ") : "Author details not supplied"));

  const metadata = node("div", "article-metadata");
  metadata.append(node("span", "metadata-pill", paper.year || "Year not supplied"));
  if (paper.type) metadata.append(node("span", "metadata-pill", paper.type));
  metadata.append(node("span", "metadata-pill", paper.doi ? `DOI ${paper.doi}` : "DOI not supplied"));
  card.append(metadata);

  const abstract = node("p", `article-abstract${paper.abstract ? "" : " is-empty"}`,
    paper.abstract || "No abstract or excerpt supplied by this record.");
  card.append(abstract);

  const citationBox = node("div", "citation-box");
  const citationLabel = node("div", "citation-label");
  citationLabel.append(node("span", "", "CITATION FROM SOURCE METADATA"));
  const copy = node("button", "", "Copy");
  copy.type = "button";
  copy.disabled = !paper.citation?.text;
  copy.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(paper.citation.text);
      showToast("Citation copied.");
    } catch {
      showToast("Clipboard unavailable. Select the citation text to copy it.");
    }
  });
  citationLabel.append(copy);
  citationBox.append(citationLabel);
  const citation = paper.citation && typeof paper.citation === "object" ? paper.citation : {};
  citationBox.append(node("p", "citation-text", citation.text || "No citation details were returned."));
  const missingDetails = Array.isArray(citation.missing) ? citation.missing.filter((item) => typeof item === "string") : [];
  if (missingDetails.length) {
    citationBox.append(node("p", "missing-details", `Missing: ${missingDetails.join(", ")}. Check the original record.`));
  }
  card.append(citationBox);

  const actions = node("div", "article-actions");
  if (url) {
    const original = node("a", "article-link", "Open original ↗");
    original.href = url;
    original.target = "_blank";
    original.rel = "noopener noreferrer";
    actions.append(original);
  } else {
    actions.append(node("span", "article-link", "Original link unavailable"));
  }
  if (saved) {
    const assignment = state.assignments.find((item) => item.id === paper.assignmentId);
    const label = node("span", "saved-label", assignment ? `Saved to ${assignment.title}` : "Saved for later");
    actions.append(label);
    const remove = node("button", "save-article", "Remove");
    remove.type = "button";
    remove.addEventListener("click", () => {
      state.savedArticles = state.savedArticles.filter((item) => item.id !== paper.id);
      persist("Removed from your reading list.");
      renderSavedArticles();
    });
    actions.append(remove);
  } else {
    const picker = document.createElement("select");
    picker.className = "save-article";
    picker.setAttribute("aria-label", `Choose where to save ${paper.title || "this article"}`);
    picker.append(new Option("Choose where to save…", ""));
    picker.append(new Option("Reading list", "__reading_list__"));
    state.assignments.forEach((item) => picker.append(new Option(item.title || "Untitled assignment", item.id)));
    const save = node("button", "save-article", "Save");
    save.type = "button";
    save.addEventListener("click", () => {
      const destination = picker.value;
      if (!destination) {
        showToast("Choose a reading list or assignment first.");
        picker.focus();
        return;
      }
      const assignmentId = destination === "__reading_list__" ? "" : destination;
      if (assignmentId && !state.assignments.some((item) => item.id === assignmentId)) {
        showToast("That assignment is no longer available.");
        renderSavedArticles();
        return;
      }
      const key = paper.doi?.toLowerCase() || String(paper.title || "").toLowerCase();
      const existing = state.savedArticles.find((item) =>
        (item.doi && key === item.doi.toLowerCase()) ||
        (!item.doi && String(item.title || "").toLowerCase() === key)
      );
      if (existing) {
        existing.assignmentId = assignmentId;
      } else {
        state.savedArticles.unshift({ ...paper, id: createId(), assignmentId });
      }
      persist("Article saved to your assignment.");
      renderSavedArticles();
      save.textContent = "Saved";
      save.disabled = true;
    });
    actions.append(picker, save);
    if (!state.assignments.length) {
      const add = node("button", "text-button", "Add an assignment first");
      add.type = "button";
      add.addEventListener("click", () => openAssignment());
      actions.append(add);
    }
  }
  card.append(actions);
  return card;
}

function renderSavedArticles() {
  const section = $("saved-section");
  const list = $("saved-articles");
  list.replaceChildren();
  section.hidden = state.savedArticles.length === 0;
  state.savedArticles.forEach((paper) => list.append(articleCard(paper, { saved: true })));
}

async function searchArticles(event) {
  event.preventDefault();
  const query = $("search-query").value.trim();
  const year = $("filter-year").value.trim();
  if (!query) return;
  if (year && !/^\d{4}$/.test(year)) {
    $("search-status").textContent = "Enter a four-digit publication year.";
    $("search-status").classList.add("is-error");
    $("filter-year").focus();
    return;
  }
  $("search-status").classList.remove("is-error");
  $("search-status").textContent = "Searching scholarly catalogs…";
  $("results-title").textContent = `Searching for “${query}”`;
  $("results-count").textContent = "";
  $("article-results").replaceChildren();
  $("search-submit").disabled = true;
  try {
    const response = await fetch("/api/search", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query, year, source: $("filter-source").value }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Search failed.");
    const results = Array.isArray(data.papers) ? data.papers : [];
    $("article-results").replaceChildren(...results.map((paper) => articleCard(paper)));
    $("results-title").textContent = `Results for “${query}”`;
    $("results-count").textContent = `${results.length} ${results.length === 1 ? "record" : "records"}`;
    const messages = [];
    if (Array.isArray(data.warnings)) messages.push(...data.warnings);
    if (!results.length) messages.push("No records found. Try broader keywords or another source.");
    $("search-status").textContent = messages.join(" ");
    $("search-status").classList.toggle("is-error", !results.length && !data.warnings?.length);
  } catch (error) {
    $("search-status").textContent = error.message || "Search failed. Please try again.";
    $("search-status").classList.add("is-error");
    $("results-title").textContent = "We couldn’t complete that search";
  } finally {
    $("search-submit").disabled = false;
  }
}

document.querySelectorAll(".nav-link").forEach((button) =>
  button.addEventListener("click", () => setView(button.dataset.view))
);
$("browse-articles").addEventListener("click", () => setView("articles"));
$("add-assignment").addEventListener("click", () => openAssignment());
$("add-assignment-inline").addEventListener("click", () => openAssignment());
$("add-class").addEventListener("click", () => {
  $("class-form").reset();
  $("class-dialog").showModal();
  $("class-subject").focus();
});

document.querySelectorAll(".close-dialog").forEach((button) =>
  button.addEventListener("click", () => button.closest("dialog").close())
);
document.querySelectorAll("dialog").forEach((dialog) =>
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) dialog.close();
  })
);

$("assignment-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const id = $("assignment-id").value;
  const existing = state.assignments.find((item) => item.id === id);
  const value = {
    id: id || createId(),
    title: $("assignment-title").value.trim(),
    subject: $("assignment-subject").value.trim(),
    type: $("assignment-type").value,
    due: $("assignment-due").value,
    notes: $("assignment-notes").value.trim(),
    completed: existing?.completed || false,
    completedAt: existing?.completedAt || "",
  };
  if (existing) Object.assign(existing, value);
  else state.assignments.push(value);
  persist(existing ? "Assignment updated." : "Assignment added.");
  $("assignment-dialog").close();
  renderDashboard();
});

$("class-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const start = $("class-start").value;
  const end = $("class-end").value;
  if (!start || !end || end <= start) {
    showToast("Choose an end time after the start time.");
    $("class-end").focus();
    return;
  }
  state.schedule.push({
    id: createId(),
    subject: $("class-subject").value.trim(),
    day: Number($("class-day").value),
    start,
    end,
    room: $("class-room").value.trim(),
  });
  persist("Added to your timetable.");
  $("class-dialog").close();
  renderTimetable();
});

$("search-form").addEventListener("submit", searchArticles);

renderDashboard();
renderSavedArticles();
