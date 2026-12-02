// Click counts for GoatCounter (no cookies, no personal data). They show up as events on the
// GoatCounter dashboard. The test copy has no GoatCounter, so nothing is counted there.
// Search picks are counted in palette.js.
const count = (path, title) => window.goatcounter?.count?.({ path, title: title || document.title, event: true });

document.addEventListener("click", (e) => {
  const el = e.target.closest("a, button");
  if (!el || el.closest("#pres")) return;
  // Star: counted when it's turned on (this runs before the star itself toggles)
  if (el.matches("[data-fav]")) {
    if (el.getAttribute("aria-pressed") !== "true") count("star-add", el.dataset.fav);
    return;
  }
  if (el.matches('[data-acc-all="open"]')) return count("open-all", location.pathname);
  const href = el.getAttribute("href") || "";
  if (/\.xlsx$/i.test(href)) return count("download-xlsx");
  if (/poe\.ninja/i.test(href)) return count("out-poe-ninja");
  if (/mobalytics\.gg/i.test(href)) return count("out-mobalytics");
  if (/twitch\.tv/i.test(href)) return count("out-twitch");
  if (/youtube\.com\/@|youtube\.com\/c\//i.test(href)) return count("out-youtube-channel");
  if (/youtube\.com|youtu\.be/i.test(href)) return count("out-youtube-video");
}, true);
