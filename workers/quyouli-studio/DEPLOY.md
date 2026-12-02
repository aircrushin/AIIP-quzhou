# Deploy the studio UI to Cloudflare

`https://ip.prompt-minder.com/` should keep working when the Windows PC is off. The Vite app is static. A Worker serves that build and, only for `/api` and `/files`, proxies to the existing named tunnel. Generation stays on the PC (`quzhou-ip studio` on `127.0.0.1:8765`, MuseTalk, FFmpeg, local assets). Do not move that pipeline onto Workers.

Leave these DNS names alone: `prompt-minder.com`, `www`, `art`, `materials`, `clerk`, and `email`. Do not add a `wenchuang` hostname.

## How requests flow

| Visitor | What serves it |
| --- | --- |
| `https://ip.prompt-minder.com/` and other UI paths | Worker `quyouli-studio-edge` static assets (`web/dist`) |
| `https://ip.prompt-minder.com/api/*` and `/files/*` | Same Worker, streamed to `https://ip-origin.prompt-minder.com` with an 8s header timeout |
| `https://ip-origin.prompt-minder.com` | Named tunnel `quyouli-studio` (`10cf6d0f-16ee-4966-bbb8-b600ffe58b67`) → `http://127.0.0.1:8765` |
| `http://127.0.0.1:8765` | Unchanged. Python serves the built UI, `/api`, and `/files` on one origin |

When the PC or tunnel is down, the Worker answers `/api` and `/files` with HTTP 503 JSON:

```json
{ "offline": true, "status": "offline", "error": "本机工坊未在线" }
```

The page still renders and shows **本机工坊未在线**. It does not surface Cloudflare error 1033.

`ip-origin` must stay a tunnel hostname with no Worker route. A same-zone Worker `fetch()` then goes to the tunnel origin. A Worker route on that name fails with error 1042. Do not set the `global_fetch_strictly_public` compatibility flag.

The browser keeps using relative `/api` and `/files` URLs, including video range requests. The Worker forwards `Range` and `X-Studio-Token`. No new generate token is added. If `QUZHOU_STUDIO_TOKEN` is already set on the PC, the existing header is passed through.

## 1. Point the tunnel at `ip-origin` without dropping `ip` yet

In Zero Trust → Networks → Tunnels → **quyouli-studio**, add a public hostname and keep the current `ip` hostname until step 3:

- Hostname: `ip-origin.prompt-minder.com`
- Service: HTTP `127.0.0.1:8765`

That creates a proxied CNAME:

`ip-origin` → `10cf6d0f-16ee-4966-bbb8-b600ffe58b67.cfargotunnel.com`

If the tunnel is configured on the PC instead of remotely, use both hostnames, then restart cloudflared:

```yaml
tunnel: 10cf6d0f-16ee-4966-bbb8-b600ffe58b67
ingress:
  - hostname: ip.prompt-minder.com
    service: http://127.0.0.1:8765
  - hostname: ip-origin.prompt-minder.com
    service: http://127.0.0.1:8765
  - service: http_status:404
```

Ingress alone does not publish DNS. Keep the existing `ip` record, then create the proxied record for the new name:

```powershell
cloudflared tunnel route dns quyouli-studio ip-origin.prompt-minder.com
```

That CNAME should be proxied and point at `10cf6d0f-16ee-4966-bbb8-b600ffe58b67.cfargotunnel.com`. If it already exists, confirm those two facts before continuing.

With the PC studio running:

```powershell
curl https://ip-origin.prompt-minder.com/api/health
```

Expect `"status": "ok"`. `https://ip.prompt-minder.com/` still uses the tunnel at this point.

## 2. Build

From this repo, on a machine that can log in to the Cloudflare account that owns `prompt-minder.com`:

```powershell
cd web
pnpm install
pnpm build
cd ..\workers\quyouli-studio
pnpm install
pnpm exec wrangler login
```

## 3. Move `ip` off the tunnel, then deploy

A Worker custom domain cannot be added while `ip.prompt-minder.com` still has a CNAME. There is a short gap between these two actions.

1. Remove only the public hostname `ip.prompt-minder.com` from tunnel `quyouli-studio`. Leave `ip-origin.prompt-minder.com` → `http://127.0.0.1:8765`.
2. In the `prompt-minder.com` DNS zone, delete the `ip` CNAME if removing the hostname did not delete it. Do not edit apex, `www`, `art`, `materials`, `clerk`, or `email`.
3. Confirm there is no Worker route on `ip-origin.prompt-minder.com` or on `*.prompt-minder.com/*`.
4. Deploy:

```powershell
cd workers\quyouli-studio
pnpm run deploy
```

`wrangler.jsonc` attaches the custom domain `ip.prompt-minder.com` and uploads `web/dist`. Later deploys are the same command; it rebuilds the web app first.

## 4. Check

- PC studio and tunnel stopped: open `https://ip.prompt-minder.com/`. The shell loads and says **本机工坊未在线**.
- PC studio and tunnel running: the same URL loads topics, history, preview, and generate. Video URLs stay on `/files/...`.
- `http://127.0.0.1:8765` still serves UI + API together.

`pnpm run dev` in `workers/quyouli-studio` proxies to `http://127.0.0.1:8765` for a local check. Build `web/dist` before that.

## Local studio

`quzhou-ip studio` does not use the Worker. After `pnpm build` in `web/`, it serves `web/dist` itself. `npm`/`pnpm` `dev` in `web/` still proxies `/api` and `/files` to port 8765.
