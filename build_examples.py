#!/usr/bin/env python3
"""Write the two example skill libraries under ./examples.

Each example is a source/copy pair, so --compare has something real to run
against. The examples are generated rather than committed so the repo stays flat
and they always match what test_drift_check.py builds.

    python3 build_examples.py
    python3 drift-check.py --library ./examples/drifting-library/copy \\
        --routing ./examples/drifting-library/copy/routing.md \\
        --log ./examples/drifting-library/copy/DECISIONS.md
"""

import datetime
import os
import shutil

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "examples")


def write(rel, text):
    path = os.path.join(ROOT, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def skill(lib, name, description, body):
    head = "---\nname: %s\n" % name
    if description:
        head += "description: %s\n" % description
    head += "---\n\n# %s\n\n" % name
    write(os.path.join(lib, name, "SKILL.md"), head + body + "\n")


def drifting_library():
    """A copy with one skill per failure mode, and a source it has fallen behind."""
    copy = os.path.join("drifting-library", "copy")
    source = os.path.join("drifting-library", "source")

    skill(copy, "report", None,
          "Cap: 30 days of history. Build the report from last week's numbers.")
    skill(copy, "cost", "Audits a quarter of costs.",
          "Cap: 30 days of history. Flag anything over it.")
    skill(copy, "notes", "Turns a meeting into decisions.",
          "Follow `knowledge/style-guide.md` for the summary.")
    skill(copy, "vendors", "Onboards a new vendor.",
          "The old checklist is superseded.")
    skill(copy, "close", "Closes the quarter.",
          "Reconcile, then file the summary.")
    write(os.path.join(copy, "routing.md"), "report\ncost\n")
    write(os.path.join(copy, "log.md"),
          "2020-01-01 | picked the report template\n"
          "2020-01-08 | retired the old vendor checklist\n")

    # The source is what the copy came from: its log kept going after the copy's
    # stopped, it has a skill the copy never received, and the copy holds a
    # scratch note that never went back.
    shutil.copytree(os.path.join(ROOT, copy), os.path.join(ROOT, source))
    skill(source, "handoff", "Writes the handoff note at the end of a shift.",
          "Name the open items, then the next owner.")
    with open(os.path.join(ROOT, source, "log.md"), "a", encoding="utf-8") as f:
        f.write("2026-12-01 | retired the old cost checklist\n")
    write(os.path.join(copy, "close", "notes.md"),
          "Scratch notes that never went back to the source.\n")


def clean_library():
    """A copy whose source it matches exactly, with every check passing."""
    copy = os.path.join("clean-library", "copy")
    source = os.path.join("clean-library", "source")

    skill(copy, "report", "Builds the Monday status report.",
          "Read `references/report-template.md` before you start.")
    write(os.path.join(copy, "report", "references", "report-template.md"),
          "Date | Owner | Status | Notes\n")
    skill(copy, "cost", "Audits a quarter of costs.",
          "Cap: 30 days of history. Superseded by the 2026-10-04 entry.")
    skill(copy, "notes", "Turns a meeting into decisions.",
          "Follow `references/style-guide.md` for the summary.")
    write(os.path.join(copy, "notes", "references", "style-guide.md"),
          "Lead with the decision, then the evidence.\n")
    skill(copy, "vendors", "Onboards a new vendor.",
          "Check the vendor against the approved list.")
    write(os.path.join(copy, "routing.md"), "report\ncost\nnotes\nvendors\n")
    write(os.path.join(copy, "log.md"),
          datetime.date.today().isoformat() + " | picked the report template\n")

    shutil.copytree(os.path.join(ROOT, copy), os.path.join(ROOT, source))


if __name__ == "__main__":
    if os.path.isdir(ROOT):
        shutil.rmtree(ROOT)
    drifting_library()
    clean_library()
    print("wrote %s" % ROOT)
