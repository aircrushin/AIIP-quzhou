import { STUDIO_OFFLINE_MESSAGE } from "./offline-message.ts";

export const DEFAULT_STUDIO_ORIGIN = "https://ip-origin.prompt-minder.com";
export const CONNECT_TIMEOUT_MS = 8_000;

const ALLOWED_METHODS = new Set(["GET", "HEAD", "POST", "OPTIONS"]);

const FORWARDED_REQUEST_HEADERS = ["accept", "accept-language", "content-type", "range", "x-studio-token"];

const FORWARDED_RESPONSE_HEADERS = [
  "accept-ranges",
  "cache-control",
  "content-disposition",
  "content-length",
  "content-range",
  "content-type",
  "etag",
  "last-modified",
];

export interface AssetFetcher {
  fetch(input: RequestInfo | URL, init?: RequestInit): Promise<Response>;
}

export interface StudioEdgeEnv {
  STUDIO_ORIGIN?: string;
  ASSETS: AssetFetcher;
}

export interface ProxyOptions {
  fetchImpl?: typeof fetch;
  connectTimeoutMs?: number;
}

export function isProxiedPath(pathname: string): boolean {
  if (pathname.includes("\\") || pathHasDotDot(pathname)) return false;
  return pathname === "/api" || pathname.startsWith("/api/") || pathname === "/files" || pathname.startsWith("/files/");
}

export function resolveStudioOrigin(configured: string | undefined, requestHost: string): string | null {
  const raw = (configured || DEFAULT_STUDIO_ORIGIN).trim();
  let url: URL;
  try {
    url = new URL(raw);
  } catch {
    return null;
  }
  if (url.protocol !== "http:" && url.protocol !== "https:") return null;
  if (url.username || url.password || url.search || url.hash) return null;
  if (url.pathname !== "/" && url.pathname !== "") return null;
  if (url.host === requestHost || url.hostname === "ip.prompt-minder.com") return null;
  return url.origin;
}

export function isOriginUnavailable(pathname: string, status: number, contentType: string): boolean {
  if (status === 530 || (status >= 520 && status <= 529)) return true;
  const html = contentType.toLowerCase().includes("text/html");
  if ((status === 502 || status === 503 || status === 504) && html) return true;
  return pathname.startsWith("/api") && html;
}

export function offlineBody(): { offline: true; status: "offline"; error: string } {
  return { offline: true, status: "offline", error: STUDIO_OFFLINE_MESSAGE };
}

export function offlineResponse(): Response {
  return Response.json(offlineBody(), {
    status: 503,
    headers: { "cache-control": "no-store" },
  });
}

export async function handleStudioEdge(
  request: Request,
  env: StudioEdgeEnv,
  options: ProxyOptions = {},
): Promise<Response> {
  const url = new URL(request.url);
  if (!isProxiedPath(url.pathname)) {
    return env.ASSETS.fetch(request);
  }
  return proxyStudioRequest(request, env.STUDIO_ORIGIN, options);
}

export async function proxyStudioRequest(
  request: Request,
  configuredOrigin: string | undefined,
  options: ProxyOptions = {},
): Promise<Response> {
  const url = new URL(request.url);
  const started = Date.now();
  if (!isProxiedPath(url.pathname)) {
    return jsonError("路径不允许", 404);
  }
  if (!ALLOWED_METHODS.has(request.method)) {
    return jsonError("方法不支持", 405, { allow: "GET, HEAD, POST, OPTIONS" });
  }

  const origin = resolveStudioOrigin(configuredOrigin, url.host);
  if (!origin) {
    logProxy("error", { path: url.pathname, outcome: "bad_origin", ms: Date.now() - started });
    return offlineResponse();
  }

  const target = new URL(url.pathname + url.search, origin);
  const controller = new AbortController();
  const timeoutMs = options.connectTimeoutMs ?? CONNECT_TIMEOUT_MS;
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  const fetchImpl = options.fetchImpl ?? fetch;

  try {
    const headers = filterRequestHeaders(request.headers);
    const init: RequestInit & { duplex?: "half" } = {
      method: request.method,
      headers,
      redirect: "manual",
      cache: "no-store",
      signal: controller.signal,
    };
    if (request.method !== "GET" && request.method !== "HEAD" && request.body) {
      init.body = request.body;
      init.duplex = "half";
    }

    const upstream = await fetchImpl(target.toString(), init);
    clearTimeout(timer);

    const contentType = upstream.headers.get("content-type") ?? "";
    if (isRedirect(upstream.status) || isOriginUnavailable(url.pathname, upstream.status, contentType)) {
      await upstream.body?.cancel();
      logProxy("info", {
        path: url.pathname,
        outcome: "offline",
        upstream_status: upstream.status,
        ms: Date.now() - started,
      });
      return offlineResponse();
    }

    const responseHeaders = filterResponseHeaders(upstream.headers);
    logProxy("info", {
      path: url.pathname,
      outcome: "proxied",
      upstream_status: upstream.status,
      ms: Date.now() - started,
    });
    return new Response(request.method === "HEAD" ? null : upstream.body, {
      status: upstream.status,
      statusText: upstream.statusText,
      headers: responseHeaders,
    });
  } catch (error) {
    clearTimeout(timer);
    logProxy("error", {
      path: url.pathname,
      outcome: "offline",
      error: error instanceof Error ? error.name : "Error",
      ms: Date.now() - started,
    });
    return offlineResponse();
  }
}

function filterRequestHeaders(headers: Headers): Headers {
  const next = new Headers();
  for (const name of FORWARDED_REQUEST_HEADERS) {
    const value = headers.get(name);
    if (value) next.set(name, value);
  }
  return next;
}

function filterResponseHeaders(headers: Headers): Headers {
  const next = new Headers();
  for (const name of FORWARDED_RESPONSE_HEADERS) {
    if (name === "cache-control") continue;
    const value = headers.get(name);
    if (value) next.set(name, value);
  }
  next.set("cache-control", "private, no-store");
  return next;
}

function pathHasDotDot(pathname: string): boolean {
  let decoded = pathname;
  try {
    decoded = decodeURIComponent(pathname);
  } catch {
    return true;
  }
  return decoded.split("/").includes("..");
}

function isRedirect(status: number): boolean {
  return status >= 300 && status < 400;
}

function jsonError(error: string, status: number, extraHeaders?: HeadersInit): Response {
  return Response.json(
    { error },
    { status, headers: { "cache-control": "no-store", ...extraHeaders } },
  );
}

function logProxy(level: "info" | "error", fields: Record<string, unknown>): void {
  const line = JSON.stringify({ message: "studio_proxy", ...fields });
  if (level === "error") console.error(line);
  else console.log(line);
}
