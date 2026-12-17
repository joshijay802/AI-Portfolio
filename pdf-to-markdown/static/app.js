"use strict";

const MAX_BYTES = 100 * 1024 * 1024;
const $ = (selector) => document.querySelector(selector);

const ui = {
  input: $("#file-input"),
  browse: $("#browse"),
  overlay: $("#drop-overlay"),
  list: $("#file-list"),
  listEmpty: $("#queue-empty"),
  count: $("#queue-count"),
  clearAll: $("#clear-all"),
  downloadAll: $("#download-all"),
  title: $("#output-title"),
  meta: $("#output-meta"),
  actions: $("#output-actions"),
  viewButtons: [...document.querySelectorAll("[data-view]")],
  copy: $("#copy"),
  download: $("#download"),
  body: $("#output-body"),
  announcer: $("#announcer"),
};

const options = {
  images: $("#opt-images"),
  pageMarkers: $("#opt-page-markers"),
  headersFooters: $("#opt-headers-footers"),
};

/** @type {Array<{id:number, file:File, name:string, state:string, row:HTMLElement}>} */
const files = [];
let nextId = 1;
let selectedId = null;
let view = "preview";
let queueRunning = false;

// Remember options and view between visits (per browser, best effort).
const store = {
  get(key) { try { return JSON.parse(localStorage.getItem(key)); } catch { return null; } },
  set(key, value) { try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* storage unavailable */ } },
};

// ---------- Helpers ----------

const mdName = (pdfName) => pdfName.replace(/\.pdf$/i, "") + ".md";
const isPdf = (file) => file.type === "application/pdf" || /\.pdf$/i.test(file.name);
const plural = (n, word) => `${n.toLocaleString()} ${word}${n === 1 ? "" : "s"}`;

function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

function elapsed(file) {
  return `${Math.floor((performance.now() - file.started) / 1000)} s`;
}

function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("class", "icon");
  svg.setAttribute("aria-hidden", "true");
  const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
  use.setAttribute("href", `#i-${name}`);
  svg.append(use);
  return svg;
}

function announce(message) {
  ui.announcer.textContent = "";
  requestAnimationFrame(() => { ui.announcer.textContent = message; });
}

function saveBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const a = Object.assign(document.createElement("a"), { href: url, download: filename });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

const current = () => files.find((f) => f.id === selectedId) ?? null;

// ---------- Adding and removing files ----------

function addFiles(fileList) {
  const added = [];
  for (const file of fileList) {
    const entry = { id: nextId++, file, name: file.name, state: "queued" };
    if (!isPdf(file)) Object.assign(entry, { state: "error", fatal: true, error: "Only PDF files can be converted." });
    else if (file.size > MAX_BYTES) Object.assign(entry, { state: "error", fatal: true, error: "This file is larger than 100 MB." });
    else if (file.size === 0) Object.assign(entry, { state: "error", fatal: true, error: "This file is empty." });
    entry.row = createRow(entry);
    files.push(entry);
    ui.list.append(entry.row);
    updateRow(entry);
    added.push(entry);
  }
  if (!added.length) return;
  if (!current()) select(added[0].id);
  updateQueueChrome();
  runQueue();
}

function removeFile(entry) {
  entry.controller?.abort();
  const index = files.indexOf(entry);
  files.splice(index, 1);
  entry.row.remove();
  if (entry.id === selectedId) {
    const neighbour = files[index] ?? files[index - 1] ?? null;
    select(neighbour?.id ?? null);
    neighbour?.row.querySelector(".file-main").focus();
  }
  updateQueueChrome();
}

function clearAll() {
  for (const entry of [...files]) removeFile(entry);
  ui.browse.focus();
}

function retry(entry) {
  if (entry.state === "converting" || entry.fatal) return;
  Object.assign(entry, { state: "queued", error: null, markdown: null, html: null });
  updateRow(entry);
  if (entry.id === selectedId) renderOutput();
  runQueue();
}

