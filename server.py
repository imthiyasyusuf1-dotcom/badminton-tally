#!/usr/bin/env python3
"""Shared badminton tally. One room, four players, live push to every screen (SSE + poll fallback)."""
import json, os, threading, queue
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PLAYERS = ["Marcus", "Wilford", "Sidney", "Yusuf"]
DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "scores.json")
lock = threading.Lock()
subs = set()

def load():
    d = {}
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE) as f:
                d = json.load(f)
        except Exception:
            d = {}
    return {p: int(d.get(p, 0)) for p in PLAYERS}

def save(d):
    with open(DATA_FILE, "w") as f:
        json.dump(d, f)

scores = load()
version = 0

def payload():
    return json.dumps({"scores": scores, "v": version})

def broadcast():
    global version
    version += 1
    msg = payload()
    for q in list(subs):
        try:
            q.put_nowait(msg)
        except Exception:
            pass

PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#121413">
<script>if(location.pathname==="/badminton")document.write('<base href="/badminton/">')</script>
<title>Badminton tally</title>
<style>
  :root{--bg:#121413;--raised:#1a1c1b;--step:#222523;--line:rgba(237,238,234,.08);--txt:#edeeea;--sec:#a3a6a1;--mut:#6f726e;--acc:#c8f04f;--red:#e5807a;--ease:cubic-bezier(.2,.7,.2,1)}
  *{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
  html,body{margin:0}
  body{font-family:-apple-system,BlinkMacSystemFont,"SF Pro Text","Segoe UI",Roboto,sans-serif;background:var(--bg);color:var(--txt);min-height:100vh;padding:max(24px,env(safe-area-inset-top)) 16px 40px;-webkit-font-smoothing:antialiased}
  .wrap{max-width:520px;margin:0 auto}
  header{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:0 4px}
  h1{font-size:22px;font-weight:600;margin:0;letter-spacing:-.2px}
  .status{display:flex;align-items:center;gap:8px;color:var(--mut);font-size:13px}
  .dot{width:8px;height:8px;border-radius:4px;background:var(--mut);transition:background-color .2s var(--ease)}
  .dot.on{background:var(--acc)}
  .hint{color:var(--sec);font-size:15px;line-height:1.4;margin:8px 4px 24px}
  .row{background:var(--raised);border:1px solid var(--line);border-radius:16px;padding:16px;margin-bottom:8px;display:grid;grid-template-columns:1fr auto;gap:12px;align-items:center;transition:border-color .2s var(--ease)}
  .row.lead{border-color:rgba(200,240,79,.45)}
  .top{display:flex;align-items:baseline;gap:8px;min-width:0}
  .name{font-size:18px;font-weight:500;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .crown{font-size:12px;font-weight:500;color:var(--acc);visibility:hidden}
  .lead .crown{visibility:visible}
  .num{font-size:32px;font-weight:500;font-variant-numeric:tabular-nums;min-width:44px;text-align:center;transition:color .2s var(--ease)}
  .lead .num{color:var(--acc)}
  .btns{display:flex;gap:8px;align-items:center;justify-content:flex-end}
  button{border:0;cursor:pointer;font-family:inherit;transition:transform .1s var(--ease),background-color .2s var(--ease)}
  button:active{transform:scale(.95)}
  button:focus-visible{outline:2px solid var(--acc);outline-offset:2px}
  button svg{display:block;margin:auto}
  .plus{width:48px;height:48px;border-radius:12px;background:var(--acc);color:#121413}
  .minus{width:40px;height:40px;border-radius:10px;background:var(--step);color:var(--sec);border:1px solid var(--line)}
  .tally{grid-column:1/-1;min-height:28px;display:flex;flex-wrap:wrap;gap:12px 16px;align-items:center;padding-top:12px;border-top:1px solid var(--line)}
  .grp{position:relative;display:flex;gap:6px;height:24px;align-items:stretch}
  .bar{width:3px;border-radius:2px;background:var(--txt)}
  .slash{position:absolute;left:-4px;right:-4px;top:50%;height:3px;margin-top:-2px;border-radius:2px;background:var(--acc);transform:rotate(-24deg)}
  .zero{color:var(--mut);font-size:13px}
  .foot{display:flex;justify-content:space-between;align-items:center;margin-top:16px;padding:0 4px;color:var(--mut);font-size:13px;font-variant-numeric:tabular-nums}
  .reset{background:transparent;color:var(--red);padding:8px 0;font-size:14px;font-weight:500}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>Badminton tally</h1>
    <div class="status"><span class="dot" id="dot"></span><span id="st">Connecting</span></div>
  </header>
  <p class="hint">Tap + after every game you win. Everyone sees it straight away</p>
  <div id="list"></div>
  <div class="foot"><span id="total"></span><button class="reset" id="resetBtn">Reset scores</button></div>
</div>
<script>
const PLAYERS = __PLAYERS__;
let state = {}, lastV = -1, prev = {};
const list = document.getElementById('list');
const rows = {};
function el(tag, cls, text){ const e = document.createElement(tag); if(cls) e.className = cls; if(text !== undefined) e.textContent = text; return e; }
PLAYERS.forEach(n => {
  const row = el('div','row');
  const top = el('div','top'); top.append(el('span','name',n), el('span','crown','Leads'));
  const btns = el('div','btns');
  const minus = el('button','minus'); minus.innerHTML = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round"><path d="M5 12h14"/></svg>'; minus.setAttribute('aria-label','Take a win off '+n); const num = el('span','num','0'); const plus = el('button','plus'); plus.innerHTML = '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M12 5v14M5 12h14"/></svg>'; plus.setAttribute('aria-label','Add a win for '+n);
  minus.onclick = () => change(n,-1); plus.onclick = () => change(n,1);
  btns.append(minus, num, plus);
  row.append(top, btns, el('div','tally'));
  list.appendChild(row); rows[n] = row;
});
function drawTally(box, n){
  box.replaceChildren();
  if(!n){ box.append(el('span','zero','no wins yet')); return; }
  const full = Math.floor(n/5), rem = n%5;
  for(let i=0;i<full;i++){
    const g = el('div','grp'); for(let k=0;k<4;k++) g.append(el('div','bar')); g.append(el('div','slash')); box.append(g);
  }
  if(rem){ const g = el('div','grp'); for(let k=0;k<rem;k++) g.append(el('div','bar')); box.append(g); }
}
function render(s){
  const max = Math.max(0, ...PLAYERS.map(p => s[p]||0));
  let total = 0;
  PLAYERS.forEach(n => {
    const v = s[n]||0; total += v; const row = rows[n];
    if(prev[n] !== v){
      row.querySelector('.num').textContent = v;
      drawTally(row.querySelector('.tally'), v);
      
    }
    row.classList.toggle('lead', max>0 && v===max);
    prev[n] = v;
  });
  document.getElementById('total').textContent = total + (total===1?' game played':' games played');
}
function apply(d){ if(d.v < lastV) return; lastV = d.v; state = d.scores; render(state); }
function live(on){ document.getElementById('dot').classList.toggle('on', on); document.getElementById('st').textContent = on ? 'Live' : 'Reconnecting'; }
async function post(path, body){
  const r = await fetch(path.replace(/^\//,''), {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(body||{})});
  apply(await r.json());
}
function change(name, delta){
  const s = Object.assign({}, state); s[name] = Math.max(0, (s[name]||0) + delta); render(s);
  post('update', {name, delta}).catch(() => {});
}
document.getElementById('resetBtn').onclick = () => { if(confirm('Reset all scores to 0?')) post('reset'); };
async function poll(){ try{ const r = await fetch('scores', {cache:'no-store'}); apply(await r.json()); live(true); }catch(e){ live(false); } }
function connect(){
  try{ const es = new EventSource('events'); es.onmessage = e => { apply(JSON.parse(e.data)); }; }catch(e){}
}
poll(); connect(); setInterval(poll, 1000);
document.addEventListener('visibilitychange', () => { if(!document.hidden) poll(); });
</script>
</body>
</html>"""

class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _send(self, body, ctype, code=200):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):
            html = PAGE.replace("__PLAYERS__", json.dumps(PLAYERS))
            self._send(html.encode(), "text/html; charset=utf-8")
        elif path == "/scores":
            with lock:
                out = payload()
            self._send(out.encode(), "application/json")
        elif path == "/events":
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache, no-transform")
            self.send_header("X-Accel-Buffering", "no")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            q = queue.Queue()
            with lock:
                subs.add(q)
                first = payload()
            try:
                self.wfile.write(f"data: {first}\n\n".encode())
                self.wfile.flush()
                while True:
                    try:
                        msg = q.get(timeout=15)
                        self.wfile.write(f"data: {msg}\n\n".encode())
                    except queue.Empty:
                        self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
            except Exception:
                pass
            finally:
                with lock:
                    subs.discard(q)
            self.close_connection = True
        else:
            self._send(b"not found", "text/plain", 404)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length) if length else b"{}"
        try:
            data = json.loads(raw or b"{}")
        except Exception:
            data = {}
        path = self.path.split("?")[0]
        if path == "/update":
            name = data.get("name")
            try:
                delta = int(data.get("delta", 0))
            except Exception:
                delta = 0
            with lock:
                if name in scores and delta:
                    scores[name] = max(0, scores[name] + delta)
                    save(scores)
                    broadcast()
                out = payload()
            self._send(out.encode(), "application/json")
        elif path == "/reset":
            with lock:
                for p in PLAYERS:
                    scores[p] = 0
                save(scores)
                broadcast()
                out = payload()
            self._send(out.encode(), "application/json")
        else:
            self._send(b"not found", "text/plain", 404)

    def log_message(self, *a):
        pass

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8765))
    ThreadingHTTPServer.daemon_threads = True
    srv = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    print(f"Serving on {port}", flush=True)
    srv.serve_forever()
