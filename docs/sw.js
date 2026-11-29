// Lets Windows (Edge/Chrome) and Android install Mara Hub as an app.
// Network only: posts and settings are always live, nothing is cached.
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
self.addEventListener('fetch', () => {});
