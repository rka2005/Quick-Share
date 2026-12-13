
const CACHE_NAME = "qshare-offline-v1";
const OFFLINE_URL = "/offline.html";

// Install the service worker
self.addEventListener("install", (event) => {

    event.waitUntil(
        (async () => {

            const cache = await caches.open(CACHE_NAME);

            await cache.add(
                new Request(OFFLINE_URL, {
                    cache: "reload"
                })
            );

            await self.skipWaiting();

        })()
    );

});

// Activate the service worker
self.addEventListener("activate", (event) => {

    event.waitUntil(
        (async () => {

            const keys = await caches.keys();

            await Promise.all(
                keys
                    .filter(key =>
                        key.startsWith("qshare-offline-") &&
                        key !== CACHE_NAME
                    )
                    .map(key => caches.delete(key))
            );

            await self.clients.claim();

        })()
    );

});

// Handle page navigation
self.addEventListener("fetch", (event) => {

    const request = event.request;
    const url = new URL(request.url);

    // Do not interfere with API or file requests
    if (
        request.method !== "GET" ||
        request.mode !== "navigate" ||
        url.origin !== self.location.origin ||
        url.pathname === "/api" ||
        url.pathname.startsWith("/api/")
    ) {
        return;
    }

    event.respondWith(
        (async () => {

            try {

                // Always try the internet first
                return await fetch(request, {
                    cache: "no-store"
                });

            } catch (error) {

                // Show offline page if unavailable
                const cache = await caches.open(CACHE_NAME);

                return await cache.match(OFFLINE_URL)
                    || Response.error();

            }

        })()
    );

});
