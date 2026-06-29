const fs = require("fs");
const path = require("path");
const http = require("http");
const { spawn } = require("child_process");

const CHROME = "C:/Program Files/Google/Chrome/Application/chrome.exe";
const PORT = 9333;
const APP_URL = "http://localhost:8502/";
const OUT_DIR = "F:/课程学习/大三下/NLP/课程设计/report_assets/screenshots";
const PROFILE_DIR = "F:/课程学习/大三下/NLP/课程设计/report_assets/chrome_profile";

fs.mkdirSync(OUT_DIR, { recursive: true });
fs.mkdirSync(PROFILE_DIR, { recursive: true });

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function log(message, data = "") {
  const line = `${new Date().toISOString()} ${message}${data ? " " + data : ""}`;
  console.log(line);
  fs.appendFileSync(path.join(OUT_DIR, "chrome_capture.log"), `${line}\n`, "utf8");
}

function httpJson(url) {
  return new Promise((resolve, reject) => {
    const req = http.get(url, (res) => {
      let data = "";
      res.setEncoding("utf8");
      res.on("data", (chunk) => (data += chunk));
      res.on("end", () => {
        try {
          resolve(JSON.parse(data));
        } catch (error) {
          reject(error);
        }
      });
    });
    req.on("error", reject);
    req.setTimeout(1500, () => req.destroy(new Error("timeout")));
  });
}

async function waitForDebugPage() {
  const deadline = Date.now() + 30000;
  while (Date.now() < deadline) {
    try {
      const pages = await httpJson(`http://127.0.0.1:${PORT}/json/list`);
      const page = pages.find((item) => item.type === "page");
      if (page?.webSocketDebuggerUrl) return page;
    } catch (_) {
      await sleep(300);
    }
  }
  throw new Error("Chrome debugging page not available");
}

async function connect(wsUrl) {
  const ws = new WebSocket(wsUrl);
  await new Promise((resolve, reject) => {
    ws.addEventListener("open", resolve, { once: true });
    ws.addEventListener("error", reject, { once: true });
  });
  let id = 0;
  const pending = new Map();
  ws.addEventListener("message", (event) => {
    const payload = JSON.parse(event.data);
    if (payload.id && pending.has(payload.id)) {
      const { resolve, reject } = pending.get(payload.id);
      pending.delete(payload.id);
      if (payload.error) reject(new Error(payload.error.message));
      else resolve(payload.result || {});
    }
  });
  return {
    send(method, params = {}) {
      const msgId = ++id;
      ws.send(JSON.stringify({ id: msgId, method, params }));
      return new Promise((resolve, reject) => {
        pending.set(msgId, { resolve, reject });
        setTimeout(() => {
          if (pending.has(msgId)) {
            pending.delete(msgId);
            reject(new Error(`CDP timeout: ${method}`));
          }
        }, 20000);
      });
    },
    close() {
      ws.close();
    },
  };
}

async function evaluate(client, expression) {
  const result = await client.send("Runtime.evaluate", {
    expression,
    returnByValue: true,
    awaitPromise: true,
  });
  if (result.exceptionDetails) {
    throw new Error(result.exceptionDetails.text || "Runtime.evaluate failed");
  }
  return result.result?.value;
}

async function screenshot(client, filename) {
  const result = await client.send("Page.captureScreenshot", { format: "png", fromSurface: true });
  fs.writeFileSync(path.join(OUT_DIR, filename), Buffer.from(result.data, "base64"));
}

async function click(client, x, y) {
  await client.send("Input.dispatchMouseEvent", { type: "mouseMoved", x, y });
  await client.send("Input.dispatchMouseEvent", { type: "mousePressed", x, y, button: "left", clickCount: 1 });
  await client.send("Input.dispatchMouseEvent", { type: "mouseReleased", x, y, button: "left", clickCount: 1 });
}

async function clickSelector(client, selector) {
  const rect = await evaluate(client, `(() => {
    const el = document.querySelector(${JSON.stringify(selector)});
    if (!el) return null;
    const r = el.getBoundingClientRect();
    return {x: r.x + r.width / 2, y: r.y + r.height / 2, w: r.width, h: r.height};
  })()`);
  if (!rect) throw new Error(`selector not found: ${selector}`);
  await click(client, rect.x, rect.y);
}

async function insertIntoSelector(client, selector, text) {
  await clickSelector(client, selector);
  await client.send("Input.insertText", { text });
  await sleep(600);
}

async function waitForText(client, text, timeoutMs = 45000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const ok = await evaluate(client, `document.body.innerText.includes(${JSON.stringify(text)})`);
    if (ok) return true;
    await sleep(1000);
  }
  return false;
}

