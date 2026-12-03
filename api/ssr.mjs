import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

let cachedTemplate = null;
let cachedRender = null;

function resolveDistPaths() {
  const cwd = process.cwd();
  const candidates = [
    path.join(cwd, 'frontend', 'dist'),
    path.join(cwd, 'dist'),
  ];
  for (const base of candidates) {
    const tplPath = path.join(base, 'server', 'template.html');
    const ssrPath = path.join(base, 'server', 'entry-server.js');
    if (fs.existsSync(tplPath) && fs.existsSync(ssrPath)) {
      return { tplPath, ssrPath };
    }
  }
  throw new Error(`SSR build artifacts not found under ${cwd}`);
}

export default async function handler(req, res) {
  try {
    if (!cachedTemplate || !cachedRender) {
      const { tplPath, ssrPath } = resolveDistPaths();
      cachedTemplate = fs.readFileSync(tplPath, 'utf-8');
      const mod = await import(pathToFileURL(ssrPath).href);
      cachedRender = mod.render;
    }

    const url = req.url || '/';
    const { html: appHtml } = cachedRender(url);
    const fullHtml = cachedTemplate.replace('<!--ssr-outlet-->', appHtml);

    res.statusCode = 200;
    res.setHeader('Content-Type', 'text/html; charset=utf-8');
    res.setHeader('Cache-Control', 'public, max-age=0, s-maxage=60, stale-while-revalidate=300');
    res.end(fullHtml);
  } catch (err) {
    console.error('[TraceGuard SSR Error]', err);
    res.statusCode = 500;
    res.setHeader('Content-Type', 'text/plain; charset=utf-8');
    res.end(`SSR Rendering Error: ${err.message}`);
  }
}
