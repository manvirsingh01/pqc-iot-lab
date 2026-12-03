"use strict";
const $ = id => document.getElementById(id);
const names = {demo: "Full demonstration", session: "Secure session", firmware: "Firmware verification", benchmark: "Host benchmark", tests: "Project checks"};
let state = null, selectedJob = null, lastJobSignature = "", lastRunsSignature = "", selectedRun = null, polling = false, submitting = false, toastTimer;
function toast(message) { $("toast").textContent = message; $("toast").hidden = false; clearTimeout(toastTimer); toastTimer = setTimeout(() => $("toast").hidden = true, 5000); }
function number(value) { return new Intl.NumberFormat().format(value); }
function cell(text, tag = "td") { const el = document.createElement(tag); el.textContent = text; return el; }
function updateDisabled() { const busy = submitting || !state || !state.crypto_ready || state.jobs.some(job => job.status === "running"); document.querySelectorAll("[data-run]").forEach(button => button.disabled = busy); }
function render() {
  $("sidebar-status").textContent = "Host connected"; $("connection-dot").classList.remove("offline");
  $("host-state").textContent = state.crypto_ready ? "HOST READY" : "CRYPTO BUILD NEEDED";
  $("runtime-pill").textContent = state.crypto_ready ? "Ready" : "Build needed";
  const simulations = state.runs.filter(run => run.source === "simulation" && run.samples > 0);
  $("simulation-pill").textContent = simulations.length ? (simulations[0].failures ? "Review" : "Recorded") : "No runs";
  const total = state.runs.reduce((sum, run) => sum + run.samples, 0), failures = state.runs.reduce((sum, run) => sum + run.failures, 0);
  $("sample-count").textContent = number(total); $("success-rate").textContent = total ? `${Math.max(0, 100 * (total - failures) / total).toFixed(1)}%` : "—";
  $("run-count").textContent = String(state.runs.length).padStart(2, "0");
  $("sample-note").textContent = `${number(failures)} failures · host & simulation records`;
  $("run-note").textContent = "Latest 20 runs · raw evidence retained";
  updateDisabled(); renderConsole();
  const signature = JSON.stringify(state.runs.map(run => [run.id, run.samples, run.failures]));
  if (signature !== lastRunsSignature) { lastRunsSignature = signature; renderResults(); }
}
function renderConsole() {
  const signature = state.jobs.map(job => job.id + job.status).join();
  if (signature !== lastJobSignature) {
    lastJobSignature = signature;
    const select = $("job-select"); select.replaceChildren();
    if (!state.jobs.length) { select.add(new Option("No experiments this session", "")); }
    [...state.jobs].reverse().forEach(job => select.add(new Option(`${names[job.action]} / ${job.status}`, job.id)));
    if (!selectedJob && state.jobs.length) selectedJob = state.jobs[state.jobs.length - 1].id;
    select.value = selectedJob || "";
  }
  const job = state.jobs.find(job => job.id === selectedJob);
  $("console-welcome").hidden = !!job; $("console-output").hidden = !job;
  if (!job) return;
  $("console-status").textContent = job.status.toUpperCase(); $("console-status").classList.toggle("running", job.status === "running");
  const elapsed = ((job.finished || Date.now() / 1000) - job.started).toFixed(1);
  $("console-meta").textContent = `HOST / ${elapsed}s / ${job.id.slice(0, 8).toUpperCase()}`;
  const text = job.status === "running" ? `› ${names[job.action]}\n\nRunning the real project tools…\nOutput will appear when the experiment finishes.\n\nElapsed: ${elapsed}s` : `› ${names[job.action]}\n\n${job.output}\n── ${job.status.toUpperCase()} · ${elapsed}s ──`;
  $("console-output").textContent = text;
}
function renderResults() {
  const source = $("source-filter").value, runs = state.runs.filter(run => source === "all" || run.source === source), body = $("results-body");
  body.replaceChildren();
  if (!runs.length) { const row = document.createElement("tr"), td = cell("No measurements in this environment yet. Run a host benchmark to get started."); td.colSpan = 6; td.className = "empty-state"; row.append(td); body.append(row); }
  runs.forEach(run => {
    const row = document.createElement("tr"), title = document.createElement("td");
    title.append(cell(run.source === "simulation" ? "ESP32 firmware self-test" : "Host primitive benchmark", "strong"), cell(run.id.slice(0, 18), "small")); row.append(title);
    const sourceCell = document.createElement("td"), label = cell(run.source.toUpperCase(), "span"); label.className = "source-label"; sourceCell.append(label); row.append(sourceCell);
    row.append(cell(number(run.samples)));
    const outcomeCell = document.createElement("td"), outcome = cell(run.samples ? (run.failures ? `${run.failures} failures` : "No failures") : "No samples", "span"); outcome.className = "outcome"; outcomeCell.append(outcome); row.append(outcomeCell);
    row.append(cell(new Date(run.date * 1000).toLocaleDateString(undefined, {month: "short", day: "numeric"})));
    const actions = document.createElement("td"), inspect = cell("Inspect", "button"); inspect.className = "table-link"; inspect.addEventListener("click", () => showDetail(run.id)); actions.append(inspect);
    if (run.samples) { const link = cell("↓", "a"); link.href = `/api/results/${encodeURIComponent(run.id)}.csv`; link.className = "download-link"; link.title = "Download CSV summary"; link.setAttribute("aria-label", `Download ${run.id} summary`); actions.append(link); }
    row.append(actions); body.append(row);
  });
  $("results-count").textContent = `${runs.length} saved experiment${runs.length === 1 ? "" : "s"} shown`;
  if (selectedRun) showDetail(selectedRun, false);
}
function showDetail(id, scroll = true) {
  const run = state.runs.find(item => item.id === id); if (!run) return;
  selectedRun = id; $("result-detail").hidden = false;
  $("detail-title").textContent = `${run.source === "simulation" ? "Simulation" : "Host"} / Operation breakdown`;
  $("detail-body").replaceChildren();
  const timing = value => value == null ? "—" : `${Number(value).toLocaleString(undefined, {maximumFractionDigits: 1})} µs`;
  run.summary.forEach(item => { const row = document.createElement("tr"); row.append(cell(`${item.stage} · ${item.algorithm}-${item.parameter_set} / ${item.operation} · boot ${item.boot_id ?? "unknown"} · ELF ${item.elf_sha256?.slice(0, 8) ?? "unavailable"}`), cell(number(item.attempts)), cell(timing(item.median_us)), cell(timing(item.p95_us)), cell(String(item.failures + item.warmup_failures))); $("detail-body").append(row); });
  if (scroll) $("result-detail").scrollIntoView({behavior: "smooth", block: "nearest"});
}
async function refresh() {
  if (polling) return;
  polling = true;
  try { const response = await fetch("/api/state"); if (!response.ok) throw new Error("Host unavailable"); state = await response.json(); render(); }
  catch { $("sidebar-status").textContent = "Host disconnected"; $("host-state").textContent = "RECONNECTING"; $("connection-dot").classList.add("offline"); state = null; updateDisabled(); }
  finally { polling = false; }
}
async function runAction(request) {
  if (!state) return toast("The host is disconnected. Start the web server and refresh.");
  submitting = true; updateDisabled();
  try {
    const response = await fetch("/api/jobs", {method: "POST", headers: {"Content-Type": "application/json", "X-Console-Token": state.token}, body: JSON.stringify(request)});
    const data = await response.json(); if (!response.ok) throw new Error(data.error || "Unable to start experiment.");
    selectedJob = data.id; lastJobSignature = ""; state.jobs.push(data); renderConsole();
    $("workbench").scrollIntoView({behavior: "smooth", block: "start"}); toast(`${names[request.action]} started.`);
  } catch (error) { toast(error.message); }
  finally { submitting = false; updateDisabled(); await refresh(); }
}
function activateTab(name, focus = false) {
  document.querySelectorAll("[data-tab]").forEach(button => { const selected = button.dataset.tab === name; button.classList.toggle("active", selected); button.setAttribute("aria-selected", String(selected)); button.tabIndex = selected ? 0 : -1; $("panel-" + button.dataset.tab).hidden = !selected; if (selected && focus) button.focus(); });
}
document.querySelectorAll("[data-tab]").forEach((button, index, buttons) => {
  button.addEventListener("click", () => activateTab(button.dataset.tab));
  button.addEventListener("keydown", event => { if (["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) { event.preventDefault(); const next = event.key === "Home" ? 0 : event.key === "End" ? buttons.length - 1 : (index + (event.key === "ArrowRight" ? 1 : -1) + buttons.length) % buttons.length; activateTab(buttons[next].dataset.tab, true); } });
});
$("demo-button").addEventListener("click", () => runAction({action: "demo"}));
$("tests-button").addEventListener("click", () => runAction({action: "tests"}));
$("panel-session").addEventListener("submit", event => { event.preventDefault(); runAction({action: "session", payload: $("message").value, tamper: $("session-tamper").checked}); });
$("panel-firmware").addEventListener("submit", async event => {
  event.preventDefault(); const file = $("firmware-file").files[0];
  if (file && (!file.size || file.size > 256 * 1024)) return toast("Choose a nonempty image up to 256 KiB.");
  try { const bytes = file ? new Uint8Array(await file.arrayBuffer()) : new TextEncoder().encode("PQC IoT demonstration firmware image.\n".repeat(32)); let binary = ""; bytes.forEach(byte => binary += String.fromCharCode(byte)); await runAction({action: "firmware", data: btoa(binary), tamper: $("firmware-tamper").checked}); }
  catch (error) { toast(`Unable to read candidate: ${error.message}`); }
});
$("firmware-file").addEventListener("change", () => { $("file-label").textContent = $("firmware-file").files[0]?.name || "Choose a binary image"; });
$("panel-benchmark").addEventListener("submit", event => { event.preventDefault(); runAction({action: "benchmark", repetitions: Number($("repetitions").value), boots: Number($("boots").value)}); });
function updateSampleEstimate() { $("expected-samples").textContent = `${number(Number($("repetitions").value) * Number($("boots").value) * 10)} measurements`; }
$("repetitions").addEventListener("change", updateSampleEstimate); $("boots").addEventListener("change", updateSampleEstimate);
$("job-select").addEventListener("change", event => { selectedJob = event.target.value; renderConsole(); });
$("source-filter").addEventListener("change", () => { if (state) renderResults(); });
$("close-detail").addEventListener("click", () => { selectedRun = null; $("result-detail").hidden = true; });
$("copy-button").addEventListener("click", async () => { if (!selectedJob) return toast("Run an experiment first."); try { await navigator.clipboard.writeText($("console-output").textContent); toast("Console output copied."); } catch { toast("Clipboard unavailable. Select and copy the console text."); } });
$("refresh-button").addEventListener("click", async () => { await refresh(); toast(state ? "Local measurements refreshed." : "Host unavailable. Check the web server."); });
$("guide-button").addEventListener("click", () => $("guide").showModal()); $("close-guide").addEventListener("click", () => $("guide").close());
$("guide-start").addEventListener("click", () => { $("guide").close(); $("workbench").scrollIntoView({behavior: "smooth"}); });
document.querySelectorAll("[data-nav]").forEach(link => link.addEventListener("click", () => { document.querySelectorAll("[data-nav]").forEach(item => item.classList.toggle("active", item === link)); }));
refresh(); setInterval(refresh, 1800);
