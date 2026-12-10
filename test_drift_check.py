#!/usr/bin/env python3
"""Self-test for drift-check.py.

Builds throwaway fake skill libraries in a temp directory, so it needs no real
library and touches nothing outside the temp dir. Run it with:

    python3 test_drift_check.py
"""

import datetime
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "drift-check.py")
OLD_DATE = "2020-01-01"


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def skill(lib, name, description="does a thing", body=""):
    head = "---\nname: %s\n" % name
    if description is not None:
        head += "description: %s\n" % description
    head += "---\n\n# %s\n\n" % name
    write(os.path.join(lib, name, "SKILL.md"), head + body)


def run(*args):
    result = subprocess.run([sys.executable, SCRIPT] + list(args),
                            capture_output=True, text=True)
    return result.returncode, result.stdout + result.stderr


def drifting_library(lib):
    """A five-skill library that trips all six checks."""
    skill(lib, "weekly-report", description=None,
          body="Retention window: 30 days.\n")
    skill(lib, "expense-audit",
          body="Retention window: 30 days.\n")
    skill(lib, "meeting-notes",
          body="Follow `knowledge/style-guide.md` for the summary.\n")
    skill(lib, "vendor-onboarding",
          body="The old checklist is superseded.\n")
    skill(lib, "quarter-close",
          body="Close the quarter, then file it.\n")
    write(os.path.join(lib, "routing.md"), "weekly-report\nexpense-audit\n")
    write(os.path.join(lib, "DECISIONS.md"), OLD_DATE + " | picked the report template\n")


def clean_library(lib):
    """The same shape, with every check passing."""
    skill(lib, "weekly-report",
          body="Read `references/report-template.md` before you start.\n")
    write(os.path.join(lib, "weekly-report", "references", "report-template.md"),
          "Date | Owner | Status\n")
    skill(lib, "expense-audit",
          body="Retention window: 30 days. Superseded by the 2026-10-04 entry.\n")
    skill(lib, "meeting-notes",
          body="Follow `references/style-guide.md` for the summary.\n")
    write(os.path.join(lib, "meeting-notes", "references", "style-guide.md"),
          "Lead with the decision.\n")
    skill(lib, "vendor-onboarding",
          body="Check the vendor against the approved list.\n")
    write(os.path.join(lib, "routing.md"),
          "weekly-report\nexpense-audit\nmeeting-notes\nvendor-onboarding\n")
    write(os.path.join(lib, "DECISIONS.md"),
          datetime.date.today().isoformat() + " | picked the report template\n")


class DriftCheckTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.lib = os.path.join(self.tmp.name, "skills")
        os.makedirs(self.lib)

    def tearDown(self):
        self.tmp.cleanup()

    def args_for(self, lib):
        return ("--library", lib,
                "--routing", os.path.join(lib, "routing.md"),
                "--log", os.path.join(lib, "DECISIONS.md"),
                "--stale-days", "7",
                "--duplicate", "Retention window")

    def test_drifting_library_trips_all_six_checks(self):
        drifting_library(self.lib)
        code, out = run(*self.args_for(self.lib))
        self.assertEqual(code, 1, out)
        self.assertIn("weekly-report/SKILL.md has no frontmatter description", out)
        self.assertIn("not named in routing.md: meeting-notes, quarter-close, vendor-onboarding", out)
        self.assertIn("meeting-notes/SKILL.md points at knowledge/style-guide.md", out)
        self.assertIn("newest entry is %s" % OLD_DATE, out)
        self.assertIn("'Retention window' appears in 2 skills", out)
        self.assertIn("vendor-onboarding/SKILL.md:8 says superseded but does not name the target", out)
        self.assertIn("5 drift item(s) across 5 skills", out)

    def test_clean_library_passes_all_six_checks(self):
        clean_library(self.lib)
        code, out = run(*self.args_for(self.lib))
        self.assertEqual(code, 0, out)
        for check in ("1. all 4 skills have a description",
                      "2. routing names all 4 skills",
                      "3. all 2 path references resolve",
                      "4. DECISIONS.md newest entry",
                      "5. 'Retention window' lives in 1 skill",
                      "6. every supersession marker names its target"):
            self.assertIn(check, out)
        self.assertIn("Clean: 4 skills, no drift", out)

    def test_empty_description_counts_as_missing(self):
        skill(self.lib, "alpha", description="")
        code, out = run("--library", self.lib)
        self.assertEqual(code, 1, out)
        self.assertIn("has no frontmatter description", out)

    def test_url_is_not_a_path(self):
        skill(self.lib, "alpha", body="See https://example.com/docs/page.md for context.\n")
        code, out = run("--library", self.lib)
        self.assertEqual(code, 0, out)

    def test_bare_filename_is_not_a_path(self):
        skill(self.lib, "alpha", body="Write to DECISIONS.md when you are done.\n")
        code, out = run("--library", self.lib)
        self.assertEqual(code, 0, out)

    def test_declared_external_dependency_is_skipped(self):
        skill(self.lib, "alpha",
              body="Read `references/playbook.md` if that path does not exist yet, build it first.\n")
        code, out = run("--library", self.lib)
        self.assertEqual(code, 0, out)

    def test_stale_log_is_drift(self):
        skill(self.lib, "alpha")
        log = os.path.join(self.tmp.name, "DECISIONS.md")
        write(log, OLD_DATE + " | an old decision\n")
        code, out = run("--library", self.lib, "--log", log, "--stale-days", "7")
        self.assertEqual(code, 1, out)
        self.assertIn("capture has stopped", out)

    def test_impossible_date_does_not_crash(self):
        skill(self.lib, "alpha")
        log = os.path.join(self.tmp.name, "DECISIONS.md")
        write(log, "2026-13-45 | a typo, not a date\n")
        code, out = run("--library", self.lib, "--log", log)
        self.assertEqual(code, 1, out)
        self.assertIn("no usable dated entries", out)

    def test_duplicate_token_warns_without_failing(self):
        skill(self.lib, "alpha", body="retry-budget: 3\n")
        skill(self.lib, "beta", body="retry-budget: 3\n")
        code, out = run("--library", self.lib, "--duplicate", "retry-budget")
        self.assertEqual(code, 0, out)
        self.assertIn("WARN", out)
        self.assertIn("appears in 2 skills", out)

    def test_compare_reports_a_file_the_copy_never_received(self):
        source = os.path.join(self.tmp.name, "source")
        skill(self.lib, "alpha")
        skill(source, "alpha")
        skill(source, "handoff")
        code, out = run("--library", self.lib, "--compare", source)
        self.assertEqual(code, 1, out)
        self.assertIn("CHECK  7. the copy matches its source", out)
        self.assertIn("handoff/SKILL.md exists in the source but not in the copy", out)

    def test_compare_reports_a_file_that_differs_with_the_line_detail(self):
        source = os.path.join(self.tmp.name, "source")
        skill(self.lib, "alpha", body="line one\nline two changed\n")
        skill(source, "alpha", body="line one\nline two\n")
        code, out = run("--library", self.lib, "--compare", source)
        self.assertEqual(code, 1, out)
        self.assertIn("alpha/SKILL.md differs from the source "
                      "(1 line(s) added, 1 removed, first difference at line 9)", out)

    def test_compare_reports_a_file_only_the_copy_has(self):
        source = os.path.join(self.tmp.name, "source")
        skill(self.lib, "alpha")
        skill(source, "alpha")
        write(os.path.join(self.lib, "alpha", "scratch.md"), "only here\n")
        code, out = run("--library", self.lib, "--compare", source)
        self.assertEqual(code, 1, out)
        self.assertIn("alpha/scratch.md exists in the copy but not in the source", out)

    def test_compare_passes_when_the_pair_matches(self):
        source = os.path.join(self.tmp.name, "source")
        skill(self.lib, "alpha")
        skill(self.lib, "beta")
        skill(source, "alpha")
        skill(source, "beta")
        code, out = run("--library", self.lib, "--compare", source)
        self.assertEqual(code, 0, out)
        self.assertIn("OK     7. all 2 files match the source", out)

    def test_compare_against_a_missing_source_is_drift(self):
        skill(self.lib, "alpha")
        code, out = run("--library", self.lib, "--compare",
                        os.path.join(self.tmp.name, "nope"))
        self.assertEqual(code, 1, out)
        self.assertIn("source directory", out)

    def test_compare_is_silent_without_the_flag(self):
        skill(self.lib, "alpha")
        code, out = run("--library", self.lib)
        self.assertEqual(code, 0, out)
        self.assertNotIn("7.", out)

    def test_compare_runs_after_check_six(self):
        source = os.path.join(self.tmp.name, "source")
        skill(self.lib, "alpha")
        skill(source, "alpha")
        skill(source, "handoff")
        code, out = run("--library", self.lib, "--compare", source)
        self.assertLess(out.index("6. a superseded rule"), out.index("7. the copy matches"))

    def test_missing_library_is_an_error(self):
        code, out = run("--library", os.path.join(self.tmp.name, "nope"))
        self.assertEqual(code, 1, out)
        self.assertIn("no such library", out)

    def test_empty_library_is_an_error(self):
        code, out = run("--library", self.lib)
        self.assertEqual(code, 1, out)
        self.assertIn("no SKILL.md found", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
