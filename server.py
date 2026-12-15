"""Controle remoto do YouTube: o PC toca, o celular escolhe.

Rode:  python server.py           (abre o player e o servidor)
       python server.py --login   (abre o YouTube no perfil do player para entrar na conta)

PC:      o player abre sozinho em http://localhost:8765/player
Celular: escaneie o QR code da tela do player (mesma rede Wi-Fi)

So usa a biblioteca padrao do Python.
"""
import hmac
import json
import os
import queue
import re
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("PORT", "8765"))
HERE = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(HERE, "static")
CONFIG = os.path.join(HERE, "config.json")
PROFILE = os.path.join(HERE, "perfil-player")


def load_code():
    """Codigo de acesso do celular. Fica salvo em config.json para o QR nao mudar."""
    if os.environ.get("CODIGO"):
        return os.environ["CODIGO"]
    try:
        with open(CONFIG, encoding="utf-8") as f:
            code = json.load(f).get("codigo")
            if code:
                return code
    except (OSError, ValueError):
        pass
    alphabet = "abcdefghjkmnpqrstuvwxyz23456789"
    code = "".join(secrets.choice(alphabet) for _ in range(8))
    with open(CONFIG, "w", encoding="utf-8") as f:
        json.dump({"codigo": code}, f, indent=2)
    return code


CODE = load_code()
VIDEOS_DIR = os.environ.get("PASTA_VIDEOS") or os.path.join(
    os.path.expanduser("~"), "Videos", "Controle YouTube")
VIDEO_EXTS = (".mp4", ".webm", ".mkv", ".m4a", ".mp3")

lock = threading.Lock()
state = {
    "current": None,   # {"id", "title", "thumb", "length", "channel"}
    "queue": [],       # lista de videos
    "status": {},      # o que o player informou por ultimo
    "error": None,
}
players = []  # filas de eventos SSE, uma por aba de player aberta


# ---------- utilidades ----------

def lan_ips():
    ips = set()
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ips.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if not ip.startswith("127.") and not ip.startswith("172."):
                ips.add(ip)
    except OSError:
        pass
    # rede de casa primeiro (192.168.x / 10.x), depois o resto (ex.: Tailscale 100.x)
    return sorted(ips, key=lambda ip: (not ip.startswith(("192.168.", "10.")), ip))


def thumb(vid):
    return f"https://i.ytimg.com/vi/{vid}/mqdefault.jpg"


ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")


def parse_video_id(text):
    text = text.strip()
    if ID_RE.match(text):
        return text
    try:
        u = urllib.parse.urlparse(text if "://" in text else "https://" + text)
    except ValueError:
        return None
    host = (u.hostname or "").lower()
    if host.endswith("youtu.be"):
        vid = u.path.strip("/").split("/")[0]
        return vid if ID_RE.match(vid) else None
    if "youtube.com" in host:
        q = urllib.parse.parse_qs(u.query)
        if "v" in q and ID_RE.match(q["v"][0]):
            return q["v"][0]
        m = re.match(r"^/(shorts|live|embed|v)/([A-Za-z0-9_-]{11})", u.path)
        if m:
            return m.group(2)
    return None


UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")


def http_get(url):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8",
        "Cookie": "CONSENT=YES+1; SOCS=CAI",
    })
    with urllib.request.urlopen(req, timeout=10) as r:
        return r.read().decode("utf-8", "replace")


def video_info(vid):
    """Titulo e canal pelo oEmbed (nao precisa de chave de API)."""
    info = {"id": vid, "title": vid, "thumb": thumb(vid), "length": "", "channel": ""}
    try:
        url = "https://www.youtube.com/oembed?format=json&url=" + urllib.parse.quote(
            f"https://www.youtube.com/watch?v={vid}")
        data = json.loads(http_get(url))
        info["title"] = data.get("title", vid)
        info["channel"] = data.get("author_name", "")
    except Exception:
        pass
    return info


