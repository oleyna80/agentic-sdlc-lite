"""Run with the standalone interpreter and -IB on Linux/WSL."""

import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = "scripts/sdlc_document.py"
SPEC = "docs/projects/sample-1/spec.md"
GOOD = "# Title\n## Section\nText\n"
REPORT = "docs/changes/WB-LITE-003/short report.md"
EXAMPLES = [
    ("intent", "docs/projects/sample-1/intent.md"),
    ("spec", SPEC),
    ("plan", "docs/projects/sample-1/plan.md"),
    ("work-block", "docs/changes/WB-LITE-003/work-block.md"),
    ("report", REPORT),
]
RULES = dict.fromkeys(("intent", "spec", "plan"), "T,S,I")
RULES.update({"work-block": "T,S", "report": "T,R"})
TEXT = {
    "T1": "Нет H1. Добавьте главный заголовок.",
    "T2": "Пустой H1. Укажите название документа.",
    "T3": "Повторный H1. Проверьте уровень заголовка.",
    "S1": "Нет разделов. Добавьте H2 после H1.",
    "S2": "Пустой H2. Укажите название раздела.",
    "S3": "Нет тела раздела. Добавьте содержимое под H2.",
    "I": "Проверьте ID в имени каталога проекта. Используйте a-z, цифры и одиночные дефисы между группами.",
    "R": "Пустой отчёт. Добавьте содержимое.",
}


def snapshot(root):
    result = {}
    for path in root.rglob("*"):
        mode = path.lstat().st_mode
        data = None
        if stat.S_ISREG(mode):
            data = path.read_bytes()
        elif stat.S_ISLNK(mode):
            data = os.readlink(path)
        result[path] = mode, data
    return result


class DocumentTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir="/tmp")
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.assertEqual(self.base.stat().st_uid, os.getuid())
        self.assertEqual(stat.S_IMODE(self.base.stat().st_mode), 0o700)
        tool = self.base / "sdlc-document"
        tool.write_bytes(f"#!{sys.executable} -IB\n".encode() + (ROOT / SCRIPT).read_bytes())
        tool.chmod(0o700)
        self.cwd = self.base / "linked tree"
        self.env = dict(PATH=f"{self.base}:{os.defpath}", HOME=str(self.base), TMPDIR=str(self.base),
                        LANG="C.UTF-8", GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)

    def write(self, name, data):
        path = self.cwd / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if isinstance(data, bytes) else data.encode())
        return path

    def execute(self, command, cwd):
        before = snapshot(self.base)
        result = subprocess.run(command, cwd=cwd, env=self.env, capture_output=True, timeout=10)
        self.assertEqual(snapshot(self.base), before)
        return result.returncode, result.stdout, result.stderr

    def check(self, kind, name, *issues):
        actual = self.execute(["sdlc-document", kind, name], self.cwd)
        output = f"{kind} {name} source=worktree rules={RULES[kind]} findings={len(issues)}\n"
        for line, code in issues:
            output += f"{name}:{line}:1: {code} {TEXT[code]}\n"
        self.assertEqual(actual, (int(bool(issues)), output.encode(), b""))
        return actual

    def refuse(self, *args, flags=None, reason=None):
        command = [sys.executable, *flags, ROOT / SCRIPT] if flags else ["sdlc-document"]
        code, out, err = self.execute([*command, *args], self.cwd)
        self.assertEqual((code, out), (2, b""))
        self.assertEqual(len(err.strip().splitlines()), 1)
        self.assertNotIn(b"PRIVATE", err)
        if reason:
            self.assertIn(reason.encode(), err)

    def test_examples_and_repairs(self):
        for kind, name in EXAMPLES:
            with self.subTest(name=name):
                original = GOOD
                self.write(name, original)
                for _ in range(2):
                    self.check(kind, name)

                def repair(broken, *issues):
                    self.write(name, broken)
                    self.check(kind, name, *issues)
                    self.write(name, original)
                    self.check(kind, name)

                if kind == "report":
                    repair("  \t\n ", (1, "R"))
                else:
                    repair(original.partition("\n")[2], (1, "T1"))
                    repair(original.splitlines()[0] + "\n", (1, "S1"))
                    repair(original + "\n##\nBody\n## Empty\n",
                           (original.count("\n") + 2, "S2"), (original.count("\n") + 4, "S3"))
                    if kind != "work-block":
                        bad = name.replace("sample-1", "Bad--ID")
                        self.write(bad, original)
                        self.check(kind, bad, (1, "I"))
                        (self.cwd / bad).rename(self.cwd / name)
                        self.check(kind, name)
                repair("#\n" + original.partition("\n")[2], (1, "T2"))
                repair("# First\n" + original, (2, "T3"))
                repair("# First\n#\n" + original.partition("\n")[2], (2, "T2"), (2, "T3"))

    def test_blocks(self):
        for ending in ("\n", "\r\n"):
            for source, issues in [
                ("Title\n===\nSection\n---\n### Topic\n" + "Текст " * 120, ()),
                (GOOD + "> # Quote\n\n- # List\n\n```\n# Code\n```", ()),
                ("## S\n```\n# Code\n```", ((1, "T1"),)),
                ("# T\n> ## Quote\n\n    ## Code", ((1, "S1"),)),
                ("##\n# T\n##\n### A\n***\n<div>x</div>\n\n# End",
                 ((3, "S2"), (3, "S3"), (8, "T3"))),
                ("# T\n## S\n> quote\n## More\n- list", ()),
                ("", ((1, "S1"), (1, "T1"))),
            ]:
                self.write(SPEC, source.replace("\n", ending))
                self.check("spec", SPEC, *issues)
            self.write(REPORT, "OK" + ending)
            self.check("report", REPORT)
        self.write("docs/changes/A B/work-block.md", GOOD)
        self.check("work-block", "docs/changes/A B/work-block.md")
        self.write("docs/changes/task/reviews/check.md", "OK")
        self.check("report", "docs/changes/task/reviews/check.md")

    def test_refusals(self):
        valid = self.write(SPEC, GOOD + "PRIVATE")
        self.write("docs/projects/bad/spec.md", b"PRIVATE\xff")
        valid.with_name("intent.md").symlink_to(valid)
        (valid.parent.parent / "Link").symlink_to(valid.parent)
        os.mkfifo(valid.with_name("plan.md"))
        for args in [
            (), ("PRIVATE", SPEC), ("spec", SPEC, "extra"), ("plan", SPEC),
            ("spec", "docs/projects/no/spec.md"), ("report", "docs/changes/t/.md"),
            ("spec", "docs/projects/../projects/sample-1/spec.md"), ("spec", str(valid)),
            ("spec", "docs//projects/sample-1/spec.md"), ("spec", "./" + SPEC),
            ("intent", "docs/projects/sample-1/intent.md"), ("spec", "docs/projects/Link/spec.md"),
            ("plan", "docs/projects/sample-1/plan.md"), ("spec", "docs/projects/bad/spec.md"),
            ("work-block", "docs/changes/t/x-work-block.md"),
        ]:
            with self.subTest(args=args):
                self.refuse(*args)
        self.write("docs/projects/PRIVATE\t/spec.md", GOOD)
        self.refuse("spec", "docs/projects/PRIVATE\t/spec.md")
        self.refuse("spec", SPEC, flags=("-IBS",), reason="markdown-it-py")
        for module in ("markdown_it", "mdurl"):
            stub = f"import runpy,sys,{module}; sys.argv.pop(0); {module}.__version__='0'; "
            stub += "runpy.run_path(sys.argv[0],run_name='__main__')"
            self.refuse("spec", SPEC, flags=("-IB", "-c", stub), reason="4.4.0")

    def test_linked_worktree(self):
        def git(root, *args):
            hooks = "core.hooksPath=" + str(self.base / "empty-hooks")
            return subprocess.check_output(["git", "-C", root, "-c", hooks, *args],
                                           env=self.env, timeout=10)

        repo = self.base / "repo"
        repo.mkdir()
        git(repo, "init", "-q", "--template=")
        (repo / SPEC).parent.mkdir(parents=True)
        (repo / SPEC).write_bytes(b"# HEAD")
        git(repo, "add", SPEC)
        git(repo, "-c", "user.name=Test", "-c", "user.email=t@example.invalid",
            "commit", "-qm", "base")
        git(repo, "worktree", "add", "-q", "--detach", self.cwd)
        index = git(self.cwd, "rev-parse", "--path-format=absolute", "--git-path", "index")
        self.assertIn(Path(os.fsdecode(index.strip())), snapshot(self.base))
        self.write(REPORT, "untracked")
        self.check("report", REPORT)
        self.write(SPEC, GOOD)
        git(self.cwd, "add", SPEC)
        self.write(SPEC, "## S\nPRIVATE")
        self.check("spec", SPEC, (1, "T1"))
        git(self.cwd, "add", SPEC)
        self.write(SPEC, GOOD)
        self.check("spec", SPEC)
        self.write(SPEC, b"PRIVATE\xff")
        self.refuse("spec", SPEC, reason="UTF-8")

    def test_task(self):
        config = json.loads((ROOT / "scripts/vscode/tasks.json").read_bytes())
        self.assertEqual(config["version"], "2.0.0")
        task, = config["tasks"]
        choice, = config["inputs"]
        self.assertEqual(choice["type"], "pickString")
        self.assertCountEqual(choice["options"], RULES.keys())
        self.assertEqual(task["type"], "process")
        self.assertEqual(task["command"], "sdlc-document")
        self.assertEqual(task["presentation"]["reveal"], "always")
        self.assertNotIn("runOptions", task)
        self.assertEqual(task["options"], {"cwd": "${workspaceFolder}"})
        selected = "${input:" + choice["id"] + "}"
        self.assertEqual(task["args"], [selected, "${relativeFile}"])
        self.env["PYTHONPATH"] = str(self.base)
        (self.base / "markdown_it.py").write_text("raise RuntimeError")
        for root in ("first root", "second root"):
            self.cwd = self.base / root
            cwd = task["options"]["cwd"].replace("${workspaceFolder}", str(self.cwd))
            for kind, name in EXAMPLES:
                values = {selected: kind, "${relativeFile}": name}
                command = [task["command"], *(values[arg] for arg in task["args"])]
                issues = ((1, "R"),) if kind == "report" else ((1, "S1"), (1, "T1"))
                for source, expected in [(GOOD, ()), (" ", issues)]:
                    self.write(name, source)
                    self.assertEqual(self.execute(command, cwd), self.check(kind, name, *expected))
        self.env["PATH"] = str(self.cwd)
        with self.assertRaisesRegex(FileNotFoundError, "sdlc-document"):
            self.execute(command, cwd)


if __name__ == "__main__":
    unittest.main()
