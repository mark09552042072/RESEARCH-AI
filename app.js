const byId = (id) => document.getElementById(id);
const form = byId("claim-form");
const input = byId("claim");
const submit = byId("submit");
const status = byId("status");
const results = byId("results");

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[char]);
}

function safeLink(url, label) {
  try {
    const parsed = new URL(url, window.location.origin);
    if (!["http:", "https:"].includes(parsed.protocol)) return escapeHtml(label);
    return `<a href="${escapeHtml(parsed.href)}" target="_blank" rel="noopener noreferrer">${escapeHtml(label)}</a>`;
  } catch {
    return escapeHtml(label);
  }
}

function renderResult(data) {
  let html = `<article class="result-card"><h2>Assessment</h2><p><span class="badge">${escapeHtml(data.verdict)}</span></p>`;
  if (data.evidence?.length) {
    html += "<h3>Verified quotations</h3>";
    html += data.evidence.map((item) =>
      `<blockquote class="evidence">“${escapeHtml(item.quote)}”<cite>${escapeHtml(item.relation)} · ${safeLink(item.url, item.title)}<br>${escapeHtml(item.citation)}</cite></blockquote>`
    ).join("");
  } else {
    html += '<p class="muted">No supported verbatim quote was found in the retrieved abstracts.</p>';
  }
  if (data.warnings?.length) {
    html += `<ul>${data.warnings.map((warning) => `<li>${escapeHtml(warning)}</li>`).join("")}</ul>`;
  }
  html += `<p class="source-note">Pipeline: ${escapeHtml((data.providers || []).join(" → ") || "no AI assessment")}</p></article>`;
  if (data.references?.length) {
    html += '<article class="result-card"><h2>Retrieved references</h2>';
    html += data.references.map((reference) =>
      `<p>${safeLink(reference.url, reference.title)}<br><span class="source-note">${escapeHtml(reference.citation)} · ${escapeHtml(reference.source)}</span></p>`
    ).join("");
    html += "</article>";
  }
  results.innerHTML = html;
}

input.addEventListener("input", () => {
  byId("char-count").textContent = `${input.value.length} / 1000`;
});

fetch("/api/status").then((response) => response.json()).then((data) => {
  status.textContent = data.ready
    ? "AI providers are configured."
    : "Setup required: configure GEMINI_API_KEY and GROQ_API_KEY on the server.";
}).catch(() => {
  status.textContent = "Could not check server configuration.";
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  results.replaceChildren();
  submit.disabled = true;
  status.className = "";
  status.textContent = "Searching the scholarly APIs and checking exact quotations…";
  try {
    const response = await fetch("/api/check", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ claim: input.value }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "The request failed.");
    renderResult(data);
    status.textContent = "Check complete. Review the papers and surrounding context.";
  } catch (error) {
    status.className = "error";
    status.textContent = error.message || "The request failed.";
  } finally {
    submit.disabled = false;
  }
});