def _text(node):
    if not isinstance(node, dict):
        return ""
    if "simpleText" in node:
        return node["simpleText"]
    return "".join(r.get("text", "") for r in node.get("runs", []))


def search(q):
    html = http_get("https://www.youtube.com/results?search_query=" + urllib.parse.quote(q))
    m = re.search(r"var ytInitialData\s*=\s*(\{.*?\});\s*</script>", html, re.S)
    if not m:
        m = re.search(r'window\["ytInitialData"\]\s*=\s*(\{.*?\});', html, re.S)
    if not m:
        return []
    data = json.loads(m.group(1))
    out, seen = [], set()

    def walk(node):
        if len(out) >= 20:
            return
        if isinstance(node, dict):
            vr = node.get("videoRenderer")
            if isinstance(vr, dict) and vr.get("videoId") and vr["videoId"] not in seen:
                seen.add(vr["videoId"])
                out.append({
                    "id": vr["videoId"],
                    "title": _text(vr.get("title")),
                    "channel": _text(vr.get("ownerText")),
                    "length": _text(vr.get("lengthText")) or "AO VIVO",
                    "thumb": thumb(vr["videoId"]),
                })
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(data)
    return out


# ---------- salvar videos no PC (yt-dlp) ----------

downloads = []            # trabalhos desta sessao: {id, title, thumb, status, progress, file, error}
download_jobs = queue.Queue()


def ytdlp_options(job):
    import imageio_ffmpeg
    parts = {}

    def hook(d):
        name = d.get("filename") or d.get("tmpfilename") or ""
        if d["status"] == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            parts[name] = (d.get("downloaded_bytes") or 0, total)
        elif d["status"] == "finished":
            done = d.get("total_bytes") or d.get("downloaded_bytes") or 0
            parts[name] = (done, done)
        got = sum(p[0] for p in parts.values())
        tot = sum(p[1] for p in parts.values())
        with lock:
            job["progress"] = round(100 * got / tot) if tot else 0
            # video e audio vem separados: so passa de ~99% quando os dois terminaram
            if job["progress"] >= 100 and len(parts) < 2:
                job["progress"] = 99

    opts = {
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "paths": {"home": VIDEOS_DIR},
        "outtmpl": "%(title)s [%(id)s].%(ext)s",
        "windowsfilenames": True,
        "format": "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/b[ext=mp4]/bv*[height<=1080]+ba/b",
        "merge_output_format": "mp4",
        "ffmpeg_location": imageio_ffmpeg.get_ffmpeg_exe(),
        "progress_hooks": [hook],
        "noplaylist": True,
    }
    try:  # interpretador de JavaScript que o YouTube passou a exigir
        import deno
        opts["js_runtimes"] = {"deno": {"path": deno.find_deno_bin()}}
    except Exception:
        pass
    return opts


def download_worker():
    while True:
        job = download_jobs.get()
        with lock:
            job["status"] = "baixando"
        try:
            import yt_dlp
        except ImportError:
            with lock:
                job["status"] = "erro"
                job["error"] = "Falta instalar o yt-dlp. Feche e abra pelo iniciar.bat."
            continue
        try:
            os.makedirs(VIDEOS_DIR, exist_ok=True)
            with yt_dlp.YoutubeDL(ytdlp_options(job)) as ydl:
                info = ydl.extract_info(f"https://www.youtube.com/watch?v={job['id']}", download=False)
                if info.get("is_live"):
                    raise RuntimeError("Transmissão ao vivo não pode ser salva")
                info = ydl.process_ie_result(info, download=True)
                path = (info.get("requested_downloads") or [{}])[0].get("filepath") \
                    or ydl.prepare_filename(info)
            with lock:
                job["status"] = "pronto"
                job["progress"] = 100
                job["file"] = os.path.basename(path)
        except Exception as e:
            msg = re.sub(r"\x1b\[[0-9;]*m", "", str(e)).replace("ERROR: ", "")
            msg = re.sub(r"^\[\w+\] [\w-]+: ", "", msg)
            with lock:
                job["status"] = "erro"
                job["error"] = msg[:200]


