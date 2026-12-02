"""Make changes to the Codex workbook the same safe way every time.

Every update chat uses this instead of writing its own script. From the repo root:

    python scripts/codex.py start
        Fetch main, note which commit it is, and keep a copy of compendium.xlsx to compare with.

    (make the approved edits in Python with the Book class below)

    python scripts/codex.py check
        Run export.py against the copy from "start": warnings, and what changed by name.
        Also recalculates in LibreOffice (when installed) to catch formula errors.

    python scripts/codex.py publish "Codex65: …"
        Stop if main has moved since "start" (another chat or an upload got there first),
        or if the export fails; otherwise commit compendium.xlsx to main and push.

Editing, in Python (run from the repo root, with scripts/ on the path):

    from codex import Book
    book = Book()                                   # opens compendium.xlsx
    book.add_row("Videos", {"Date": datetime.date(2026, 12, 5), "Title": "…", "Type": "Build Guide",
                            "Patch": "0.5.5", "ID": "V45", "URL": "https://www.youtube.com/watch?v=…"})
    book.add_row("Builds", {"Build": "…", "Status": "Current", "Video": "V45", …},
                 links={"poe.ninja": "https://poe.ninja/poe2/pob/…"})
    r = book.find("Mechanics", ID="M40")
    book.set("Mechanics", r, "More sources", "V29, V44")
    book.save()

add_row puts new rows where each tab keeps its newest entries: at the top of Builds and Videos
(row 2), at the bottom of the other tabs. It moves the rows below it down with their values,
formats, links and heights (openpyxl's own insert_rows leaves links behind), extends the
table, writes the new row's Watch formula for its own row, and sets a row height that fits
the text. Nothing is renamed and no other cell changes.
"""
import copy, datetime, math, os, re, shutil, subprocess, sys, tempfile

import openpyxl

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKBOOK = os.path.join(ROOT, "compendium.xlsx")
GITDIR = os.path.join(ROOT, ".git")
BASE_SHA = os.path.join(GITDIR, "codex-base")        # inside .git, so never committed
BASE_BOOK = os.path.join(GITDIR, "codex-before.xlsx")

NEWEST_FIRST = {"Builds", "Videos"}                  # everything else: new rows at the bottom
SKIP_FOR_HEIGHT = {"Full description", "Full write-up"}  # long text that's meant to scroll
CELL_REF = re.compile(r"(?<![A-Za-z!:])(\$?[A-Z]{1,3}\$?)(\d+)\b")  # A2, $Q2; not Videos!$G:$G


def _shift_refs(formula, at, by):
    """Move same-sheet row references at or below row `at` down by `by` rows."""
    return CELL_REF.sub(lambda m: m.group(1) + str(int(m.group(2)) + by if int(m.group(2)) >= at else int(m.group(2))),
                        formula)


def _retarget(formula, old_row, new_row):
    return CELL_REF.sub(lambda m: m.group(1) + (str(new_row) if int(m.group(2)) == old_row else m.group(2)), formula)


