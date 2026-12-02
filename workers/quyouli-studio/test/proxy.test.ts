import assert from "node:assert/strict";
import { createServer, type IncomingMessage, type ServerResponse } from "node:http";
import { once } from "node:events";
import type { AddressInfo, Socket } from "node:net";
import test from "node:test";
import { STUDIO_OFFLINE_MESSAGE } from "../../../web/src/lib/studio-status.ts";
import { STUDIO_OFFLINE_MESSAGE as WORKER_OFFLINE_MESSAGE } from "../src/offline-message.ts";
import {
  handleStudioEdge,
  isOriginUnavailable,
  isProxiedPath,
  offlineBody,
  resolveStudioOrigin,
  type StudioEdgeEnv,
} from "../src/proxy.ts";

test("offline copy matches the frontend", () => {
  assert.equal(WORKER_OFFLINE_MESSAGE, STUDIO_OFFLINE_MESSAGE);
  assert.equal(offlineBody().error, STUDIO_OFFLINE_MESSAGE);
  assert.equal(offlineBody().offline, true);
});

test("origin resolution stays on the tunnel host", () => {
  assert.equal(
    resolveStudioOrigin(undefined, "ip.prompt-minder.com"),
    "https://ip-origin.prompt-minder.com",
  );
  assert.equal(resolveStudioOrigin("http://127.0.0.1:8765", "127.0.0.1:8787"), "http://127.0.0.1:8765");
  assert.equal(resolveStudioOrigin("https://ip.prompt-minder.com", "workers.dev"), null);
  assert.equal(resolveStudioOrigin("https://ip-origin.prompt-minder.com/api", "ip.prompt-minder.com"), null);
  assert.equal(resolveStudioOrigin("https://user:pass@ip-origin.prompt-minder.com", "ip.prompt-minder.com"), null);
});

test("only api and files are proxied", () => {
  assert.equal(isProxiedPath("/api/health"), true);
  assert.equal(isProxiedPath("/files/output/demo.mp4"), true);
  assert.equal(isProxiedPath("/"), false);
  assert.equal(isProxiedPath("/assets/index.js"), false);
  assert.equal(isProxiedPath("/api/../../etc/passwd"), false);
  assert.equal(isProxiedPath("/files/%2e%2e/secrets"), false);
});

test("cloudflare tunnel errors become offline", () => {
  assert.equal(isOriginUnavailable("/api/health", 530, "text/html"), true);
  assert.equal(isOriginUnavailable("/files/a.mp4", 502, "text/html; charset=utf-8"), true);
  assert.equal(isOriginUnavailable("/api/overview", 200, "text/html"), true);
  assert.equal(isOriginUnavailable("/api/overview", 200, "application/json"), false);
  assert.equal(isOriginUnavailable("/api/jobs/missing", 404, "application/json"), false);
  assert.equal(isOriginUnavailable("/files/a.mp4", 206, "video/mp4"), false);
});

