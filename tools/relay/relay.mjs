#!/usr/bin/env node
// 远程 QQ 授权中转：headless Chrome 打开乐跑(QQ 互联 appid 1105660458)的移动授权页，
// 把画面推给客户浏览器、把点击/输入转发回来；授权完成时捕获 auth://tauth.qq.com/#access_token=...
// 并自动调用 client/qq_web_login.py 换成该账号的乐跑 token。
//
// 用法： node relay.mjs --port 8899 [--account 客户A] [--nick 张三] [--chrome /path/to/Chrome]
import http from 'node:http';
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

import { createRequire } from 'node:module';
const require = createRequire(import.meta.url);
const PW = process.env.PW_MODULE || '/opt/homebrew/lib/node_modules/playwright';
const { chromium } = require(PW);

const argv = process.argv.slice(2);
const arg = (k, d) => { const i = argv.indexOf('--' + k); return i >= 0 ? argv[i + 1] : d; };
const PORT = Number(arg('port', '8899'));
const ACCOUNT = arg('account', 'qqweb');
const NICK = arg('nick', '');
const CHROME = arg('chrome', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome');
const VW = 393, VH = 852;
const APPID = '1105660458';
const AUTHZ = `https://graph.qq.com/oauth2.0/m_authorize?response_type=token&client_id=${APPID}`
  + `&display=mobile&scope=get_user_info&redirect_uri=auth%3A%2F%2Ftauth.qq.com%2F`;
const HERE = path.dirname(fileURLToPath(import.meta.url));
const LOGIN_PY = path.resolve(HERE, '../../client/qq_web_login.py');

const st = { token: null, openid: null, login: null, busy: false, note: '等待登录…' };

console.log('[relay] launching chrome…');
const browser = await chromium.launch({ headless: true, executablePath: CHROME });
const ctx = await browser.newContext({
  viewport: { width: VW, height: VH }, deviceScaleFactor: 2, isMobile: true, hasTouch: true,
  userAgent: 'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36',
});
const page = await ctx.newPage();
const cdp = await ctx.newCDPSession(page);
await cdp.send('Page.enable');
cdp.on('Page.frameRequestedNavigation', (e) => { try { onUrl(e.url); } catch (_) {} });
page.on('request', (r) => onUrl(r.url()));

async function onUrl(u) {
  if (!u || st.token || st.busy) return;
  if (!u.startsWith('auth://tauth.qq.com')) return;
  const q = u.split('#')[1] || u.split('?')[1] || '';
  const p = new URLSearchParams(q);
  const token = p.get('access_token');
  if (!token) return;
  st.busy = true; st.token = token; st.note = '已拿到 access_token，正在换乐跑 token…';
  let openid = p.get('openid');
  if (!openid) {
    try {
      const r = await fetch('https://graph.qq.com/oauth2.0/me?access_token=' + encodeURIComponent(token));
      const txt = await r.text();
      const m = txt.match(/"openid"\s*:\s*"([^"]+)"/);
      if (m) openid = m[1];
    } catch (e) { /* 留给 python 报错 */ }
  }
  st.openid = openid;
  const args = [LOGIN_PY, '--access-token', token, '--openid', openid || '', '--account', ACCOUNT];
  if (NICK) args.push('--nick', NICK);
  const py = spawn('python3', args, { cwd: path.dirname(LOGIN_PY) });
  let out = '', err = '';
  py.stdout.on('data', (d) => (out += d));
  py.stderr.on('data', (d) => (err += d));
  py.on('close', () => {
    st.busy = false;
    try { st.login = JSON.parse(out.trim().split('\n').pop()); }
    catch (_) { st.login = { ok: false, raw: out.trim(), err: err.trim().slice(-400) }; }
    st.note = st.login?.ok ? '✅ 换 token 成功：已写入 accounts/' + ACCOUNT + '.json' : '❌ 换 token 失败，见下方';
  });
}

await page.goto(AUTHZ, { waitUntil: 'domcontentloaded', timeout: 30000 }).catch((e) => { st.note = '打开授权页失败: ' + e.message; });

let shot = null, shotAt = 0;
async function jpeg() {
  const now = Date.now();
  if (shot && now - shotAt < 500) return shot;
  shot = await page.screenshot({ type: 'jpeg', quality: 62, animations: 'disabled' }).catch(() => shot);
  shotAt = now;
  return shot;
}

