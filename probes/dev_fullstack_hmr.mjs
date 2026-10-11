// 驗證實際 Vite 熱更新事件；改動的合成 CSS 註解會在 finally 還原。
import { readFile, writeFile } from 'node:fs/promises';
const base = 'http://127.0.0.1:5173';
const css = new URL('../apps/web/src/App.css', import.meta.url);
const original = await readFile(css);
const client = await (await fetch(base + '/@vite/client')).text();
const token = client.match(/const wsToken = "([^"]+)"/)[1];
await fetch(base + '/src/App.css');
const ws = new WebSocket('ws://127.0.0.1:5173/?token=' + token, 'vite-hmr');
try {
  await new Promise((resolve, reject) => {
    ws.addEventListener('open', resolve, { once: true });
    ws.addEventListener('error', reject, { once: true });
  });
  const update = new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error('HMR_TIMEOUT')), 15000);
    ws.addEventListener('message', event => {
      const message = JSON.parse(event.data);
      if (message.type === 'update' && message.updates.some(item => item.path === '/src/App.css')) {
        clearTimeout(timer); resolve(true);
      }
    });
  });
  await writeFile(css, Buffer.concat([original, Buffer.from('\n/* 合成熱更新驗收 */\n')]));
  const result = { css_hmr_event: await update, css_http: (await fetch(base + '/src/App.css')).status };
  await writeFile(new URL('results/dev-fullstack-hmr.json', import.meta.url), JSON.stringify(result, null, 2) + '\n');
  console.log(JSON.stringify(result));
} finally {
  await writeFile(css, original);
  ws.close();
}