// ---------- File list rows ----------

function createRow(entry) {
  const row = document.createElement("li");
  row.className = "file";

  const main = document.createElement("button");
  main.type = "button";
  main.className = "file-main";
  const name = Object.assign(document.createElement("span"), { className: "file-name", textContent: entry.name });
  const status = Object.assign(document.createElement("span"), { className: "file-status" });
  main.append(icon("file"), name, status);
  main.title = entry.name;
  main.addEventListener("click", () => select(entry.id));

  const actions = Object.assign(document.createElement("div"), { className: "file-actions" });
  const again = Object.assign(document.createElement("button"), { type: "button", className: "icon-btn", title: "Convert again with current settings" });
  again.setAttribute("aria-label", `Convert ${entry.name} again`);
  again.append(icon("refresh"));
  again.addEventListener("click", () => retry(entry));
  const remove = Object.assign(document.createElement("button"), { type: "button", className: "icon-btn", title: "Remove" });
  remove.setAttribute("aria-label", `Remove ${entry.name}`);
  remove.append(icon("x"));
  remove.addEventListener("click", () => removeFile(entry));
  actions.append(again, remove);

  const progress = Object.assign(document.createElement("div"), { className: "file-progress" });
  row.append(main, actions, progress);
  return row;
}

function statusText(entry) {
  switch (entry.state) {
    case "queued": return "Waiting";
    case "converting": return `Converting, ${elapsed(entry)}`;
    case "done": return plural(entry.pages, "page");
    default: return "Failed";
  }
}

function updateRow(entry) {
  const { row } = entry;
  row.dataset.state = entry.state;
  row.querySelector(".file-status").textContent = statusText(entry);
  row.querySelector(".file-actions .icon-btn").hidden = entry.fatal || entry.state === "converting" || entry.state === "queued";
}

function updateQueueChrome() {
  const done = files.filter((f) => f.state === "done").length;
  ui.count.textContent = files.length ? files.length : "";
  ui.listEmpty.hidden = files.length > 0;
  ui.clearAll.hidden = files.length === 0;
  ui.downloadAll.hidden = done < 2;
}

function select(id) {
  selectedId = id;
  for (const f of files) f.row.setAttribute("aria-current", String(f.id === id));
  renderOutput();
}

// ---------- Conversion queue ----------

async function runQueue() {
  if (queueRunning) return;
  queueRunning = true;
  try {
    let next;
    while ((next = files.find((f) => f.state === "queued"))) await convert(next);
  } finally {
    queueRunning = false;
  }
}

async function convert(entry) {
  entry.state = "converting";
  entry.started = performance.now();
  entry.controller = new AbortController();
  updateRow(entry);
  if (entry.id === selectedId) renderOutput();

  const body = new FormData();
  body.append("file", entry.file);
  for (const [key, input] of Object.entries(options)) body.append(key, String(input.checked));

  try {
    const res = await fetch("/api/convert", { method: "POST", body, signal: entry.controller.signal });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || `The converter returned an error (${res.status}).`);
    Object.assign(entry, {
      state: "done",
      markdown: data.markdown,
      pages: data.pages,
      seconds: data.seconds,
      words: (data.markdown.replace(/data:[^)\s]+/g, "").match(/\S+/g) || []).length,
      bytes: new Blob([data.markdown]).size,
      hasImages: /!\[[^\]]*\]\(data:/.test(data.markdown),
      html: null,
    });
    announce(`${entry.name} converted.`);
  } catch (err) {
    if (err.name === "AbortError") return; // file was removed
    entry.state = "error";
    entry.error = err instanceof TypeError
      ? "Could not reach the converter. Make sure app.py is still running, then try again."
      : err.message;
    announce(`${entry.name} could not be converted.`);
  } finally {
    entry.controller = null;
  }

  if (!files.includes(entry)) return;
  updateRow(entry);
  updateQueueChrome();
  if (entry.id === selectedId) renderOutput();
}

