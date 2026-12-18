// Real live-session capture for the v6 film conform (#volc, 实时互动).
// Chrome headless + CDP screencast at 1920x1080 (DPR 1), same as the Dec 17 volc take.
// The page's microphone is fed from two pre-synthesized viewer questions so that
// 衢有礼 answers in her own real-time voice, lip-synced, without any clicks on mic/gift.
//
// Usage: NODE_PATH=... node film/li_film/capture_volc_v6.cjs <q1.wav> <q2.wav> [outRoot]
import fs from 'node:fs';
import { spawn, spawnSync } from 'node:child_process';
import { join, resolve } from 'node:path';

const CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const BASE = process.env.QZ_STUDIO_URL || 'http://127.0.0.1:8765';
const Q1 = resolve(process.argv[2] || 'output/li-cut/live/v6/ask-1.wav');
const Q2 = process.argv[3] === '-' ? null : resolve(process.argv[3] || 'output/li-cut/live/v6/ask-2.wav');
const TAIL = Number(process.argv[5] || 24);
const outRoot = resolve(process.argv[4] || fs.mkdtempSync('output/li-cut/live/take-v6-'));
const port = 9700 + Math.floor(Math.random() * 200);
const profile = join('/tmp', `qz-v6-${process.pid}`);
console.log('OUT', outRoot);
fs.mkdirSync(outRoot, { recursive: true });

const chrome = spawn(CHROME, [
  '--headless=new', `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`,
  '--window-size=1920,1080', '--hide-scrollbars', '--force-device-scale-factor=1',
  '--autoplay-policy=no-user-gesture-required', '--use-fake-ui-for-media-stream',
  'about:blank',
], { stdio: 'ignore' });

const sleep = ms => new Promise(r => setTimeout(r, ms));

