"""Commit, release and runner checks. Synthetic numbers, local bytes and temporary files only."""

import contextlib
import hashlib
import io
import sys
from copy import deepcopy
from unittest.mock import patch
from zipfile import ZipFile

from base import Local, ROOT, SKILL
from common import RELEASE, VERSION
from test_p2 import invoke
import package
import release_check as release
import verify


class Distribution(Local):
    def test_exact_repository_and_archive_memberships(self):
        lab = package.contents()
        self.assertFalse(any(name.startswith(".github/") for name in lab))
        self.assertEqual(len(lab), len(package.TOP) + len(package.FILES))
        self.assertEqual(set(package.REPOSITORY_ONLY), {
            ".github/ISSUE_TEMPLATE/fee-schedule.md", ".github/ISSUE_TEMPLATE/unexpected-result.md",
            ".github/ISSUE_TEMPLATE/offline-exercise.md",
            ".github/workflows/offline.yml", ".github/pull_request_template.md",
        })
        if (ROOT/".github").exists() or (ROOT/".git").exists():
            repo = package.repository_contents()
            self.assertEqual(set(repo) - set(lab), set(package.REPOSITORY_ONLY))
            self.assertTrue(lab.items() <= repo.items())
        else:
            # An extracted lab can rebuild both distributions, never a Git proof.
            with self.assertRaises(ValueError):
                package.repository_contents()

    def test_new_private_files_do_not_enter_archives(self):
        with patch.object(package, "ROOT", self.d), patch.object(package, "TOP", ["README.md"]), \
                patch.object(package, "FILES", ["SKILL.md"]):
            (self.d/package.SKILL).mkdir(parents=True)
            (self.d/"README.md").write_bytes(b"lab\r\n")
            (self.d/package.SKILL/"SKILL.md").write_bytes(b"skill\n")
            for name in ("studies.sqlite3", "paper.sqlite3", "account.csv", "report.json", "prices.csv.gz"):
                (self.d/package.SKILL/name).write_bytes(b"excluded")
            out = self.d/"dist"
            with contextlib.redirect_stdout(io.StringIO()):
                package.build(out)
            with ZipFile(out/"trade-replay-lab.zip") as z:
                self.assertEqual(set(z.namelist()), {"trade-replay-lab/README.md",
                                                     "trade-replay-lab/.agents/skills/trade-replay/SKILL.md"})
            with ZipFile(out/"trade-replay.zip") as z:
                self.assertEqual(z.namelist(), ["trade-replay/SKILL.md"])
            # Changing even the checksum list must fail before extraction.
            (out/"SHA256SUMS.txt").write_bytes(b"invalid")
            with self.assertRaises(ValueError):
                release.verify_pair(out, self.d/"install")
            self.assertFalse((self.d/"install").exists())

    def test_private_archive_member_is_refused_even_with_new_matching_sums(self):
        out = self.d/"bundle"
        with contextlib.redirect_stdout(io.StringIO()):
            package.build(out)
        with ZipFile(out/"trade-replay-lab.zip", "a") as z:
            z.writestr("trade-replay-lab/private/paper.sqlite3", b"generated marker")
        sums = "".join(hashlib.sha256((out/name).read_bytes()).hexdigest()+"  "+name+"\n"
                       for name in ("trade-replay.zip", "trade-replay-lab.zip"))
        (out/"SHA256SUMS.txt").write_text(sums, encoding="utf-8", newline="\n")
        with self.assertRaises(ValueError):
            release.verify_pair(out, self.d/"tampered")
        self.assertFalse((self.d/"tampered").exists())

    def test_repository_only_entry_cannot_overlap_or_escape(self):
        for extra in ("README.md", "readme.md", "../outside"):
            with self.subTest(extra=extra), patch.object(package, "REPOSITORY_ONLY", [extra]), \
                    self.assertRaises(ValueError):
                package.repository_contents()

    def test_changed_or_missing_maintenance_file_fails_before_extraction(self):
        path = ".github/workflows/offline.yml"
        entry = b"100644 blob "+b"1"*40+b" 2\t"+path.encode()+b"\0"
        blob = b"1"*40+b" blob 2\nx\n\n"
        for listing, expected in ((b"", {path: b"x\n"}), (entry, {path: b"y\n"}), (entry, {"extra": b"x\n"})):
            with self.subTest(expected=expected), patch.object(package, "repository_contents", return_value=expected), \
                    patch.object(release, "git_read", side_effect=[b"2"*40, listing, blob]), \
                    self.assertRaises(ValueError):
                release.extract_revision("HEAD", self.d/"tree")
            self.assertFalse((self.d/"tree").exists())

    def test_journal_registry_histories_and_sidecars_are_probed(self):
        self.assertTrue({"reports/proof.json", "dist/SHA256SUMS.txt", "raw/history.json"}
                        <= set(release.PRIVATE_ROOTS))
        probes = set(release.PRIVATE_PROBES)
        for db in ("paper.sqlite3", "studies.sqlite3"):
            for suffix in ("", "-wal", "-shm", "-journal"):
                self.assertIn(db+suffix, probes)
        self.assertTrue({"reuse.local.json", "prices.csv", "prices.csv.gz", "history.json.gz", ".env", "backup.zip"} <= probes)

    def test_markdown_and_both_launchers_agree(self):
        files = package.contents()
        self.assertEqual(release.run(ROOT, "replay.py", "--version"), RELEASE)
        self.assertEqual(release.run(SKILL, "scripts/run.py", "--version"), RELEASE)
        self.assertEqual(release.check_versions(files, RELEASE), VERSION)
        for key in ("README.md", "README.fr.md", (package.SKILL/"SKILL.md").as_posix()):
            for bad in (b"", files[key].replace(VERSION.encode(), b"99.0.0")):
                with self.subTest(key=key), self.assertRaises(ValueError):
                    release.check_versions({**files, key: bad}, RELEASE)
        with self.assertRaises(ValueError):
            release.check_versions(files, RELEASE+"-stale")

    def test_skill_interface_rejects_missing_or_ambiguous_activation(self):
        template = (SKILL/"agents/openai.yaml").read_text(encoding="utf-8")
        folder = self.d/"agents"
        folder.mkdir()
        ui = folder/"openai.yaml"
        ui.write_text(template, encoding="utf-8")
        self.assertTrue(release.skill_prompt(self.d).startswith("$trade-replay "))
        for broken in (template.replace("$trade-replay", "$other"),
                       template.replace("allow_implicit_invocation: true", "allow_implicit_invocation: false"),
                       template.replace("  short_description:", "  short_description: []\n  short_description:"),
                       template.replace("  display_name:", "  display_name: #"), ""):
            ui.write_text(broken, encoding="utf-8")
            with self.assertRaises(ValueError):
                release.skill_prompt(self.d)
        files = package.contents()
        key = (package.SKILL/"SKILL.md").as_posix()
        for bad in (b"name: wrong", b"name: trade-replay\nname: trade-replay"):
            with self.assertRaises(ValueError):
                release.check_versions({**files, key: files[key].replace(b"name: trade-replay", bad)}, RELEASE)

    def test_front_matter_accepts_crlf_and_rejects_ambiguous_metadata(self):
        files = package.contents()
        key = (package.SKILL/"SKILL.md").as_posix()
        raw = files[key].replace(b"\n", b"\r\n")
        self.assertEqual(release.check_versions({**files, key: raw}, RELEASE), VERSION)
        for bad in (raw.replace(b"metadata:", b"unrelated:"),
                    raw.replace(b"metadata:", b'metadata:\r\n  version: "0.0.0"'),
                    raw.replace(b"metadata:", b"metadata:\r\nmetadata:")):
            with self.assertRaises(ValueError):
                release.check_versions({**files, key: bad}, RELEASE)


