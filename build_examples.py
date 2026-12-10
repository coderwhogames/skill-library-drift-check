#!/usr/bin/env python3
"""Write the two example skill libraries under ./examples.

The examples are generated rather than committed so the repo stays flat and the
libraries always match what test_drift_check.py builds.

    python3 build_examples.py
    python3 drift-check.py --library ./examples/drifting-library \\
        --routing ./examples/drifting-library/routing.md \\
        --log ./examples/drifting-library/DECISIONS.md
"""

import datetime
import os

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
    """One skill per failure mode."""
    skill("drifting-library", "weekly-report", None,
          "Retention window: 30 days. Build the report from last week's numbers.")
    skill("drifting-library", "expense-audit", "Audits a quarter of expenses.",
          "Retention window: 30 days. Flag anything over the cap.")
    skill("drifting-library", "meeting-notes", "Turns a meeting into decisions.",
          "Follow `knowledge/style-guide.md` for the summary.")
    skill("drifting-library", "vendor-onboarding", "Onboards a new vendor.",
          "The old checklist is superseded.")
    skill("drifting-library", "quarter-close", "Closes the quarter.",
          "Reconcile, then file the summary.")
    write("drifting-library/routing.md", "weekly-report\nexpense-audit\n")
    write("drifting-library/DECISIONS.md",
          "2020-01-01 | picked the report template\n"
          "2020-01-08 | retired the old vendor checklist\n")


def clean_library():
    """The same shape, with every check passing."""
    skill("clean-library", "weekly-report", "Builds the Monday status report.",
          "Read `references/report-template.md` before you start.")
    write("clean-library/weekly-report/references/report-template.md",
          "Date | Owner | Status | Notes\n")
    skill("clean-library", "expense-audit", "Audits a quarter of expenses.",
          "Retention window: 30 days. Superseded by the 2026-10-04 entry.")
    skill("clean-library", "meeting-notes", "Turns a meeting into decisions.",
          "Follow `references/style-guide.md` for the summary.")
    write("clean-library/meeting-notes/references/style-guide.md",
          "Lead with the decision, then the evidence.\n")
    skill("clean-library", "vendor-onboarding", "Onboards a new vendor.",
          "Check the vendor against the approved list.")
    write("clean-library/routing.md",
          "weekly-report\nexpense-audit\nmeeting-notes\nvendor-onboarding\n")
    write("clean-library/DECISIONS.md",
          datetime.date.today().isoformat() + " | picked the report template\n")


if __name__ == "__main__":
    drifting_library()
    clean_library()
    print("wrote %s" % ROOT)
