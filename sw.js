// The Strumming Ladder's service worker: once the page has been opened, it opens again with no network, and it can be
// installed as an app. The page's script registers it (js/offline.js); the generator copies this file beside the page
// as sw.js: as it is beside the public page (build.py --public), and beside the wiki's page with START and PAGES
// written in (build.py, app_files()). It is not bundled into the page, and runs in the worker's scope, not the page's.
//
// - The public page: from the network, so a reader always gets the newest version; its copy here is updated each time.
//   With no network, or no answer within four seconds, the copy kept here (if any; the network's answer, when it comes,
//   still updates the copy).
// - The wiki's page and its song pages (PAGES, which the public page has none of): all fetched when the worker
//   installs, and then served from the copies kept here, network or not, as the computer that serves them is often out
//   of reach. Each copy is kept under its page's address and a hash of the page, which the build writes in PAGES: a
//   build that changes a page changes this file, so the browser installs it again, and that fetches only the pages
//   whose hash changed. An install cut short keeps the pages it got, so the next one fetches only the rest.
// - The icons and the manifest: the copy kept here, refreshed from the network for next time.
// - Anything from another site (the visit counter): left to the browser.
//
// The types: the checker knows the page's (DOM) types, not a worker's, so the few used here are written out.
/** @typedef {Event & { waitUntil(p: Promise<unknown>): void }} ExtendableEvent */
/** @typedef {ExtendableEvent & { request: Request, respondWith(r: Promise<Response>): void }} FetchEvent */
/** @typedef {{ skipWaiting(): Promise<void>, clients: { claim(): Promise<void> }, registration: { scope: string } }} Worker */
const worker = /** @type {Worker} */ (/** @type {unknown} */ (self));
const CACHE = 'strumming-ladder';
// The page the app opens on, and the pages kept whole, each as [its path from here, its hash]: build.py writes the
// wiki's in, each on its line as it is here.
const START = './';
/** @type {[string, string][]} */
const PAGES = [];
// A folder's index.html is kept and looked up as the folder: some servers (Tailscale Serve) answer index.html with a
// redirect to the folder, and a browser will not open a page from a redirect kept here.
/** @param {URL} url */
const asFolder = function (url) {
  url.pathname = url.pathname.replace(/\/index\.html$/, '/');
  return url;
};
const KEPT = new Map(PAGES.map(([path, hash]) => [asFolder(new URL(path, worker.registration.scope)).href, hash]));
const PAGE = new URL(START, worker.registration.scope).href;
const FILES = [
  ...(KEPT.has(PAGE) ? [] : [PAGE]),
  'manifest.webmanifest',
  'icon-192.png',
  'icon-512.png',
  'icon-maskable.png',
  'apple-touch-icon.png',
];
const WAIT = 4000;

/**
 * The key a kept page's copy is kept under: its address and its hash.
 * @param {string} url
 * @param {string} hash
 */
const keptKey = (url, hash) => url + '?v=' + hash;

/**
 * Fetch the kept pages that have no copy at their hash yet, six at a time. A page the network does not give fails the
 * install, which the browser tries again on a later visit; the copies made so far stay.
 * @param {Cache} c
 */
async function keepPages(c) {
  const have = new Set((await c.keys()).map((r) => r.url));
  const todo = [...KEPT].filter(([url, hash]) => !have.has(keptKey(url, hash)));
  const fetcher = async function () {
    for (let t = todo.pop(); t; t = todo.pop()) {
      const r = await fetch(t[0], { cache: 'no-cache' });
      if (!r.ok) throw new Error(t[0] + ': ' + r.status);
      await c.put(keptKey(t[0], t[1]), r);
    }
  };
  await Promise.all([1, 2, 3, 4, 5, 6].map(fetcher));
}

/**
 * Remove the copies of kept pages at a hash no longer theirs, and of pages no longer kept.
 * @param {Cache} c
 */
function dropOld(c) {
  return c.keys().then((keys) =>
    Promise.all(
      keys.filter(function (r) {
        const u = new URL(r.url), hash = u.searchParams.get('v');
        u.search = '';
        return hash !== null && KEPT.get(u.href) !== hash;
      }).map((r) => c.delete(r)),
    )
  );
}

self.addEventListener('install', function (ev) {
  const e = /** @type {ExtendableEvent} */ (ev);
  e.waitUntil(
    caches.open(CACHE).then((c) => c.addAll(FILES).then(() => keepPages(c))).then(() => worker.skipWaiting()),
  );
});

self.addEventListener('activate', function (ev) {
  const e = /** @type {ExtendableEvent} */ (ev);
  e.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => caches.open(CACHE)).then(dropOld).then(() => worker.clients.claim()),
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
    const url = asFolder(new URL(req.url));
    url.search = url.hash = ''; // a link to a pattern (#rung-9) or with a tempo (?bpm=) opens the same page
    const hash = KEPT.get(url.href);
    if (hash !== undefined) {
      const key = keptKey(url.href, hash);
      e.respondWith(caches.match(key).then((hit) => hit || fetchAndKeep(req, key)));
      return;
    }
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
