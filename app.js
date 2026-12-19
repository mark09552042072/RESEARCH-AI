const byId = (id) => document.getElementById(id);
const form = byId("chat-form");
const promptInput = byId("prompt");
const paperInput = byId("paper-text");
const submit = byId("submit");
const activity = byId("activity");
const stageList = byId("stage-list");
const chat = byId("chat");
const conversation = [];
let busy = false;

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

function appendMessage(role, content, data = null) {
  const article = document.createElement("article");
  article.className = `message ${role}`;
  let html = `<p>${escapeHtml(content).replace(/\n/g, "<br>")}</p>`;
  if (data?.evidence?.length) {
    html += '<h3>Verified quotations</h3>';
    html += data.evidence.map((item) =>
      `<blockquote class="evidence">“${escapeHtml(item.quote)}”<cite>${escapeHtml(item.relation)} · ${safeLink(item.url, item.title)}<br>${escapeHtml(item.citation)}</cite></blockquote>`
    ).join("");
  }
  if (data?.references?.length) {
    html += '<details class="references"><summary>Sources and citations</summary>';
    html += data.references.map((reference) =>
      `<p>${safeLink(reference.url, reference.title)}<br><span class="source-note">${escapeHtml(reference.citation)} · ${escapeHtml(reference.source)}</span></p>`
    ).join("");
    html += "</details>";
  }
  if (data?.warnings?.length) {
    html += `<ul class="warnings">${data.warnings.map((warning) => `<li>${escapeHtml(warning)}</li>`).join("")}</ul>`;
  }
  if (data?.providers?.length) {
    html += `<p class="source-note">AI steps: ${escapeHtml(data.providers.join(" → "))}</p>`;
  }
  article.innerHTML = html;
  chat.append(article);
  article.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

function setStage(message) {
  stageList.querySelectorAll(".stage-step").forEach((step) => {
    step.classList.remove("is-active");
    step.classList.add("is-done");
  });
  const step = document.createElement("div");
  step.className = "stage-step is-active";
  step.innerHTML = '<span class="stage-indicator" aria-hidden="true"></span><span></span>';
  step.lastElementChild.textContent = message;
  stageList.append(step);
  activity.hidden = false;
}

function finishStage(message) {
  if (message) {
    stageList.querySelectorAll(".stage-step").forEach((step) => {
      step.classList.remove("is-active");
      step.classList.add("is-done");
    });
    const step = document.createElement("div");
    step.className = "stage-step is-done";
    step.innerHTML = '<span class="stage-indicator" aria-hidden="true"></span><span></span>';
    step.lastElementChild.textContent = message;
    stageList.append(step);
  }
  activity.hidden = stageList.childElementCount === 0;
}

async function consumeEvents(response, onStage, onResult) {
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}));
    throw new Error(payload.error || "The request failed.");
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let result;
  while (true) {
    const { value, done } = await reader.read();
    buffer += decoder.decode(value || new Uint8Array(), { stream: !done });
    const events = buffer.split(/\r?\n\r?\n/);
    buffer = events.pop() || "";
    for (const eventText of events) {
      const eventName = eventText.match(/^event:\s*(.+)$/m)?.[1]?.trim();
      const dataText = eventText.match(/^data:\s*(.+)$/m)?.[1];
      if (!eventName || !dataText) continue;
      const data = JSON.parse(dataText);
      if (eventName === "stage") onStage(data.text);
      if (eventName === "result") {
        result = data;
        onResult(data);
      }
      if (eventName === "error") throw new Error(data.error || "The request failed.");
    }
    if (done) break;
  }
  if (!result) throw new Error("The server ended without a response.");
  return result;
}

byId("prompt").addEventListener("input", () => {
  byId("char-count").textContent = `${promptInput.value.length} / 2000`;
  promptInput.style.height = "auto";
  promptInput.style.height = `${Math.min(promptInput.scrollHeight, 180)}px`;
});

byId("prompt").addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    form.requestSubmit();
  }
});

byId("new-chat").addEventListener("click", () => window.location.reload());

document.querySelectorAll(".suggestion").forEach((button) => {
  button.addEventListener("click", () => {
    promptInput.value = button.dataset.prompt || "";
    promptInput.dispatchEvent(new Event("input"));
    promptInput.focus();
  });
});

byId("paper-file").addEventListener("change", async (event) => {
  const file = event.target.files?.[0];
  if (!file) return;
  if (file.size > 55_000) {
    setStage("Text files must be no larger than 55 KB.");
    event.target.value = "";
    return;
  }
  try {
    paperInput.value = await file.text();
    if (!byId("source-title").value) {
      byId("source-title").value = file.name.replace(/\.(txt|md)$/i, "");
    }
    finishStage(`Loaded ${file.name}. Add a message describing what you want from it.`);
  } catch {
    setStage("Could not read that file. Paste the paper text instead.");
  }
});

fetch("/api/status").then((response) => response.json()).then((data) => {
  byId("provider-status").textContent = data.ready
    ? "AI providers are connected"
    : "AI setup needed · configure Gemini and Groq on the server";
}).catch(() => {
  byId("provider-status").textContent = "Could not check AI provider setup";
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (busy) return;
  const prompt = promptInput.value.trim();
  if (!prompt) return;
  busy = true;
  submit.disabled = true;
  const context = conversation.slice(-8);
  byId("welcome")?.remove();
  appendMessage("user", prompt);
  conversation.push({ role: "user", content: prompt });
  promptInput.value = "";
  byId("char-count").textContent = "0 / 2000";
  promptInput.style.height = "auto";
  setStage(paperInput.value.trim() ? "Reading the text you provided…" : "Thinking about your question…");
  try {
    const response = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        prompt,
        conversation: context,
        paper_text: paperInput.value,
        source_title: byId("source-title").value,
        source_authors: byId("source-authors").value,
        source_year: byId("source-year").value,
        source_doi: byId("source-doi").value,
      }),
    });
    await consumeEvents(response, setStage, (data) => {
      const responseText = data.intent === "citation"
        ? "Here are the citations available from the source metadata."
        : data.answer;
      appendMessage("assistant", responseText, data);
      conversation.push({ role: "assistant", content: responseText });
    });
    finishStage("Done. Review the quotations and open the cited sources.");
  } catch (error) {
    finishStage(error.message || "The request failed.");
    stageList.lastElementChild?.classList.add("has-error");
  } finally {
    busy = false;
    submit.disabled = false;
  }
});
