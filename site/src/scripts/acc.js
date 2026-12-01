// Title lists that open in place (Mechanics, Mindset, Trial of Chaos, Patch Changes).
// Mechanics and Mindset entries start as a preview: title plus the first 2 lines (.acc-peek, shown while closed).
// Trial of Chaos and Patch Changes entries are short, so they start fully open (<details open>).
// Tapping the title or the preview opens the full entry. "Close all" goes to titles only (no previews).
// - A link to an entry (#p3, #t12, #c2, from search, favourites or a shared link) opens it.
// - "Open all" / "Close all" buttons.
function openFromHash() {
  const id = decodeURIComponent(location.hash.slice(1));
  if (!id) return;
  const el = document.getElementById(id);
  const d = el && el.querySelector("details");
  if (!d) return;
  d.open = true;
  requestAnimationFrame(() => el.scrollIntoView({ block: "start" }));
}
openFromHash();
addEventListener("hashchange", openFromHash);

document.querySelectorAll("[data-acc-all]").forEach((b) => b.addEventListener("click", () => {
  const open = b.dataset.accAll === "open";
  document.documentElement.classList.toggle("acc-titles", !open);
  document.querySelectorAll(".acc-item details").forEach((d) => { d.open = open; });
}));

document.querySelectorAll(".acc-peek").forEach((p) => p.addEventListener("click", () => {
  const d = p.parentElement.querySelector("details");
  if (d) d.open = true;
}));
