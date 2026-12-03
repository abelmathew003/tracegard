/**
 * Local Node.js SSR Server for TraceGuard (supports Vite SSR dev mode & production SSR preview).
 * Proxies /api/* and /ws/* to the FastAPI backend on 127.0.0.1:8000.
 */

import fs from 'node:fs';
import http from 'node:http';
import net from 'node:net';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const isProd = process.env.NODE_ENV === 'production';
const PORT = Number(process.env.PORT || 5173);
const HOST = process.env.HOST || '127.0.0.1';
const BACKEND_URL = new URL(process.env.BACKEND_URL || 'http://127.0.0.1:8000');
const BACKEND_HOST = process.env.BACKEND_HOST || BACKEND_URL.hostname;
const BACKEND_PORT = Number(
  process.env.BACKEND_PORT || BACKEND_URL.port || (BACKEND_URL.protocol === 'https:' ? 443 : 80)
);

const MIME_TYPES = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.mjs': 'application/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.ico': 'image/x-icon',
};

function proxyHttpToBackend(req, res) {
  const proxyReq = http.request(
    {
      hostname: BACKEND_HOST,
      port: BACKEND_PORT,
      path: req.url,
      method: req.method,
      headers: {
        ...req.headers,
        host: `${BACKEND_HOST}:${BACKEND_PORT}`,
      },
    },
    (proxyRes) => {
      res.writeHead(proxyRes.statusCode || 502, proxyRes.headers);
      proxyRes.pipe(res, { end: true });
    }
  );

  proxyReq.on('error', (err) => {
    res.statusCode = 502;
    res.setHeader('Content-Type', 'application/json');
    res.end(JSON.stringify({ detail: `Backend unavailable: ${err.message}` }));
  });

  req.pipe(proxyReq, { end: true });
}

async function startServer() {
  let vite = null;
  let prodTemplate = null;
  let prodRender = null;

  if (!isProd) {
    const { createServer: createViteServer } = await import('vite');
    vite = await createViteServer({
      server: { middlewareMode: true },
      appType: 'custom',
      root: __dirname,
    });
  } else {
    prodTemplate = fs.readFileSync(path.join(__dirname, 'dist/server/template.html'), 'utf-8');
    const mod = await import(pathToFileURL(path.join(__dirname, 'dist/server/entry-server.js')).href);
    prodRender = mod.render;
  }

  const server = http.createServer(async (req, res) => {
    const reqUrl = req.url || '/';
    const urlPath = reqUrl.split('?')[0];

    // Proxy API requests to FastAPI
    if (urlPath.startsWith('/api')) {
      proxyHttpToBackend(req, res);
      return;
    }

    // Serve static assets in production
    if (isProd && urlPath.startsWith('/assets/')) {
      const filePath = path.join(__dirname, 'dist/client', urlPath);
      if (fs.existsSync(filePath) && fs.statSync(filePath).isFile()) {
        const ext = path.extname(filePath);
        res.statusCode = 200;
        res.setHeader('Content-Type', MIME_TYPES[ext] || 'application/octet-stream');
        fs.createReadStream(filePath).pipe(res);
        return;
      }
    }

    const handleSsr = async () => {
      try {
        let template;
        let render;

        if (!isProd) {
          template = fs.readFileSync(path.join(__dirname, 'index.html'), 'utf-8');
          template = await vite.transformIndexHtml(reqUrl, template);
          ({ render } = await vite.ssrLoadModule('/src/entry-server.jsx'));
        } else {
          template = prodTemplate;
          render = prodRender;
        }

        const { html: appHtml } = render(reqUrl);
        const fullHtml = template.replace('<!--ssr-outlet-->', appHtml);

        res.statusCode = 200;
        res.setHeader('Content-Type', 'text/html; charset=utf-8');
        res.end(fullHtml);
      } catch (err) {
        if (!isProd && vite) vite.ssrFixStacktrace(err);
        console.error('[SSR Error]', err);
        res.statusCode = 500;
        res.setHeader('Content-Type', 'text/plain; charset=utf-8');
        res.end(err.stack || err.message);
      }
    };

    if (!isProd && vite) {
      vite.middlewares(req, res, handleSsr);
    } else {
      await handleSsr();
    }
  });

  // Tunnel WebSocket upgrades (/ws/* -> FastAPI backend, others -> Vite HMR)
  server.on('upgrade', (req, socket, head) => {
    const urlPath = (req.url || '').split('?')[0];
    if (urlPath.startsWith('/ws')) {
      const upstream = net.connect(BACKEND_PORT, BACKEND_HOST, () => {
        const headerLines = [`${req.method} ${req.url} HTTP/${req.httpVersion}`];
        for (let i = 0; i < req.rawHeaders.length; i += 2) {
          headerLines.push(`${req.rawHeaders[i]}: ${req.rawHeaders[i + 1]}`);
        }
        upstream.write(`${headerLines.join('\r\n')}\r\n\r\n`);
        if (head && head.length > 0) upstream.write(head);
        socket.pipe(upstream);
        upstream.pipe(socket);
      });
      upstream.on('error', () => socket.destroy());
      socket.on('error', () => upstream.destroy());
    }
  });

  server.listen(PORT, HOST, () => {
    console.log(
      `[TraceGuard SSR] ${isProd ? 'Production' : 'Dev'} server listening on http://${HOST}:${PORT}`
    );
  });
}

startServer();