async function targetUrl() {
  for (let i = 0; i < 80; i++) {
    try {
      const list = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
      const page = list.find(t => t.type === 'page');
      if (page) return page.webSocketDebuggerUrl;
    } catch { /* still starting */ }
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

// ——— microphone feed + virtual cursor, installed before the app boots ———
// Viewer questions as 16 kHz mono int16 PCM (the rate the avatar SDK records at).
const pcmOf = f => {
  const raw = spawnSync('ffmpeg', ['-v', 'error', '-i', f, '-ac', '1', '-ar', '16000', '-f', 's16le', '-'], { maxBuffer: 1 << 28 }).stdout;
  return { b64: raw.toString('base64'), n: raw.length / 2 };
};
const q1 = pcmOf(Q1);
const q2 = Q2 ? pcmOf(Q2) : { b64: '', n: 0 };
const boot = `
(() => {
  const B64 = { q1: ${JSON.stringify(q1)}, q2: ${JSON.stringify(q2)} };
  const setup = (async () => {
    const AC = window.AudioContext || window.webkitAudioContext;
    const ctx = new AC({ sampleRate: 48000 });
    const toBuf = ({ b64, n }) => {
      if (!n) return null;
      const bin = Uint8Array.from(atob(b64), c => c.charCodeAt(0));
      const pcm = new Int16Array(bin.buffer, bin.byteOffset, n);
      const buf = ctx.createBuffer(1, n, 16000);
      buf.getChannelData(0).set(Array.from(pcm, v => v / 32768));
      return buf;
    };
    const bufs = { q1: toBuf(B64.q1), q2: toBuf(B64.q2) };
    const dest = ctx.createMediaStreamDestination();
    const gain = ctx.createGain(); gain.gain.value = 0.85; gain.connect(dest);
    const md = navigator.mediaDevices;
    const orig = md.getUserMedia.bind(md);
    md.getUserMedia = async (c = {}) => (c.audio ? dest.stream : orig(c));
    window.__qzMic = { ready: true, ctx, speak(name) {
      return new Promise(res => {
        const src = ctx.createBufferSource();
        src.buffer = bufs[name]; src.connect(gain);
        src.onended = () => setTimeout(res, 120);
        src.start();
      });
    } };
  })();
  window.__qzMicReady = () => setup;

  const cursor = () => {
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
  };
  document.addEventListener('DOMContentLoaded', cursor);
})();`;
await send('Page.addScriptToEvaluateOnNewDocument', { source: boot });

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
const text = () => evaluate('document.body.innerText');
async function waitText(needle, timeout = 45000) {
  const t0 = Date.now();
  while (Date.now() - t0 < timeout) {
    if ((await text()).includes(needle)) return Date.now();
    await sleep(250);
  }
  return 0;
}

// ——— screencast ———
let writing = Promise.resolve();
let frames = 0;
const dir = join(outRoot, 'volc');
fs.mkdirSync(dir, { recursive: true });
const stamps = [];
const handler = msg => {
  if (msg.method !== 'Page.screencastFrame') return;
  const { data, sessionId, metadata } = msg.params;
  const idx = String(frames++).padStart(6, '0');
  writing = writing.then(() => fs.promises.writeFile(join(dir, `${idx}.jpg`), Buffer.from(data, 'base64')));
  stamps.push({ f: `${idx}.json`, t: metadata.timestamp });
  fs.writeFileSync(join(dir, `${idx}.json`), JSON.stringify({ t: metadata.timestamp }));
  send('Page.screencastFrameAck', { sessionId }).catch(() => {});
};
listeners.push(handler);

const marks = {};
const mark = (k) => { marks[k] = Date.now() / 1000; console.log('[v6]', k, (marks[k] - marks.start).toFixed(2)); };

try {
  await send('Page.navigate', { url: `${BASE}/#volc` });
  await sleep(2500);
  if ((await evaluate('location.hash')) !== '#volc') await evaluate(`location.hash = '#volc'`);
  if (!(await waitText('准备好了就开始直播', 25000))) throw new Error('实时互动页未就绪');
  await evaluate(cursorJs);
  await evaluate('window.__qzMicReady()');
  await sleep(1200);

  const btn = await evaluate(`(() => { const b = [...document.querySelectorAll('button')].find(x => /开始直播/.test(x.innerText)); if (!b) return null; const r = b.getBoundingClientRect(); return { x: r.x + r.width / 2, y: r.y + r.height / 2 }; })()`);
  if (!btn) throw new Error('找不到「开始直播」按钮');

  await send('Page.startScreencast', { format: 'jpeg', quality: 90, maxWidth: 1920, maxHeight: 1080, everyNthFrame: 1 });
  mark('start');
  await sleep(900);
  await moveTo(620, 640, 700);
  await moveTo(btn.x, btn.y, 700);
  await clickAt(btn.x, btn.y);
  mark('clicked');
  if (!(await waitText('直播中', 45000))) throw new Error('会话未能建立');
  mark('live');
  // Park the pointer on the left panel so it never covers the avatar; the
  // conform crops past x=260 anyway.
  await evaluate('__qzMove(120, 1040)');
  if (!(await waitText('直接对衢有礼说话', 20000))) throw new Error('麦克风未开启');
  mark('mic');
  await sleep(2500);
  await evaluate("window.__qzMic.speak('q1')");
  mark('q1');
  // Let her answer question 1 in full, then ask the follow-up (if any).
  await sleep(13000);
  if (Q2) {
    await evaluate("window.__qzMic.speak('q2')");
    mark('q2');
  }
  await sleep(TAIL * 1000);
  mark('stop');
} catch (error) {
  console.error('[v6] 失败：', error.message);
  process.exitCode = 1;
} finally {
  await send('Page.stopScreencast').catch(() => {});
  listeners.splice(listeners.indexOf(handler), 1);
  await writing;
  stamps.sort((a, b) => a.f.localeCompare(b.f));
  fs.writeFileSync(join(dir, 'timestamps.json'), JSON.stringify(stamps));
  fs.writeFileSync(join(outRoot, 'marks.json'), JSON.stringify(marks, null, 1));
  console.log('[v6] frames', frames);
  try { ws.close(); } catch {}
  chrome.kill('SIGTERM');
}
