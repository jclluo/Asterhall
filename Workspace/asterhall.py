"""Asterhall's standalone layout and offline dictation service. Python 3.10+."""
from __future__ import annotations
import argparse
import collab, chatfiles, language, references
import shutil
from urllib.parse import parse_qs, quote
import ctypes
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.client import HTTPConnection
from pathlib import Path
import threading
import time
from urllib.parse import urlsplit
import desktop

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
ROOT = Path(__file__).resolve().parent
HOST = "127.0.0.1"
APP = "asterhall-local-workspace-1"
FILES = {"index.html": "text/html", "ui.css": "text/css", "projects.css": "text/css", "references.css": "text/css",
         "hall.css": "text/css", "desk.css": "text/css", "themes.css": "text/css"}
FILES.update(dict.fromkeys(["language.js", "phrases.js", "app.js", "squad.js", "harnesses.js", "peer.js", "projects.js", "worlds.js", "icons.js", "themes.js", "sprites.js", "palace.js", "salon.js",
                            "hall.js", "desk.js", "briefing.js", "persist.js", "references.js", "run_files.js", "bridge.js", "attachments.js", "voice.js", "capture.js"], "text/javascript"))
inference = threading.Lock()
model = None
model_error = False
SAMPLE_RATE = 16000
MAX_SIZE = 32 * SAMPLE_RATE * 2

last_used = 0.0
use_cpu = os.environ.get("ASTERHALL_SPEECH_DEVICE") == "cpu"
cuda_libs = []

def local_cuda():
    import ctranslate2
    if ctranslate2.get_cuda_device_count() < 1:
        return False
    if os.name == "nt" and not cuda_libs:
        # Reuse installed NVIDIA runtime DLLs by absolute path in this process only.
        # Ollama is never started or contacted. Do not alter the system PATH.
        roots = []
        if os.environ.get("CUDA_PATH"):
            roots.append(Path(os.environ["CUDA_PATH"]) / "bin")
        roots.append(Path.home() / "AppData/Local/Programs/Ollama/lib/ollama/cuda_v12")
        for root in roots:
            paths = [root / f"{lib}64_12.dll" for lib in ("cublasLt", "cublas")]
            if root.is_absolute() and all(path.is_file() for path in paths):
                cuda_libs.extend([ctypes.WinDLL(str(path)) for path in paths])
                break
        return bool(cuda_libs)
    return True

def load_model():
    # All model operations run under inference, including warmup and idle release.
    global model, model_error, use_cpu
    if model is not None:
        return model
    try:
        from faster_whisper import WhisperModel
        if not use_cpu:
            try:
                if local_cuda():
                    model = WhisperModel("small", device="cuda", compute_type="float16",
                                         cpu_threads=2, local_files_only=True)
            except Exception:
                use_cpu = True
        if model is None:
            use_cpu = True
            model = WhisperModel("small", device="cpu", compute_type="int8",
                                 cpu_threads=min(6, os.cpu_count() or 2), local_files_only=True)
        model_error = False
        return model
    except Exception:
        model_error = True
        raise

def release_idle_model():
    global model
    while True:
        time.sleep(30)
        with inference:
            if model is not None and time.monotonic() - last_used > 600:
                model = None

def simplified(text):
    """Use Windows NLS locally. Count UTF-16 units in the API, including surrogate pairs."""
    if not text or text.isascii():
        return text
    convert = ctypes.WinDLL('kernel32', use_last_error=True).LCMapStringEx
    convert.argtypes = [ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_wchar_p, ctypes.c_int,
                        ctypes.POINTER(ctypes.c_wchar), ctypes.c_int, ctypes.c_void_p,
                        ctypes.c_void_p, ctypes.c_ssize_t]
    convert.restype = ctypes.c_int
    args = ('zh-CN', 0x02000000, text, -1)  # LCMAP_SIMPLIFIED_CHINESE
    size = convert(*args, None, 0, None, None, 0)
    if not size:
        raise ctypes.WinError(ctypes.get_last_error())
    buf = ctypes.create_unicode_buffer(size)
    if not convert(*args, buf, size, None, None, 0):
        raise ctypes.WinError(ctypes.get_last_error())
    return buf.value

