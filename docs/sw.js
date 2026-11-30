// Lets Windows (Edge/Chrome), Android and iPhone install the Model Hub as an app.
// Network only: posts and settings are always live, nothing is cached.
// Also shows the phone alerts the hourly run sends (web push), with the to-review count as the icon badge.
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
self.addEventListener('fetch', () => {});

self.addEventListener('push', e => {
  let d = {};
  try { d = e.data ? e.data.json() : {}; } catch (x) { d = { body: e.data ? e.data.text() : '' }; }
  const jobs = [self.registration.showNotification(d.title || 'Model Hub', {
    body: d.body || '', icon: 'icon-192.png', badge: 'icon-192.png', tag: d.tag || 'hub', renotify: true,
    data: { url: d.url || './' }
  })];
  if (self.navigator && self.navigator.setAppBadge && typeof d.badge === 'number') {
    jobs.push((d.badge ? self.navigator.setAppBadge(d.badge) : self.navigator.clearAppBadge()).catch(() => {}));
  }
  e.waitUntil(Promise.all(jobs));
});

self.addEventListener('notificationclick', e => {
  e.notification.close();
  const url = new URL((e.notification.data && e.notification.data.url) || './', self.registration.scope).href;
  e.waitUntil(self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(list => {
    for (const w of list) {
      if ('focus' in w) return (w.navigate ? w.navigate(url).catch(() => w) : Promise.resolve(w)).then(c => (c || w).focus());
    }
    return self.clients.openWindow(url);
  }));
});
