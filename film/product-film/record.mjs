#!/usr/bin/env node
// 真实录屏：用 Chrome headless + CDP screencast 录下工坊 24h 实时互动数字人直播页。
// 用法：node film/product-film/record.mjs <输出目录> [场景]
// 场景：volc（默认，火山 FlowAct-R1 实时数字人）| studio（六端内容工坊）
import { spawn } from 'node:child_process';
import { mkdirSync, rmSync, writeFileSync, existsSync } from 'node:fs';
import { join, resolve } from 'node:path';

const CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const BASE = process.env.QZ_STUDIO_URL || 'http://127.0.0.1:8765';
const outDir = resolve(process.argv[2] || 'film/product-film/work/rec');
const scenes = (process.argv[3] || 'volc').split(',');
const port = 9333 + Math.floor(Math.random() * 400);

mkdirSync(outDir, { recursive: true });
const profile = join('/tmp', `qz-rec-${process.pid}`);
rmSync(profile, { recursive: true, force: true });

const chrome = spawn(CHROME, [
  '--headless=new', `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`,
  '--window-size=1920,1080', '--hide-scrollbars', '--force-device-scale-factor=1',
  '--autoplay-policy=no-user-gesture-required', '--use-fake-ui-for-media-stream',
  '--use-fake-device-for-media-stream', 'about:blank',
], { stdio: 'ignore' });

const sleep = ms => new Promise(r => setTimeout(r, ms));

async function targetUrl() {
  for (let i = 0; i < 60; i++) {
    try {
      const list = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
      const page = list.find(t => t.type === 'page');
      if (page) return page.webSocketDebuggerUrl;
    } catch { /* chrome still starting */ }
    await sleep(250);
  }
  throw new Error('Chrome CDP 未就绪');
}

const ws = new WebSocket(await targetUrl());
await new Promise((r, j) => { ws.onopen = r; ws.onerror = j; });

let seq = 0;
const pending = new Map();
const listeners = [];
ws.onmessage = ev => {
  const msg = JSON.parse(ev.data);
  if (msg.id && pending.has(msg.id)) {
    const { res, rej } = pending.get(msg.id);
    pending.delete(msg.id);
    msg.error ? rej(new Error(JSON.stringify(msg.error))) : res(msg.result);
  } else if (msg.method) {
    for (const fn of listeners) fn(msg);
  }
};
function send(method, params = {}) {
  const id = ++seq;
  ws.send(JSON.stringify({ id, method, params }));
  return new Promise((res, rej) => pending.set(id, { res, rej }));
}
async function evaluate(expression) {
  const r = await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
  if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || 'eval failed');
  return r.result.value;
}

await send('Page.enable');
await send('Runtime.enable');
await send('Emulation.setDeviceMetricsOverride', { width: 1920, height: 1080, deviceScaleFactor: 1, mobile: false });

// 光标：在页面里画一个虚拟指针，按脚本轨迹移动并显示点击涟漪。
const cursorJs = `
(() => {
  if (window.__qzCursor) return;
  const c = document.createElement('div');
  c.style.cssText = 'position:fixed;z-index:2147483647;left:0;top:0;width:22px;height:22px;pointer-events:none;transition:transform .55s cubic-bezier(.3,.7,.2,1);will-change:transform';
  c.innerHTML = '<svg viewBox="0 0 24 24" width="22" height="22" style="filter:drop-shadow(0 2px 3px rgba(0,0,0,.45))"><path d="M4 2 L4 19 L8.6 14.6 L11.4 21 L14 19.9 L11.3 13.7 L17.5 13.6 Z" fill="#fff" stroke="#111" stroke-width="1.4"/></svg>';
  document.body.appendChild(c);
  window.__qzCursor = c;
  window.__qzMove = (x, y) => { c.style.transform = 'translate(' + (x - 3) + 'px,' + (y - 2) + 'px)'; };
  window.__qzClick = (x, y) => {
    const r = document.createElement('div');
    r.style.cssText = 'position:fixed;z-index:2147483646;left:' + (x - 18) + 'px;top:' + (y - 18) + 'px;width:36px;height:36px;border-radius:50%;border:3px solid rgba(255,201,77,.95);background:rgba(255,201,77,.25);pointer-events:none;animation:qzr .5s ease-out forwards';
    const s = document.createElement('style');
    s.textContent = '@keyframes qzr{to{transform:scale(1.9);opacity:0}}';
    document.head.appendChild(s); document.body.appendChild(r);
    setTimeout(() => r.remove(), 520);
  };
})();`;

async function moveTo(x, y, settle = 700) { await evaluate(`__qzMove(${x},${y})`); await sleep(settle); }
async function clickAt(x, y) {
  await evaluate(`__qzClick(${x},${y})`);
  for (const type of ['mouseMoved', 'mousePressed', 'mouseReleased']) {
    await send('Input.dispatchMouseEvent', { type, x, y, button: 'left', clickCount: 1 });
  }
  await sleep(120);
}
async function center(sel) {
  return evaluate(`(() => { const el = document.querySelector(${JSON.stringify(sel)}); if (!el) return null; const r = el.getBoundingClientRect(); return { x: r.x + r.width / 2, y: r.y + r.height / 2 }; })()`);
}
async function clickSel(sel, settle = 900) {
  const p = await center(sel);
  if (!p) throw new Error(`找不到元素 ${sel}`);
  await moveTo(p.x, p.y, 600);
  await clickAt(p.x, p.y);
  await sleep(settle);
}
const text = () => evaluate('document.body.innerText');
async function waitText(needle, timeout = 40000) {
  const t0 = Date.now();
  while (Date.now() - t0 < timeout) {
    if ((await text()).includes(needle)) return true;
    await sleep(300);
  }
  return false;
}

