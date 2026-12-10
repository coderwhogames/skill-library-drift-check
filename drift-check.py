#!/usr/bin/env python3
"""drift-check - find stale, dangling and unrouted content in a skill library.

A skill library is a set of directories that each hold a SKILL.md, plus a routing
file that decides which skill a task loads. Libraries rot in six predictable ways,
and each check below exists because one of them caused a real, repeated failure:

  1. A skill with no frontmatter description. Nothing can route to it, so it never runs.
  2. A skill the routing file never names. Same outcome, quieter.
  3. A file a skill tells you to read that does not exist. A rule the work cannot
     open is not a rule.
  4. A capture log whose newest dated entry is older than --stale-days. Corrections
     have stopped landing where the work reads them.
  5. One rule repeated across many skills with no single source.
  6. A line that says something is superseded without naming what it supersedes.
  7. With --compare, a copy that has fallen behind the source it came from: a file
     the source has and the copy does not, a file that exists in both but differs,
     a file only the copy has.

Read-only: it never writes to the library. Exit 0 clean, 1 on drift.

    python3 drift-check.py --library ./skills
    python3 drift-check.py --library ./skills --routing ./skills/routing/SKILL.md \\
        --log ./skills/DECISIONS.md --stale-days 7 --duplicate "retention window"
    python3 drift-check.py --library ./skills --compare ./skills-source

Notes on check 3. Only tokens that name a file with a known extension count as
path references; prose slashes such as "hold/close" do not. A reference resolves
against the skill's own directory, the library root, and any --resolve-against
root, so "references/playbook.md" is correct inside a skill folder. A reference on
a line that says the target may be absent is treated as a declared external
dependency and skipped, which is how you keep an intentional pointer to a repo you
do not have without silencing the check. Paths that only exist after a recipe runs
(a local install, a scratch output) will be reported; add the same "may be absent"
wording to that line if the pointer is intentional.
"""

import argparse
import datetime
import difflib
import hashlib
import os
import re
import sys

DATE_RE = re.compile(r"(20\d\d)-(\d\d)-(\d\d)")
# A path reference must look like a path: at least one directory segment and a
# file name with an extension. Bare names ("DECISIONS.md"), prose slashes
# ("hold/close") and URL suffixes ("direct/.json") are not references.
PATH_RE = re.compile(
    r"/?[\w.-]+/[\w./-]*[\w-]\.(?:md|py|sh|json|txt|ya?ml|toml|cfg|ini|csv|pdf|mp4|png|jpe?g|so|deb|xz|gz|tar)"
)
SUPERSEDE_RE = re.compile(r"\bsupersede[sd]?\b", re.I)
SUPERSEDE_TARGET_RE = re.compile(
    r"(line \d+|#\d+|20\d\d-\d\d-\d\d|20\d\d-\d\d|\d{1,2} \w{3}"
    r"|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\w* 20\d\d"
    r"|\bthe \w+ (?:entry|line|section)|\bbelow\b|\babove\b)",
    re.I,
)
EXTERNAL_MARKERS = ("unavailable", "if that path does not exist", "may be absent", "not present")