test("static assets are served when the studio path is not used", async () => {
  let assetCalls = 0;
  const env: StudioEdgeEnv = {
    STUDIO_ORIGIN: "http://127.0.0.1:9",
    ASSETS: {
      fetch: async (input) => {
        assetCalls += 1;
        const url = typeof input === "string" ? input : input instanceof URL ? input.toString() : input.url;
        return new Response(`asset ${url}`, { headers: { "content-type": "text/html; charset=utf-8" } });
      },
    },
  };
  const response = await handleStudioEdge(new Request("https://ip.prompt-minder.com/"), env);
  assert.equal(response.status, 200);
  assert.match(await response.text(), /asset https:\/\/ip\.prompt-minder\.com\//);
  assert.equal(assetCalls, 1);
});

test("api and files proxy to the studio and preserve range plus token", async () => {
  const seen: Array<{ method: string; url: string; headers: IncomingMessage["headers"]; body: string }> = [];
  const origin = await listen((req, res) => {
    const chunks: Buffer[] = [];
    req.on("data", (chunk: Buffer) => chunks.push(chunk));
    req.on("end", () => {
      const body = Buffer.concat(chunks).toString("utf8");
      seen.push({ method: req.method ?? "", url: req.url ?? "", headers: req.headers, body });
      if (req.url === "/api/health") {
        res.writeHead(200, { "content-type": "application/json" });
        res.end(JSON.stringify({ status: "ok", active_jobs: 0 }));
        return;
      }
      if (req.url === "/api/generate") {
        res.writeHead(202, { "content-type": "application/json" });
        res.end(JSON.stringify({ job_id: "job-1", status: "running" }));
        return;
      }
      if (req.url?.startsWith("/files/demo.mp4")) {
        const payload = Buffer.from("0123456789abcdef");
        res.writeHead(206, {
          "content-type": "video/mp4",
          "content-range": "bytes 0-15/16",
          "content-length": String(payload.length),
          "accept-ranges": "bytes",
        });
        res.end(payload);
        return;
      }
      res.writeHead(404, { "content-type": "application/json" });
      res.end(JSON.stringify({ error: "nope" }));
    });
  });

  try {
    const env = edgeEnv(origin);
    const health = await handleStudioEdge(new Request(`${origin.publicUrl}/api/health`), env);
    assert.equal(health.status, 200);
    assert.deepEqual(await health.json(), { status: "ok", active_jobs: 0 });
    assert.equal(health.headers.get("cache-control"), "private, no-store");

    const generate = await handleStudioEdge(
      new Request(`${origin.publicUrl}/api/generate`, {
        method: "POST",
        headers: {
          "content-type": "application/json",
          "x-studio-token": "secret-token",
          cookie: "session=nope",
        },
        body: JSON.stringify({ topic_id: "ancient_city_night" }),
      }),
      env,
    );
    assert.equal(generate.status, 202);
    assert.equal(seen.at(-1)?.headers["x-studio-token"], "secret-token");
    assert.equal(seen.at(-1)?.headers.cookie, undefined);
    assert.equal(seen.at(-1)?.body, JSON.stringify({ topic_id: "ancient_city_night" }));

    const file = await handleStudioEdge(
      new Request(`${origin.publicUrl}/files/demo.mp4`, { headers: { range: "bytes=0-15" } }),
      env,
    );
    assert.equal(file.status, 206);
    assert.equal(file.headers.get("content-range"), "bytes 0-15/16");
    assert.equal(file.headers.get("content-type"), "video/mp4");
    assert.equal(Buffer.from(await file.arrayBuffer()).toString("utf8"), "0123456789abcdef");
    assert.equal(seen.at(-1)?.headers.range, "bytes=0-15");
  } finally {
    await origin.close();
  }
});

test("a down tunnel returns offline json instead of a cloudflare error page", async () => {
  const origin = await listen((_req, res) => {
    res.writeHead(530, { "content-type": "text/html; charset=UTF-8" });
    res.end("<html>Error 1033 Ray ID</html>");
  });
  try {
    const response = await handleStudioEdge(new Request(`${origin.publicUrl}/api/overview`), edgeEnv(origin));
    assert.equal(response.status, 503);
    assert.equal(response.headers.get("content-type")?.includes("application/json"), true);
    const body = await response.json();
    assert.deepEqual(body, offlineBody());
    assert.equal(JSON.stringify(body).includes("1033"), false);
  } finally {
    await origin.close();
  }
});

test("a refused studio port returns offline json quickly", async () => {
  const closed = await closedPort();
  const response = await handleStudioEdge(new Request("https://ip.prompt-minder.com/api/health"), {
    STUDIO_ORIGIN: `http://127.0.0.1:${closed}`,
    ASSETS: { fetch: async () => new Response("unused") },
  });
  assert.equal(response.status, 503);
  assert.deepEqual(await response.json(), offlineBody());
});

test("a hung studio is cut off at the connect timeout", async () => {
  const origin = await listen(() => {
    // Accept the socket and never write a response.
  });
  try {
    const started = Date.now();
    const response = await handleStudioEdge(new Request(`${origin.publicUrl}/api/health`), edgeEnv(origin), {
      connectTimeoutMs: 200,
    });
    assert.equal(response.status, 503);
    assert.deepEqual(await response.json(), offlineBody());
    assert.ok(Date.now() - started < 2_000);
  } finally {
    await origin.close();
  }
});

function edgeEnv(origin: { origin: string }): StudioEdgeEnv {
  return {
    STUDIO_ORIGIN: origin.origin,
    ASSETS: {
      fetch: async () => {
        throw new Error("assets should not be fetched for /api or /files");
      },
    },
  };
}

async function listen(
  handler: (req: IncomingMessage, res: ServerResponse) => void,
): Promise<{ origin: string; publicUrl: string; close: () => Promise<void> }> {
  const server = createServer(handler);
  const sockets = new Set<Socket>();
  server.on("connection", (socket) => {
    sockets.add(socket);
    socket.on("close", () => sockets.delete(socket));
  });
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  const address = server.address() as AddressInfo;
  const origin = `http://127.0.0.1:${address.port}`;
  return {
    origin,
    publicUrl: "https://ip.prompt-minder.com",
    close: () =>
      new Promise((resolve, reject) => {
        for (const socket of sockets) socket.destroy();
        server.close((error) => (error ? reject(error) : resolve()));
      }),
  };
}

async function closedPort(): Promise<number> {
  const server = createServer();
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  const { port } = server.address() as AddressInfo;
  await new Promise<void>((resolve, reject) => {
    server.close((error) => (error ? reject(error) : resolve()));
  });
  return port;
}
