/* Smart-B – mở được khi mất mạng.
   Có mạng: luôn lấy bản mới nhất (rồi lưu lại một bản).
   Mất mạng: dùng bản đã lưu lần gần nhất. Dữ liệu khách vẫn chỉ ở máy (localStorage), không đi qua đây. */
const C = "smartb-v1";
const CORE = ["./", "index.html", "icon.png?v=3", "favicon.svg?v=1", "favicon-32.png?v=1"];

self.addEventListener("install", e => {
  e.waitUntil(caches.open(C).then(c => c.addAll(CORE)).catch(() => {}).then(() => self.skipWaiting()));
});
self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== C).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});
self.addEventListener("fetch", e => {
  const r = e.request;
  if (r.method !== "GET") return;
  const u = new URL(r.url);
  const same = u.origin === location.origin;
  const cdn = u.hostname === "cdnjs.cloudflare.com";
  if (!same && !cdn) return;
  if (cdn) { // thư viện cố định phiên bản: có sẵn thì dùng luôn
    e.respondWith(caches.match(r).then(h => h || fetch(r).then(res => {
      if (res.ok) { const cp = res.clone(); caches.open(C).then(c => c.put(r, cp)); }
      return res;
    })));
    return;
  }
  e.respondWith(fetch(r).then(res => {
    if (res.ok && res.type === "basic") { const cp = res.clone(); caches.open(C).then(c => c.put(r, cp)); }
    return res;
  }).catch(() => caches.match(r, { ignoreSearch: r.mode === "navigate" || /ket-qua\.json/.test(u.pathname) })
    .then(h => h || (r.mode === "navigate" ? caches.match("index.html", { ignoreSearch: true }) : Response.error()))));
});