class Book:
    def __init__(self, path=WORKBOOK):
        self.path = path
        self.wb = openpyxl.load_workbook(path)

    # --- reading ---------------------------------------------------------------
    def headers(self, tab):
        return {c.value: c.column for c in self.wb[tab][1] if c.value}

    def last_row(self, tab):
        ws = self.wb[tab]
        for r in range(ws.max_row, 1, -1):
            if any(c.value not in (None, "") for c in ws[r]):
                return r
        return 1

    def find(self, tab, **match):
        """The one row whose cells equal every header=value given, e.g. find("Builds", Build="…", Version=None)."""
        h = self.headers(tab)
        ws = self.wb[tab]
        rows = [r for r in range(2, self.last_row(tab) + 1)
                if all(ws.cell(r, h[k]).value == v for k, v in match.items())]
        if len(rows) != 1:
            raise ValueError(f"{tab}: {len(rows)} rows match {match}")
        return rows[0]

    def get(self, tab, row, header):
        return self.wb[tab].cell(row, self.headers(tab)[header]).value

    # --- writing ---------------------------------------------------------------
    def set(self, tab, row, header, value, link=None):
        """Change one cell. If the new text needs more room, the row grows (it never shrinks)."""
        ws = self.wb[tab]
        cell = ws.cell(row, self.headers(tab)[header])
        cell.value = value
        if link is not None:
            cell.hyperlink = link or None
        need = self.fit_height(tab, row)
        if need > (ws.row_dimensions[row].height or 0):
            ws.row_dimensions[row].height = need
        return cell

    def add_row(self, tab, values, links=None, at=None, height=None):
        """Add a row and return its number. `values` and `links` are keyed by column heading."""
        ws = self.wb[tab]
        h = self.headers(tab)
        unknown = set(values) | set(links or {})
        unknown -= set(h)
        if unknown:
            raise KeyError(f"{tab} has no column(s) {sorted(unknown)}")
        last = self.last_row(tab)
        if at is None:
            at = 2 if tab in NEWEST_FIRST else last + 1
        template = at if at <= last else last          # an existing row to copy formats from
        ncols = ws.max_column

        if at <= last:                                  # make room: move rows at..last down one
            for r in range(last, at - 1, -1):
                for c in range(1, ncols + 1):
                    a, b = ws.cell(r, c), ws.cell(r + 1, c)
                    v = a.value
                    if isinstance(v, str) and v.startswith("="):
                        v = _shift_refs(v, at, 1)
                    b.value = v
                    b._style = copy.copy(a._style)
                    b.hyperlink = None
                    if a.hyperlink:
                        b.hyperlink = copy.copy(a.hyperlink)
                        b.hyperlink.ref = b.coordinate
                ws.row_dimensions[r + 1].height = ws.row_dimensions[r].height
            template += 1                               # the template row moved down too
            # formulas above the insert point that point into the moved rows
            for r in range(2, at):
                for c in range(1, ncols + 1):
                    v = ws.cell(r, c).value
                    if isinstance(v, str) and v.startswith("="):
                        ws.cell(r, c).value = _shift_refs(v, at, 1)

        for c in range(1, ncols + 1):                   # the new row: template formats, given values
            cell, t = ws.cell(at, c), ws.cell(template, c)
            cell._style = copy.copy(t._style)
            cell.hyperlink = None
            head = ws.cell(1, c).value
            tv = t.value
            if head in values:
                cell.value = values[head]
            elif isinstance(tv, str) and tv.startswith("="):
                cell.value = _retarget(tv, template, at)  # Watch: same formula, its own row
            else:
                cell.value = None
            if links and head in links and links[head]:
                cell.hyperlink = links[head]
                if head not in values:                  # same link text as the row it copies
                    cell.value = tv if t.hyperlink else links[head]

        for table in ws.tables.values():               # keep the Excel Table covering every row
            start, end = table.ref.split(":")
            new_end = re.sub(r"\d+$", str(max(int(re.search(r"\d+$", end).group()), self.last_row(tab))), end)
            table.ref = f"{start}:{new_end}"
        ws.row_dimensions[at].height = height or self.fit_height(tab, at)
        return at

    def fit_height(self, tab, row):
        """A row height that shows all the wrapped text: 4 + 12.75 per line, as the workbook uses."""
        ws = self.wb[tab]
        lines = 1
        for c in ws[row]:
            v = c.value
            head = ws.cell(1, c.column).value
            if not isinstance(v, str) or v.startswith("=") or head in SKIP_FOR_HEIGHT:
                continue
            width = ws.column_dimensions[c.column_letter].width or 8.43
            n = sum(max(1, math.ceil(len(p) * 1.2 / width)) for p in v.split("\n"))  # errs on the roomy side
            lines = max(lines, n)
        return 4 + 12.75 * lines

    def save(self, path=None):
        self.wb.save(path or self.path)


