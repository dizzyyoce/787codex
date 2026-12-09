"""Turn the Codex workbook into the JSON file the website is built from.

Usage: python scripts/export.py compendium.xlsx site/src/data/codex.json [--previous old.xlsx]

It also checks the workbook and prints a warning, with the tab and row, for anything that
would show wrongly on the site: a build name in "Affected build(s)" or "Superseded by" that
matches nothing, a "Mechanics used" entry that doesn't link, a dropdown value that isn't on
the Lists tab, a duplicate ID, a Watch formula pointing at the wrong row, and so on.
Warnings never stop the build. A few problems the site can't be built with at all (a
renamed tab or heading, a blank name, ID or video date) stop it with a plain message.

With --previous (the workbook before this change), it also lists what changed, by name,
and warns when a page link people may have shared would stop working.
"""
import sys, json, datetime, re, os
import openpyxl

args = sys.argv[1:]
# TEMPORARY (remove before merging): the test copy reads the Codex66 workbook kept on this branch.
_pw = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "preview-workbook.xlsx")
if os.environ.get("SITE_PREVIEW") and os.path.exists(_pw) and args:
    args[0] = _pw
PREV = None
if "--previous" in args:
    i = args.index("--previous")
    PREV = args[i + 1]
    del args[i:i + 2]
SRC, OUT = args[:2]
wb = openpyxl.load_workbook(SRC)
warnings = []


def warn(tab, row, msg):
    warnings.append(f"{tab} row {row}: {msg}" if row else f"{tab}: {msg}")


def stop(msg):
    sys.exit(f"Workbook problem, the site can't be built: {msg}")


# --- tabs and headings ------------------------------------------------------------
# The site reads tabs and column headings by name. A missing one the export needs stops it
# with a clear message; a missing optional one would quietly drop that column from the site.
NEEDED = {
    "Builds": ["Build", "Version", "Nickname", "Class", "Ascendancy", "Main skill(s)", "Status", "Patch",
               "Last checked", "poe.ninja", "Key Tech", "Mechanics used", "Family", "Superseded by", "Video", "Build ID"],
    "Mechanics": ["Mechanic", "Type", "Description", "Notes", "Patch", "Video", "More sources", "ID"],
    "Patch Changes": ["Patch", "Item / node / mechanic", "What changed", "Affected build(s)", "Source", "Video"],
    "Trial of Chaos": ["Section", "Topic", "Note", "Patch", "Video"],
    "Mindset": ["Category", "Title", "Takeaway", "Video", "More sources"],
    "Videos": ["Date", "Title", "Type", "Patch", "ID", "URL"],
}
OPTIONAL = {"Builds": ["Mobalytics", "Watch"], "Mechanics": ["Full description", "Watch"], "Patch Changes": ["Watch"],
            "Trial of Chaos": ["Watch"], "Mindset": ["Full write-up", "Watch"], "Videos": ["Watch"]}
for tab, heads in NEEDED.items():
    if tab not in wb.sheetnames:
        stop(f"there is no '{tab}' tab (tabs are read by name; was it renamed?)")
    have = {c.value for c in wb[tab][1]}
    for h in heads:
        if h not in have:
            stop(f"the {tab} tab has no '{h}' column (headings are read by name; was it renamed?)")
    for h in OPTIONAL.get(tab, []):
        if h not in have:
            warn(tab, None, f"no '{h}' column, so it won't show on the site (was it renamed?)")


def rows(name):
    ws = wb[name]
    hdr = [c.value for c in ws[1]]
    out = []
    for r in range(2, ws.max_row + 1):
        rec = {"_row": r}
        for c, h in enumerate(hdr, 1):
            if h is None:
                continue
            cell = ws.cell(r, c)
            v = cell.value
            if isinstance(v, str) and v.startswith("="):
                v = None  # formula columns (Watch links) are rebuilt on the site
            if isinstance(v, datetime.datetime):
                v = v.strftime("%Y-%m-%d")
            if isinstance(v, str):
                v = v.strip() or None
            rec[h] = v
            if cell.hyperlink:
                rec[h + "__url"] = cell.hyperlink.target
        if any(v not in (None, "") for k, v in rec.items() if k != "_row"):
            out.append(rec)
    return out


