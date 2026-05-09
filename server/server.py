#!/usr/bin/env python3
"""Claude Code GUI server — multimodal canvas backend (notebook > pages > history)

Environment variables:
  CLAUDE_CODE_GUI_DATA  - data directory (default: ~/.claude-code-gui)
  CLAUDE_CODE_GUI_PORT  - listen port (default: 8766)
  OPENAI_API_KEY        - required for /visualize (GPT-Image-2)
"""
import os, json, time, shutil, uuid, re, mimetypes, secrets, urllib.request, urllib.error, threading, base64
from http.server import HTTPServer, ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

VISUALIZE_JOBS = {}
JOBS_LOCK = threading.Lock()

PLUGIN_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get('CLAUDE_CODE_GUI_DATA', os.path.expanduser('~/.claude-code-gui'))
PORT = int(os.environ.get('CLAUDE_CODE_GUI_PORT', '8766'))
os.makedirs(ROOT, exist_ok=True)
MARKS = os.path.join(ROOT, 'marks.json')
CLAUDE_MARKS = os.path.join(ROOT, 'claude_marks.json')
HISTORY_DIR = os.path.join(ROOT, 'history')
PAGES_FILE = os.path.join(ROOT, 'pages.json')
CURRENT_PAGE_FILE = os.path.join(ROOT, 'current_page.json')
INSTRUCTIONS_FILE = os.path.join(ROOT, 'pending_instructions.json')
FILES_DIR = os.path.join(ROOT, 'files')
FILE_REGISTRY_FILE = os.path.join(ROOT, 'file_registry.json')
os.makedirs(HISTORY_DIR, exist_ok=True)
os.makedirs(FILES_DIR, exist_ok=True)


def sanitize_filename(name):
    name = (name or '').replace('\\', '/').split('/')[-1]
    return re.sub(r'[^\w.\-]', '_', name) or 'file'


def load_file_registry():
    if os.path.exists(FILE_REGISTRY_FILE):
        with open(FILE_REGISTRY_FILE, encoding='utf-8') as f:
            return json.load(f)
    return []


def save_file_registry(items):
    with open(FILE_REGISTRY_FILE, 'w', encoding='utf-8') as f:
        json.dump(items, f, ensure_ascii=False, indent=2)


def get_openai_api_key():
    """環境変数 OPENAI_API_KEY から取得 (~/.claude/settings.json の env 経由でも可)"""
    return os.environ.get('OPENAI_API_KEY', '').strip()


def build_multipart(fields, files):
    """fields: dict, files: list of (name, filename, mime, bytes)"""
    boundary = '----mtcanvas' + secrets.token_hex(12)
    body = bytearray()
    for name, value in fields.items():
        body += f'--{boundary}\r\n'.encode()
        body += f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode()
        body += str(value).encode('utf-8')
        body += b'\r\n'
    for name, filename, mime, content in files:
        body += f'--{boundary}\r\n'.encode()
        body += f'Content-Disposition: form-data; name="{name}"; filename="{filename}"\r\n'.encode()
        body += f'Content-Type: {mime}\r\n\r\n'.encode()
        body += content
        body += b'\r\n'
    body += f'--{boundary}--\r\n'.encode()
    return bytes(body), boundary