// Keep the elapsed time ticking for whatever is converting.
setInterval(() => {
  const active = files.find((f) => f.state === "converting");
  if (!active) return;
  updateRow(active);
  if (active.id === selectedId) {
    const el = ui.body.querySelector("[data-elapsed]");
    if (el) el.textContent = elapsed(active);
  }
}, 1000);

// ---------- Output panel ----------

function fromTemplate(id) {
  return document.getElementById(id).content.firstElementChild.cloneNode(true);
}

function renderOutput() {
  const entry = current();
  const done = entry?.state === "done";
  ui.actions.hidden = !done;
  ui.meta.replaceChildren();
  ui.body.scrollTop = 0;

  if (!entry) {
    ui.title.textContent = "No file selected";
    ui.body.replaceChildren(fromTemplate("tpl-empty"));
    return;
  }

  ui.title.textContent = done ? mdName(entry.name) : entry.name;

  if (entry.state === "queued" || entry.state === "converting") {
    const node = fromTemplate("tpl-working");
    const converting = entry.state === "converting";
    node.querySelector("[data-status]").textContent = converting ? "Converting" : "Waiting for earlier files to finish";
    node.querySelector("[data-elapsed]").textContent = converting ? elapsed(entry) : "";
    node.querySelector("[data-hint]").textContent = converting
      ? "Large files and scanned pages take longer, because scanned pages are read with OCR."
      : "";
    ui.body.replaceChildren(node);
    return;
  }

  if (entry.state === "error") {
    const node = fromTemplate("tpl-error");
    node.querySelector("[data-message]").textContent = entry.error;
    const again = node.querySelector("[data-retry]");
    if (entry.fatal) again.remove();
    else again.addEventListener("click", () => retry(entry));
    ui.body.replaceChildren(node);
    return;
  }

  const facts = [
    plural(entry.pages, "page"),
    plural(entry.words, "word"),
    formatBytes(entry.bytes),
    `converted in ${entry.seconds.toFixed(1)} s`,
  ];
  ui.meta.append(...facts.map((text) => Object.assign(document.createElement("span"), { textContent: text })));

  for (const b of ui.viewButtons) b.setAttribute("aria-pressed", String(b.dataset.view === view));
  ui.body.replaceChildren(view === "preview" ? renderPreview(entry) : renderSource(entry));
}

function renderPreview(entry) {
  entry.html ??= DOMPurify.sanitize(marked.parse(entry.markdown, { gfm: true }));
  const article = Object.assign(document.createElement("article"), { className: "prose" });
  article.innerHTML = entry.html; // sanitized above
  for (const table of article.querySelectorAll("table")) {
    const wrap = Object.assign(document.createElement("div"), { className: "table-wrap" });
    table.replaceWith(wrap);
    wrap.append(table);
  }
  return article;
}

function renderSource(entry) {
  const fragment = document.createDocumentFragment();
  let text = entry.markdown;
  if (entry.hasImages) {
    // Base64 image data is unreadable and can be megabytes long; shorten it on screen only.
    text = text.replace(/\(data:(image\/[\w+.-]+);base64,([A-Za-z0-9+/=]+)\)/g,
      (_, type, data) => `(data:${type};base64,…${formatBytes(Math.round(data.length * 0.75))})`);
    const note = Object.assign(document.createElement("p"), {
      className: "source-note",
      textContent: "Embedded image data is shortened in this view. Copy and Download include it in full.",
    });
    fragment.append(note);
  }
  const pre = Object.assign(document.createElement("pre"), { className: "source" });
  pre.append(Object.assign(document.createElement("code"), { textContent: text }));
  fragment.append(pre);
  return fragment;
}

// Links inside the preview open in a new tab, so the app keeps its state.
function setupSanitizer() {
  DOMPurify.addHook("afterSanitizeAttributes", (node) => {
    if (node.tagName === "A" && node.hasAttribute("href")) {
      node.setAttribute("target", "_blank");
      node.setAttribute("rel", "noopener noreferrer");
    }
  });
}

