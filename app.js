const byId = (id) => document.getElementById(id);
const form = byId("chat-form");
const promptInput = byId("prompt");
const paperInput = byId("paper-text");
const submit = byId("submit");
const status = byId("status");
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
  status.textContent = message;
  status.classList.remove("error");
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
    setStage(`Loaded ${file.name}. Add a message describing what you want from it.`);
  } catch {
    setStage("Could not read that file. Paste the paper text instead.");
  }
});

fetch("/api/status").then((response) => response.json()).then((data) => {
  if (!data.ready) {
    status.textContent = "Setup needed: configure GEMINI_API_KEY and GROQ_API_KEY on the server.";
  }
}).catch(() => {
  status.textContent = "Could not check server configuration.";
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (busy) return;
  const prompt = promptInput.value.trim();
  if (!prompt) return;
  busy = true;
  submit.disabled = true;
  const context = conversation.slice(-8);
  appendMessage("user", prompt);
  conversation.push({ role: "user", content: prompt });
  promptInput.value = "";
  byId("char-count").textContent = "0 / 2000";
  setStage(paperInput.value.trim() ? "Reading the text you provided…" : "Thinking about your question…");
  try {
    let responseText = "";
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
      responseText = data.intent === "citation"
        ? "Here are the citations available from the source metadata."
        : data.answer;
      appendMessage("assistant", responseText, data);
      conversation.push({ role: "assistant", content: responseText });
    });
    setStage("Done. Review the quotations and open the cited sources.");
  } catch (error) {
    status.textContent = error.message || "The request failed.";
    status.classList.add("error");
  } finally {
    busy = false;
    submit.disabled = false;
  }
});
