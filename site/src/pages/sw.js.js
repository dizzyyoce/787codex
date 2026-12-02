// The offline copy was removed in Dec 2026. Readers who visited before still have the old
// service worker; their browser fetches this file, installs it, and it deletes the saved
// pages and unregisters itself. Keep this file until mid-2027, then delete it.
export function GET() {
  const js = `
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys()
    .then((keys) => Promise.all(keys.filter((k) => k.startsWith("codex-")).map((k) => caches.delete(k))))
    .then(() => self.registration.unregister()));
});
`;
  return new Response(js, { headers: { "Content-Type": "text/javascript" } });
}