def run_visualize_job(job_id, payload, api_key):
    """別スレッドで実行する OpenAI 画像生成。完了したら file_registry へ追加 + ジョブ状態更新。"""
    try:
        page_id = payload.get('page_id', '')
        prompt_text = payload.get('prompt', '').strip()
        ref_ids = payload.get('reference_file_ids', []) or []
        size = payload.get('size', '1024x1024')
        reg = load_file_registry()
        ref_files = []
        for fid in ref_ids:
            e = next((x for x in reg if x.get('id') == fid), None)
            if not e or e.get('source') != 'local':
                continue
            p = e.get('path', '')
            if not os.path.exists(p):
                continue
            with open(p, 'rb') as fh:
                data = fh.read()
            ref_files.append(('image[]', os.path.basename(p), e.get('mime', 'image/png'), data))
        if ref_files:
            fields = {'prompt': prompt_text, 'model': 'gpt-image-2', 'size': size, 'n': '1'}
            mp_body, boundary = build_multipart(fields, ref_files)
            headers = {'Authorization': f'Bearer {api_key}', 'Content-Type': f'multipart/form-data; boundary={boundary}'}
            req = urllib.request.Request('https://api.openai.com/v1/images/edits', data=mp_body, headers=headers, method='POST')
        else:
            payload_data = json.dumps({'prompt': prompt_text, 'model': 'gpt-image-2', 'size': size, 'n': 1}).encode('utf-8')
            headers = {'Authorization': f'Bearer {api_key}', 'Content-Type': 'application/json'}
            req = urllib.request.Request('https://api.openai.com/v1/images/generations', data=payload_data, headers=headers, method='POST')
        resp = urllib.request.urlopen(req, timeout=300).read()
        result = json.loads(resp)
        img_b64 = result['data'][0]['b64_json']
        img_bytes = base64.b64decode(img_b64)
        fid = uuid.uuid4().hex[:12]
        fname = f'visualize_{int(time.time())}.png'
        save_path = os.path.join(FILES_DIR, f'{fid}_{fname}')
        with open(save_path, 'wb') as fh:
            fh.write(img_bytes)
        entry = {
            'id': fid, 'type': 'image', 'source': 'local', 'path': save_path,
            'mime': 'image/png', 'name': fname, 'size': len(img_bytes),
            'page_id': page_id, 'opened_at': int(time.time() * 1000),
            'generated': True, 'prompt': prompt_text[:500],
        }
        reg = load_file_registry()
        reg.append(entry)
        save_file_registry(reg)
        with JOBS_LOCK:
            VISUALIZE_JOBS[job_id]['status'] = 'done'
            VISUALIZE_JOBS[job_id]['result_id'] = fid
            VISUALIZE_JOBS[job_id]['finished_at'] = int(time.time() * 1000)
    except urllib.error.HTTPError as he:
        detail = ''
        try:
            detail = he.read().decode('utf-8', errors='ignore')
        except Exception:
            pass
        with JOBS_LOCK:
            VISUALIZE_JOBS[job_id]['status'] = 'error'
            VISUALIZE_JOBS[job_id]['error'] = f'HTTP {he.code}: {detail[:300]}'
            VISUALIZE_JOBS[job_id]['finished_at'] = int(time.time() * 1000)
    except Exception as ex:
        with JOBS_LOCK:
            VISUALIZE_JOBS[job_id]['status'] = 'error'
            VISUALIZE_JOBS[job_id]['error'] = str(ex)
            VISUALIZE_JOBS[job_id]['finished_at'] = int(time.time() * 1000)


def parse_multipart(body, boundary):
    """軽量 multipart パーサ。1〜複数のファイルを {filename, content, mime} で返す"""
    sep = ('--' + boundary).encode()
    parts = body.split(sep)
    out = []
    for p in parts:
        if len(p) < 6:
            continue
        idx = p.find(b'\r\n\r\n')
        if idx < 0:
            continue
        headers = p[:idx].decode('utf-8', errors='ignore')
        content = p[idx + 4:]
        if content.endswith(b'\r\n'):
            content = content[:-2]
        if content.endswith(b'--'):
            content = content[:-2]
        if content.endswith(b'\r\n'):
            content = content[:-2]
        m = re.search(r'filename="([^"]*)"', headers)
        if not m or not m.group(1):
            continue
        ct = re.search(r'Content-Type:\s*([^\r\n;]+)', headers, re.IGNORECASE)
        out.append({
            'filename': m.group(1),
            'content': content,
            'mime': ct.group(1).strip() if ct else 'application/octet-stream',
        })
    return out