def decode(pcm, language, preview=False):
    import numpy as np
    if not pcm:  # Page warmup has no microphone data.
        load_model()
        return ""
    audio = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768.
    if len(audio) < SAMPLE_RATE // 6 or np.max(np.abs(audio)) < 0.003:
        return ""
    rows, info = load_model().transcribe(
        audio, task="transcribe", language=language, beam_size=1 if preview else 3,
        temperature=0.0, vad_filter=True,
        vad_parameters=dict(min_silence_duration_ms=650, speech_pad_ms=280, threshold=.38),
        condition_on_previous_text=False, without_timestamps=True)
    text = "".join(row.text for row in rows).strip()
    return simplified(text) if (language or info.language) in ('zh', 'yue') else text

def transcribe(pcm, language, preview=False):
    global last_used, model, use_cpu
    # Drop previews under load. Only completed phrases should ever wait in line.
    if not inference.acquire(blocking=not preview):
        return ""
    try:
        try:
            return decode(pcm, language, preview)
        except Exception:
            if use_cpu or model is None:
                raise
            # A CUDA driver or allocation failure may happen on the first decode.
            model = None
            use_cpu = True
        return decode(pcm, language, preview)
    finally:
        last_used = time.monotonic()
        inference.release()

class Server(ThreadingHTTPServer):
    # One page opens many connections at once. The default queue of five refuses some of them on a busy PC.
    request_queue_size = 128