// ---------- Actions ----------

let copyTimer;
async function copyMarkdown() {
  const entry = current();
  if (entry?.state !== "done") return;
  const label = ui.copy.querySelector("span");
  const use = ui.copy.querySelector("use");
  try {
    await navigator.clipboard.writeText(entry.markdown);
    label.textContent = "Copied";
    use.setAttribute("href", "#i-check");
    announce("Markdown copied to clipboard.");
  } catch {
    label.textContent = "Copy failed";
  }
  clearTimeout(copyTimer);
  copyTimer = setTimeout(() => {
    label.textContent = "Copy";
    use.setAttribute("href", "#i-copy");
  }, 1600);
}

function downloadMarkdown() {
  const entry = current();
  if (entry?.state !== "done") return;
  saveBlob(new Blob([entry.markdown], { type: "text/markdown;charset=utf-8" }), mdName(entry.name));
}

async function downloadAll() {
  const done = files.filter((f) => f.state === "done");
  if (!done.length) return;
  const label = ui.downloadAll.querySelector("span");
  ui.downloadAll.disabled = true;
  label.textContent = "Preparing .zip";
  try {
    const res = await fetch("/api/zip", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ files: done.map((f) => ({ name: f.name, markdown: f.markdown })) }),
    });
    if (!res.ok) throw new Error();
    saveBlob(await res.blob(), "markdown.zip");
  } catch {
    announce("Could not create the .zip file. Make sure app.py is still running.");
    label.textContent = "Download failed, try again";
    ui.downloadAll.disabled = false;
    return;
  }
  ui.downloadAll.disabled = false;
  label.textContent = "Download all as .zip";
}

function setView(next) {
  view = next;
  store.set("view", view);
  renderOutput();
}

// ---------- Drag and drop anywhere in the window ----------

let dragDepth = 0;
const carriesFiles = (e) => [...(e.dataTransfer?.types ?? [])].includes("Files");

function setDragging(on) {
  ui.overlay.hidden = !on;
  document.body.classList.toggle("is-dragging", on);
}

window.addEventListener("dragenter", (e) => {
  if (!carriesFiles(e)) return;
  e.preventDefault();
  dragDepth += 1;
  setDragging(true);
});
window.addEventListener("dragover", (e) => {
  if (!carriesFiles(e)) return;
  e.preventDefault();
  e.dataTransfer.dropEffect = "copy";
});
window.addEventListener("dragleave", (e) => {
  if (!carriesFiles(e)) return;
  dragDepth = Math.max(0, dragDepth - 1);
  if (dragDepth === 0) setDragging(false);
});
window.addEventListener("drop", (e) => {
  if (!carriesFiles(e)) return;
  e.preventDefault();
  dragDepth = 0;
  setDragging(false);
  addFiles(e.dataTransfer.files);
});

// ---------- Wiring ----------

ui.browse.addEventListener("click", () => ui.input.click());
ui.input.addEventListener("change", () => {
  addFiles(ui.input.files);
  ui.input.value = ""; // allow picking the same file again
});
ui.clearAll.addEventListener("click", clearAll);
ui.downloadAll.addEventListener("click", downloadAll);
ui.copy.addEventListener("click", copyMarkdown);
ui.download.addEventListener("click", downloadMarkdown);
for (const b of ui.viewButtons) b.addEventListener("click", () => setView(b.dataset.view));

const savedOptions = store.get("options") ?? {};
for (const [key, input] of Object.entries(options)) {
  input.checked = savedOptions[key] === true;
  input.addEventListener("change", () => {
    store.set("options", Object.fromEntries(Object.entries(options).map(([k, el]) => [k, el.checked])));
  });
}
if (store.get("view") === "source") view = "source";

setupSanitizer();
updateQueueChrome();
renderOutput();