async function main() {
  const chrome = spawn(CHROME, [
    `--remote-debugging-port=${PORT}`,
    `--user-data-dir=${PROFILE_DIR}`,
    "--window-size=1280,900",
    "--new-window",
    APP_URL,
  ], { detached: true, stdio: "ignore" });
  chrome.unref();

  const page = await waitForDebugPage();
  const client = await connect(page.webSocketDebuggerUrl);
  try {
    await client.send("Page.enable");
    await client.send("Runtime.enable");
    await client.send("Page.navigate", { url: APP_URL });
    await sleep(3500);

    await screenshot(client, "01_home_open.png");
    const initial = await evaluate(client, `(() => {
      const sidebar = document.querySelector('section[data-testid="stSidebar"]')?.getBoundingClientRect();
      const hero = document.querySelector('.vl-hero')?.getBoundingClientRect();
      const header = document.querySelector('header')?.getBoundingClientRect();
      return {sidebarX: sidebar?.x, sidebarWidth: sidebar?.width, heroTop: hero?.top, headerBottom: header?.bottom};
    })()`);
    log("initial", JSON.stringify(initial));

    await clickSelector(client, "#vl-close-sidebar");
    await sleep(900);
    await screenshot(client, "02_sidebar_collapsed.png");
    const collapsed = await evaluate(client, `(() => {
      const sidebar = document.querySelector('section[data-testid="stSidebar"]')?.getBoundingClientRect();
      const open = getComputedStyle(document.querySelector('#vl-open-sidebar')).display;
      return {collapsed: document.documentElement.classList.contains('vl-sidebar-collapsed'), sidebarX: sidebar?.x, sidebarWidth: sidebar?.width, open};
    })()`);
    log("collapsed", JSON.stringify(collapsed));

    await clickSelector(client, "#vl-open-sidebar");
    await sleep(1200);
    await screenshot(client, "03_sidebar_reopened.png");
    const reopened = await evaluate(client, `(() => {
      const sidebar = document.querySelector('section[data-testid="stSidebar"]')?.getBoundingClientRect();
      const open = getComputedStyle(document.querySelector('#vl-open-sidebar')).display;
      return {collapsed: document.documentElement.classList.contains('vl-sidebar-collapsed'), sidebarX: sidebar?.x, sidebarWidth: sidebar?.width, open};
    })()`);
    log("reopened", JSON.stringify(reopened));

    await insertIntoSelector(client, "textarea", "某科技文章称，2026年 GPT-4 仍然是 OpenAI 发布的最新模型，并且目前所有主流 AI 产品都只能处理文本，不能处理图片、音频或视频。文章还声称该结论来自公开资料，但没有给出具体来源。");
    const inputRects = await evaluate(client, `Array.from(document.querySelectorAll('input[type="text"]')).map((el, i) => {
      const r = el.getBoundingClientRect();
      return {i, x: r.x + r.width / 2, y: r.y + r.height / 2, value: el.value};
    })`);
    const titleRect = inputRects[inputRects.length - 2];
    const urlRect = inputRects[inputRects.length - 1];
    await click(client, titleRect.x, titleRect.y);
    await client.send("Input.insertText", { text: "AI 多模态能力事实核查示例" });
    await click(client, urlRect.x, urlRect.y);
    await client.send("Input.insertText", { text: "https://example.com/demo-ai-claim" });
    await click(client, 28, 568);
    await sleep(3000);
    await screenshot(client, "04_input_filled.png");

    const startRect = await evaluate(client, `(() => {
      const b = Array.from(document.querySelectorAll('button')).find(el => el.innerText.includes('开始核查'));
      b.scrollIntoView({block: 'center'});
      const r = b.getBoundingClientRect();
      return {x: r.x + r.width / 2, y: r.y + r.height / 2, top: r.y, bottom: r.bottom};
    })()`);
    await sleep(800);
    log("startRect", JSON.stringify(startRect));
    await click(client, startRect.x, startRect.y);
    const hasResult = await waitForText(client, "整体结论", 60000);
    if (!hasResult) {
      const body = await evaluate(client, `document.body.innerText.slice(0, 2000)`);
      log("missing-result", body);
      throw new Error("Chrome UI run did not reach result state");
    }
    await evaluate(client, `window.scrollTo(0, 650)`);
    await sleep(1000);
    await screenshot(client, "05_result_summary.png");
    await evaluate(client, `window.scrollTo(0, 1300)`);
    await sleep(1000);
    await screenshot(client, "06_result_details.png");

    const finalState = await evaluate(client, `(() => ({
      hasConclusion: document.body.innerText.includes('整体结论'),
      hasRisk: document.body.innerText.includes('风险等级'),
      hasDownload: document.body.innerText.includes('下载'),
      hasValidation: document.body.innerText.includes('请输入 20 到 12000'),
      title: document.querySelector('h1')?.innerText
    }))()`);
    log("final", JSON.stringify(finalState));
    client.close();
  } catch (error) {
    client.close();
    throw error;
  }
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});