threading.Thread(target=download_worker, daemon=True).start()


def start_download(video):
    for job in downloads:
        if job["id"] == video["id"] and job["status"] in ("na fila", "baixando", "pronto"):
            return {"ok": True, "already": True}
    job = {"id": video["id"], "title": video.get("title") or video["id"],
           "thumb": video.get("thumb") or thumb(video["id"]),
           "status": "na fila", "progress": 0, "file": None, "error": None}
    downloads.insert(0, job)
    del downloads[30:]
    download_jobs.put(job)
    return {"ok": True}


def saved_files():
    try:
        entries = [e for e in os.scandir(VIDEOS_DIR)
                   if e.is_file() and e.name.lower().endswith(VIDEO_EXTS)]
    except OSError:
        return []
    entries.sort(key=lambda e: e.stat().st_mtime, reverse=True)
    out = []
    for e in entries[:60]:
        m = re.search(r"\[([A-Za-z0-9_-]{11})\]\.\w+$", e.name)
        out.append({
            "file": e.name,
            "title": re.sub(r"\s*\[[A-Za-z0-9_-]{11}\]$", "", os.path.splitext(e.name)[0]),
            "size_mb": round(e.stat().st_size / 1048576, 1),
            "thumb": thumb(m.group(1)) if m else "",
        })
    return out


# ---------- controle do player ----------

def send_to_players(msg):
    data = json.dumps(msg)
    for q in list(players):
        q.put(data)


def play_now(video):
    state["current"] = video
    state["error"] = None
    state["status"] = {}
    send_to_players({"type": "load", "id": video["id"]})


def play_next():
    if state["queue"]:
        play_now(state["queue"].pop(0))
    else:
        state["current"] = None
        state["status"] = {}
        send_to_players({"type": "stop"})


def handle_cmd(cmd):
    a = cmd.get("action")
    with lock:
        if a in ("play_now", "enqueue"):
            video = cmd.get("video")
            if not video:
                vid = parse_video_id(cmd.get("url", ""))
                if not vid:
                    return {"ok": False, "error": "Link do YouTube invalido"}
                video = video_info(vid)
            if a == "play_now" or state["current"] is None:
                play_now(video)
            else:
                state["queue"].append(video)
        elif a == "download":
            video = cmd.get("video") or state["current"]
            if not video:
                return {"ok": False, "error": "Nenhum vídeo para salvar"}
            return start_download(video)
        elif a == "next":
            play_next()
        elif a == "remove":
            i = int(cmd.get("index", -1))
            if 0 <= i < len(state["queue"]):
                state["queue"].pop(i)
        elif a == "play_from_queue":
            i = int(cmd.get("index", -1))
            if 0 <= i < len(state["queue"]):
                play_now(state["queue"].pop(i))
        elif a == "clear_queue":
            state["queue"].clear()
        elif a == "stop":
            state["current"] = None
            state["status"] = {}
            send_to_players({"type": "stop"})
        elif a in ("play", "pause", "toggle", "fullscreen"):
            send_to_players({"type": a})
        elif a == "seek":
            send_to_players({"type": "seek", "to": float(cmd.get("to", 0))})
        elif a == "seek_rel":
            send_to_players({"type": "seek_rel", "by": float(cmd.get("by", 0))})
        elif a == "volume":
            send_to_players({"type": "volume", "value": int(cmd.get("value", 50))})
        elif a == "mute":
            send_to_players({"type": "mute"})
        else:
            return {"ok": False, "error": "acao desconhecida"}
    return {"ok": True}


def public_state():
    with lock:
        return {
            "current": state["current"],
            "queue": state["queue"],
            "status": state["status"],
            "error": state["error"],
            "players": len(players),
            "downloads": [dict(d) for d in downloads if d["status"] != "pronto"],
            "saved": saved_files(),
            "videos_dir": VIDEOS_DIR,
        }


