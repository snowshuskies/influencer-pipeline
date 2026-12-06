"""Instahoor Model Builder - the app window.

The window is a small web page (ui/index.html) shown by Windows' own Edge WebView2;
every button calls a method on Api below."""
import json, os, sys, threading

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine


class Api:
    def __init__(self):
        self._window = None
        self._eng = engine.Engine(notify=self._notify)

    def _notify(self, event, data):
        if self._window:
            self._window.evaluate_js(f'window.mb && window.mb.on({json.dumps(event)}, {json.dumps(data)})')

    # everything the page can call
    def status(self): return self._eng.status()
    def sliders(self): return self._eng.sliders
    def list_models(self): return self._eng.list_models()
    def load_model(self, folder): return self._eng.load_model(folder)
    def create_model(self, name): return self._eng.create_model(name)
    def save_spec(self, spec): return self._eng.save_spec(spec)
    def describe(self, spec, text): return self._eng.describe(spec, text)
    def undo(self, folder): return self._eng.undo(folder)
    def build(self, spec, mode, shots=''): return self._eng.build(spec, mode, shots)
    def cancel(self): return self._eng.cancel()
    def finish_quote(self, folder, names): return self._eng.finish_quote(folder, names)
    def finish(self, folder, names, cap): return self._eng.finish(folder, names, cap)
    def save_settings(self, changes): return self._eng.save_settings(changes)
    def install_blender(self): return self._eng.install_blender()
    def open_folder(self, folder=''): return self._eng.open_folder(folder)
    def check_update(self): return self._eng.check_update()

    def install_update(self, url):
        r = self._eng.install_update(url)
        if r.get('quit'):
            threading.Timer(1.0, self._window.destroy).start()
        return r

    def pick_folder(self):
        r = self._window.create_file_dialog(webview.FOLDER_DIALOG)
        return r[0] if r else ''


def selftest(path):
    """Used by the build machine: proves the packaged app starts and finds its files, without a window."""
    e = engine.Engine()
    res = {'version': engine.VERSION, 'sliders': len(e.sliders), 'blender_dir': os.path.isdir(engine.BLENDER_DIR),
           'ui': os.path.exists(os.path.join(engine.UI_DIR, 'index.html')),
           'targets': len(os.listdir(os.path.join(engine.BLENDER_DIR, 'assets', 'targets')))}
    json.dump(res, open(path, 'w'))


def main():
    import webview  # pywebview (only needed for the window)
    globals()['webview'] = webview
    if '--selftest' in sys.argv:
        return selftest(sys.argv[sys.argv.index('--selftest') + 1])
    api = Api()
    api._window = webview.create_window('Instahoor Model Builder', os.path.join(engine.UI_DIR, 'index.html'),
                                       js_api=api, width=1360, height=860, min_size=(1024, 680),
                                       background_color='#141210')
    webview.start(debug='--debug' in sys.argv)


if __name__ == '__main__':
    main()
