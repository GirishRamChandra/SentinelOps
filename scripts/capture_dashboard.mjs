/* Loopback-only browser QA and screenshots using an installed Chromium-family browser. */
import { spawn } from "node:child_process";
import { mkdir, mkdtemp, readFile, readdir, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { setTimeout as pause } from "node:timers/promises";

const origin = "http://127.0.0.1:8508/";
const mobile = process.argv.includes("--mobile");
const onlyPage = process.argv.find(arg => arg.startsWith("--page="))?.slice(7);
const output = resolve("docs/screenshots");
const profile = await mkdtemp(join(tmpdir(), "sentinelops-browser-"));
const downloads = join(profile, "downloads");
await mkdir(output, { recursive: true });
await mkdir(downloads);
const browser = spawn(process.env.SENTINELOPS_BROWSER || "brave-browser", [
  "--headless=new", "--no-sandbox", "--disable-background-networking", "--disable-sync",
  "--disable-component-update", "--disable-extensions", "--no-first-run", "--no-proxy-server",
  "--remote-debugging-port=0", "--remote-debugging-address=127.0.0.1",
  `--user-data-dir=${profile}`, "about:blank",
], { stdio: "ignore" });

async function until(check, label, ms = 20000) {
  const deadline = Date.now() + ms;
  while (Date.now() < deadline) {
    const value = await check();
    if (value) return value;
    await pause(300);
  }
  throw new Error(`Timed out waiting for ${label}`);
}

async function connect(url) {
  const socket = new WebSocket(url);
  await new Promise((resolve, reject) => {
    socket.addEventListener("open", resolve, { once: true });
    socket.addEventListener("error", reject, { once: true });
  });
  let sequence = 0;
  const pending = new Map();
  socket.addEventListener("message", ({ data }) => {
    const response = JSON.parse(data);
    const entry = pending.get(response.id);
    if (!entry) return;
    pending.delete(response.id);
    if (response.error) entry.reject(new Error(response.error.message));
    else entry.resolve(response.result);
  });
  return {
    send(method, params = {}) {
      return new Promise((resolve, reject) => {
        const id = ++sequence;
        pending.set(id, { resolve, reject });
        socket.send(JSON.stringify({ id, method, params }));
      });
    },
    close: () => socket.close(),
  };
}

const pages = [
  "Command Center", "Incident Investigation", "Agent Observatory", "Evidence Explorer",
  "Recovery Control Center", "Experimental Analytics", "Safety and Audit Logs", "System Information",
];
const slug = (name) => name.toLowerCase().replaceAll(" ", "-");

try {
  const port = await until(async () => {
    try {
      return Number((await readFile(join(profile, "DevToolsActivePort"), "utf8")).split("\n")[0]);
    } catch {
      return false;
    }
  }, "browser debugger");
  const debug = `http://127.0.0.1:${port}`;

  async function tab(page) {
    const target = await fetch(`${debug}/json/new?about:blank`, { method: "PUT" });
    const cdp = await connect((await target.json()).webSocketDebuggerUrl);
    await cdp.send("Page.enable");
    await cdp.send("Emulation.setDeviceMetricsOverride", {
      width: mobile ? 390 : 1440, height: mobile ? 844 : 1100, deviceScaleFactor: 1, mobile,
    });
    await cdp.send("Page.navigate", { url: `${origin}?page=${encodeURIComponent(page)}` });
    return cdp;
  }

  async function evaluate(cdp, expression) {
    const res = await cdp.send("Runtime.evaluate", { expression, returnByValue: true });
    if (res.exceptionDetails) {
      throw new Error(res.exceptionDetails.exception?.description || res.exceptionDetails.text);
    }
    return res.result.value;
  }

  async function pageReady(cdp, page) {
    await until(() => evaluate(cdp,
      `document.querySelector('h1')?.innerText === ${JSON.stringify(page)}`), page);
    await until(() => evaluate(cdp, "document.body.innerText.includes('SYNTHETIC ENVIRONMENT')"), "mode banner");
    if (page === "Command Center" || page === "Experimental Analytics") {
      await until(() => evaluate(cdp, "!!document.querySelector('.js-plotly-plot .main-svg')"),
        `${page} rendered charts`, 30000);
    }
    await pause(1200);
    if (await evaluate(cdp, "!!document.querySelector('[data-testid=stException]')")) {
      throw new Error(`Streamlit exception on ${page}`);
    }
  }

  async function click(cdp, text) {
    await until(() => evaluate(cdp,
      `[...document.querySelectorAll('button')].find(button =>
        button.textContent.trim() === ${JSON.stringify(text)} && !button.disabled
      )?.tagName`), text);
    await evaluate(cdp,
      `[...document.querySelectorAll('button')].find(button =>
        button.textContent.trim() === ${JSON.stringify(text)}
      ).click(); true`);
  }

  async function screenshot(cdp, filename) {
    const pic = await cdp.send("Page.captureScreenshot", { format: "png", fromSurface: true });
    await writeFile(join(output, filename + ".png"), Buffer.from(pic.data, "base64"));
  }

  if (onlyPage && !pages.includes(onlyPage)) throw new Error("Unknown page");
  for (const [index, page] of pages.entries()) {
    if (onlyPage && page !== onlyPage) continue;
    const current = await tab(page);
    await pageReady(current, page);
    if (page === "System Information") {
      await click(current, "Verify frozen artifacts");
      await until(() => evaluate(current, "/(?:820|13) SHA-256 checks matched/.test(document.body.innerText)"),
        "frozen artifact integrity");
    }
    await screenshot(current, `${String(index + 1).padStart(2, "0")}-${slug(page)}`);
    if (page === "Recovery Control Center") {
      await evaluate(current, `[...document.querySelectorAll('summary')]
        .find(node => node.textContent.includes('Original operator review')).click(); true`);
      await until(() => evaluate(current, "document.body.innerText.includes('Captured review payload')"),
        "captured approval binding");
      await pause(850);
      await screenshot(current, "10-recorded-approval-review");
    }
    current.close();
  }

  if (process.argv.includes("--recorded-only")) {
    console.log(onlyPage ? `Captured ${onlyPage}.` : "Captured eight recorded pages and the original operator review.");
  } else {
  const live = await tab("Incident Investigation");
  await pageReady(live, "Incident Investigation");
  const box = await evaluate(live, `(() => {
    const select = [...document.querySelectorAll('[data-testid=stSelectbox]')]
      .find(node => node.textContent.includes('Application mode'));
    const rect = select.querySelector('[role=combobox]').getBoundingClientRect();
    return {x: rect.left + Math.min(rect.width / 2, 20), y: rect.top + rect.height / 2};
  })()`);
  await live.send("Input.dispatchMouseEvent", {type: "mousePressed", ...box, button: "left", clickCount: 1});
  await live.send("Input.dispatchMouseEvent", {type: "mouseReleased", ...box, button: "left", clickCount: 1});
  const choice = await until(() => evaluate(live, `(() => {
    const item = [...document.querySelectorAll('[role=option], [role=listbox] li')]
      .find(x=>x.textContent.includes('Live Investigation'));
    if (!item) return null;
    const rect = item.getBoundingClientRect();
    return {x: rect.left + 30, y: rect.top + rect.height / 2};
  })()`), "live mode menu");
  await live.send("Input.dispatchMouseEvent", {type: "mousePressed", ...choice, button: "left", clickCount: 1});
  await live.send("Input.dispatchMouseEvent", {type: "mouseReleased", ...choice, button: "left", clickCount: 1});
  await click(live, "Start live investigation");
  await until(() => evaluate(live, "document.body.innerText.includes('Investigation running')"),
    "real Ollama investigation progress");

  await until(() => evaluate(live,
    "document.body.innerText.includes('Evidence collected') && !document.body.innerText.includes('Investigation running')"),
  "completed live investigation", 170000);
  await screenshot(live, "09-live-investigation");
  await live.send("Browser.setDownloadBehavior", { behavior: "allow", downloadPath: downloads });
  await click(live, "Download JSON");
  const file = await until(async () => {
    const available = await readdir(downloads);
    return available.find(name => name === "investigation.json");
  }, "live dashboard export");
  const trace = JSON.parse(await readFile(join(downloads, file), "utf8"));
  if (!trace.report?.model_calls?.length || !trace.timeline.some(row => row.event === "tool_call")) {
    throw new Error("Expected real model and diagnostic calls in UI export");
  }
  await writeFile("reports/task_08_live_dashboard_trace.json", JSON.stringify(trace, null, 2) + "\n");
  await evaluate(live, `[...document.querySelectorAll('[data-testid=stSidebar] label')]
    .find(x=>x.textContent.trim()==='Recovery Control Center').click(); true`);
  await pageReady(live, "Recovery Control Center");
  if (await evaluate(live, "document.body.innerText.includes('Operator decision')")) {
    await screenshot(live, "10-live-pending-approval");
  }
  live.close();
  const report = trace.report;
  console.log(`Eight recorded pages captured. Live run: ${report.status}, ${report.termination_reason}, ${report.model_calls.length} model calls.`);
  }
} finally {
  browser.kill();
  await pause(350);
  await rm(profile, { recursive: true, force: true });
}
