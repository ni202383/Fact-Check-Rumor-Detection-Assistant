const fs = require("fs");
const path = require("path");
const http = require("http");

const PORT = 9333;
const OUT_DIR = "F:/课程学习/大三下/NLP/课程设计/report_assets/screenshots";

function httpJson(url) {
  return new Promise((resolve, reject) => {
    http.get(url, (res) => {
      let data = "";
      res.on("data", (chunk) => (data += chunk));
      res.on("end", () => resolve(JSON.parse(data)));
    }).on("error", reject);
  });
}

async function connect(wsUrl) {
  const ws = new WebSocket(wsUrl);
  await new Promise((resolve) => ws.addEventListener("open", resolve, { once: true }));
  let id = 0;
  const pending = new Map();
  ws.addEventListener("message", (event) => {
    const payload = JSON.parse(event.data);
    if (payload.id && pending.has(payload.id)) {
      const { resolve, reject } = pending.get(payload.id);
      pending.delete(payload.id);
      payload.error ? reject(new Error(payload.error.message)) : resolve(payload.result || {});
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
            reject(new Error(`timeout ${method}`));
          }
        }, 20000);
      });
    },
    close() {
      ws.close();
    },
  };
}

async function main() {
  const pages = await httpJson(`http://127.0.0.1:${PORT}/json/list`);
  const page = pages.find((item) => item.type === "page");
  const client = await connect(page.webSocketDebuggerUrl);
  await client.send("Page.enable");
  await client.send("Runtime.enable");
  const metrics = await client.send("Page.getLayoutMetrics");
  const width = Math.min(1280, Math.ceil(metrics.cssContentSize?.width || 1280));
  const contentHeight = Math.ceil(metrics.cssContentSize?.height || 2200);
  const shots = [
    ["05_result_summary.png", Math.min(760, Math.max(0, contentHeight - 1000))],
    ["06_result_details.png", Math.min(1320, Math.max(0, contentHeight - 720))],
  ];
  for (const [name, y] of shots) {
    await client.send("Runtime.evaluate", {
      expression: `window.scrollTo(0, ${Math.max(0, y - 80)});`,
      awaitPromise: false,
    });
    await new Promise((resolve) => setTimeout(resolve, 700));
    const result = await client.send("Page.captureScreenshot", {
      format: "png",
      fromSurface: true,
      captureBeyondViewport: true,
      clip: { x: 0, y, width, height: 900, scale: 1 },
    });
    fs.writeFileSync(path.join(OUT_DIR, name), Buffer.from(result.data, "base64"));
  }
  client.close();
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});
