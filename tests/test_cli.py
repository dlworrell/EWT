# SPDX-FileCopyrightText: 2026 Donovan Worrell
# SPDX-License-Identifier: Apache-2.0
"""EWT-SPEC-001, with stand-in tools. Set EWT_EDT and EWT_AEMS to run the real ones."""

import contextlib
import io
import json
import os
import shutil
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPOSITORY = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPOSITORY))
from ewt.cli import main  # noqa: E402
from ewt.workspace import sha256  # noqa: E402

EXAMPLE = REPOSITORY / "examples" / "brace"
EDT = """#!{python}
import pathlib, sys
if sys.argv[1] == "build":
    source = pathlib.Path("output/import/edom/canonical-document.edom.json").read_text()
    pathlib.Path("output/book.md").write_text(source)
    print("wrote", pathlib.Path("output/book.md").absolute())
sys.exit({codes}[sys.argv[1]])
"""


class Commands(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()
        self.workspace = self.folder / "workspace"
        shutil.copytree(EXAMPLE, self.workspace)
        self.output = self.folder / "out"

    def edt(self, build=0, check=0):
        path = self.folder / "edt"
        path.write_text(EDT.format(python=sys.executable, codes={"build": build, "check": check}))
        path.chmod(path.stat().st_mode | stat.S_IXUSR)
        return str(path)

    def aems(self, body):
        scripts = self.folder / "aems" / "scripts"
        scripts.mkdir(parents=True, exist_ok=True)
        (scripts / "aes_sec_001_scan.py").write_text(body)
        return str(scripts.parent)

    def run_ewt(self, *arguments):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main([str(a) for a in arguments])
        return code, out.getvalue(), err.getvalue()

    def build(self, **codes):
        return self.run_ewt("build", self.workspace, "--output", self.output, "--edt", self.edt(**codes))

    def report(self, *more):
        code, out, _ = self.run_ewt("report", self.workspace, "--output", self.output, *more)
        return code, json.loads(out)

    def snapshot(self):
        return {str(p.relative_to(self.workspace)): p.read_bytes() if p.is_file() else None
                for p in self.workspace.rglob("*")}

    def test_inspect_lists_projects_and_digests(self):
        code, out, err = self.run_ewt("inspect", self.workspace, "--edt", "no-such-edt")
        result = json.loads(out)
        self.assertEqual((code, err, result["tools"]), (0, "", {"edt": False}))
        [project] = result["projects"]
        self.assertEqual((project["id"], project["kind"]), ("brace", "edt-document"))
        self.assertEqual(project["files"]["edt.toml"], sha256(self.workspace / "project/edt.toml"))

    def test_nothing_in_the_workspace_changes(self):
        before = self.snapshot()
        self.run_ewt("inspect", self.workspace)
        self.assertEqual(self.build()[0], 0)
        self.report("--aems", self.aems("print('{\"findings\": []}')"))
        self.assertEqual(self.snapshot(), before)

    def test_build_and_report_pass(self):
        code, out, _ = self.build()
        self.assertEqual((code, out), (0, "brace: passed\n"))
        record = json.loads((self.output / "ewt-build.json").read_text())
        [project] = record["projects"]
        self.assertEqual(list(project["outputs"]), ["output/book.md"])
        self.assertEqual(project["steps"]["build"]["stdout"], "wrote ./output/book.md\n")
        code, result = self.report()
        self.assertEqual((code, result["projects"][0]["status"], result["aems"]), (0, "passed", None))

    def test_a_failing_tool_is_recorded_and_returned(self):
        for codes, steps in (({"build": 1}, ["build"]), ({"check": 1}, ["build", "check"])):
            self.output = self.folder / steps[-1]
            code, out, _ = self.build(**codes)
            self.assertEqual((code, out), (1, "brace: failed\n"))
            record = json.loads((self.output / "ewt-build.json").read_text())
            self.assertEqual(list(record["projects"][0]["steps"]), steps)
            code, result = self.report()
            self.assertEqual((code, result["projects"][0]["status"]), (1, "failed"))

    def test_report_notices_changes_after_the_build(self):
        self.build()
        (self.output / "brace/output/book.md").write_text("edited")
        code, result = self.report()
        self.assertEqual((code, result["projects"][0]["status"]), (1, "outputs changed"))
        self.assertEqual(result["projects"][0]["changed"], ["output/book.md"])
        (self.workspace / "project/edt.toml").write_text("")
        self.assertEqual(self.report()[1]["projects"][0]["status"], "stale")

    def test_a_manifest_changed_after_the_build_makes_it_stale(self):
        other = self.workspace / "project/other.json"
        other.write_text("{}")
        self.build()
        self.assertEqual(self.report()[1]["projects"][0]["status"], "passed")
        # No project file changes: the manifest now names a document that was never built.
        manifest = self.workspace / "ewt.toml"
        manifest.write_text(manifest.read_text().replace("document.edom.json", "other.json"))
        code, result = self.report()
        self.assertEqual((code, result["projects"][0]["status"]), (1, "stale"))

    def test_report_passes_on_what_aems_finds(self):
        self.build()
        for body, code, status in (
            ("print('{\"findings\": [{\"rule\": \"x\"}]}')", 1, "findings"),
            ("print('not json')", 1, "failed"),
            ("import sys; print('{\"findings\": []}'); sys.exit(2)", 1, "failed"),
            ("print('{\"findings\": []}')", 0, "no findings"),
        ):
            result = self.report("--aems", self.aems(body))
            self.assertEqual((result[0], result[1]["aems"]["status"]), (code, status))

    def test_missing_tools(self):
        code, _, err = self.run_ewt("build", self.workspace, "--output", self.output, "--edt", "no-such-edt")
        self.assertEqual(code, 3)
        self.assertIn("EDT was not found: no-such-edt", err)
        self.assertFalse(self.output.exists())
        self.build()
        self.assertEqual(self.run_ewt("report", self.workspace, "--output", self.output,
                                      "--aems", self.folder)[0], 3)

    def test_unsafe_output_folders_are_refused(self):
        full = self.folder / "full"
        full.mkdir()
        (full / "keep").write_text("mine")
        for output, words in ((self.workspace / "out", "outside the workspace"), (full, "new or empty")):
            code, _, err = self.run_ewt("build", self.workspace, "--output", output, "--edt", self.edt())
            self.assertEqual(code, 2)
            self.assertIn(words, err)
        self.assertEqual((full / "keep").read_text(), "mine")

    def test_bad_workspaces_are_refused(self):
        manifest = self.workspace / "ewt.toml"
        good = manifest.read_text()
        for old, new, words in (
            ("schema_version = 1", "schema_version = 2", "schema_version = 1"),
            ('path = "project"', 'path = "../elsewhere"', "inside the workspace"),
            ('path = "project"', 'path = "/etc"', "inside the workspace"),
            ('path = "project"', 'path = "missing"', "not a folder"),
            ('"document.edom.json"', '"missing.json"', "does not exist"),
            ('"edt-document"', '"c-program"', "must be one of: edt-document; got c-program"),
            ('id = "brace"', 'id = "../x"', "lower-case letters"),
            ('id = "brace"', 'id = "brace"\ncommand = "rm"', "unknown keys: command"),
            ("[[project]]", "[[projects]]", "at least one"),
            ("[[project]]", "[[project", "cannot read"),
        ):
            with self.subTest(new=new):
                self.assertIn(old, good)
                manifest.write_text(good.replace(old, new))
                code, out, err = self.run_ewt("inspect", self.workspace)
                self.assertEqual((code, out), (2, ""))
                self.assertIn(words, err)
        manifest.write_text(good + good.split("\n\n", 1)[1])
        self.assertIn("unique", self.run_ewt("inspect", self.workspace)[2])
        manifest.unlink()
        self.assertIn("no ewt.toml", self.run_ewt("inspect", self.workspace)[2])

    def test_links_are_refused(self):
        (self.workspace / "project/secret").symlink_to("/etc/hostname")
        code, _, err = self.build()
        self.assertEqual(code, 2)
        self.assertIn("secret is a link", err)
        self.assertFalse(self.output.exists())

    def test_a_project_path_through_a_link_is_refused(self):
        manifest = self.workspace / "ewt.toml"
        good = manifest.read_text()
        outside = self.folder / "outside"
        shutil.copytree(self.workspace / "project", outside / "sub")
        (self.workspace / "link").symlink_to(outside)
        (self.workspace / "direct").symlink_to(outside / "sub")
        (self.workspace / "real").mkdir()
        (self.workspace / "real/link").symlink_to(outside)
        (self.workspace / "inner").symlink_to(self.workspace)
        for path, link in (("link/sub", "link"), ("direct", "direct"), ("real/link/sub", "real/link"),
                           ("inner/project", "inner")):
            manifest.write_text(good.replace('path = "project"', f'path = "{path}"'))
            for command in (("inspect", self.workspace),
                            ("build", self.workspace, "--output", self.output, "--edt", self.edt())):
                with self.subTest(path=path, command=command[0]):
                    code, out, err = self.run_ewt(*command)
                    self.assertEqual((code, out), (2, ""))
                    self.assertIn(f"goes through a link: {link}\n", err)
                    self.assertFalse(self.output.exists())

    def test_a_workspace_reached_through_a_link_works(self):
        alias = self.folder / "alias"
        alias.symlink_to(self.workspace)
        self.assertEqual(self.run_ewt("inspect", alias)[0], 0)

    def test_a_tool_that_runs_too_long_counts_as_failed(self):
        slow = self.folder / "slow"
        slow.write_text(f"#!{sys.executable}\nimport time\ntime.sleep(30)\n")
        slow.chmod(0o755)
        with mock.patch("ewt.cli.TIMEOUT", 0.5):
            code, out, _ = self.run_ewt("build", self.workspace, "--output", self.output, "--edt", slow)
        self.assertEqual((code, out), (1, "brace: failed\n"))
        [project] = json.loads((self.output / "ewt-build.json").read_text())["projects"]
        self.assertEqual(list(project["steps"]), ["build"])
        self.assertIsNone(project["steps"]["build"]["exit_code"])
        self.assertIn("stopped after", project["steps"]["build"]["stderr"])
        code, result = self.report()
        self.assertEqual((code, result["projects"][0]["status"]), (1, "failed"))

    def test_a_tool_that_cannot_run(self):
        tool = self.folder / "tool"
        for mode, words in ((0o644, "EDT was not found"), (0o755, "cannot run")):
            tool.write_text("#!/no/such/interpreter\n")
            tool.chmod(mode)
            with self.subTest(mode=oct(mode)):
                code, _, err = self.run_ewt("build", self.workspace, "--output", self.output, "--edt", tool)
                self.assertEqual(code, 3)
                self.assertIn(words, err)
                self.assertFalse((self.output / "ewt-build.json").exists())

    def test_an_unusable_record_is_refused(self):
        for text in (None, "{", "[]", '{"schema_version": 1, "projects": [{"id": "brace"}]}'):
            if text is not None:
                self.output.mkdir(exist_ok=True)
                (self.output / "ewt-build.json").write_text(text)
            self.assertEqual(self.run_ewt("report", self.workspace, "--output", self.output)[0], 2)

    @unittest.skipUnless(os.environ.get("EWT_EDT") and os.environ.get("EWT_AEMS"), "needs EDT and AEMS")
    def test_the_example_with_the_real_tools(self):
        self.assertEqual(self.run_ewt("build", self.workspace, "--output", self.output,
                                      "--edt", os.environ["EWT_EDT"])[0], 0)
        code, result = self.report("--aems", os.environ["EWT_AEMS"])
        self.assertEqual((code, result["aems"]["status"]), (0, "no findings"))
        outputs = json.loads((self.output / "ewt-build.json").read_text())["projects"][0]["outputs"]
        for line in (EXAMPLE / "expected.sha256").read_text().splitlines():
            digest, name = line.split("  ")
            self.assertEqual(outputs[name], digest, name)


if __name__ == "__main__":
    unittest.main()
