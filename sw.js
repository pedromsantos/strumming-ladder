// The Strumming Ladder's service worker: once the page has been opened, it opens again with no network, and it can be
// installed as an app. The page's script registers it (js/offline.js); the generator copies this file beside the page
// as sw.js (build.py --public). It is not bundled into the page, and runs in the worker's scope, not the page's.
//
// - The page: from the network, so a reader always gets the newest version; its copy here is updated each time. With
//   no network, or no answer within four seconds, the copy kept here (if any; the network's answer, when it comes,
//   still updates the copy).
// - The icons and the manifest: the copy kept here, refreshed from the network for next time.
// - Anything from another site (the visit counter): left to the browser.
//
// The types: the checker knows the page's (DOM) types, not a worker's, so the few used here are written out.
/** @typedef {Event & { waitUntil(p: Promise<unknown>): void }} ExtendableEvent */
/** @typedef {ExtendableEvent & { request: Request, respondWith(r: Promise<Response>): void }} FetchEvent */
/** @typedef {{ skipWaiting(): Promise<void>, clients: { claim(): Promise<void> }, registration: { scope: string } }} Worker */
const worker = /** @type {Worker} */ (/** @type {unknown} */ (self));
const CACHE = 'strumming-ladder';
const PAGE = new URL('./', worker.registration.scope).href;
const FILES = [
  PAGE,
  'manifest.webmanifest',
  'icon-192.png',
  'icon-512.png',
  'icon-maskable.png',
  'apple-touch-icon.png',
];
const WAIT = 4000;

self.addEventListener('install', function (ev) {
  const e = /** @type {ExtendableEvent} */ (ev);
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(FILES)).then(() => worker.skipWaiting()));
});

self.addEventListener('activate', function (ev) {
  const e = /** @type {ExtendableEvent} */ (ev);
  e.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(
      () => worker.clients.claim(),
    ),
  );
});

/**
 * The network's answer, and a copy of it kept under key when it is a good one.
 * @param {Request} req
 * @param {string} key
 */
function fetchAndKeep(req, key) {
  return fetch(req).then(function (r) {
    if (r.ok && r.type === 'basic') {
      const copy = r.clone();
      caches.open(CACHE).then((c) => c.put(key, copy));
    }
    return r;
  });
}

self.addEventListener('fetch', function (ev) {
  const e = /** @type {FetchEvent} */ (ev), req = e.request;
  if (req.method !== 'GET' || new URL(req.url).origin !== location.origin) return;
  if (req.mode === 'navigate') {
    const net = fetchAndKeep(req, PAGE);
    e.waitUntil(net.catch(() => null));
    e.respondWith(
      new Promise(function (resolve) {
        let done = false;
        /** @param {Response | undefined} r */
        const answer = function (r) {
          if (r && !done) {
            done = true;
            resolve(r);
          }
        };
        const kept = () => caches.match(PAGE);
        const timer = setTimeout(() => kept().then(answer), WAIT);
        net.then(
          function (r) {
            clearTimeout(timer);
            answer(r);
          },
          function () {
            clearTimeout(timer);
            kept().then((r) => answer(r || Response.error()));
          },
        );
      }),
    );
    return;
  }
  const key = new URL(req.url).href;
  const fresh = fetchAndKeep(req, key);
  e.waitUntil(fresh.catch(() => null));
  e.respondWith(caches.match(req).then((hit) => hit || fresh));
});