// —— screencast 录制 ——
let writing = Promise.resolve();
let frames = 0;
async function startRecording(name, quality = 88) {
  const { readFile, writeFile } = await import('node:fs/promises');
  const dir = join(outDir, name);
  mkdirSync(dir, { recursive: true });
  frames = 0;
  const handler = msg => {
    if (msg.method !== 'Page.screencastFrame') return;
    const { data, sessionId, metadata } = msg.params;
    const idx = String(frames++).padStart(6, '0');
    writing = writing.then(() => writeFile(join(dir, `${idx}.jpg`), Buffer.from(data, 'base64')));
    writeFileSync(join(dir, `${idx}.json`), JSON.stringify({ t: metadata.timestamp }));
    send('Page.screencastFrameAck', { sessionId }).catch(() => {});
  };
  listeners.push(handler);
  await send('Page.startScreencast', { format: 'jpeg', quality, maxWidth: 1920, maxHeight: 1080, everyNthFrame: 1 });
  return {
    async stop() {
      await send('Page.stopScreencast');
      listeners.splice(listeners.indexOf(handler), 1);
      await writing;
      const stamps = await Promise.all(
        (await import('node:fs')).readdirSync(dir).filter(f => f.endsWith('.json'))
          .map(async f => ({ f, t: JSON.parse(await readFile(join(dir, f), 'utf8')).t })));
      writeFileSync(join(dir, 'timestamps.json'), JSON.stringify(stamps.sort((a, b) => a.f.localeCompare(b.f))));
      console.log(`[record] ${name}: ${frames} 帧`);
    },
  };
}

async function gotoLive() {
  await send('Page.navigate', { url: `${BASE}/#volc` });
  await sleep(2500);
  if ((await evaluate('location.hash')) !== '#volc') await evaluate(`location.hash = '#volc'`);
  await waitText('准备好了就开始直播', 20000);
  await evaluate(cursorJs);
}

async function recordVolc() {
  await gotoLive();
  await sleep(1500);
  const btn = await evaluate(`(() => { const b = [...document.querySelectorAll('button')].find(x => /开始直播/.test(x.innerText)); if (!b) return null; const r = b.getBoundingClientRect(); return { x: r.x + r.width / 2, y: r.y + r.height / 2 }; })()`);
  if (!btn) throw new Error('找不到「开始直播」按钮');
  const rec = await startRecording('volc');
  await sleep(1200);
  await moveTo(620, 640, 700);
  await moveTo(btn.x, btn.y, 700);
  await clickAt(btn.x, btn.y);
  let live = false;
  const t0 = Date.now();
  while (Date.now() - t0 < 45000) {
    // 状态文案只在侧栏与画面上方出现，这里轮询左侧状态行，命中「直播中」即开始正式录段
    if ((await text()).includes('直播中')) { live = true; break; }
    await sleep(250);
  }
  console.log('[record] 会话已建立：', live, `${((Date.now() - t0) / 1000).toFixed(1)}s`);
  if (!live) { await sleep(2000); await rec.stop(); return live; }
  await sleep(2500);
  // 鼠标沿真实控件走一圈：点赞按钮、麦克风、礼物，展示真实互动
  const rect = (needle) => evaluate(`(() => {
    const els = [...document.querySelectorAll('button, [role=button]')];
    const b = els.find(x => (x.getAttribute('aria-label') || '') .includes(${JSON.stringify(needle)}) || x.innerText.includes(${JSON.stringify(needle)}));
    if (!b) return null; const r = b.getBoundingClientRect(); return { x: r.x + r.width / 2, y: r.y + r.height / 2 };
  })()`);
  for (const name of ['点赞', '麦克风', '礼物']) {
    const p = await rect(name);
    if (!p) continue;
    await moveTo(p.x, p.y, 800);
    await clickAt(p.x, p.y);
    await sleep(name === '麦克风' ? 2200 : 1200);
  }
  await moveTo(btn.x, btn.y + 60, 900);
  await sleep(5000);
  await rec.stop();
  return true;
}

async function recordStudio() {
  await send('Page.navigate', { url: `${BASE}/#create` });
  await sleep(3000);
  await evaluate(cursorJs);
  const rec = await startRecording('studio');
  await sleep(800);
  const card = await evaluate(`(() => { const el = document.querySelector('[data-topic], button'); const r = el?.getBoundingClientRect(); return r ? { x: r.x + r.width/2, y: r.y + r.height/2 } : null; })()`);
  if (card) { await moveTo(card.x, card.y, 900); }
  await sleep(5000);
  await rec.stop();
}

try {
  for (const scene of scenes) {
    if (scene === 'volc') await recordVolc();
    else if (scene === 'studio') await recordStudio();
    else throw new Error(`未知场景 ${scene}`);
  }
} catch (error) {
  console.error('[record] 失败：', error.message);
  process.exitCode = 1;
} finally {
  try { ws.close(); } catch {}
  chrome.kill('SIGTERM');
  // Chrome 退出时仍在写缓存，临时 profile 留给系统清理
}
