import { createScan, SAMPLE_LINES } from "./scan.js";

const $ = (selector) => document.querySelector(selector);
const STOPPED = "The converter has stopped. Start it again, then reload this page.";
const MAX_BYTES = 100 * 1024 * 1024;
const ICONS = {
  remove: "M4 4l8 8M12 4l-8 8",
  get: "M8 2.5v7.5M4.700 7L8 10.300 11.300 7M3 13.500h10",
  go: "M2.5 8h10M8.500 3.500L13 8l-4.500 4.500",
};

const state = { view: "ready", files: [], current: 0 };
const scan = createScan($("#scan"), (percent) => $("#percent").setAttribute("aria-valuenow", percent));
const sample = createScan($("#sample"));
let adding = Promise.resolve();

const accepted = () => state.files.filter((file) => file.status !== "refused");
const converted = () => state.files.filter((file) => file.status === "converted");
const markdownName = (file) => file.outputName;

class Stopped extends Error {}

async function call(path, options) {
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new Stopped();
  }
  const body = response.headers.get("content-type")?.includes("json") ? await response.json() : {};
  return { ok: response.ok, body };
}

function formatSize(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

function element(tag, properties = {}, ...children) {
  const node = Object.assign(document.createElement(tag), properties);
  node.append(...children);
  return node;
}

function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  const attributes = { width: 18, height: 18, viewBox: "0 0 16 16", fill: "none", stroke: "currentColor", "stroke-width": 2, "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true" };
  for (const [key, value] of Object.entries(attributes)) svg.setAttribute(key, value);
  const path = document.createElementNS(svg.namespaceURI, "path");
  path.setAttribute("d", ICONS[name]);
  svg.append(path);
  return svg;
}

const LABELS = { PDF: "PDF", Word: "DOC", PowerPoint: "PPT", Excel: "XLS", "Web page": "HTML", CSV: "CSV", JSON: "JSON", XML: "XML", ZIP: "ZIP", "E-book": "EPUB" };

function svgNode(tag, attributes) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  return node;
}

// a small sheet of paper in the file type's colour; the row's text already names the type
function badge(file) {
  const fromName = file.name.includes(".") ? file.name.split(".").pop().slice(0, 4).toUpperCase() : "FILE";
  const label = LABELS[file.kind] ?? fromName;
  const svg = svgNode("svg", { width: 36, height: 44, viewBox: "0 0 36 44", "aria-hidden": "true" });
  const text = svgNode("text", { x: 18, y: 32, "text-anchor": "middle" });
  text.textContent = label;
  svg.append(
    svgNode("path", { class: "sheet", d: "M5 0h19l12 12v27a5 5 0 0 1-5 5H5a5 5 0 0 1-5-5V5a5 5 0 0 1 5-5z" }),
    svgNode("path", { class: "fold", d: "M24 0l12 12H28a4 4 0 0 1-4-4z" }),
    text);
  const node = element("span", { className: "badge" }, svg);
  node.dataset.type = file.status === "refused" ? "none" : LABELS[file.kind] ?? "none";
  return node;
}

const DETAILS = {
  checking: () => "Checking",
  ready: (file) => `${file.kind}, ${formatSize(file.size)}`,
  waiting: (file) => `${file.kind}, waiting`,
  converting: (file) => `${file.kind}, converting`,
  converted: (file) => `${file.kind}, converted`,
  failed: (file) => `${file.kind}, could not be converted`,
  refused: (file) => file.reason,
};

// the main buttons: a short label with an icon in a round well, so they read as buttons
function label(button, name, text) {
  button.replaceChildren(element("span", { className: "well" }, icon(name)), element("span", { textContent: text }));
}

function updateRow(file) {
  const busy = state.view === "busy";
  const status = busy && file.status === "ready" ? "waiting" : file.status;
  file.row.dataset.status = status;
  file.row.querySelector(".badge").replaceWith(badge(file));
  file.row.querySelector(".detail").textContent = DETAILS[status](file);

  const wanted = status === "converted" ? "get" : state.view === "ready" && status !== "checking" ? "remove" : "";
  let button = file.row.querySelector(".remove, .get");
  if (button && !button.classList.contains(wanted)) button.remove(), (button = null);
  if (button || !wanted) return;
  if (wanted === "remove") {
    button = element("button", { type: "button", className: "remove" }, icon("remove"));
    button.setAttribute("aria-label", `Remove ${file.name}`);
    button.addEventListener("click", () => remove(file));
  } else {
    button = element("a", { className: "get", href: `api/files/${file.id}/download`, download: markdownName(file) }, icon("get"));
    button.setAttribute("aria-label", `Download ${markdownName(file)}`);
  }
  file.row.append(button);
}

function render() {
  document.body.dataset.view = state.view;
  document.body.dataset.empty = state.files.length === 0; // centred until there is a file, then the list takes its own column
  state.files.forEach(updateRow);
  const total = state.files.length;
  $("#count").textContent = total === 0 ? "No files yet" : total === 1 ? "1 file" : `${total} files`;

  const ready = accepted().length;
  const checking = state.files.some((file) => file.status === "checking");
  $("#convert").hidden = state.view !== "ready" || ready === 0;
  $("#convert").disabled = checking;
  label($("#convert"), "go", ready === 1 ? "Convert 1 file" : `Convert ${ready} files`);

  if (state.view === "busy") {
    const queue = accepted();
    $("#progress").textContent = `File ${state.current + 1} of ${queue.length}`;
  }
}