def slugify(s):
    s = str(s or "").lower().replace("&", " and ").replace("’", "").replace("'", "")
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def unique_slugs(items, base, tab=None):
    seen = {}
    for it in items:
        s = slugify(base(it)) or it["id"].lower()
        if s in seen:
            seen[s] += 1
            if tab:
                warn(tab, it.get("_row"), f"page link '{s}' is already used by another entry, so this one gets '{s}-{seen[s]}'")
            s = f"{s}-{seen[s]}"
        else:
            seen[s] = 1
        it["slug"] = s


def split_list(s, sep=r"\s*[·,]\s*"):
    return [x for x in re.split(sep, s or "") if x]


def sentences(s):
    return len(re.findall(r"[.!?](\s|$)", s or ""))


videos = [{"id": v["ID"], "date": v["Date"], "title": v["Title"], "type": v["Type"], "patch": v["Patch"], "url": v["URL"],
           "_row": v["_row"]} for v in rows("Videos")]
vids = {v["id"] for v in videos}

builds = [{"id": b["Build ID"], "name": b["Build"], "version": b["Version"], "nick": b["Nickname"], "cls": b["Class"],
           "asc": b["Ascendancy"], "skills": b["Main skill(s)"], "status": b["Status"], "patch": b["Patch"],
           "checked": b["Last checked"], "ninja": b.get("poe.ninja__url"),
           "ninjaNote": None if b.get("poe.ninja__url") else b["poe.ninja"],
           "moba": b.get("Mobalytics__url"), "tech": b["Key Tech"], "mech": b["Mechanics used"],
           "family": b["Family"], "supersededBy": b["Superseded by"], "video": b["Video"], "_row": b["_row"]}
          for b in rows("Builds")]
mechanics = [{"id": m["ID"], "name": m["Mechanic"], "type": m["Type"], "desc": m["Description"], "notes": m["Notes"],
              "notesUrl": m.get("Notes__url"), "patch": m["Patch"], "checked": m.get("Last checked"), "video": m["Video"],
              "full": m.get("Full description"),
              "more": split_list(m["More sources"]), "_row": m["_row"]} for m in rows("Mechanics")]
changes = [{"patch": c["Patch"], "item": c["Item / node / mechanic"], "what": c["What changed"],
            "affects": c["Affected build(s)"], "source": c["Source"], "video": c["Video"],
            "buildIdsCol": c.get("Build IDs"), "_row": c["_row"]}
           for c in rows("Patch Changes")]
toc = [{"section": t["Section"], "topic": t["Topic"], "note": t["Note"], "patch": t["Patch"], "video": t["Video"],
        "_row": t["_row"]} for t in rows("Trial of Chaos")]
mindset = [{"cat": m["Category"], "title": m["Title"], "text": m["Takeaway"], "full": m.get("Full write-up"), "video": m["Video"],
            "more": split_list(m["More sources"]), "_row": m["_row"]} for m in rows("Mindset")]

# Blank names, IDs and video dates break the site build, so stop here with the row instead.
for tab, items, need in (("Builds", builds, (("name", "Build"), ("id", "Build ID"))),
                         ("Mechanics", mechanics, (("name", "Mechanic"), ("id", "ID"))),
                         ("Mindset", mindset, (("title", "Title"),)),
                         ("Videos", videos, (("id", "ID"), ("date", "Date"), ("url", "URL")))):
    for it in items:
        for key, head in need:
            if not it.get(key):
                stop(f"{tab} row {it['_row']}: the {head} cell is blank (if the row was cleared, delete the whole row)")

unique_slugs(builds, lambda b: b["name"] + (" " + b["version"] if b["version"] else ""), "Builds")
unique_slugs(mechanics, lambda m: m["name"], "Mechanics")
for i, m in enumerate(mindset):
    m["id"] = f"p{i + 1}"
unique_slugs(mindset, lambda m: m["title"], "Mindset")


# --- link builds and mechanics -------------------------------------------------
def norm(s):
    return re.sub(r"[^a-z0-9]+", " ", re.sub(r"\(.*?\)", "", (s or "").lower())).strip()


STOP = {"on", "the", "a", "an", "and", "of", "vs", "as", "with", "for", "to", "s"}


def words(s):
    return [w[:-1] if len(w) > 4 and w.endswith("s") else w for w in norm(s).split() if w not in STOP]


