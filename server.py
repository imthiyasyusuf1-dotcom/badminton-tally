#!/usr/bin/env python3
"""Shared badminton tally. One room, four players, live push to every screen (SSE + poll fallback)."""
import json, os, threading, queue
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PLAYERS = ["Matty", "Wilford", "Sidney", "Marcus"]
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
<meta name="theme-color" content="#0b1220">
<script>if(location.pathname==="/badminton")document.write('<base href="/badminton/">')</script>
<title>Badminton Tally</title>
<style>
  :root{--bg:#0b1220;--card:#131c2e;--line:#22304a;--txt:#f1f5f9;--mut:#8a99b3;--acc:#a3e635;--red:#f87171}
  *{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
  html,body{margin:0}
  body{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;background:radial-gradient(1200px 600px at 50% -200px,#1b2a4a,var(--bg));color:var(--txt);min-height:100vh;padding:max(18px,env(safe-area-inset-top)) 16px 40px}
  .wrap{max-width:520px;margin:0 auto}
  h1{font-size:24px;font-weight:800;text-align:center;margin:8px 0 4px;letter-spacing:.2px}
  .status{display:flex;align-items:center;justify-content:center;gap:8px;color:var(--mut);font-size:13px;margin-bottom:6px}
  .dot{width:9px;height:9px;border-radius:50%;background:#64748b}
  .dot.on{background:var(--acc);box-shadow:0 0 0 0 rgba(163,230,53,.6);animation:pulse 1.8s infinite}
  @keyframes pulse{70%{box-shadow:0 0 0 9px rgba(163,230,53,0)}100%{box-shadow:0 0 0 0 rgba(163,230,53,0)}}
  .hint{text-align:center;color:var(--mut);font-size:13px;margin:0 0 16px}
  .row{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:14px 14px 14px 16px;margin-bottom:12px;display:grid;grid-template-columns:1fr auto;gap:10px 12px;align-items:center;transition:border-color .25s}
  .row.lead{border-color:var(--acc);box-shadow:0 0 0 1px var(--acc) inset}
  .row.bump{animation:bump .35s}
  @keyframes bump{40%{transform:scale(1.025)}}
  .top{display:flex;align-items:baseline;gap:10px;min-width:0}
  .name{font-size:20px;font-weight:700;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .crown{font-size:16px;visibility:hidden}
  .lead .crown{visibility:visible}
  .num{font-size:34px;font-weight:800;color:var(--acc);font-variant-numeric:tabular-nums;min-width:44px;text-align:center}
  .btns{display:flex;gap:8px;align-items:center;justify-content:flex-end}
  button{border:0;cursor:pointer;font-weight:800;transition:transform .08s}
  button:active{transform:scale(.9)}
  .plus{width:54px;height:54px;border-radius:16px;background:var(--acc);color:#0b1220;font-size:28px}
  .minus{width:42px;height:42px;border-radius:13px;background:#1c2942;color:var(--red);font-size:22px;border:1px solid var(--line)}
  .tally{grid-column:1/-1;min-height:34px;display:flex;flex-wrap:wrap;gap:12px 16px;align-items:center;padding:2px 0 0 4px}
  .grp{position:relative;display:flex;gap:5px;height:30px;align-items:stretch}
  .bar{width:3px;border-radius:2px;background:var(--txt);animation:pop .25s}
  .slash{position:absolute;left:-3px;right:-3px;top:50%;height:3px;margin-top:-1px;border-radius:2px;background:var(--acc);transform:rotate(-24deg)}
  @keyframes pop{from{transform:scaleY(0)}to{transform:scaleY(1)}}
  .zero{color:var(--mut);font-size:13px}
  .foot{display:flex;justify-content:space-between;align-items:center;margin-top:18px;color:var(--mut);font-size:13px}
  .reset{background:transparent;color:var(--red);border:1px solid var(--line);padding:10px 16px;border-radius:12px;font-size:13px;font-weight:700}
</style>
</head>
<body>
<div class="wrap">
  <h1>🏸 Badminton Tally</h1>
  <div class="status"><span class="dot" id="dot"></span><span id="st">connecting...</span></div>
  <div class="hint">tap + when you win a game. everyone sees it instantly.</div>
  <div id="list"></div>
  <div class="foot"><span id="total"></span><button class="reset" id="resetBtn">Reset all</button></div>
</div>
<script>
const PLAYERS = __PLAYERS__;
let state = {}, lastV = -1, prev = {};
const list = document.getElementById('list');
const rows = {};
function el(tag, cls, text){ const e = document.createElement(tag); if(cls) e.className = cls; if(text !== undefined) e.textContent = text; return e; }
PLAYERS.forEach(n => {
  const row = el('div','row');
  const top = el('div','top'); top.append(el('span','name',n), el('span','crown','\u{1F451}'));
  const btns = el('div','btns');
  const minus = el('button','minus','\u2212'); const num = el('span','num','0'); const plus = el('button','plus','+');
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
      if(prev[n] !== undefined && v > prev[n]){ row.classList.remove('bump'); void row.offsetWidth; row.classList.add('bump'); }
    }
    row.classList.toggle('lead', max>0 && v===max);
    prev[n] = v;
  });
  document.getElementById('total').textContent = total + (total===1?' game played':' games played');
}
function apply(d){ if(d.v < lastV) return; lastV = d.v; state = d.scores; render(state); }
function live(on){ document.getElementById('dot').classList.toggle('on', on); document.getElementById('st').textContent = on ? 'live' : 'reconnecting...'; }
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