class Verification(Local):
    def test_only_the_event_commit_and_matching_tag_are_accepted(self):
        head = "b"*40
        env = dict(GITHUB_ACTIONS="true", GITHUB_SHA=head, GITHUB_REF="refs/pull/42/merge",
                   GITHUB_RUN_ID="42", GITHUB_RUN_ATTEMPT="2")
        self.assertEqual(verify.check_context(head, VERSION, {}), {"runner": "local"})
        self.assertEqual(verify.check_context(head, VERSION, env),
                         {"runner": "github-actions", "run_id": "42", "attempt": 2})
        verify.check_context(head, VERSION, dict(env, GITHUB_REF="refs/tags/v"+VERSION))
        for bad in (dict(env, GITHUB_SHA="a"*40), dict(env, GITHUB_SHA=""),
                    dict(env, GITHUB_REF="refs/tags/v0.0.0"), dict(env, GITHUB_RUN_ID=""),
                    dict(env, GITHUB_RUN_ATTEMPT="0")):
            with self.assertRaises(ValueError):
                verify.check_context(head, VERSION, bad)

    def test_dirty_worktree_or_a_different_tip_stops_before_tests(self):
        for status in (b"?? private.txt\0", b" M README.md\0", b"A  extra.py\0"):
            with patch.object(release, "git_read", return_value=status), self.assertRaises(ValueError):
                verify.clean_head()
        with patch.object(verify, "clean_head", return_value="a"*40), \
                patch.object(release, "extract_revision", return_value="b"*40), \
                patch.object(verify, "suites", side_effect=AssertionError), self.assertRaises(ValueError):
            verify.verify("b"*40)

    def test_exact_counts_require_nonempty_complete_test_suites(self):
        log = "...\nRan 3 tests in 0.123s\n\nOK\n"
        tap = "# tests 4\n# pass 4\n# fail 0\n# cancelled 0\n# skipped 0\n# todo 0\n"
        self.assertEqual(verify.test_counts(log, tap), {"python": 3, "node": 4})
        for bad in ("", log.replace("3 tests", "0 tests"), log.replace("OK", "OK (skipped=1)"),
                    log.replace("OK", "FAILED")):
            with self.assertRaises(ValueError):
                verify.test_counts(bad, tap)
        for bad in ("", tap+tap, tap.replace("4", "0"), tap.replace("pass 4", "pass 3"),
                    *(tap.replace(key+" 0", key+" 1") for key in ("fail", "skipped", "cancelled", "todo"))):
            with self.assertRaises(ValueError):
                verify.test_counts(log, bad)

    def test_child_failure_cannot_be_reported_as_success(self):
        with self.assertRaisesRegex(ValueError, "23"):
            verify.run(self.d, sys.executable, "-B", "-c", "raise SystemExit(23)")

    def test_fict_requires_a_block_real_costs_and_same_capital_savings(self):
        doc = invoke("card", "--profile", SKILL/"assets/example.json", "--symbol", "FICT",
                     "--entry", "101.50", "--stop", "100.20", "--target", "103.45", "--qty", 5)
        self.assertEqual(release.check_fict(doc, RELEASE)["state"], "BLOCK")
        for path, wrong in (("paper_only", False), ("synthetic", False), ("symbol", "OTHER"), ("state", "PAPER"),
                            ("sizing.target_net", 1.32), ("sizing.break_even_limit", 103.15),
                            ("sizing.gap_5_net", -35), ("funding.held_loss", 35),
                            ("sizing.passive.capital", 100), ("sizing.passive.savings.source", "UNKNOWN")):
            changed = deepcopy(doc)
            target = changed
            *fields, field = path.split(".")
            for key in fields:
                target = target[key]
            target[field] = wrong
            with self.subTest(path=path), self.assertRaises(ValueError):
                release.check_fict(changed, RELEASE)