mech_words = [(m["id"], words(m["name"])) for m in mechanics]

# A build's "Mechanics used" entry links to a mechanic only when its words are the
# opening words of that mechanic's name ("Wolf Pack loop" does not match, "Culling Strike" does).
for b in builds:
    b["mechIds"], b["mechParts"] = [], []
    for part in split_list(b["mech"], r"\s*·\s*"):
        w = words(part)
        hits = [mid for mid, mw in mech_words if w and mw[:len(w)] == w] if not (len(w) == 1 and len(w[0]) < 4) else []
        mid = hits[0] if len(hits) == 1 else None
        b["mechParts"].append({"text": part, "id": mid})
        if mid and mid not in b["mechIds"]:
            b["mechIds"].append(mid)

# --- which builds each patch change affects ----------------------------------------
# An optional "Build IDs" column on the Patch Changes tab (e.g. "B03, B20") is used as-is.
# Otherwise build names are matched in the "Affected build(s)" text before each " — ".
# When several versions share a name, a version word in the text picks one ("Original");
# otherwise the newest non-superseded version is used.
def affected_builds(change):
    if change.get("buildIdsCol"):
        for i in split_list(change["buildIdsCol"]):
            if not any(b["id"] == i for b in builds):
                warn("Patch Changes", change["_row"], f"Build IDs has {i}, which isn't a Build ID on the Builds tab")
        return [i for i in split_list(change["buildIdsCol"]) if any(b["id"] == i for b in builds)]
    text = change["affects"] or ""
    if re.search(r"not tied to a specific build|no builds tab entry", text, re.I):
        return []
    ids = []
    for sentence in re.split(r"(?<=\.)\s+", text):
        # keep words in brackets here: "Frog Build (Poisonburst Oracle)"
        head = re.sub(r"[^a-z0-9]+", " ", sentence.split(" — ")[0].lower()).strip()
        matched = False
        for name in sorted({b["name"] for b in builds}, key=len, reverse=True):
            if not re.search(r"(?<![a-z0-9])" + re.escape(norm(name)) + r"(?![a-z0-9])", head):
                continue
            matched = True
            same = [b for b in builds if b["name"] == name]
            pick = [b for b in same if b["version"] and norm(b["version"]).split()[0] in head.split()]
            if not pick:
                pick = [b for b in same if b["status"] != "Superseded"][:1] or same[:1]
            for b in pick:
                if b["id"] not in ids:
                    ids.append(b["id"])
            head = head.replace(norm(name), " ")
        if not matched and head:
            warn("Patch Changes", change["_row"], f"'{sentence.split(' — ')[0][:60]}' in Affected build(s) doesn't match a build "
                 "name on the Builds tab, so no build page shows this change (use the exact Build name, "
                 "or write 'not tied to a specific build')")
    return ids


for c in changes:
    c["buildIds"] = affected_builds(c)
    c.pop("buildIdsCol", None)
for b in builds:
    b["changeIdx"] = [i for i, c in enumerate(changes) if b["id"] in c["buildIds"]]

# --- short names used to link mechanics inside text ("Culling Strike", "Hollow Palm Technique")
# The name a mechanic starts with, up to the first lowercase word or "+", plus any build
# "Mechanics used" entry that matched it. Vague single words are skipped.
VAGUE = {"how", "order", "choosing", "checking", "treat", "attack", "area", "projectile", "crafting",
         "overlapping", "concoction", "berserk", "charge", "mana", "weapon", "reduced", "cast"}
CONNECT = {"on", "of", "the"}


def lead_phrase(name):
    toks = []
    for t in re.split(r"\s+", re.split(r"[:(+—]", name)[0].strip()):
        if t[:1].isupper() or (toks and t in CONNECT):
            toks.append(t)
        else:
            break
    while toks and toks[-1] in CONNECT:
        toks.pop()
    return " ".join(toks).strip("'\"")


phrase_owner = {}
for m in mechanics:
    cands = [lead_phrase(m["name"])] + [p["text"] for b in builds for p in b["mechParts"] if p["id"] == m["id"]]
    if m["name"].lower().startswith("reduced skill effect duration"):
        cands.append("reduced skill effect duration")
    for c in cands:
        c = c.strip()
        if not c or "+" in c or "/" in c or len(c) < 4:
            continue
        if " " not in c and (c.lower() in VAGUE or "-" in c):
            continue
        phrase_owner.setdefault(c, m["id"])
