import data from "../data/codex.json";

export const DATA = data;

// A description can open with a patch note as its own paragraph ("1.0: …", then a blank line).
// The site shows it as a highlighted box above the older text, so readers know the rest predates it.
export function splitPatchNote(s) {
  const t = String(s ?? "");
  const m = t.match(/^(\d+(?:\.\d+)+):[ \t]*([\s\S]*?)(?:\n[ \t]*\n([\s\S]*))?$/);
  if (!m) return { note: null, rest: t };
  const body = m[2].trim();
  return { note: { patch: m[1], body: body.charAt(0).toUpperCase() + body.slice(1) }, rest: (m[3] || "").trim() };
}

// Headings are shown in title case (AP style) without changing the workbook, where the
// capitalisation drives mechanic auto-linking: every word capitalised except short articles,
// conjunctions and prepositions, which stay lower case unless they start or end the heading or
// follow a colon or dash. Words that already have capitals inside them (PoE2, AoE, iLvl) are kept.
const SMALL = new Set(["a", "an", "the", "and", "but", "or", "nor", "for", "so", "yet", "if", "as", "at", "by", "in", "of", "off", "on", "per", "to", "up", "via", "vs", "vs."]);
export function titleCase(s) {
  if (!s) return s;
  const parts = String(s).split(/(\s+)/);
  const words = parts.filter((p) => p.trim());
  let wi = 0, afterBreak = true;
  return parts.map((p) => {
    if (!p.trim()) return p;
    const first = wi === 0, last = wi === words.length - 1;
    wi++;
    const brk = afterBreak;
    afterBreak = /[:—–]$/.test(p) || p === "-" || p === "—" || p === "–";
    return p.split(/([-/])/).map((w, i, arr) => {
      if (w === "-" || w === "/") return w;
      const m = w.match(/^([^A-Za-z0-9]*)([A-Za-z0-9].*)?$/);
      if (!m || !m[2]) return w;
      const [, lead, word] = m;
      const bare = word.replace(/[^A-Za-z.]+$/, "").toLowerCase();
      if (/[A-Z]/.test(word.slice(1))) return w;                      // keep PoE2, AoE, DPS
      if (!first && !last && !brk && i === 0 && arr.length === 1 && (!lead || lead === "(") && SMALL.has(bare)) return lead + word.toLowerCase();
      return lead + word[0].toUpperCase() + word.slice(1);
    }).join("");
  }).join("");
}
for (const m of data.mechanics) m.head = titleCase(m.name);
for (const c of data.changes) c.head = titleCase(c.item);
for (const t of data.toc) t.head = titleCase(t.topic);
for (const p of data.mindset) p.head = titleCase(p.title);

// Favourite keys, stable across workbook updates. Builds keep their bare ID (older saved
// favourites); everything else is "<kind>:<ID or slug of its title>".
{
  const sl = (s) => String(s || "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  const give = (list, kind, name) => {
    const seen = {};
    for (const it of list) {
      let k = kind + ":" + sl(name(it));
      seen[k] = (seen[k] || 0) + 1;
      if (seen[k] > 1) k += "-" + seen[k];
      it.fav = k;
    }
  };
  for (const b of data.builds) b.fav = b.id;
  for (const m of data.mechanics) m.fav = "m:" + m.id;
  for (const v of data.videos) v.fav = "v:" + v.id;
  give(data.changes, "c", (c) => c.item);
  give(data.toc, "t", (t) => t.topic);
  give(data.mindset, "p", (p) => p.title);
}
export const V = Object.fromEntries(data.videos.map((v) => [v.id, v]));
export const B = Object.fromEntries(data.builds.map((b) => [b.id, b]));
export const M = Object.fromEntries(data.mechanics.map((m) => [m.id, m]));

