const shell = "yolab-count-shell-v1";
self.addEventListener("install", (event) =>
  event.waitUntil(
    caches
      .open(shell)
      .then((cache) =>
        cache.addAll([
          "/",
          "/static/app.css",
          "/static/app.js",
          "/static/count.js",
          "/static/yolab-logo.png",
        ]),
      )
      .then(() => self.skipWaiting()),
  ),
);
self.addEventListener("activate", (event) =>
  event.waitUntil(self.clients.claim()),
);
self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (
    event.request.method !== "GET" ||
    url.origin !== location.origin ||
    !(url.pathname === "/" || url.pathname.startsWith("/static/"))
  )
    return;
  event.respondWith(
    fetch(event.request).catch(() => caches.match(event.request)),
  );
});
