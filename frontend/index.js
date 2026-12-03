/**
 * Express SSR Entrypoint for TraceGuard Frontend Service (Vercel Express + Local Production).
 * - Renders React routes server-side via dist/server/entry-server.js + dist/server/template.html.
 * - Uses Vercel Service Binding `process.env.BACKEND_URL` when calling/proxying the backend service.
 * - Static client assets in `public/assets/*` are served by Vercel CDN in production
 *   and by express.static('public') when running locally.
 */

import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import express from 'express';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const app = express();

let cachedTemplate = null;
let cachedRender = null;

async function getSsrRenderer() {
  if (!cachedTemplate || !cachedRender) {
    const tplPath = path.join(__dirname, 'dist', 'server', 'template.html');
    const ssrPath = path.join(__dirname, 'dist', 'server', 'entry-server.js');
    cachedTemplate = fs.readFileSync(tplPath, 'utf-8');
    const mod = await import(pathToFileURL(ssrPath).href);
    cachedRender = mod.render;
  }
  return { template: cachedTemplate, render: cachedRender };
}

function getBackendBaseUrl() {
  return (process.env.BACKEND_URL || 'http://127.0.0.1:8000').replace(/\/+$/, '');
}

// Serve static assets locally (Vercel ignores express.static and serves public/ via CDN)
app.use(express.static(path.join(__dirname, 'public'), { index: false }));

// Internal service-binding proxy fallback for /api/* when running locally or if routed via frontend
app.use('/api', async (req, res) => {
  try {
    const targetUrl = new URL(req.originalUrl, getBackendBaseUrl());
    const headers = new Headers();
    for (const [key, value] of Object.entries(req.headers)) {
      if (key.toLowerCase() === 'host' || key.toLowerCase() === 'content-length') continue;
      if (Array.isArray(value)) {
        value.forEach((v) => headers.append(key, v));
      } else if (value !== undefined) {
        headers.set(key, String(value));
      }
    }

    const chunks = [];
    for await (const chunk of req) {
      chunks.push(chunk);
    }
    const body =
      req.method === 'GET' || req.method === 'HEAD' || chunks.length === 0
        ? undefined
        : Buffer.concat(chunks);

    const upstream = await fetch(targetUrl, {
      method: req.method,
      headers,
      body,
    });

    res.status(upstream.status);
    upstream.headers.forEach((val, key) => {
      if (key.toLowerCase() === 'transfer-encoding' || key.toLowerCase() === 'content-encoding') return;
      res.setHeader(key, val);
    });
    const buf = Buffer.from(await upstream.arrayBuffer());
    res.send(buf);
  } catch (err) {
    res.status(502).json({ detail: `Backend service unreachable: ${err.message}` });
  }
});

// Server-Side Rendered React Routes
app.get('*', async (req, res) => {
  try {
    const { template, render } = await getSsrRenderer();
    const { html: appHtml } = render(req.originalUrl || '/');
    const fullHtml = template.replace('<!--ssr-outlet-->', appHtml);
    res.status(200).setHeader('Content-Type', 'text/html; charset=utf-8').send(fullHtml);
  } catch (err) {
    console.error('[TraceGuard SSR Error]', err);
    res.status(500).setHeader('Content-Type', 'text/plain; charset=utf-8').send(err.message);
  }
});

export default app;

// Start local HTTP listener when not running inside Vercel serverless
const isMainModule =
  process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url);
if (isMainModule && !process.env.VERCEL) {
  const PORT = Number(process.env.PORT || 5173);
  const HOST = process.env.HOST || '127.0.0.1';
  app.listen(PORT, HOST, () => {
    console.log(`[TraceGuard Express SSR] Listening on http://${HOST}:${PORT}`);
  });
}
