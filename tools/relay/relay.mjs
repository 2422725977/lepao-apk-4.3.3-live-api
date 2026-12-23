#!/usr/bin/env node
// 客户自助授权：给每个客户发一条链接，他自己在手机/电脑上输 QQ 号密码（或扫码）并同意，
// 我们在 Mac 上的隔离浏览器里接住 token，直接换出他这个 QQ 的乐跑 token。
// 客户不需要装乐跑、不用把密码给我们、也不用我们远程控制他的手机。
//
// 用法： node relay.mjs --port 8899 [--public http://<内网IP>:8899]
//   1) 打开 /            建一条客户授权链接（填客户名 → 出链接）
//   2) 把 /s/<id> 发给客户
//   3) 客户授权完，页面显示 ok，token 落 ~/.lepao/accounts/<客户名>.json
import http from 'node:http';
import { spawn } from 'node:child_process';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import crypto from 'node:crypto';
import path from 'node:path';

const require = createRequire(import.meta.url);
const { chromium } = require(process.env.PW_MODULE || '/opt/homebrew/lib/node_modules/playwright');
const argv = process.argv.slice(2);
const arg = (k, d) => { const i = argv.indexOf('--' + k); return i >= 0 ? argv[i + 1] : d; };
const PORT = Number(arg('port', '8899'));
const PUBLIC = arg('public', 'http://127.0.0.1:' + PORT);
const CHROME = arg('chrome', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome');
const VW = 393, VH = 852;
const APPID = '1105660458';
const AUTHZ = `https://graph.qq.com/oauth2.0/m_authorize?response_type=token&client_id=${APPID}`
  + `&display=mobile&scope=get_user_info&redirect_uri=auth%3A%2F%2Ftauth.qq.com%2F`;
const HERE = path.dirname(fileURLToPath(import.meta.url));
const LOGIN_PY = path.resolve(HERE, '../../client/qq_web_login.py');

const fs = await import('node:fs');
const browser = await chromium.launch({ headless: true, ...(fs.existsSync(CHROME) ? { executablePath: CHROME } : {}) });
const sessions = new Map();   // id -> {id,name,page,cdp,shot,shotAt,token,openid,login,busy,note,created}

const safeName = (n) => String(n || '').replace(/[^0-9A-Za-z_\u4e00-\u9fa5-]/g, '_').slice(0, 40) || ('client-' + crypto.randomBytes(3).toString('hex'));
async function newSession(rawName) {
  const name = safeName(rawName);
  const id = crypto.randomBytes(6).toString('hex');
  const ctx = await browser.newContext({
    viewport: { width: VW, height: VH }, deviceScaleFactor: 2, isMobile: true, hasTouch: true,
    userAgent: 'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36',
  });
  const page = await ctx.newPage();
  const cdp = await ctx.newCDPSession(page);
  await cdp.send('Page.enable');
  const s = { id, name: name || ('client-' + id), page, cdp, shot: null, shotAt: 0,
              token: null, openid: null, login: null, busy: false, note: '等待客户登录…', created: Date.now() };
  sessions.set(id, s);
  cdp.on('Page.frameRequestedNavigation', (e) => onUrl(s, e.url));
  page.on('request', (r) => onUrl(s, r.url()));
  await page.goto(AUTHZ, { waitUntil: 'domcontentloaded', timeout: 30000 }).catch((e) => { s.note = '打开授权页失败: ' + e.message; });
  return s;
}

async function onUrl(s, u) {
  if (!u || s.token || s.busy || !u.startsWith('auth://tauth.qq.com')) return;
  const p = new URLSearchParams(u.split('#')[1] || u.split('?')[1] || '');
  const token = p.get('access_token');
  if (!token) return;
  s.busy = true; s.token = token; s.note = '已拿到 access_token，正在换乐跑 token…';
  let openid = p.get('openid');
  if (!openid) {
    try {
      const r = await fetch('https://graph.qq.com/oauth2.0/me?access_token=' + encodeURIComponent(token));
      const m = (await r.text()).match(/"openid"\s*:\s*"([^"]+)"/);
      if (m) openid = m[1];
    } catch (_) {}
  }
  s.openid = openid;
  const py = spawn('python3', [LOGIN_PY, '--access-token', token, '--openid', openid || '', '--account', s.name]);
  let out = '', err = '';
  py.stdout.on('data', (d) => (out += d)); py.stderr.on('data', (d) => (err += d));
  py.on('close', () => {
    s.busy = false;
    try { s.login = JSON.parse(out.trim().split('\n').pop()); }
    catch (_) { s.login = { ok: false, raw: out.trim(), err: err.trim().slice(-400) }; }
    s.note = s.login?.ok ? `✅ ${s.name} 换 token 成功` : '❌ 换 token 失败，见下方输出';
    console.log('[relay]', s.name, s.note);
  });
}

async function jpeg(s) {
  const now = Date.now();
  if (s.shot && now - s.shotAt < 500) return s.shot;
  s.shot = await s.page.screenshot({ type: 'jpeg', quality: 62, animations: 'disabled' }).catch(() => s.shot);
  s.shotAt = now;
  return s.shot;
}