def load_instructions():
    if os.path.exists(INSTRUCTIONS_FILE):
        with open(INSTRUCTIONS_FILE, encoding='utf-8') as f:
            return json.load(f)
    return []


def save_instructions(items):
    with open(INSTRUCTIONS_FILE, 'w', encoding='utf-8') as f:
        json.dump(items, f, ensure_ascii=False, indent=2)


def get_current_page_id():
    if os.path.exists(CURRENT_PAGE_FILE):
        with open(CURRENT_PAGE_FILE, encoding='utf-8') as f:
            return json.load(f).get('page_id')
    return None


def set_current_page_id(pid):
    with open(CURRENT_PAGE_FILE, 'w', encoding='utf-8') as f:
        json.dump({'page_id': pid, 'updated_at': int(time.time()*1000)}, f)


def load_pages():
    if os.path.exists(PAGES_FILE):
        with open(PAGES_FILE, encoding='utf-8') as f:
            return json.load(f)
    return []


def save_pages(pages):
    with open(PAGES_FILE, 'w', encoding='utf-8') as f:
        json.dump(pages, f, ensure_ascii=False, indent=2)


def migrate():
    """初回起動: Welcome ページを1つだけ作成"""
    if load_pages():
        return
    base = int(time.time() * 1000)
    welcome = {"id": "p1", "title": "Welcome", "parent_id": None, "timestamp": base}
    save_pages([welcome])
    set_current_page_id("p1")


