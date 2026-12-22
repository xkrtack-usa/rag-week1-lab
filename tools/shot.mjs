import { spawn } from 'node:child_process';
import fs from 'node:fs';

const CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const url = process.argv[2];
const outPrefix = process.argv[3];
const widths = process.argv.slice(4).map(Number);
const PORT = Number(process.env.CDP_PORT || 9334);
const WAIT = Number(process.env.WAIT_MS || 2500);
const VIEW_H = Number(process.env.VIEW_H || 900);
const PROFILE = process.env.CHROME_PROFILE || '/tmp/chrome-shot-profile';

const chrome = spawn(CHROME, [
  '--headless=new',
  `--remote-debugging-port=${PORT}`,
  `--user-data-dir=${PROFILE}`,
  '--no-first-run',
  '--no-default-browser-check',
  '--hide-scrollbars',
  '--disable-gpu',
  'about:blank',
], { stdio: 'ignore' });

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function getWs() {
  for (let i = 0; i < 60; i++) {
    try {
      const res = await fetch(`http://127.0.0.1:${PORT}/json/list`);
      const list = await res.json();
      const page = list.find((t) => t.type === 'page');
      if (page) return page.webSocketDebuggerUrl;
    } catch {}
    await sleep(250);
  }
  throw new Error('chrome devtools not ready');
}

const ws = new WebSocket(await getWs());
await new Promise((r) => ws.addEventListener('open', r, { once: true }));

let seq = 0;
const pending = new Map();
const events = [];
ws.addEventListener('message', (ev) => {
  const msg = JSON.parse(ev.data);
  if (msg.id && pending.has(msg.id)) {
    const { resolve, reject } = pending.get(msg.id);
    pending.delete(msg.id);
    if (msg.error) reject(new Error(JSON.stringify(msg.error)));
    else resolve(msg.result);
  } else if (msg.method) {
    events.push(msg);
  }
});

function send(method, params = {}) {
  const id = ++seq;
  ws.send(JSON.stringify({ id, method, params }));
  return new Promise((resolve, reject) => pending.set(id, { resolve, reject }));
}

await send('Page.enable');
await send('Runtime.enable');
await send('Log.enable');

const report = {};
for (const width of widths) {
  const mobile = width < 700;
  await send('Emulation.setDeviceMetricsOverride', {
    width, height: VIEW_H, deviceScaleFactor: 1, mobile,
  });
  await send('Page.navigate', { url });
  await sleep(WAIT);

  const metrics = await send('Runtime.evaluate', {
    returnByValue: true,
    expression: `(() => {
      document.querySelectorAll('.rv').forEach(e => e.classList.add('in'));
      const de = document.documentElement;
      const bad = [];
      document.querySelectorAll('main *').forEach(el => {
        const r = el.getBoundingClientRect();
        if (r.width === 0 && r.height === 0) return;
        const cs = getComputedStyle(el);
        const scrollable = ['auto','scroll'].includes(cs.overflowX);
        if (!scrollable && (r.right > window.innerWidth + 1 || r.left < -1)) {
          bad.push(el.tagName + '.' + String(el.className).slice(0,40) + ' L' + Math.round(r.left) + ' R' + Math.round(r.right));
        }
      });
      return {
        innerWidth: window.innerWidth,
        docScrollWidth: de.scrollWidth,
        scrollHeight: de.scrollHeight,
        overflowCount: bad.length,
        overflow: bad.slice(0, 15),
        fonts: [...new Set([...document.fonts].filter(f => f.status === 'loaded').map(f => f.family))],
      };
    })()`,
  });

  if (process.env.PRE_JS) {
    await send('Runtime.evaluate', { expression: process.env.PRE_JS });
    await sleep(400);
  }

  const layout = await send('Page.getLayoutMetrics');
  const size = layout.cssContentSize || layout.contentSize;
  const shot = await send('Page.captureScreenshot', {
    format: 'png',
    captureBeyondViewport: true,
    clip: { x: 0, y: 0, width: size.width, height: size.height, scale: 1 },
  });
  const file = `${outPrefix}-${width}.png`;
  fs.writeFileSync(file, Buffer.from(shot.data, 'base64'));
  report[width] = { file, ...metrics.result.value, height: size.height };
}

const errors = events.filter(
  (e) => e.method === 'Runtime.exceptionThrown' || (e.method === 'Log.entryAdded' && e.params.entry.level === 'error')
).map((e) => JSON.stringify(e.params).slice(0, 300));

console.log(JSON.stringify({ report, errors }, null, 2));
ws.close();
chrome.kill();
process.exit(0);
