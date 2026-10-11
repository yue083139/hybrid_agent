// 合成代理驗證，不讀取憑證或呼叫雲端。
import { createRequire } from 'node:module';
import { createServer as httpServer } from 'node:http';
import { writeFile } from 'node:fs/promises';
import { fileURLToPath, pathToFileURL } from 'node:url';
const require = createRequire(new URL('../apps/web/package.json', import.meta.url));
const { createServer, version } = await import(pathToFileURL(require.resolve('vite')).href);
let seen;
const backend = httpServer((req, res) => {
  seen = { host: req.headers.host, origin: req.headers.origin, method: req.method };
  res.setHeader('Content-Type', 'application/json');
  res.end(JSON.stringify({ synthetic: true }));
});
await new Promise(resolve => backend.listen(18426, '127.0.0.1', resolve));
let server;
try {
  server = await createServer({ configFile: false, root: fileURLToPath(new URL('../apps/web', import.meta.url)), server: { host: '127.0.0.1', port: 18427, strictPort: true, proxy: { '/v1': { target: 'http://127.0.0.1:18426', changeOrigin: true } } } });
  await server.listen();
  const response = await fetch('http://127.0.0.1:18427/v1/synthetic', { method: 'POST', headers: { Origin: 'http://127.0.0.1:18427' } });
  const hmr = await fetch('http://127.0.0.1:18427/@vite/client');
  const result = { vite: version, proxy_http: response.status, host_rewritten: seen.host === '127.0.0.1:18426', origin_preserved: seen.origin === 'http://127.0.0.1:18427', hmr_http: hmr.status };
  await writeFile(new URL('results/dev-fullstack-vite.json', import.meta.url), JSON.stringify(result, null, 2) + '\n');
  console.log(JSON.stringify(result));
  if (!result.host_rewritten || !result.origin_preserved || result.hmr_http !== 200) process.exitCode = 1;
} finally {
  await server?.close();
  await new Promise(resolve => backend.close(resolve));
}