link_phrases = sorted(({"text": t, "id": i} for t, i in phrase_owner.items()), key=lambda x: -len(x["text"]))

# "Superseded by" names a build; when several versions share that name, it points at the
# newest version that isn't itself Superseded (newest = latest video date, then the higher
# row on the Builds tab). This keeps the link right whatever order the Builds rows are in.
video_date = {v["id"]: str(v["date"] or "") for v in videos}


def newest_version(name, exclude):
    same = [b for b in builds if norm(b["name"]) == norm(name) and b is not exclude]
    pool = [b for b in same if b["status"] != "Superseded"] or same
    if not pool:
        return None
    # max() keeps the first of equal keys, i.e. the higher row on the Builds tab
    return max(pool, key=lambda b: video_date.get(b["video"], ""))["id"]


for b in builds:
    b["supersededById"] = newest_version(b["supersededBy"], b) if b["supersededBy"] else None
    # older versions that point at this build
for b in builds:
    b["olderIds"] = [o["id"] for o in builds if o["supersededById"] == b["id"]]
B_BY_ID = {b["id"]: b for b in builds}

# --- checks --------------------------------------------------------------------
KEY_TECH_MAX = 500  # characters, about 13 lines on a phone


def lists_column(head):
    if "Lists" not in wb.sheetnames:
        return None
    ws = wb["Lists"]
    for c in ws[1]:
        if c.value == head:
            return {str(ws.cell(r, c.column).value).strip() for r in range(2, ws.max_row + 1)
                    if ws.cell(r, c.column).value not in (None, "")}
    return None


def check_values(tab, items, key, head, list_head):
    allowed = lists_column(list_head)
    if not allowed:
        return
    for it in items:
        v = it.get(key)
        if v not in (None, "") and str(v).strip() not in allowed:
            warn(tab, it["_row"], f"{head} '{v}' isn't on the Lists tab's {list_head} list "
                 "(a new value needs adding there, and a colour, before it shows properly)")


for tab, items, key, head, lst in (
        ("Builds", builds, "status", "Status", "Status"), ("Builds", builds, "patch", "Patch", "Patch"),
        ("Builds", builds, "checked", "Last checked", "Patch"), ("Builds", builds, "cls", "Class", "Class"),
        ("Builds", builds, "asc", "Ascendancy", "Ascendancy"), ("Mechanics", mechanics, "type", "Type", "Mechanic type"),
        ("Mechanics", mechanics, "patch", "Patch", "Patch"), ("Patch Changes", changes, "patch", "Patch", "Patch"),
        ("Trial of Chaos", toc, "section", "Section", "Section"), ("Trial of Chaos", toc, "patch", "Patch", "Patch"),
        ("Mindset", mindset, "cat", "Category", "Mindset category"), ("Videos", videos, "type", "Type", "Video type"),
        ("Videos", videos, "patch", "Patch", "Patch")):
    check_values(tab, items, key, head, lst)

for tab, items, key, what in (("Builds", builds, "id", "Build ID"), ("Mechanics", mechanics, "id", "ID"),
                              ("Videos", videos, "id", "ID"), ("Mindset", mindset, "title", "title"),
                              ("Trial of Chaos", toc, "topic", "topic"), ("Patch Changes", changes, "item", "item")):
    seen = {}
    for it in items:
        k = it.get(key)
        if k and k in seen:
            warn(tab, it["_row"], f"{what} '{k}' is also used on row {seen[k]}"
                 + ("" if key == "id" else " (favourites are remembered by it)"))
        elif k:
            seen[k] = it["_row"]

YT = re.compile(r"^https://(www\.)?(youtube\.com/watch\?v=|youtu\.be/)[\w-]{11}")
for v in videos:
    if not YT.match(str(v["url"])):
        warn("Videos", v["_row"], f"URL for {v['id']} isn't a full YouTube link starting https:// ({v['url']})")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(v["date"])):
        warn("Videos", v["_row"], f"Date for {v['id']} isn't a date ({v['date']}); type it as a date, not text")

