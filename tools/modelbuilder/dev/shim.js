// dev only: makes window.pywebview.api talk to dev/serve.py
window.pywebview = {api: new Proxy({}, {get: (_, name) => (...args) => fetch('/api/' + name, {method: 'POST', body: JSON.stringify(args)}).then(r => r.json())})};
(async function poll() { try { const ev = await (await fetch('/events')).json(); ev.forEach(([e, d]) => window.mb && window.mb.on(e, d)); } catch (e) {} setTimeout(poll, 50); })();
window.addEventListener('DOMContentLoaded', () => setTimeout(() => window.dispatchEvent(new Event('pywebviewready')), 50));