function renderResults() {
  const good = converted();
  const bad = state.files.filter((file) => file.status === "failed" || file.status === "refused");
  $("#done-title").textContent = good.length === 0 ? "Not completed" : "Completed";
  $("#tick").toggleAttribute("hidden", good.length === 0);
  $("#result").textContent = good.length === 0 ? "Nothing could be converted" : good.length === 1 ? "1 file is ready" : `${good.length} files are ready`;
  $("#failures").replaceChildren(...bad.map((file) => element("li", { textContent: `${file.name}: ${file.reason}` })));

  const link = $("#download");
  link.hidden = good.length === 0;
  const name = good.length === 1 ? markdownName(good[0]) : "";
  $("#download-name").textContent = name;
  $("#download-name").title = name;
  if (good.length === 1) {
    link.href = `api/files/${good[0].id}/download`;
    link.download = name;
    label(link, "get", "Download Markdown");
  } else if (good.length > 1) {
    link.href = `api/download?ids=${good.map((file) => file.id).join(",")}`;
    link.download = "markdown-files.zip";
    label(link, "get", "Download ZIP");
  }
}

async function upload(file, data) {
  if (data.size > MAX_BYTES) {
    Object.assign(file, { status: "refused", reason: "This file is over 100 MB." });
    render();
    return;
  }
  const form = new FormData();
  form.append("file", data, data.name);
  try {
    const { ok, body } = await call("api/files", { method: "POST", body: form });
    if (ok) Object.assign(file, { id: body.id, kind: body.kind, size: body.size, status: "ready" });
    else Object.assign(file, { status: "refused", reason: body.reason ?? "This file could not be added." });
  } catch (error) {
    // the browser also fails like this for a dropped folder or a file that has moved
    const running = await fetch("icon.svg").then((response) => response.ok, () => false);
    Object.assign(file, { status: "refused", reason: running ? "This could not be read. Folders can't be added, so add the files inside." : "Not added." });
    if (!running) $("#notice").textContent = STOPPED;
  }
  render();
}

function add(list) {
  if (state.view === "busy" || list.length === 0) return;
  if (state.view === "done") reset();
  $("#notice").textContent = "";
  for (const data of list) {
    const row = element("li", {}, element("div", { className: "text" },
      element("div", { className: "name", textContent: data.name, title: data.name }),
      element("div", { className: "detail" })));
    const file = { name: data.name, status: "checking", row };
    row.prepend(badge(file));
    state.files.push(file);
    $("#files").append(row);
    adding = adding.then(() => upload(file, data));
  }
  render();
}

function discard(file) {
  if (file.id) call(`api/files/${file.id}`, { method: "DELETE", keepalive: true }).catch(() => {});
}

function remove(file) {
  discard(file);
  file.row.remove();
  state.files.splice(state.files.indexOf(file), 1);
  render();
  $("#choose").focus();
}

function reset() {
  state.files.forEach(discard);
  state.files = [];
  state.view = "ready";
  $("#files").replaceChildren();
  $("#notice").textContent = "";
  render();
  sample.still(SAMPLE_LINES);
}

async function convertAll() {
  const queue = accepted();
  if (state.view !== "ready" || queue.length === 0) return;
  $("#notice").textContent = "";
  state.view = "busy";
  try {
    for (const [index, file] of queue.entries()) {
      state.current = index;
      file.status = "converting";
      render();
      file.row.scrollIntoView({ block: "nearest" });
      scan.start(file);
      const { ok, body } = await call(`api/files/${file.id}/convert`, { method: "POST" });
      if (ok) Object.assign(file, { status: "converted", outputName: body.output_name });
      else Object.assign(file, { status: "failed", reason: body.reason ?? "The converter no longer has this file. Add it again." });
      await scan.finish({ ok, lines: body.preview ?? [], reason: file.reason });
    }
  } catch (error) {
    if (!(error instanceof Stopped)) throw error;
    scan.stop();
    for (const file of queue) if (file.status === "converting") file.status = "ready";
    state.view = "ready";
    render();
    $("#notice").textContent = STOPPED;
    return;
  }
  scan.stop();
  state.view = "done";
  renderResults();
  render();
  $("#files").scrollTop = 0;
  $("#done-title").focus();
}

$("#choose").addEventListener("click", () => $("#picker").click());
$("#picker").addEventListener("change", (event) => {
  add([...event.target.files]);
  event.target.value = "";
});
$("#convert").addEventListener("click", convertAll);
$("#reset").addEventListener("click", () => { reset(); $("#choose").focus(); });

// files can be dropped anywhere; without this Chrome would open them instead
let dragDepth = 0;
const carriesFiles = (event) => event.dataTransfer?.types.includes("Files");
function endDrag() {
  dragDepth = 0;
  document.body.classList.remove("dragging");
}
addEventListener("dragenter", (event) => {
  if (!carriesFiles(event)) return;
  dragDepth++;
  document.body.classList.add("dragging");
});
addEventListener("dragleave", () => { if (dragDepth && --dragDepth === 0) endDrag(); });
addEventListener("dragover", (event) => { if (carriesFiles(event)) event.preventDefault(); });
addEventListener("drop", (event) => {
  if (!carriesFiles(event)) return;
  event.preventDefault();
  endDrag();
  add([...event.dataTransfer.files]);
});

// leaving or reloading the page deletes this page's files from the converter
addEventListener("pagehide", () => state.files.forEach(discard));
addEventListener("pageshow", (event) => { if (event.persisted) location.reload(); });

render();
sample.still(SAMPLE_LINES);