def read(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def find_skills(lib):
    found = []
    for root, dirs, files in os.walk(lib):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        if "SKILL.md" in files:
            found.append((os.path.relpath(root, lib), os.path.join(root, "SKILL.md")))
    return sorted(found)


def snapshot(lib):
    """Relative path -> sha256 for every file under lib, hidden files excluded."""
    snap = {}
    for root, dirs, files in os.walk(lib):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for name in files:
            if name.startswith("."):
                continue
            path = os.path.join(root, name)
            rel = os.path.relpath(path, lib).replace(os.sep, "/")
            with open(path, "rb") as f:
                snap[rel] = hashlib.sha256(f.read()).hexdigest()
    return snap


def diff_detail(copy_path, source_path):
    """Per-file difference in words: lines added, removed, first line that differs."""
    try:
        copy_lines = read(copy_path).splitlines()
        source_lines = read(source_path).splitlines()
    except OSError:
        return " (could not be read for a line diff)"
    added = removed = 0
    for line in difflib.unified_diff(source_lines, copy_lines, n=0, lineterm=""):
        if line.startswith("+") and not line.startswith("+++"):
            added += 1
        elif line.startswith("-") and not line.startswith("---"):
            removed += 1
    first = min(len(copy_lines), len(source_lines)) + 1
    for i, (a, b) in enumerate(zip(copy_lines, source_lines), 1):
        if a != b:
            first = i
            break
    return " (%d line(s) added, %d removed, first difference at line %d)" % (added, removed, first)


def check_compare(out, bad, lib, source, label):
    """7. the copy against the source it came from, one line per file."""
    out("CHECK", "7. the copy matches its source (%s)" % label)
    if not os.path.isdir(source):
        bad("source directory %s does not exist" % source)
        return 0
    copy_snap, source_snap = snapshot(lib), snapshot(source)
    findings = 0
    for rel in sorted(source_snap):
        if rel not in copy_snap:
            bad("%s exists in the source but not in the copy" % rel)
            findings += 1
        elif source_snap[rel] != copy_snap[rel]:
            bad("%s differs from the source%s"
                % (rel, diff_detail(os.path.join(lib, rel), os.path.join(source, rel))))
            findings += 1
    for rel in sorted(copy_snap):
        if rel not in source_snap:
            bad("%s exists in the copy but not in the source" % rel)
            findings += 1
    if not findings:
        out("OK", "7. all %d files match the source" % len(source_snap))
    return findings


def main():
    ap = argparse.ArgumentParser(description="Find drift in a skill library.")
    ap.add_argument("--library", required=True, help="root of the skill library")
    ap.add_argument("--compare",
                    help="source library this one was copied from; diffs the two file trees")
    ap.add_argument("--routing", help="routing file that names which skills a task loads")
    ap.add_argument("--log", action="append", default=[],
                    help="capture log with dated entries; repeatable")
    ap.add_argument("--stale-days", type=int, default=7,
                    help="a log older than this is drift (default 7)")
    ap.add_argument("--duplicate", action="append", default=[],
                    help="token that should live in one skill; repeatable")
    ap.add_argument("--resolve-against", action="append", default=[],
                    help="extra root to resolve references against; repeatable")
    args = ap.parse_args()

    lib = os.path.abspath(args.library)
    if not os.path.isdir(lib):
        print("no such library: %s" % lib)
        return 1
    skills = find_skills(lib)
    if not skills:
        print("no SKILL.md found under %s" % lib)
        return 1

    drift, warn = [], []

    def out(tag, msg):
        print("%-6s %s" % (tag, msg))

    def bad(msg):
        drift.append(msg)
        out("DRIFT", msg)

    # 1. descriptions
    out("CHECK", "1. every skill declares itself in frontmatter")
    for name, path in skills:
        txt = read(path)
        if not (txt.startswith("---") and re.search(r"^description:[ \t]*\S", txt[:2000], re.M)):
            bad("%s/SKILL.md has no frontmatter description - nothing can route to it" % name)
    if not any("no frontmatter" in d for d in drift):
        out("OK", "1. all %d skills have a description" % len(skills))

    # 2. routing coverage
    out("CHECK", "2. the routing file names every skill")
    routing = args.routing
    if not routing:
        cands = [p for n, p in skills if "routing" in n.lower()]
        routing = cands[0] if len(cands) == 1 else None
    if routing and os.path.isfile(routing):
        text = read(routing)
        missing = [os.path.basename(n) for n, _ in skills if os.path.basename(n) not in text]
        if missing:
            bad("not named in %s: %s" % (os.path.relpath(routing, lib), ", ".join(missing)))
        else:
            out("OK", "2. routing names all %d skills" % len(skills))
    else:
        out("SKIP", "2. no routing file given or found; pass --routing")

    # 3. path references
    out("CHECK", "3. every file a skill tells you to read exists")
    roots = [lib] + [os.path.abspath(r) for r in args.resolve_against]
    # A skill may declare an external root on a line that says it may be absent.
    # References under that root are declared dependencies, not drift.
    external_roots = set()
    for _n, _p in skills:
        for _line in read(_p).splitlines():
            if any(marker in _line for marker in EXTERNAL_MARKERS):
                for _t in re.findall(r"/[\w.-]+(?:/[\w.-]+){1,2}", _line):
                    external_roots.add(_t)
    checked = 0
    for name, path in skills:
        body = read(path)
        skill_dir = os.path.dirname(path)
        for m in PATH_RE.finditer(body):
            ref = m.group(0).strip("`").rstrip("`.,;:)")
            if not ref or "http" in body[max(0, m.start() - 8):m.start()]:
                continue
            # Scratch, home and shell-variable paths belong to a session, not the library.
            if ref.startswith(("/tmp/", "~")) or "HOME" in ref:
                continue
            if ref.startswith(("usr/", "bin/", "opt/", "etc/")):
                continue
            if body[max(0, m.start() - 1):m.start()] == "$":
                continue
            checked += 1
            line = body[max(0, m.start() - 250):m.end() + 150]
            if any(marker in line for marker in EXTERNAL_MARKERS):
                continue
            if any(ref.startswith(prefix) for prefix in external_roots):
                continue
            cands = [ref, os.path.expanduser(ref), os.path.join(skill_dir, ref)]
            cands += [os.path.join(r, ref) for r in roots]
            if not any(os.path.exists(c) for c in cands):
                bad("%s/SKILL.md points at %s, which does not exist" % (name, ref))
    if not any("points at" in d for d in drift):
        out("OK", "3. all %d path references resolve" % checked)

    # 4. capture logs
    out("CHECK", "4. capture logs are current (limit %d days)" % args.stale_days)
    if not args.log:
        out("SKIP", "4. no --log given; pass one per capture log")
    today = datetime.date.today()
    for log in args.log:
        if not os.path.isfile(log):
            bad("%s is missing" % log)
            continue
        dates = DATE_RE.findall(read(log))
        parsed = []
        for a, b, c in dates:
            try:
                parsed.append(datetime.date(int(a), int(b), int(c)))
            except ValueError:
                pass
        if not parsed:
            bad("%s has no usable dated entries" % log)
            continue
        newest = max(parsed)
        age = (today - newest).days
        if age > args.stale_days:
            bad("%s newest entry is %s, %d days old - capture has stopped"
                % (os.path.basename(log), newest, age))
        else:
            out("OK", "4. %s newest entry %s (%d days)"
                % (os.path.basename(log), newest, age))

    # 5. duplicated rules
    out("CHECK", "5. each rule lives in one place")
    if not args.duplicate:
        out("SKIP", "5. no --duplicate token given")
    for token in args.duplicate:
        hits = [n for n, p in skills if token in read(p)]
        if len(hits) > 1:
            warn.append(token)
            out("WARN", "5. '%s' appears in %d skills (%s) - confirm each one points at a single source"
                % (token, len(hits), ", ".join(hits)))
        else:
            out("OK", "5. '%s' lives in %d skill" % (token, len(hits)))

    # 6. supersession markers
    out("CHECK", "6. a superseded rule names what it supersedes")
    for name, path in skills:
        for i, line in enumerate(read(path).splitlines(), 1):
            if SUPERSEDE_RE.search(line) and not SUPERSEDE_TARGET_RE.search(line):
                bad("%s/SKILL.md:%d says superseded but does not name the target" % (name, i))
    if not any("does not name the target" in d for d in drift):
        out("OK", "6. every supersession marker names its target")

    # 7. the copy against its source
    if args.compare:
        check_compare(out, bad, lib, os.path.abspath(args.compare), args.compare)

    print()
    if drift:
        print("%d drift item(s) across %d skills. Fix or record each before trusting the library."
              % (len(drift), len(skills)))
        return 1
    print("Clean: %d skills, no drift%s."
          % (len(skills), ", %d warning(s)" % len(warn) if warn else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