for b, raw in zip(builds, rows("Builds")):
    if raw.get("poe.ninja") and not b["ninja"] and raw["poe.ninja"] not in ("League archived", "No character linked"):
        warn("Builds", b["_row"], f"{b['name']}: poe.ninja says '{str(raw['poe.ninja'])[:40]}' but has no link "
             "(paste it as a hyperlink, or write 'League archived' / 'No character linked')")
    if raw.get("Mobalytics") and not b["moba"]:
        warn("Builds", b["_row"], f"{b['name']}: Mobalytics has text but no link")

for b in builds:
    for part in b["mechParts"]:
        if not part["id"]:
            hint = " (separate entries with ' · ', not commas)" if "," in part["text"] else \
                " (start the entry with the mechanic's name as it begins on the Mechanics tab)"
            warn("Builds", b["_row"], f"{b['name']}: '{part['text'][:50]}' in Mechanics used doesn't link to a mechanic{hint}")
    if b["tech"] and len(b["tech"]) > KEY_TECH_MAX:
        warn("Builds", b["_row"], f"{b['name']}: Key Tech is {len(b['tech'])} characters, about "
             f"{round(len(b['tech']) / 37)} lines on a phone (aim for a short overview, under {KEY_TECH_MAX})")
    if b["status"] == "Superseded" and not b["supersededBy"]:
        warn("Builds", b["_row"], f"{b['name']} is Superseded but 'Superseded by' is blank")
    if b["supersededBy"] and b["status"] != "Superseded":
        warn("Builds", b["_row"], f"{b['name']} has 'Superseded by' but its Status is {b['status']}")
    if b["supersededById"] and B_BY_ID[b["supersededById"]]["status"] == "Superseded":
        warn("Builds", b["_row"], f"{b['name']}: 'Superseded by' points at a version that is itself Superseded")

for c in changes:
    if not c["affects"] and not c.get("buildIds"):
        warn("Patch Changes", c["_row"], "Affected build(s) is blank (write 'not tied to a specific build' if none)")

# Watch formulas must point at their own row (they're rewritten when rows are inserted)
ROWREF = re.compile(r"\$?[A-Z]{1,3}\$?(\d+)")
for tab in ("Builds", "Mechanics", "Patch Changes", "Trial of Chaos", "Mindset", "Videos"):
    ws = wb[tab]
    col = next((c.column for c in ws[1] if c.value == "Watch"), None)
    if not col:
        continue
    for r in range(2, ws.max_row + 1):
        f = ws.cell(r, col).value
        if isinstance(f, str) and f.startswith("="):
            bad = {int(n) for n in ROWREF.findall(f)} - {r}  # whole-column refs (Videos!$G:$G) have no row
            if bad:
                warn(tab, r, f"Watch formula points at row {min(bad)}, not its own row {r}")


for b in builds:
    if not b["id"]:
        warn("Builds", b["_row"], "missing Build ID")
    if b["video"] and b["video"] not in vids:
        warn("Builds", b["_row"], f"video {b['video']} is not on the Videos tab")
    if sentences(b["tech"]) > 3:
        warn("Builds", b["_row"], f"Key Tech runs to {sentences(b['tech'])} sentences (aim for 3)")
    if b["supersededBy"] and not b["supersededById"]:
        warn("Builds", b["_row"], f"'Superseded by' doesn't match a build name: {b['supersededBy']}")
for tab, items in (("Mechanics", mechanics), ("Patch Changes", changes), ("Trial of Chaos", toc), ("Mindset", mindset)):
    for it in items:
        refs = [it.get("video")] + list(it.get("more") or [])
        for ref in refs:
            if ref and ref not in vids:
                warn(tab, it["_row"], f"video {ref} is not on the Videos tab")

# --- compared with the previous workbook (--previous) ---------------------------
def page_links(book):
    """Every build, mechanic and Mindset page link the workbook makes, by the site's rules."""
    def tab_rows(name):
        ws = book[name]
        hdr = [c.value for c in ws[1]]
        for r in range(2, ws.max_row + 1):
            rec = {h: ws.cell(r, i).value for i, h in enumerate(hdr, 1) if h}
            if any(v not in (None, "") for v in rec.values()):
                yield rec
    links = {}
    for kind, name, base in (("builds", "Builds", lambda r: f"{r.get('Build') or ''} {r.get('Version') or ''}"),
                             ("mechanics", "Mechanics", lambda r: r.get("Mechanic")),
                             ("mindset", "Mindset", lambda r: r.get("Title"))):
        seen = {}
        for r in tab_rows(name):
            s = slugify(str(base(r) or "").strip())
            if not s:
                continue
            seen[s] = seen.get(s, 0) + 1
            if seen[s] > 1:
                s = f"{s}-{seen[s]}"
            links[f"{kind}/{s}/"] = str(base(r) or "").strip()
    return links