class H(BaseHTTPRequestHandler):
    def _cors(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'POST, GET, DELETE, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')

    def _ok(self, body=b'{"ok":true}', code=200):
        if isinstance(body, str):
            body = body.encode('utf-8')
        self.send_response(code); self._cors()
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.end_headers()
        self.wfile.write(body)

    def _404(self):
        self.send_response(404); self._cors(); self.end_headers()

    def do_OPTIONS(self):
        self.send_response(204); self._cors(); self.end_headers()

    def log_message(self, *args):
        pass

    def do_POST(self):
        path = urlparse(self.path).path
        n = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(n)
        if path == '/marks':
            qs = parse_qs(urlparse(self.path).query)
            pid = qs.get('page_id', ['_'])[0]
            fp = os.path.join(ROOT, f'marks_{pid}.json')
            with open(fp, 'wb') as f: f.write(body)
            return self._ok()
        if path == '/claude-marks':
            qs = parse_qs(urlparse(self.path).query)
            pid = qs.get('page_id', ['_'])[0]
            fp = os.path.join(ROOT, f'claude_marks_{pid}.json')
            with open(fp, 'wb') as f: f.write(body)
            return self._ok()
        if path == '/questions':
            qs = parse_qs(urlparse(self.path).query)
            pid = qs.get('page_id', ['_'])[0]
            fp = os.path.join(ROOT, f'claude_questions_{pid}.json')
            with open(fp, 'wb') as f: f.write(body)
            return self._ok()
        if path == '/answers':
            qs = parse_qs(urlparse(self.path).query)
            pid = qs.get('page_id', ['_'])[0]
            fp = os.path.join(ROOT, f'claude_answers_{pid}.json')
            try:
                existing = json.loads(open(fp, encoding='utf-8').read()) if os.path.exists(fp) else []
            except Exception:
                existing = []
            try:
                answer = json.loads(body.decode('utf-8'))
            except Exception as e:
                return self._ok(json.dumps({'error': str(e)}), 400)
            answer['timestamp'] = int(time.time() * 1000)
            existing.append(answer)
            with open(fp, 'w', encoding='utf-8') as f:
                json.dump(existing, f, ensure_ascii=False, indent=2)
            return self._ok()
        if path == '/files':
            ct = self.headers.get('Content-Type', '')
            if not ct.startswith('multipart/form-data'):
                return self._ok(json.dumps({'error': 'multipart required'}), 400)
            m = re.search(r'boundary=([^;]+)', ct)
            if not m:
                return self._ok(json.dumps({'error': 'no boundary'}), 400)
            files = parse_multipart(body, m.group(1).strip())
            if not files:
                return self._ok(json.dumps({'error': 'no file'}), 400)
            f0 = files[0]
            fid = uuid.uuid4().hex[:12]
            safe = sanitize_filename(f0['filename'])
            save_path = os.path.join(FILES_DIR, f'{fid}_{safe}')
            with open(save_path, 'wb') as fh:
                fh.write(f0['content'])
            qs = parse_qs(urlparse(self.path).query)
            entry = {
                'id': fid,
                'type': 'image' if f0['mime'].startswith('image/') else 'file',
                'source': 'local',
                'path': save_path,
                'mime': f0['mime'],
                'name': f0['filename'],
                'size': len(f0['content']),
                'page_id': qs.get('page_id', [''])[0],
                'opened_at': int(time.time() * 1000),
            }
            reg = load_file_registry()
            reg.append(entry)
            save_file_registry(reg)
            return self._ok(json.dumps(entry, ensure_ascii=False))
        if path == '/visualize':
            api_key = get_openai_api_key()
            if not api_key:
                return self._ok(json.dumps({'error': 'OPENAI_API_KEY 未設定'}), 500)
            try:
                d = json.loads(body.decode('utf-8'))
            except Exception:
                return self._ok('{"error":"json"}', 400)
            if not d.get('prompt', '').strip():
                return self._ok(json.dumps({'error': 'prompt が空'}), 400)
            job_id = uuid.uuid4().hex[:12]
            with JOBS_LOCK:
                VISUALIZE_JOBS[job_id] = {
                    'id': job_id,
                    'status': 'pending',
                    'page_id': d.get('page_id', ''),
                    'started_at': int(time.time() * 1000),
                    'summary': (d.get('prompt', '') or '')[:120],
                    'size': d.get('size', '1024x1024'),
                }
            threading.Thread(target=run_visualize_job, args=(job_id, d, api_key), daemon=True).start()
            return self._ok(json.dumps({'job_id': job_id, 'status': 'pending'}, ensure_ascii=False))
        if path == '/file-registry':
            try:
                d = json.loads(body.decode('utf-8'))
            except Exception:
                return self._ok('{"error":"json"}', 400)
            entry = {
                'id': uuid.uuid4().hex[:12],
                'type': d.get('type', 'image'),
                'source': d.get('source', 'url'),
                'path': d.get('path', ''),
                'name': d.get('name', d.get('path', '')),
                'mime': d.get('mime', 'image/*'),
                'page_id': d.get('page_id', ''),
                'opened_at': int(time.time() * 1000),
            }
            reg = load_file_registry()
            reg.append(entry)
            save_file_registry(reg)
            return self._ok(json.dumps(entry, ensure_ascii=False))
        if path == '/history':
            try:
                data = json.loads(body.decode('utf-8'))
            except Exception as e:
                return self._ok(json.dumps({'error': str(e)}), 400)
            ts = int(time.time() * 1000)
            entry_id = str(ts)
            edir = os.path.join(HISTORY_DIR, entry_id)
            os.makedirs(edir, exist_ok=True)
            meta = {
                'id': entry_id,
                'page_id': data.get('page_id'),
                'trigger': data.get('trigger', ''),
                'label': data.get('label', ''),
                'timestamp': ts,
            }
            with open(os.path.join(edir, 'meta.json'), 'w', encoding='utf-8') as f:
                json.dump(meta, f, ensure_ascii=False)
            with open(os.path.join(edir, 'body.svg'), 'w', encoding='utf-8') as f:
                f.write(data.get('body_svg', ''))
            return self._ok(json.dumps(meta, ensure_ascii=False))
        if path == '/pages':
            try:
                data = json.loads(body.decode('utf-8'))
            except Exception as e:
                return self._ok(json.dumps({'error': str(e)}), 400)
            ts = int(time.time() * 1000)
            new_id = "p" + str(ts)
            pages = load_pages()
            page = {
                'id': new_id,
                'title': data.get('title', '無題'),
                'parent_id': data.get('parent_id'),
                'timestamp': ts
            }
            pages.append(page)
            save_pages(pages)
            set_current_page_id(new_id)  # ★ 新規作成と同時に current 更新 → 全クライアントが自動遷移
            return self._ok(json.dumps(page, ensure_ascii=False))
        if path == '/current-page':
            try:
                d = json.loads(body.decode('utf-8'))
            except Exception:
                return self._ok('{"error":"json"}', 400)
            set_current_page_id(d.get('page_id'))
            return self._ok()
        if path == '/instructions':
            try:
                d = json.loads(body.decode('utf-8'))
            except Exception:
                return self._ok('{"error":"json"}', 400)
            items = load_instructions()
            ts = int(time.time() * 1000)
            items.append({
                'id': str(ts),
                'page_id': d.get('page_id'),
                'mark': d.get('mark'),
                'text': d.get('text', ''),
                'timestamp': ts,
            })
            save_instructions(items)
            return self._ok(json.dumps({'ok': True, 'count': len(items)}))
        self._404()

    def do_DELETE(self):
        path = urlparse(self.path).path
        if path.startswith('/history/'):
            entry_id = path[len('/history/'):]
            edir = os.path.join(HISTORY_DIR, entry_id)
            if not os.path.isdir(edir):
                return self._404()
            shutil.rmtree(edir)
            return self._ok()
        if path.startswith('/pages/'):
            page_id = path[len('/pages/'):]
            pages = [p for p in load_pages() if p['id'] != page_id]
            save_pages(pages)
            return self._ok()
        if path == '/instructions':
            save_instructions([])
            return self._ok()
        if path.startswith('/instructions/'):
            iid = path[len('/instructions/'):]
            items = [it for it in load_instructions() if it.get('id') != iid]
            save_instructions(items)
            return self._ok()
        if path == '/questions':
            qs = parse_qs(urlparse(self.path).query)
            pid = qs.get('page_id', ['_'])[0]
            fp = os.path.join(ROOT, f'claude_questions_{pid}.json')
            if os.path.exists(fp): os.remove(fp)
            return self._ok()
        if path == '/answers':
            qs = parse_qs(urlparse(self.path).query)
            pid = qs.get('page_id', ['_'])[0]
            fp = os.path.join(ROOT, f'claude_answers_{pid}.json')
            if os.path.exists(fp): os.remove(fp)
            return self._ok()
        if path.startswith('/file-registry/'):
            fid = path[len('/file-registry/'):]
            reg = load_file_registry()
            target = next((e for e in reg if e.get('id') == fid), None)
            reg = [e for e in reg if e.get('id') != fid]
            save_file_registry(reg)
            # ローカルファイル本体も削除
            if target and target.get('source') == 'local' and os.path.exists(target.get('path', '')):
                try: os.remove(target['path'])
                except Exception: pass
            return self._ok()
        self._404()

    def do_GET(self):
        url = urlparse(self.path)
        path = url.path
        qs = parse_qs(url.query)
        # 静的ファイル: canvas.html (プラグインに同梱)
        if path in ('/', '/canvas.html', '/canvas'):
            fp = os.path.join(PLUGIN_DIR, 'canvas.html')
            if not os.path.exists(fp):
                return self._404()
            self.send_response(200); self._cors()
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            with open(fp, 'rb') as f:
                data = f.read()
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if path == '/marks':
            pid = qs.get('page_id', ['_'])[0]
            fp = os.path.join(ROOT, f'marks_{pid}.json')
            return self._ok(open(fp, 'rb').read() if os.path.exists(fp) else b'[]')
        if path == '/claude-marks':
            pid = qs.get('page_id', ['_'])[0]
            fp = os.path.join(ROOT, f'claude_marks_{pid}.json')
            return self._ok(open(fp, 'rb').read() if os.path.exists(fp) else b'[]')
        if path == '/questions':
            pid = qs.get('page_id', ['_'])[0]
            fp = os.path.join(ROOT, f'claude_questions_{pid}.json')
            return self._ok(open(fp, 'rb').read() if os.path.exists(fp) else b'[]')
        if path == '/answers':
            pid = qs.get('page_id', ['_'])[0]
            fp = os.path.join(ROOT, f'claude_answers_{pid}.json')
            return self._ok(open(fp, 'rb').read() if os.path.exists(fp) else b'[]')
        if path == '/file-registry':
            items = load_file_registry()
            pid = qs.get('page_id', [None])[0]
            if pid:
                items = [it for it in items if it.get('page_id') == pid]
            return self._ok(json.dumps(items, ensure_ascii=False))
        if path.startswith('/visualize/jobs/'):
            jid = path[len('/visualize/jobs/'):]
            with JOBS_LOCK:
                job = VISUALIZE_JOBS.get(jid)
            if not job:
                return self._404()
            return self._ok(json.dumps(job, ensure_ascii=False))
        if path == '/visualize/jobs':
            page_id = qs.get('page_id', [None])[0]
            active_only = qs.get('active', ['0'])[0] == '1'
            with JOBS_LOCK:
                jobs = list(VISUALIZE_JOBS.values())
            if page_id:
                jobs = [j for j in jobs if j.get('page_id') == page_id]
            if active_only:
                jobs = [j for j in jobs if j.get('status') == 'pending']
            return self._ok(json.dumps(jobs, ensure_ascii=False))
        if path.startswith('/files/'):
            fid = path[len('/files/'):]
            entry = next((e for e in load_file_registry() if e.get('id') == fid), None)
            if not entry or entry.get('source') != 'local' or not os.path.exists(entry.get('path', '')):
                return self._404()
            self.send_response(200); self._cors()
            mime = entry.get('mime') or mimetypes.guess_type(entry['path'])[0] or 'application/octet-stream'
            self.send_header('Content-Type', mime)
            with open(entry['path'], 'rb') as f:
                data = f.read()
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if path == '/pages':
            return self._ok(json.dumps(load_pages(), ensure_ascii=False))
        if path == '/current-page':
            return self._ok(json.dumps({'page_id': get_current_page_id()}))
        if path == '/instructions':
            return self._ok(json.dumps(load_instructions(), ensure_ascii=False))
        if path.startswith('/pages/'):
            page_id = path[len('/pages/'):]
            page = next((p for p in load_pages() if p['id'] == page_id), None)
            if not page:
                return self._404()
            return self._ok(json.dumps(page, ensure_ascii=False))
        if path == '/history':
            entries = []
            page_filter = qs.get('page_id', [None])[0]
            for d in sorted(os.listdir(HISTORY_DIR)):
                mp = os.path.join(HISTORY_DIR, d, 'meta.json')
                if os.path.exists(mp):
                    with open(mp, encoding='utf-8') as f:
                        meta = json.load(f)
                    if page_filter and meta.get('page_id') != page_filter:
                        continue
                    entries.append(meta)
            return self._ok(json.dumps(entries, ensure_ascii=False))
        if path.startswith('/history/'):
            entry_id = path[len('/history/'):]
            edir = os.path.join(HISTORY_DIR, entry_id)
            if not os.path.isdir(edir):
                return self._404()
            with open(os.path.join(edir, 'meta.json'), encoding='utf-8') as f:
                meta = json.load(f)
            bsp = os.path.join(edir, 'body.svg')
            meta['body_svg'] = open(bsp, encoding='utf-8').read() if os.path.exists(bsp) else ''
            return self._ok(json.dumps(meta, ensure_ascii=False))
        self._404()


if __name__ == '__main__':
    migrate()
    print(f'claude-code-gui server on http://127.0.0.1:{PORT}/canvas.html  (data: {ROOT})', flush=True)
    ThreadingHTTPServer(('127.0.0.1', PORT), H).serve_forever()