const pageHtml = (id) => `<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>乐跑 QQ 授权</title>
<style>
 body{margin:0;font:14px/1.5 system-ui,-apple-system,"PingFang SC",sans-serif;background:#111;color:#eee}
 header{padding:8px 12px;background:#1b1b1b;position:sticky;top:0;z-index:5}
 #st{color:#8fd}
 #wrap{position:relative;max-width:393px;margin:0 auto}
 #v{width:100%;display:block}
 #out{white-space:pre-wrap;word-break:break-all;padding:8px 12px;font-size:12px;color:#bbb}
 .bar{position:fixed;left:0;right:0;bottom:0;background:#1b1b1b;padding:8px;display:flex;gap:6px;flex-wrap:wrap}
 input,button{font-size:16px;padding:8px 10px;border-radius:8px;border:1px solid #444;background:#222;color:#eee}
 #t{flex:1;min-width:120px}
</style>
<header><b>步道乐跑 · QQ 授权</b><div id=st>加载中…</div></header>
<div id=wrap><img id=v alt="screen"></div>
<div id=out></div>
<div class=bar>
 <input id=t placeholder="输入QQ号/密码后点「输入」" autocomplete=off>
 <button onclick="send()">输入</button><button onclick="key('Enter')">回车</button>
 <button onclick="key('Backspace')">退格</button><button onclick="key('Tab')">Tab</button>
 <button onclick="clr()">清空栏</button>
</div>
<script>
const ID='${id}', v=document.getElementById('v'), st=document.getElementById('st'), out=document.getElementById('out');
let last='', tick=Date.now();
setInterval(()=>{v.src='/s/'+ID+'/shot.jpg?t='+(tick=Date.now());},700);
async function poll(){try{const r=await (await fetch('/s/'+ID+'/state')).json();
 st.textContent=r.note||''; if(r.login) out.textContent=JSON.stringify(r.login,null,1);}catch(e){st.textContent='连接断开';}}
setInterval(poll,1200);poll();
v.addEventListener('click',ev=>{const b=v.getBoundingClientRect();
 post('tap',{x:(ev.clientX-b.left)/b.width*${VW},y:(ev.clientY-b.top)/b.height*${VH}});});
function post(p,b){return fetch('/s/'+ID+'/'+p,{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(b)});}
function key(k){return post('key',{k});}
async function send(){const el=document.getElementById('t'),val=el.value;if(!val)return;
 if(val.startsWith(last)) await post('text',{t:val.slice(last.length)});
 else {await key('Control+a');await post('text',{t:val});}
 last=val;}
async function clr(){last='';document.getElementById('t').value='';await key('Control+a');await key('Backspace');}
</script>`;

const indexHtml = () => `<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>建一条客户授权链接</title>
<style>body{font:15px/1.7 system-ui,"PingFang SC",sans-serif;max-width:720px;margin:40px auto;padding:0 16px}
input,button{font-size:15px;padding:8px 10px;border-radius:8px;border:1px solid #bbb}
li{margin:6px 0}code{background:#f3f3f3;padding:2px 6px;border-radius:4px}</style>
<h2>乐跑 QQ 授权 · 建链接</h2>
<form method=get action=/new><input name=name placeholder="客户名（会用作账号文件名）" required>
<button>生成授权链接</button></form>
<p>已是：${[...sessions.values()].map(s=>`<li><code>${s.name}</code> — <a href="/s/${s.id}">/s/${s.id}</a> — ${s.note}${s.login?.ok?' ✅':''}</li>`).join('')||'<li>暂无</li>'}</ul>`;

const readJson = (req) => new Promise((res) => { let b = ''; req.on('data', (d) => (b += d)); req.on('end', () => { try { res(JSON.parse(b || '{}')); } catch { res({}); } }); });

http.createServer(async (req, res) => {
  const u = new URL(req.url, 'http://x');
  const m = u.pathname.match(/^\/s\/([0-9a-f]+)(\/.*)?$/);
  if (u.pathname === '/') { res.writeHead(200, { 'content-type': 'text/html; charset=utf-8' }); return res.end(indexHtml()); }
  if (u.pathname === '/new') {
    const s = await newSession(u.searchParams.get('name'));
    res.writeHead(302, { location: '/s/' + s.id }); return res.end();
  }
  if (m) {
    const s = sessions.get(m[1]); const sub = m[2] || '/';
    if (!s) { res.writeHead(404); return res.end('session gone'); }
    if (sub === '/') { res.writeHead(200, { 'content-type': 'text/html; charset=utf-8' }); return res.end(pageHtml(s.id)); }
    if (sub === '/shot.jpg') { const b = await jpeg(s); res.writeHead(b ? 200 : 503, { 'content-type': 'image/jpeg', 'cache-control': 'no-store' }); return res.end(b || ''); }
    if (sub === '/state') { res.writeHead(200, { 'content-type': 'application/json' });
      return res.end(JSON.stringify({ note: s.note, login: s.login })); }
    if (sub === '/tap') { const { x, y } = await readJson(req); await s.page.mouse.click(x, y); res.writeHead(200); return res.end('ok'); }
    if (sub === '/key') { const { k } = await readJson(req); await s.page.keyboard.press(k); res.writeHead(200); return res.end('ok'); }
    if (sub === '/text') { const { t } = await readJson(req); await s.page.keyboard.insertText(String(t || '')); res.writeHead(200); return res.end('ok'); }
  }
  res.writeHead(404); res.end();
}).listen(PORT, '0.0.0.0', () => console.log('[relay] ' + PUBLIC + '  (每客户一条 /s/<id>，token → ~/.lepao/accounts/<name>.json)'));