class Workspace(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # No per-request logs or transcript logging.

    def setup(self):
        super().setup()
        self.connection.settimeout(45)

    @property
    def local_host(self):
        return f"{HOST}:{self.server.server_port}"

    def send_bytes(self, status, kind, body):
        self.send_response(status)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Permissions-Policy", "microphone=(self), camera=(), geolocation=()")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; worker-src 'self'; "
                         "style-src 'self' 'unsafe-inline'; frame-src blob:; media-src 'self' blob:; connect-src 'self'; img-src 'self' data: blob:; "
                         "base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (ConnectionError, TimeoutError):
            pass

    def reply(self, status, **fields):
        self.send_bytes(status, "application/json", json.dumps(fields).encode())

    def do_GET(self):
        if self.headers.get("Host") != self.local_host:
            return self.reply(403)
        path = urlsplit(self.path).path
        if path == "/api/status":
            return self.reply(200, app=APP, live=True, migrated=True,
                              speech="unavailable" if model_error else "ready" if model else "on-demand",
                              device=("cpu" if use_cpu else "cuda") if model else None)
        if path.startswith('/api/'):
            if self.headers.get('Sec-Fetch-Site') not in ('same-origin', 'none', None):
                return self.reply(403)
            if path.startswith('/api/reference-media/'):
                if self.headers.get('Sec-Fetch-Site')!='same-origin' or self.headers.get('Sec-Fetch-Dest') not in ('video','audio'):
                    return self.reply(403)
                return references.media(self,collab,path.split('/')[-1])
            if path.startswith('/api/portrait/'):
                if self.headers.get('Sec-Fetch-Site') != 'same-origin':
                    return self.reply(403)
                file = collab.roster.portrait(path.removeprefix('/api/portrait/'))
                if not file:
                    return self.reply(404)
                return self.send_bytes(200, 'image/png', file.read_bytes())
            if path.startswith('/api/cover/'):
                with collab.database() as db:
                    item=db.execute('select cover from asterhall_projects where id=?',(path[11:],)).fetchone()
                if not item or not item[0]:return self.reply(404)
                return self.send_bytes(200,'image/jpeg',item[0])
            if path.startswith('/api/file/'):
                item=collab.download(path[10:])
                if not item:return self.reply(404)
                file,filename=item
                self.send_response(200)
                self.send_header("Content-Type","application/octet-stream")
                self.send_header("Content-Disposition","attachment; filename*=UTF-8''"+quote(filename,safe=''))
                self.send_header("Content-Length",str(file.stat().st_size))
                self.send_header("X-Content-Type-Options","nosniff")
                self.send_header("Cache-Control","no-store")
                self.send_header("Cross-Origin-Resource-Policy","same-origin")
                self.end_headers()
                try:
                    with file.open('rb') as f:shutil.copyfileobj(f,self.wfile,262144)
                except (ConnectionError,TimeoutError):pass
                return
            if self.headers.get('X-Asterhall-Client')!='workspace':return self.reply(403)
            params=parse_qs(urlsplit(self.path).query)
            if path=='/api/window':
                inbox=collab.alerts.inbox
                if not inbox:return self.reply(503,error='Notifications are starting.')
                return self.reply(200,activation=inbox.window_event(params.get('after',[''])[0]))
            if path=='/api/history':
                after=params.get('after',['0'])[0]
                if not after.isdigit() or len(after)>12:return self.reply(400)
                return self.reply(200,**collab.state(int(after),params.get('roster',[None])[0]))
            if path=='/api/changes':
                try:
                    index=int(params['index'][0]) if 'index' in params else None
                    return self.reply(200,**collab.changes(params.get('batch',[''])[0],index))
                except (OSError,ValueError):return self.reply(400,error='Review unavailable.')
            if path=='/api/themes':
                return self.reply(200,**collab.themes.listing())
            if path=='/api/desk':
                try:return self.reply(200,**collab.desk(params.get('project',[''])[0]))
                except ValueError as exc:return self.reply(404,error=str(exc)[:140])
            if path=='/api/context':
                return self.reply(200,**collab.context_receipt(params.get('post',[''])[0]))
            if path=='/api/records':
                return self.reply(200,**collab.dossier(params.get('thread',[''])[0]))
            return self.reply(404)
        name = "index.html" if path == "/" else path[1:]
        if name not in FILES:
            return self.reply(404)
        if name == 'phrases.js':
            body = language.script()
        else:
            body = (ROOT / name).read_bytes()
        if name == 'index.html':
            body = body.replace(b'__ASTERHALL_STORAGE__', collab.roster.STORAGE.encode('ascii'))
            body = collab.themes.page(language.page(body.decode('utf8'))).encode('utf8')
        self.send_bytes(200, FILES[name], body)

    def do_POST(self):
        if self.path=='/api/send' and self.headers.get('Content-Type')=='application/octet-stream':
            if (self.headers.get('Host')!=self.local_host or self.headers.get('Origin')!='http://'+self.local_host
                    or self.headers.get('X-Asterhall-Client')!='workspace'):
                return self.reply(403)
            try:
                size=int(self.headers.get('Content-Length','0'))
                prefix=int(self.headers.get('X-Asterhall-Metadata-Bytes','0'))
                if size>chatfiles.LIMIT+chatfiles.META:return self.reply(413,error='Use up to 64 MiB of attachments.')
                args,uploads=chatfiles.receive(self.rfile,size,prefix)
                result=collab.action('send',args,uploads)
            except (json.JSONDecodeError,UnicodeError,TypeError,AttributeError):
                return self.reply(400,error='Invalid attachment request.')
            except ValueError as exc:return self.reply(400,error=str(exc)[:150])
            except Exception:return self.reply(500,error='Asterhall could not store your attachments. Check disk space.')
            return self.reply(200,**result)
        if self.path=='/api/peer':
            # Only the native local helper uses this endpoint. Reject browser-origin calls.
            if (self.headers.get('Host')!=self.local_host or self.headers.get('Origin') is not None
                or self.headers.get('Sec-Fetch-Site') is not None or self.headers.get('X-Asterhall-Peer')!='1'
                or self.headers.get('Content-Type')!='application/json'):
                return self.reply(403)
            try:
                n=int(self.headers.get('Content-Length','0'))
                if not 0<n<=90*1024*1024:return self.reply(413,error='Peer request too large.')
                data=json.loads(self.rfile.read(n).decode('utf8'))
                return self.reply(200,**collab.peer.transport(data))
            except (KeyError,TypeError,AttributeError,json.JSONDecodeError,UnicodeError):
                return self.reply(400,error='Invalid peer request.')
            except ValueError as e:return self.reply(400,error=str(e)[:180])
            except Exception:return self.reply(500,error='Peer service unavailable. Check receipt before retrying.')
        if self.path in ('/api/send','/api/new','/api/stop','/api/settings','/api/rescan','/api/resolve','/api/project','/api/move','/api/pick-folder','/api/peer-decision','/api/retry-plan','/api/tool-decision','/api/tool-details','/api/alerts','/api/reference','/api/git-review',
                         '/api/briefing','/api/record','/api/brief','/api/answer','/api/session','/api/language','/api/squad','/api/theme','/api/persist','/api/take-back'):
            if (self.headers.get('Host')!=self.local_host or self.headers.get('Origin')!='http://'+self.local_host
                    or self.headers.get('Content-Type')!='application/json'
                    or self.headers.get('X-Asterhall-Client')!='workspace'):
                return self.reply(403)
            try:
                n=int(self.headers.get('Content-Length','0'))
                if not 0<n<=(2100000 if self.path=='/api/project' else 200000):return self.reply(413)
                args=json.loads(self.rfile.read(n).decode('utf8'))
                if self.path=='/api/reference':
                    result=references.handle(collab,args)
                    if isinstance(result,bytes):return self.send_bytes(200,'application/octet-stream',result)
                else:
                    result=collab.action(self.path[5:],args)
            except (json.JSONDecodeError,UnicodeError,TypeError,AttributeError):
                return self.reply(400,error='Invalid request.')
            except ValueError as e:
                return self.reply(400,error=str(e)[:140])
            except Exception:
                return self.reply(500,error='Asterhall could not save the request. Check the local workspace.')
            return self.reply(200,**result)
        if (self.headers.get("Host") != self.local_host or
            self.headers.get("Origin") != "http://" + self.local_host or
            self.headers.get("Content-Type") != "application/octet-stream" or
            self.headers.get("X-Asterhall-Audio") != "pcm16-16000"):
            return self.reply(403)
        if self.path not in ("/api/dictate", "/api/preview", "/api/prepare"):
            return self.reply(404)
        lang = self.headers.get("X-Asterhall-Language")
        if lang not in ("auto", "zh", "en"):
            return self.reply(400)
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return self.reply(400)
        if self.path == "/api/prepare" and size == 0:
            try:
                transcribe(b"", None, preview=True)
            except Exception:
                return self.reply(503, error="model")
            return self.reply(200, ready=model is not None)
        if self.path == "/api/prepare" or not 0 < size <= MAX_SIZE or size % 2:
            return self.reply(413)
        data = self.rfile.read(size)
        if len(data) != size:
            return self.reply(400)
        try:
            text = transcribe(data, None if lang == "auto" else lang, self.path == "/api/preview")
        except Exception:
            return self.reply(503, error="model" if model_error else "decode")
        self.reply(200, text=text)

def main():
    parser = argparse.ArgumentParser()
    port_file = ROOT / "asterhall-port.txt"
    parser.add_argument("--port", default=int(port_file.read_text("ascii")) if port_file.exists() else 41882, type=int)
    parser.add_argument("--open", action="store_true")
    args = parser.parse_args()
    try:
        server = Server((HOST, args.port), Workspace)
    except OSError:
        with HTTPConnectionContext(HOST, args.port, timeout=2) as conn:
            conn.request("GET", "/api/status")
            if json.loads(conn.getresponse().read(1024)).get("app") != APP:
                raise RuntimeError("Port already in use. No changes made.")
        if args.open:
            desktop.show(args.port)
        return
    with server:
        collab.start()
        collab.alerts.start(collab.DATA,args.port)
        threading.Thread(target=release_idle_model, daemon=True).start()
        if args.open:
            threading.Thread(target=desktop.show, args=(args.port,), daemon=True).start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            if args.open:
                desktop.close(args.port)

class HTTPConnectionContext(HTTPConnection):
    def __enter__(self): return self
    def __exit__(self, *args): self.close()

if __name__ == "__main__":
    main()