# ---------- HTTP ----------

class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        pass  # silencioso

    def _json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _file(self, name, ctype):
        path = os.path.join(STATIC, name)
        with open(path, "rb") as f:
            body = f.read()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if not n:
            return {}
        try:
            return json.loads(self.rfile.read(n))
        except ValueError:
            return {}

    # --- acesso ---
    # O proprio PC (localhost) entra direto. O celular precisa do codigo, que vem
    # no link do QR code (?k=...) e fica guardado num cookie por 1 ano.

    def _is_local(self):
        return self.client_address[0] in ("127.0.0.1", "::1")

    def _has_code(self):
        if self._is_local():
            return True
        for part in (self.headers.get("Cookie") or "").split(";"):
            name, _, value = part.strip().partition("=")
            if name == "codigo" and hmac.compare_digest(value, CODE):
                return True
        return False

    def _ask_code(self, wrong=False):
        msg = "Código errado. " if wrong else ""
        body = f"""<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Controle YouTube</title>
<style>body{{background:#0f0f12;color:#eee;font-family:system-ui,sans-serif;display:flex;flex-direction:column;
align-items:center;justify-content:center;min-height:90vh;gap:14px;padding:20px;text-align:center}}
input{{font-size:22px;padding:12px;border-radius:12px;border:1px solid #333;background:#1a1a1f;color:#fff;
text-align:center;width:220px}}button{{font-size:18px;padding:12px 28px;border:0;border-radius:12px;
background:#ff0033;color:#fff;font-weight:600}}p{{color:#9b9ba5;max-width:320px}}</style></head><body>
<h2>Controle do YouTube</h2><p>{msg}Escaneie o QR code na tela do PC ou digite o código de acesso.</p>
<form method="get" action="/"><input name="k" autocomplete="off" autocapitalize="off" placeholder="código">
<br><br><button>Entrar</button></form></body></html>""".encode()
        self.send_response(401)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        p = u.path
        if p in ("/", "/controle"):
            k = urllib.parse.parse_qs(u.query).get("k", [None])[0]
            if k is not None:
                if hmac.compare_digest(k.strip().lower(), CODE.lower()):
                    self.send_response(303)
                    self.send_header("Set-Cookie",
                                     f"codigo={CODE}; Max-Age=31536000; Path=/; SameSite=Lax; HttpOnly")
                    self.send_header("Location", "/")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                return self._ask_code(wrong=True)
            if not self._has_code():
                return self._ask_code()
            return self._file("controle.html", "text/html; charset=utf-8")
        if p == "/player":
            if not self._is_local():
                return self.send_error(403, "O player so abre no proprio PC")
            return self._file("player.html", "text/html; charset=utf-8")
        if p == "/events":
            if not self._is_local():
                return self.send_error(403)
            return self._sse()
        if p == "/api/info":
            if not self._is_local():
                return self.send_error(403)
            return self._json({"ips": lan_ips(), "port": PORT, "code": CODE})
        if not self._has_code():
            return self._json({"ok": False, "error": "sem codigo de acesso"}, 401)
        if p == "/api/state":
            return self._json(public_state())
        if p == "/api/search":
            q = urllib.parse.parse_qs(u.query).get("q", [""])[0].strip()
            if not q:
                return self._json({"results": []})
            vid = parse_video_id(q)
            if vid:
                return self._json({"results": [video_info(vid)]})
            try:
                return self._json({"results": search(q)})
            except Exception as e:
                return self._json({"results": [], "error": f"Falha na busca: {e}"})
        self.send_error(404)

    def do_POST(self):
        p = urllib.parse.urlparse(self.path).path
        body = self._body()
        if p == "/api/cmd":
            if not self._has_code():
                return self._json({"ok": False, "error": "sem codigo de acesso"}, 401)
            return self._json(handle_cmd(body))
        # daqui para baixo: so o player, que roda no proprio PC
        if not self._is_local():
            return self.send_error(403)
        if p == "/api/status":
            with lock:
                state["status"] = body
            return self._json({"ok": True})
        if p == "/api/ended":
            with lock:
                if state["current"] and body.get("id") == state["current"]["id"]:
                    play_next()
            return self._json({"ok": True})
        if p == "/api/error":
            with lock:
                code = body.get("code")
                msgs = {
                    2: "ID de video invalido",
                    5: "Erro do player HTML5",
                    100: "Video removido ou privado",
                    101: "O dono do video nao permite tocar fora do YouTube",
                    150: "O dono do video nao permite tocar fora do YouTube",
                    153: "O YouTube recusou o player (referer)",
                }
                title = state["current"]["title"] if state["current"] else ""
                state["error"] = f"{msgs.get(code, f'Erro {code}')}: {title}"
                if state["current"] and body.get("id") == state["current"]["id"]:
                    err = state["error"]
                    play_next()
                    state["error"] = err
            return self._json({"ok": True})
        self.send_error(404)

    def _sse(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "keep-alive")
        self.end_headers()
        q = queue.Queue()
        with lock:
            players.append(q)
            if state["current"]:
                q.put(json.dumps({"type": "load", "id": state["current"]["id"]}))
        try:
            while True:
                try:
                    data = q.get(timeout=15)
                    self.wfile.write(f"data: {data}\n\n".encode())
                except queue.Empty:
                    self.wfile.write(b": ping\n\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass
        finally:
            with lock:
                if q in players:
                    players.remove(q)


def find_browser():
    """Edge ou Chrome, para abrir o player numa janela propria que toca sem precisar de clique."""
    pf86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    pf = os.environ.get("ProgramFiles", r"C:\Program Files")
    local = os.environ.get("LOCALAPPDATA", "")
    candidates = [
        os.path.join(pf86, r"Microsoft\Edge\Application\msedge.exe"),
        os.path.join(pf, r"Microsoft\Edge\Application\msedge.exe"),
        os.path.join(pf, r"Google\Chrome\Application\chrome.exe"),
        os.path.join(pf86, r"Google\Chrome\Application\chrome.exe"),
        os.path.join(local, r"Google\Chrome\Application\chrome.exe"),
    ]
    for c in candidates:
        if os.path.isfile(c):
            return c
    for name in ("msedge", "chrome", "google-chrome", "chromium"):
        p = shutil.which(name)
        if p:
            return p
    return None


def open_player():
    url = f"http://localhost:{PORT}/player"
    browser = find_browser()
    if not browser:
        webbrowser.open(url)  # navegador padrao: precisa de um clique para liberar o som
        return
    subprocess.Popen([
        browser,
        f"--user-data-dir={PROFILE}",          # perfil separado, so do player
        "--autoplay-policy=no-user-gesture-required",
        "--no-first-run", "--no-default-browser-check",
        "--start-fullscreen",
        f"--app={url}",
    ])


def open_login():
    browser = find_browser()
    if not browser:
        print("Nao achei Edge nem Chrome.")
        return
    subprocess.Popen([browser, f"--user-data-dir={PROFILE}", "--no-first-run",
                      "https://accounts.google.com/ServiceLogin?service=youtube&continue=https://www.youtube.com/"])
    print("Entre na sua conta do YouTube na janela que abriu e depois feche a janela.")


def main():
    if "--login" in sys.argv:
        return open_login()
    srv = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    srv.daemon_threads = True
    print("=" * 60)
    print(" Controle do YouTube rodando")
    print(f" Player (neste PC): http://localhost:{PORT}/player")
    for ip in lan_ips():
        print(f" Celular:           http://{ip}:{PORT}/?k={CODE}")
    print(f" Codigo de acesso:  {CODE}")
    print(" Ctrl+C para parar")
    print("=" * 60)
    if os.environ.get("NO_BROWSER") != "1":
        threading.Timer(0.8, open_player).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
