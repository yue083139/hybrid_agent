// settings-preferences 提案期探針：測試環境（jsdom）是否支援本卡依賴的瀏覽器 API。
// 執行：node probes/ui_preferences_jsdom_probe.mjs（需先 make web-install）
import { createRequire } from "node:module";
const require = createRequire(new URL("../apps/web/package.json", import.meta.url));
const { JSDOM } = require("jsdom");
const { window } = new JSDOM("<form><textarea></textarea><button type=submit>送出</button></form>", { url: "http://127.0.0.1/" });
const { document } = window;
console.log("jsdom", require("jsdom/package.json").version);
const form = document.querySelector("form");
let submits = 0;
form.addEventListener("submit", (e) => { e.preventDefault(); submits += 1; });
console.log("requestSubmit 型別", typeof form.requestSubmit);
form.requestSubmit();
console.log("requestSubmit 後 submit 事件次數", submits);
const composing = new window.KeyboardEvent("keydown", { key: "Enter", isComposing: true });
console.log("KeyboardEvent isComposing 初始化", composing.isComposing);
const legacy = new window.KeyboardEvent("keydown", { key: "Enter", keyCode: 229 });
console.log("KeyboardEvent keyCode 229 初始化", legacy.keyCode);
console.log("matchMedia 型別", typeof window.matchMedia);
console.log("scrollIntoView 型別", typeof window.HTMLElement.prototype.scrollIntoView);
console.log("localStorage 型別", typeof window.localStorage);
window.localStorage.setItem("hybrid-agent.ui-preferences", "{壞");
try { JSON.parse(window.localStorage.getItem("hybrid-agent.ui-preferences")); } catch (e) { console.log("壞 JSON 解析拋出", e.name); }