const HTML = `<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>乐跑 QQ 登录（远程）</title>
<style>
 body{margin:0;font:14px/1.5 system-ui,-apple-system,"PingFang SC",sans-serif;background:#111;color:#eee}
 header{padding:8px 12px;background:#1b1b1b;position:sticky;top:0;z-index:5}
 #st{color:#8fd}
 #wrap{position:relative;max-width:393px;margin:0 auto}
 #v{width:100%;display:block;touch-action:manipulation}
 .bar{position:fixed;left:0;right:0;bottom:0;background:#1b1b1b;padding:8px;display:flex;gap:6px;flex-wrap:wrap}
 input,button{font-size:16px;padding:8px 10px;border-radius:8px;border:1px solid #444;background:#222;color:#eee}
 #t{flex:1;min-width:120px}
 #out{white-space:pre-wrap;word-break:break-all;padding:8px 12px;font-size:12px;color:#bbb}
</style>
<header><b>步道乐跑 · QQ 登录</b><div id=st>…</div></header>
<div id=wrap><img id=v src="/shot.jpg" alt="screen"></div>
<div id=out></div>
<div class=bar>
 <input id=t placeholder="在这里输入QQ号/密码，回车提交" autocomplete=off>
 <button onclick="send()">输入</button>
 <button onclick="key('Enter')">回车</button>
 <button onclick="key('Backspace')">退格</button>
 <button onclick="key('Tab')">Tab</button>
 <button onclick="clr()">清空栏</button>
</div>
<script>
const v=document.getElementById('v'), out=document.getElementById('out'), st=document.getElementById('st');
let last='';
setInterval(()=>{const i=new Image();i.onload=()=>{v.src=i.src;};i.src='/shot.jpg?t='+Date.now();},700);
async function poll(){try{const r=await (await fetch('/state')).json();st.textContent=r.note||'';
 if(r.login){out.textContent=JSON.stringify(r.login,null,1);}}catch(e){st.textContent='连接断开';}}
setInterval(poll,1200);poll();
v.addEventListener('click',async ev=>{
 const b=v.getBoundingClientRect(), x=(ev.clientX-b.left)/b.width*${VW}, y=(ev.clientY-b.top)/b.height*${VH};
 await fetch('/tap',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({x,y})});
});
async function key(k){await fetch('/key',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({k})});}
async function send(){
 const el=document.getElementById('t'), val=el.value;
 if(!val) return;
 if(val.startsWith(last)){ await fetch('/text',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({t:val.slice(last.length)})}); }
 else { await key('Control+a'); await fetch('/text',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({t:val})}); }
 last=val;
}
async function clr(){last='';document.getElementById('t').value='';await key('Control+a');await key('Backspace');}
</script>`;

const readJson = (req) => new Promise((res) => { let b = ''; req.on('data', (d) => (b += d)); req.on('end', () => { try { res(JSON.parse(b || '{}')); } catch { res({}); } }); });

http.createServer(async (req, res) => {
  const u = new URL(req.url, 'http://x');
  if (u.pathname === '/' ) { res.writeHead(200, { 'content-type': 'text/html; charset=utf-8' }); return res.end(HTML); }
  if (u.pathname === '/shot.jpg') {
    const buf = await jpeg();
    if (!buf) { res.writeHead(503); return res.end(); }
    res.writeHead(200, { 'content-type': 'image/jpeg', 'cache-control': 'no-store' }); return res.end(buf);
  }
  if (u.pathname === '/state') { res.writeHead(200, { 'content-type': 'application/json' }); return res.end(JSON.stringify(st)); }
  if (u.pathname === '/tap') {
    const { x, y } = await readJson(req);
    await page.mouse.click(x, y); res.writeHead(200); return res.end('ok');
  }
  if (u.pathname === '/key') {
    const { k } = await readJson(req);
    await page.keyboard.press(k); res.writeHead(200); return res.end('ok');
  }
  if (u.pathname === '/text') {
    const { t } = await readJson(req);
    await page.keyboard.insertText(String(t || '')); res.writeHead(200); return res.end('ok');
  }
  res.writeHead(404); res.end();
}).listen(PORT, '0.0.0.0', () => {
  console.log('[relay] http://127.0.0.1:' + PORT + '  (account=' + ACCOUNT + ', appid=' + APPID + ')');
});