# --- command line --------------------------------------------------------------
def _git(*args, check=True):
    return subprocess.run(["git", "-C", ROOT, *args], check=check, capture_output=True, text=True).stdout.strip()


def _export(book_path, previous=None):
    out = os.path.join(tempfile.mkdtemp(), "codex.json")
    cmd = [sys.executable, os.path.join(ROOT, "scripts", "export.py"), book_path, out]
    if previous:
        cmd += ["--previous", previous]
    return subprocess.run(cmd, capture_output=True, text=True)


def _recalc_errors(book_path):
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        return None
    outdir = tempfile.mkdtemp()
    subprocess.run([soffice, "--headless", "--calc", "--convert-to", "xlsx", "--outdir", outdir, book_path],
                   capture_output=True, timeout=300)
    done = os.path.join(outdir, os.path.basename(book_path))
    if not os.path.exists(done):
        return ["LibreOffice could not open the workbook"]
    wb = openpyxl.load_workbook(done, data_only=True)
    return [f"{ws.title}!{c.coordinate} {c.value}" for ws in wb for row in ws.iter_rows() for c in row
            if isinstance(c.value, str) and re.fullmatch(r"#[A-Z/0!?]+[!?]?", c.value)]


def main(argv):
    cmd = argv[0] if argv else "help"
    if cmd == "start":
        _git("fetch", "-q", "origin", "main")
        if _git("status", "--porcelain", "--", "compendium.xlsx"):
            sys.exit("compendium.xlsx has uncommitted changes; start from a clean copy of main.")
        if _git("rev-parse", "HEAD") != _git("rev-parse", "origin/main"):
            sys.exit("This checkout isn't at the latest main; run: git checkout main && git pull")
        open(BASE_SHA, "w").write(_git("rev-parse", "origin/main"))
        shutil.copyfile(WORKBOOK, BASE_BOOK)
        print(f"Started from main {_git('rev-parse', '--short', 'origin/main')}; kept a copy to compare with.")
    elif cmd == "check":
        if not os.path.exists(BASE_BOOK):
            sys.exit('Run "python scripts/codex.py start" first.')
        res = _export(WORKBOOK, BASE_BOOK)
        print(res.stdout + res.stderr, end="")
        errs = _recalc_errors(WORKBOOK)
        if errs is None:
            print("(LibreOffice not installed: formulas not recalculated)")
        elif errs:
            print("Formula errors after recalculating:", *errs, sep="\n  ")
        else:
            print("Recalculated in LibreOffice: no formula errors.")
        return 0 if res.returncode == 0 and not errs else 1
    elif cmd == "publish":
        if len(argv) < 2:
            sys.exit('Give a commit message: python scripts/codex.py publish "Codex65: …"')
        if not os.path.exists(BASE_SHA):
            sys.exit('Run "python scripts/codex.py start" first.')
        _git("fetch", "-q", "origin", "main")
        base, now = open(BASE_SHA).read().strip(), _git("rev-parse", "origin/main")
        if base != now:
            sys.exit(f"main has moved since start ({base[:7]} -> {now[:7]}): someone else pushed. "
                     "Nothing was pushed. Start again from the new main and redo the edits.")
        res = _export(WORKBOOK, BASE_BOOK)
        if res.returncode != 0:
            sys.exit("The export failed, so nothing was pushed:\n" + res.stdout + res.stderr)
        _git("add", "compendium.xlsx")
        _git("commit", "-q", "-m", argv[1])
        push = subprocess.run(["git", "-C", ROOT, "-c", "push.negotiate=true", "push", "-q", "origin", "HEAD:main"],
                              capture_output=True, text=True)
        if push.returncode != 0:
            sys.exit("Committed locally but the push failed (upload compendium.xlsx on GitHub instead):\n" + push.stderr)
        os.remove(BASE_SHA)
        print(f"Pushed {_git('rev-parse', '--short', 'HEAD')} to main. Check the latest Actions run.")
    else:
        print(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
