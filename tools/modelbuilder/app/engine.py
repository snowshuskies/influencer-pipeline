"""Everything the window asks for: models, specs, Blender runs, photo finish, settings, updates.
Plain Python with no extra packages, so it is easy to test and to package."""
import base64, glob, json, os, re, shutil, subprocess, sys, threading, time, urllib.request
from datetime import datetime, timezone

import catalog
import secrets_store
import describe

VERSION = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'VERSION')).read().strip() \
    if os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'VERSION')) else 'dev'
REPO = 'snowshuskies/influencer-pipeline'
IS_WIN = sys.platform == 'win32'

# Photo finish pricing (Nano Banana 2.1, 2K, list price Nov 2026). The quote is also the hard cap.
FINISH_PRICE = 0.0504
DEFAULT_IMAGE_MODEL = 'gemini-nano-banana-2.1'


def base_dir():
    """Where the app's own files are (works both from source and inside the packaged .exe)."""
    if getattr(sys, 'frozen', False):
        return getattr(sys, '_MEIPASS', os.path.dirname(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


BLENDER_DIR = os.path.join(base_dir(), 'blender')
UI_DIR = os.path.join(base_dir(), 'app', 'ui') if not getattr(sys, 'frozen', False) else os.path.join(base_dir(), 'ui')


def app_data():
    root = os.environ.get('APPDATA') or os.path.expanduser('~/.config')
    d = os.path.join(root, 'Instahoor Model Builder')
    os.makedirs(d, exist_ok=True)
    return d


def now():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def safe_name(name):
    name = re.sub(r'[<>:"/\\|?*]+', '', name).strip().strip('.')
    return name[:40] or 'New model'


class Engine:
    def __init__(self, notify=lambda event, data: None):
        self.notify = notify               # pushes progress to the window
        self.sliders = catalog.load(os.path.join(BLENDER_DIR, 'assets', 'target.json'))
        self.settings_path = os.path.join(app_data(), 'settings.json')
        self.settings = self._load_settings()
        self.job = None                    # running Blender process
        self.cancel_flag = False
        self.lock = threading.Lock()

    # ---------- settings ----------
    def _load_settings(self):
        s = {'portfolios': r'C:\Instahoor\Portfolios' if IS_WIN else os.path.expanduser('~/Instahoor/Portfolios'),
             'blender': '', 'use_gpu': True, 'image_model': DEFAULT_IMAGE_MODEL, 'last_model': ''}
        try:
            s.update(json.load(open(self.settings_path, encoding='utf-8')))
        except Exception:
            pass
        return s

    def save_settings(self, changes):
        for k in ('portfolios', 'blender', 'use_gpu', 'image_model', 'last_model'):
            if k in changes:
                self.settings[k] = changes[k]
        if changes.get('gemini_key') is not None:
            key = changes['gemini_key'].strip()
            if key:
                secrets_store.save('gemini_key', key)
            else:
                secrets_store.delete('gemini_key')
        json.dump(self.settings, open(self.settings_path, 'w', encoding='utf-8'), indent=2)
        return self.status()

    def status(self):
        b = self.find_blender()
        return {'version': VERSION, 'settings': self.settings, 'blender': b,
                'has_key': bool(secrets_store.load('gemini_key')), 'finish_price': FINISH_PRICE,
                'portfolio_count': 42}

    # ---------- Blender ----------
    def find_blender(self):
        cands = []
        if self.settings.get('blender'):
            cands.append(self.settings['blender'])
        if IS_WIN:
            for root in (os.environ.get('ProgramFiles', r'C:\Program Files'), os.environ.get('LOCALAPPDATA', '')):
                cands += sorted(glob.glob(os.path.join(root, 'Blender Foundation', '*', 'blender.exe')), reverse=True)
                cands += sorted(glob.glob(os.path.join(root, 'Programs', 'Blender Foundation', '*', 'blender.exe')), reverse=True)
        found = shutil.which('blender')
        if found:
            cands.append(found)
        for c in cands:
            if c and os.path.exists(c):
                return c
        return ''

    def install_blender(self):
        """One click: installs free Blender with Windows' own installer (winget)."""
        if not IS_WIN:
            return {'ok': False, 'message': 'Blender install only works on Windows.'}
        self.notify('stage', {'text': 'Installing Blender (free). Windows may ask for permission: click Yes.'})
        r = subprocess.run(['winget', 'install', '--id', 'BlenderFoundation.Blender', '-e', '--silent',
                            '--accept-package-agreements', '--accept-source-agreements'],
                           capture_output=True, text=True, creationflags=0x08000000)
        b = self.find_blender()
        return {'ok': bool(b), 'blender': b,
                'message': 'Blender is ready.' if b else 'Blender did not install. ' + (r.stdout[-300:] or r.stderr[-300:])}

    # ---------- models ----------
    def root(self):
        os.makedirs(self.settings['portfolios'], exist_ok=True)
        return self.settings['portfolios']

    def model_dir(self, name):
        return os.path.join(self.root(), safe_name(name), '3D model')

    def list_models(self):
        out = []
        for spec in sorted(glob.glob(os.path.join(self.root(), '*', '3D model', 'model_spec.json'))):
            d = os.path.dirname(spec)
            try:
                s = json.load(open(spec, encoding='utf-8'))
            except Exception:
                continue
            thumb = self._first_image(d)
            out.append({'name': s.get('display_name') or os.path.basename(os.path.dirname(d)),
                        'folder': os.path.basename(os.path.dirname(d)), 'updated': s.get('updated', ''),
                        'thumb': self._data_url(thumb, 240) if thumb else '',
                        'renders': len(glob.glob(os.path.join(d, 'renders', '*.jpg'))),
                        'finished': len(glob.glob(os.path.join(d, 'finished', '*.jpg')))})
        return out

    def _first_image(self, d):
        for sub in ('finished', 'renders', 'preview'):
            for n in ('head-turn+0', 'head-turn+35', 'half+20'):
                p = os.path.join(d, sub, n + '.jpg')
                if os.path.exists(p):
                    return p
        return ''

    def new_spec(self, name):
        s = json.load(open(os.path.join(BLENDER_DIR, 'example_spec.json'), encoding='utf-8'))
        s.update({'model_id': re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-') or 'model',
                  'display_name': name, 'folder_name': safe_name(name), 'note': '', 'sliders': dict(catalog.STARTING_FACE),
                  'face': {}, 'created': now(), 'updated': now()})
        s['marks'] = []
        return s

    def load_model(self, folder):
        p = os.path.join(self.root(), folder, '3D model', 'model_spec.json')
        s = with_defaults(json.load(open(p, encoding='utf-8')))
        self.settings['last_model'] = folder
        self.save_settings({})
        return {'spec': s, 'images': self.images(folder)}

    def create_model(self, name):
        name = name.strip()
        folder = safe_name(name)
        if os.path.exists(os.path.join(self.root(), folder, '3D model', 'model_spec.json')):
            return {'ok': False, 'message': f'There is already a model called {folder}.'}
        s = self.new_spec(name)
        self.save_spec(s)
        return {'ok': True, 'folder': folder, **self.load_model(folder)}

    def describe(self, spec, text):
        """'5'10\" blonde, blue eyes, 150 lb, C cup, in heels' -> her settings (local, free)."""
        spec = with_defaults(spec)
        notes = describe.apply(spec, text)
        return {'spec': spec, 'notes': notes}

    def save_spec(self, spec):
        spec['updated'] = now()
        spec['face'] = catalog.to_targets(self.sliders, spec.get('sliders', {}))
        d = self.model_dir(spec['folder_name'])
        os.makedirs(d, exist_ok=True)
        p = os.path.join(d, 'model_spec.json')
        if os.path.exists(p):   # keep the previous version: every change can be undone
            hist = os.path.join(d, 'history'); os.makedirs(hist, exist_ok=True)
            shutil.copy(p, os.path.join(hist, datetime.now().strftime('model_spec-%Y%m%d-%H%M%S.json')))
            olds = sorted(glob.glob(os.path.join(hist, '*.json')))
            for old in olds[:-30]:
                os.remove(old)
        tmp = p + '.tmp'
        json.dump(spec, open(tmp, 'w', encoding='utf-8'), indent=2)
        os.replace(tmp, p)
        return {'ok': True, 'updated': spec['updated']}

    def undo(self, folder):
        hist = sorted(glob.glob(os.path.join(self.root(), folder, '3D model', 'history', '*.json')))
        if not hist:
            return {'ok': False, 'message': 'Nothing to undo.'}
        p = os.path.join(self.root(), folder, '3D model', 'model_spec.json')
        shutil.copy(hist[-1], p); os.remove(hist[-1])
        return {'ok': True, **self.load_model(folder)}

    def images(self, folder):
        d = os.path.join(self.root(), folder, '3D model')
        res = {}
        for sub in ('preview', 'renders', 'finished'):
            res[sub] = [{'name': os.path.splitext(os.path.basename(p))[0], 'path': p,
                         'url': self._data_url(p, 520), 'time': os.path.getmtime(p)}
                        for p in sorted(glob.glob(os.path.join(d, sub, '*.jpg')))]
        fm = os.path.join(d, 'facemap.jpg')
        res['facemap'] = {'url': self._data_url(fm, 800), 'info': json.load(open(os.path.join(d, 'facemap.json')))} \
            if os.path.exists(fm) and os.path.exists(os.path.join(d, 'facemap.json')) else None
        res['costs'] = self.model_costs(folder)
        return res

    @staticmethod
    def _data_url(path, size):
        try:
            from PIL import Image
            import io
            im = Image.open(path); im.thumbnail((size, size * 2))
            b = io.BytesIO(); im.convert('RGB').save(b, 'JPEG', quality=86)
            data = b.getvalue()
        except Exception:
            data = open(path, 'rb').read()
        return 'data:image/jpeg;base64,' + base64.b64encode(data).decode()

    def open_folder(self, folder):
        d = os.path.join(self.root(), folder, '3D model') if folder else self.root()
        os.makedirs(d, exist_ok=True)
        if IS_WIN:
            os.startfile(d)
        return {'ok': True, 'path': d}

    # ---------- building ----------
    def build(self, spec, mode, shots=''):
        """mode: facemap | preview | portfolio. Runs Blender in the background; progress goes to the window."""
        with self.lock:
            if self.job:
                return {'ok': False, 'message': 'A build is already running.'}
            blender = self.find_blender()
            if not blender:
                return {'ok': False, 'need_blender': True, 'message': 'Blender is not installed yet.'}
            self.save_spec(spec)
            out = self.model_dir(spec['folder_name'])
            if mode == 'portfolio':
                shutil.rmtree(os.path.join(out, 'renders'), ignore_errors=True)
            cmd = [blender, '--background', '--factory-startup', '--python', os.path.join(BLENDER_DIR, 'build_model.py'),
                   '--', '--spec', os.path.join(out, 'model_spec.json'), '--out', out, '--mode', mode]
            if shots:
                cmd += ['--shots', shots]
            if self.settings.get('use_gpu', True):
                cmd.append('--gpu')
            self.cancel_flag = False
            kw = {'creationflags': 0x08000000} if IS_WIN else {}
            self.job = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                        encoding='utf-8', errors='replace', **kw)
        threading.Thread(target=self._watch, args=(self.job, spec['folder_name'], mode, out), daemon=True).start()
        return {'ok': True}

    def _watch(self, proc, folder, mode, out):
        total, tail, started = 1, [], time.time()
        log = open(os.path.join(out, 'build.log'), 'w', encoding='utf-8')
        for line in proc.stdout:
            log.write(line)
            tail = (tail + [line.rstrip()])[-25:]
            if not line.startswith('MB:'):
                continue
            kind, _, rest = line[3:].strip().partition(' ')
            if kind == 'STAGE':
                self.notify('stage', {'text': rest})
            elif kind == 'TOTAL':
                total = int(rest)
                self.notify('progress', {'done': 0, 'total': total, 'mode': mode})
            elif kind == 'SHOT':
                i, name, path = rest.split(' ', 2)
                el = time.time() - started
                self.notify('shot', {'done': int(i), 'total': total, 'name': name, 'mode': mode,
                                     'url': self._data_url(path, 520), 'path': path,
                                     'eta': round(el / int(i) * (total - int(i)))})
            elif kind == 'ERROR':
                self.notify('error', {'text': rest})
        proc.wait()
        log.close()
        self.job = None
        ok = proc.returncode == 0 and not self.cancel_flag
        if ok and mode == 'portfolio':
            self._log_cost(folder, 'blender portfolio', 0.0, shots=total)
        self.notify('finished', {'ok': ok, 'mode': mode, 'cancelled': self.cancel_flag,
                                 'message': '' if ok else '\n'.join(tail[-6:]), 'images': self.images(folder)})

    def cancel(self):
        self.cancel_flag = True
        if self.job:
            self.job.terminate()
        return {'ok': True}

    # ---------- photo finish (paid, Gemini) ----------
    def finish_quote(self, folder, names):
        n = len(names)
        return {'count': n, 'price': FINISH_PRICE, 'cap': round(n * FINISH_PRICE, 2), 'model': self.settings['image_model']}

    def finish(self, folder, names, cap):
        """Turns Blender renders into real-looking photos. Stops before spending more than `cap` dollars."""
        key = secrets_store.load('gemini_key')
        if not key:
            return {'ok': False, 'need_key': True, 'message': 'Add your Google AI Studio key in Settings first.'}
        if self.job:
            return {'ok': False, 'message': 'Wait for the current build to finish.'}
        self.job = 'finish'
        threading.Thread(target=self._finish_run, args=(folder, names, float(cap), key), daemon=True).start()
        return {'ok': True}

    def _finish_prompt(self, spec):
        marks = '; '.join(f"a small {m.get('kind', 'mole')} on her {m['side']} side, {m['out_mm']} mm from the middle of her face "
                          f"and {abs(m['up_mm'])} mm {'below' if m['up_mm'] < 0 else 'above'} her eyes" for m in spec.get('marks', []))
        who = f"She is: {spec['description']}. " if spec.get('description') else ''
        return ("Image 1 is a 3D render of a fictional woman. Turn it into a real photograph of the same woman, taken with a "
                f"full-frame camera. {who}"
                "Keep exactly from the render: her face shape and proportions, eye colour, hair colour (including any darker roots), "
                "length and parting, her body proportions and build, the type and colour of her clothes and shoes, the camera angle "
                "and framing, and the lighting direction. "
                f"Keep her identity marks exactly where they are: {marks or 'none'}. Do not add any other moles, tattoos or marks. "
                "Make it a real photo: real skin with fine pores and natural tone variation (no plastic or CGI look), soft natural "
                "make-up, real hair strands with a few flyaways, natural eyes with catchlights and real lashes, real fabric with clean "
                "hems and natural folds, natural relaxed hands. A relaxed, confident expression. Professional photo studio. "
                "Adult woman, tasteful. No text, no watermark.")

    def _finish_run(self, folder, names, cap, key):
        d = os.path.join(self.root(), folder, '3D model')
        spec = json.load(open(os.path.join(d, 'model_spec.json'), encoding='utf-8'))
        os.makedirs(os.path.join(d, 'finished'), exist_ok=True)
        spent, done = 0.0, 0
        prompt = self._finish_prompt(spec)
        board = self._board(folder)
        first = None
        self.notify('progress', {'done': 0, 'total': len(names), 'mode': 'finish'})
        try:
            for name in names:
                if self.cancel_flag:
                    break
                if spent + FINISH_PRICE > cap + 1e-9:
                    self.notify('error', {'text': f'Stopped at the ${cap:.2f} cap you approved.'})
                    break
                src = os.path.join(d, 'renders', name + '.jpg')
                if not os.path.exists(src):
                    src = os.path.join(d, 'preview', name + '.jpg')
                ident = board or first
                refs = [open(src, 'rb').read()] + ([open(ident, 'rb').read()] if ident else [])
                self.notify('stage', {'text': f'Photo finish: {name}'})
                img = gemini_image(key, self.settings['image_model'], prompt + (
                    ' Image 2 is a real photo of this same woman: match her face, eyes, hair and marks to it exactly.' if ident else ''), refs)
                spent += FINISH_PRICE
                self._log_cost(folder, 'photo finish', FINISH_PRICE, shot=name, model=self.settings['image_model'])
                path = os.path.join(d, 'finished', name + '.jpg')
                open(path, 'wb').write(img)
                first = first or path   # the first finished photo keeps every later one the same woman
                done += 1
                self.notify('shot', {'done': done, 'total': len(names), 'name': name, 'mode': 'finish',
                                     'url': self._data_url(path, 520), 'path': path, 'eta': 0})
            ok, msg = True, ''
        except Exception as e:
            ok, msg = False, str(e)[:400]
        self.job = None
        self.notify('finished', {'ok': ok, 'mode': 'finish', 'message': msg, 'spent': round(spent, 2),
                                 'images': self.images(folder)})

    def _board(self, folder):
        for p in ('Character board/board.jpg', 'Character board/face.jpg', 'board.jpg'):
            f = os.path.join(self.root(), folder, *p.split('/'))
            if os.path.exists(f):
                return f
        return ''

    # ---------- costs (same idea as the pipeline's costs.jsonl) ----------
    def _log_cost(self, folder, what, usd, **extra):
        p = os.path.join(self.root(), folder, '3D model', 'costs.jsonl')
        with open(p, 'a', encoding='utf-8') as fh:
            fh.write(json.dumps({'time': now(), 'what': what, 'usd': round(usd, 4), **extra}) + '\n')

    def model_costs(self, folder):
        p = os.path.join(self.root(), folder, '3D model', 'costs.jsonl')
        total = 0.0
        if os.path.exists(p):
            for line in open(p, encoding='utf-8'):
                try:
                    total += json.loads(line).get('usd', 0)
                except Exception:
                    pass
        return round(total, 2)

    # ---------- updates ----------
    def check_update(self):
        try:
            rel = latest_release()
        except Exception as e:
            return {'ok': False, 'message': f'Could not check for updates ({e}).'}
        if not rel:
            return {'ok': True, 'newer': False}
        return {'ok': True, 'newer': newer(rel['version'], VERSION), **rel}

    def install_update(self, url):
        if not IS_WIN:
            return {'ok': False, 'message': 'Updates install on Windows only.'}
        dst = os.path.join(os.environ.get('TEMP', app_data()), 'InstahoorModelBuilder-Setup.exe')
        urllib.request.urlretrieve(url, dst)
        subprocess.Popen([dst, '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/RELAUNCH=1'])
        return {'ok': True, 'quit': True}


DEFAULTS = {'body': {'ethnicity': {'caucasian': 0.34, 'african': 0.33, 'asian': 0.33}, 'proportions': 1.0, 'weight': 0.0, 'muscle': 0.0, 'cup': 0.0, 'firmness': 0.0, 'legs_in_deg': 4, 'arms_down_deg': 38},
            'shoes': {'heel_cm': 0, 'rgb': [0.03, 0.025, 0.025]},
            'outfit': {'style': 'tee-jeans'},
            'makeup': {'eyeshadow': 0.25, 'eyeshadow_rgb': [0.3, 0.22, 0.19], 'lash_line': 0.5}}


def with_defaults(spec):
    """Fills settings added in later versions, so older models still open."""
    for k, d in DEFAULTS.items():
        spec.setdefault(k, {})
        for kk, v in d.items():
            spec[k].setdefault(kk, v)
    spec.setdefault('description', '')
    return spec


def latest_release():
    req = urllib.request.Request(f'https://api.github.com/repos/{REPO}/releases?per_page=20',
                                 headers={'Accept': 'application/vnd.github+json', 'User-Agent': 'instahoor-model-builder'})
    rels = json.load(urllib.request.urlopen(req, timeout=15))
    for r in rels:
        if r.get('tag_name', '').startswith('modelbuilder-v') and not r.get('draft') and not r.get('prerelease'):
            asset = next((a for a in r.get('assets', []) if a['name'].endswith('.exe')), None)
            if asset:
                return {'version': r['tag_name'][len('modelbuilder-v'):], 'url': asset['browser_download_url'],
                        'notes': (r.get('body') or '')[:600]}
    return None


def newer(a, b):
    def parts(v):
        return [int(x) for x in re.findall(r'\d+', v)] or [0]
    return b != 'dev' and parts(a) > parts(b)


def gemini_image(key, model, prompt, refs, size='2K'):
    parts = [{'inline_data': {'mime_type': 'image/jpeg', 'data': base64.b64encode(r).decode()}} for r in refs]
    body = {'contents': [{'role': 'user', 'parts': parts + [{'text': prompt}]}],
            'generationConfig': {'responseModalities': ['IMAGE'], 'imageConfig': {'aspectRatio': '4:5', 'imageSize': size}}}
    req = urllib.request.Request(f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent',
                                 data=json.dumps(body).encode(), method='POST',
                                 headers={'x-goog-api-key': key, 'Content-Type': 'application/json'})
    try:
        r = json.load(urllib.request.urlopen(req, timeout=180))
    except urllib.error.HTTPError as e:
        raise RuntimeError(f'Google said: {e.code} {e.read()[:200].decode(errors="replace")}')
    for c in r.get('candidates', []):
        for p in c.get('content', {}).get('parts', []):
            blob = p.get('inlineData') or p.get('inline_data')
            if blob:
                return base64.b64decode(blob['data'])
    raise RuntimeError('Google returned no picture (often a safety block). Nothing was saved.')
