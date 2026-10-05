// 只向迴環合成接收端送出資料，確認 Vite 的 Host 與 Origin；不代替 gateway 真棧驗收。
import assert from "node:assert/strict";
import http from "node:http";
import { fileURLToPath } from "node:url";
import { createServer } from "../apps/web/node_modules/vite/dist/node/index.js";

const observations = [];
const receiver = http.createServer((req, res) => {
  observations.push({ method: req.method, host: req.headers.host, origin: req.headers.origin });
  req.resume();
  res.writeHead(204).end();
});
let vite;
try {
  await new Promise((resolve, reject) => {
    receiver.once("error", reject);
    receiver.listen(8000, "127.0.0.1", resolve);
  });
  vite = await createServer({ root: fileURLToPath(new URL("../apps/web", import.meta.url)), logLevel: "silent" });
  await vite.listen();
  for (const method of ["POST", "PUT", "DELETE"]) {
    const path = method === "POST" ? "/v1/chat" : "/v1/keys/openai";
    const res = await fetch(`http://127.0.0.1:5173${path}`, {
      method,
      headers: { Origin: "http://127.0.0.1:5173", "Content-Type": "application/json" },
      ...(method === "DELETE" ? {} : { body: JSON.stringify(method === "POST" ? { message: "合成探針", target: { provider: "ollama", model: "qwen3:14b" } } : { api_key: "sk-" + "0".repeat(24) }) }),
    });
    assert.equal(res.status, 204);
  }
  assert.deepEqual(observations.map((o) => o.method), ["POST", "PUT", "DELETE"]);
  for (const o of observations) {
    assert.equal(o.host, "127.0.0.1:8000");
    assert.equal(o.origin, "http://127.0.0.1:5173");
    console.log(`${o.method} Host=${o.host} Origin=${o.origin}`);
  }
  console.log("代理探針通過；gateway 真棧未跑");
} finally {
  await vite?.close();
  receiver.closeAllConnections();
  await new Promise((resolve) => receiver.close(resolve));
}