def snapshot(book):
    """Each tab's rows by name, with their cell values and links, to list what changed."""
    keys = {"Builds": ("Build", "Version"), "Mechanics": ("ID",), "Patch Changes": ("Item / node / mechanic",),
            "Trial of Chaos": ("Topic",), "Mindset": ("Title",), "Videos": ("ID",)}
    labels = {"Mechanics": "Mechanic", "Videos": "Title"}
    snap = {}
    for tab, key in keys.items():
        if tab not in book.sheetnames:
            continue
        ws = book[tab]
        hdr = [c.value for c in ws[1]]
        for r in range(2, ws.max_row + 1):
            rec = {}
            for i, h in enumerate(hdr, 1):
                if not h or h == "Watch":
                    continue
                cell = ws.cell(r, i)
                rec[h] = (cell.value, cell.hyperlink.target if cell.hyperlink else None)
            if not any(v[0] not in (None, "") for v in rec.values()):
                continue
            k = " ".join(str(rec.get(x, (None,))[0]) for x in key if rec.get(x, (None,))[0] not in (None, ""))
            label = str(rec.get(labels.get(tab, ""), (k,))[0] or k)
            snap[(tab, k)] = (label, rec)
    return snap


changes_list = []
if PREV:
    old_book = openpyxl.load_workbook(PREV)
    old_links, new_links = page_links(old_book), page_links(wb)
    for link, name in old_links.items():
        if link not in new_links:
            warnings.append(f"page link /{link} ({name}) no longer exists, so links people shared will break "
                            "(if it was renamed on purpose, a mechanic needs a redirect in OLD_MECH_SLUGS)")
    for link, name in new_links.items():
        if link not in old_links and re.search(r"[^\x00-\x7f]", name):
            warnings.append(f"new page link /{link} drops the accented letters in '{name}'")
    old_snap, new_snap = snapshot(old_book), snapshot(wb)
    for key in new_snap:
        tab = key[0]
        label, rec = new_snap[key]
        if key not in old_snap:
            changes_list.append(f"{tab}: added {label}")
            continue
        old = old_snap[key][1]
        diff = [h for h in rec if rec[h] != old.get(h)] + [h for h in old if h not in rec]
        if diff:
            changes_list.append(f"{tab}: {label} ({', '.join(diff)})")
    for key in old_snap:
        if key not in new_snap:
            changes_list.append(f"{key[0]}: removed {old_snap[key][0]}")

for coll in (videos, builds, mechanics, changes, toc, mindset):
    for it in coll:
        it.pop("_row", None)

data = {"linkPhrases": link_phrases, "videos": videos, "builds": builds, "mechanics": mechanics, "changes": changes, "toc": toc, "mindset": mindset,
        "updated": max(v["date"] for v in videos if v["date"])}
os.makedirs(os.path.dirname(OUT) or ".", exist_ok=True)
with open(OUT, "w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False, indent=1)

print(f"wrote {OUT} | builds {len(builds)} | mechanics {len(mechanics)} | videos {len(videos)}")
if PREV:
    print(f"changed since the previous workbook: {len(changes_list) or 'nothing'}")
    for c in changes_list:
        print("  ", c)
for w in warnings:
    print("warning:", w)
    if "GITHUB_ACTIONS" in os.environ:
        print(f"::warning title=Workbook check::{w}")
# On GitHub, also put the result on the run's summary page (no sign-in needed to read it)
if os.environ.get("GITHUB_STEP_SUMMARY"):
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
        f.write(f"### Workbook check: {len(warnings) or 'no'} warning{'' if len(warnings) == 1 else 's'}\n\n")
        f.writelines(f"- {w}\n" for w in warnings)
        if PREV:
            f.write(f"\n### Changed since the previous workbook: {len(changes_list) or 'nothing'}\n\n")
            f.writelines(f"- {c}\n" for c in changes_list)