const BASE = import.meta.env.BASE_URL.endsWith("/") ? import.meta.env.BASE_URL : import.meta.env.BASE_URL + "/";
/** Link to a page on this site, e.g. url("builds/") */
export const url = (p = "") => BASE + p.replace(/^\//, "");

export const buildUrl = (b) => url(`builds/${b.slug}/`);
export const mechUrl = (m) => url(`mechanics/${m.slug}/`);
export const mindUrl = (p) => url(`mindset/${p.slug}/`);
// Mechanics renamed after people may have shared links: old page link -> mechanic ID.
export const OLD_MECH_SLUGS = {
  "treat-an-anoint-and-a-jewel-mod-as-interchangeable-when-price-checking": "M39",
};

export const slug = (s) => String(s || "").toLowerCase().replace(/[^a-z0-9]+/g, "-");
export const statusClass = (s) => "s-" + slug(s);
/** Colour class for a dropdown value (field: mtype, mcat, sec, vtype); colours match the workbook. */
export const tagClass = (field, v) => "chip k-" + field + "-" + slug(v);
export const fmtDate = (d) =>
  new Date(d + "T00:00:00").toLocaleDateString("en-AU", { day: "numeric", month: "long", year: "numeric" });

// Newest first by the upload date of each item's video (Videos tab Date). Items with no video keep
// their workbook order after the dated ones. Ties keep workbook order unless `tie` says otherwise.
export const videoDate = (it) => (V[it.video] && V[it.video].date) || "";
export const byVideoDate = (items, tie) =>
  items.slice().sort((a, b) => {
    const da = videoDate(a), db = videoDate(b);
    if (!da !== !db) return da ? -1 : 1;
    return db.localeCompare(da) || (tie ? tie(a, b) : 0);
  });
const idDesc = (a, b) => b.id.localeCompare(a.id, undefined, { numeric: true });
export const buildsNewest = (list = data.builds) => byVideoDate(list, idDesc);
export const mechanicsNewest = () => byVideoDate(data.mechanics, idDesc);
export const comparePatch = (a, b) => String(a || "").localeCompare(String(b || ""), undefined, { numeric: true });

// --- PoE2 1.0 ------------------------------------------------------------------------
// From this date (UTC) the site shows the 1.0 view: builds last checked before 1.0 get a
// "Pre-1.0" label and are hidden from the Builds list by default (see Base.astro).
export const ERA_START = "2026-12-11T00:00:00Z";
export const isPre10 = (b) => comparePatch(b.checked || b.patch, "1.0") < 0;
// The frozen copy of the site from before 1.0, at /787codex/archive/ (git tag "archive-pre-1.0").
export const archiveUrl = (p = "") => url("archive/" + p.replace(/^\//, ""));

export const newestVideos = (n = 3) => data.videos.slice().sort((a, b) => b.date.localeCompare(a.date)).slice(0, n);

/** The Codex entries made from a video (it's their main video): builds, mechanics, Mindset ideas,
 *  then one link each for Trial of Chaos notes and patch changes. Labels are the entries' own names. */
export function entriesForVideo(id) {
  const out = [];
  for (const b of buildsNewest(data.builds.filter((b) => b.video === id)))
    out.push({ label: b.name + (b.version ? ` (${b.version})` : ""), href: buildUrl(b), hc: "b:" + b.id });
  for (const m of data.mechanics.filter((m) => m.video === id)) out.push({ label: m.head, href: mechUrl(m), hc: "m:" + m.id });
  for (const p of data.mindset.filter((p) => p.video === id)) out.push({ label: p.head, href: mindUrl(p) });
  if (data.toc.some((t) => t.video === id)) out.push({ label: "Trial of Chaos", href: url("trial-of-chaos/") });
  const ci = data.changes.findIndex((c) => c.video === id);
  if (ci >= 0) out.push({ label: "Patch Changes", href: url(`patch-changes/#c${ci + 1}`) });
  return out;
}

export const SECTIONS = [
  { key: "builds", label: "Builds", path: "builds/", count: data.builds.length },
  { key: "mechanics", label: "Mechanics", path: "mechanics/", count: data.mechanics.length },
  { key: "mindset", label: "Mindset", path: "mindset/", count: data.mindset.length },
  { key: "toc", label: "Trial of Chaos", path: "trial-of-chaos/", count: data.toc.length },
  { key: "changes", label: "Patch Changes", path: "patch-changes/", count: data.changes.length },
  { key: "videos", label: "Videos", path: "videos/", count: data.videos.length },
];

/** First sentence or so of a long text, for previews. */
export const short = (s, n = 180) => {
  s = String(s || "").replace(/\s+/g, " ").trim();
  if (s.length <= n) return s;
  const cut = s.slice(0, n);
  return cut.slice(0, cut.lastIndexOf(" ")) + "…";
};

// --- mechanic names inside text become links -------------------------------------
// Multi-word names match any capitalisation; single words ("Ward") must match exactly.
const esc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const seenText = new Set();
const PHRASES = data.linkPhrases.filter((p) => {
  const k = p.text.includes(" ") ? p.text.toLowerCase() : p.text;
  if (seenText.has(k)) return false;
  seenText.add(k);
  return true;
}).map((p) => ({
  ...p,
  re: new RegExp(`(?<![\\w'-])${esc(p.text)}(?![\\w-])`, p.text.includes(" ") ? "gi" : "g"),
}));

/**
 * Split text into pieces: { t } plain text or { t, id } a mechanic link.
 * Each mechanic is linked once per text; `exclude` skips the page's own mechanic.
 */
export function linkify(text, exclude) {
  text = String(text || "");
  const hits = [];
  const usedIds = new Set();
  for (const p of PHRASES) {
    if (p.id === exclude || usedIds.has(p.id)) continue;
    p.re.lastIndex = 0;
    let m;
    while ((m = p.re.exec(text))) {
      const s = m.index, e = s + m[0].length;
      if (!hits.some((h) => s < h.e && e > h.s)) { hits.push({ s, e, id: p.id }); usedIds.add(p.id); break; }
    }
  }
  hits.sort((a, b) => a.s - b.s);
  const out = [];
  let i = 0;
  for (const h of hits) {
    if (h.s > i) out.push({ t: text.slice(i, h.s) });
    out.push({ t: text.slice(h.s, h.e), id: h.id });
    i = h.e;
  }
  if (i < text.length) out.push({ t: text.slice(i) });
  return out;
}

// --- related builds ----------------------------------------------------------------
// Other builds that share mechanics (strongest signal), ascendancy or class with this one.
// Other versions of the same build and superseded builds are left out.
export function relatedBuilds(b, n = 4) {
  const short = (m) => m.name.split(/ as | lets | plus |:| \(| — /)[0];
  return data.builds
    .filter((o) => o.id !== b.id && o.name !== b.name && o.status !== "Superseded")
    .map((o) => {
      const shared = o.mechIds.filter((id) => b.mechIds.includes(id));
      const sameAsc = o.asc === b.asc, sameCls = o.cls === b.cls;
      const score = shared.length * 3 + (sameAsc ? 2 : 0) + (sameCls ? 1 : 0) + (o.status === "Current" ? 0.5 : 0);
      const why = [
        shared.length ? "Shares " + shared.map((id) => b.mechParts.find((p) => p.id === id)?.text || short(M[id])).slice(0, 3).join(", ") : "",
        sameAsc ? "Also " + o.asc : sameCls ? "Also " + o.cls : "",
      ].filter(Boolean).join(" · ");
      return { o, score, why };
    })
    .filter((r) => r.score >= 2)
    .sort((x, y) => y.score - x.score)
    .slice(0, n);
}

/** YouTube video ID from a watch / youtu.be / shorts link. */
export function ytId(u) {
  try {
    const x = new URL(u);
    if (x.hostname.includes("youtu.be")) return x.pathname.slice(1);
    if (x.pathname.startsWith("/shorts/")) return x.pathname.split("/")[2];
    return x.searchParams.get("v");
  } catch { return null; }
}
