from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import os
import re
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "sdlc_preflight.py"


def _git(repo: Path, *args: str) -> str:
    proc = subprocess.run(
        [
            "git",
            "-C",
            str(repo),
            "-c",
            "user.name=Preflight Test",
            "-c",
            "user.email=preflight@example.invalid",
            *args,
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"git {args} failed: {proc.stderr or proc.stdout}"
    return proc.stdout.strip()


def _repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    return repo


def _commit_file(repo: Path, rel: str, content: str, message: str) -> str:
    path = repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    _git(repo, "add", "--", rel)
    _git(repo, "commit", "-q", "-m", message)
    return _git(repo, "rev-parse", "HEAD")


def _run(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--repo", str(repo), *args],
        cwd=str(repo),
        capture_output=True,
        text=True,
        check=False,
    )


def _assert_clean(repo: Path) -> None:
    assert _git(repo, "status", "--porcelain") == ""


def test_artifact_binding_checks_existence_and_exact_blob(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    commit = _commit_file(repo, "docs/spec.md", "spec\n", "initial")
    blob = _git(repo, "rev-parse", f"{commit}:docs/spec.md")

    ok = _run(repo, "--artifact", f"{commit}:docs/spec.md={blob}")
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert "PASS artifacts" in ok.stdout
    assert "RESULT: PASS" in ok.stdout

    wrong = _run(repo, "--artifact", f"{commit}:docs/spec.md={'0' * 40}")
    assert wrong.returncode == 1
    assert "FAIL artifacts" in wrong.stdout
    assert "blob mismatch" in wrong.stdout

    missing_path = _run(repo, "--artifact", f"{commit}:docs/missing.md={blob}")
    assert missing_path.returncode == 1
    assert "path not found" in missing_path.stdout

    missing_commit = _run(repo, "--artifact", f"{'f' * 40}:docs/spec.md={blob}")
    assert missing_commit.returncode == 1
    assert "commit not found" in missing_commit.stdout
    _assert_clean(repo)


def test_object_check_reports_type_and_missing_object(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    commit = _commit_file(repo, "a.txt", "a\n", "initial")

    ok = _run(repo, "--object", f"{commit}:a.txt")
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert "PASS objects" in ok.stdout
    assert "=blob" in ok.stdout

    missing = _run(repo, "--object", "f" * 40)
    assert missing.returncode == 1
    assert "FAIL objects" in missing.stdout


def test_required_paths_check_head_tree_and_worktree(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    commit = _commit_file(repo, "docs/required.md", "required\n", "initial")

    in_head = _run(
        repo,
        "--base",
        commit,
        "--head",
        commit,
        "--required-path",
        "docs/required.md",
    )
    assert in_head.returncode == 0, in_head.stdout
    assert "PASS required-paths" in in_head.stdout

    missing_head = _run(
        repo,
        "--base",
        commit,
        "--head",
        commit,
        "--required-path",
        "docs/missing.md",
    )
    assert missing_head.returncode == 1
    assert "required path missing at" in missing_head.stdout

    draft = repo / "docs" / "untracked-draft.md"
    draft.write_text("draft\n", encoding="utf-8")
    in_worktree = _run(repo, "--required-path", "docs/untracked-draft.md")
    assert in_worktree.returncode == 0, in_worktree.stdout
    assert "PASS required-paths" in in_worktree.stdout


@pytest.mark.parametrize(
    ("existing", "planned"),
    [
        ("039-spec-critic-r1.md", "039-spec-critic-r1.md"),
        ("039-spec-critic-r1.md", "039-spec-critic-r01.md"),
        ("039-spec-critic-r1.md", "039-spec-critic-r1.MD"),
    ],
)
def test_report_name_collisions_and_round_suffix(
    tmp_path: Path, existing: str, planned: str
) -> None:
    repo = _repo(tmp_path)
    _commit_file(repo, f"docs/changes/039/{existing}", "report\n", "initial")

    failed = _run(
        repo,
        "--report-dir",
        "docs/changes/039",
        "--report-name",
        planned,
    )
    assert failed.returncode == 1
    assert "FAIL report-names" in failed.stdout
    assert "collision" in failed.stdout


def test_report_names_unique_planned_and_duplicate_planned(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _commit_file(repo, "docs/changes/039/039-spec-critic-r1.md", "report\n", "initial")

    ok = _run(
        repo,
        "--report-dir",
        "docs/changes/039",
        "--report-name",
        "039-spec-critic-r2.md",
        "--report-name",
        "039-review-r1.md",
    )
    assert ok.returncode == 0, ok.stdout
    assert "PASS report-names" in ok.stdout

    duplicate = _run(
        repo,
        "--report-dir",
        "docs/changes/new-task",
        "--report-name",
        "review-r1.md",
        "--report-name",
        "REVIEW-R01.md",
    )
    assert duplicate.returncode == 1
    assert "duplicate planned report name" in duplicate.stdout


def test_write_set_and_protected_path_checks(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    base = _commit_file(repo, "src/allowed.py", "x = 1\n", "base")
    _commit_file(repo, "src/allowed.py", "x = 2\n", "allowed change")
    head = _commit_file(
        repo,
        "config/settings.json",
        '{"changed": true}\n',
        "runtime change",
    )

    out_of_scope = _run(
        repo,
        "--protected-path", "config/settings.json",
        "--base",
        base,
        "--head",
        head,
        "--write-set",
        "src/allowed.py",
    )
    assert out_of_scope.returncode == 1
    assert "FAIL write-set" in out_of_scope.stdout
    assert "config/settings.json" in out_of_scope.stdout
    assert "FAIL protected-paths" in out_of_scope.stdout
    assert "protected path changed" in out_of_scope.stdout

    allowed = _run(
        repo,
        "--base",
        base,
        "--head",
        head,
        "--write-set",
        "src",
        "--write-set",
        "config/settings.json",
    )
    assert "PASS write-set" in allowed.stdout
    assert allowed.returncode == 0
    protected = _run(repo, "--base", base, "--head", head, "--write-set", "src",
                     "--write-set", "config", "--protected-path", "config/settings.json")
    assert protected.returncode == 1
    assert "PASS write-set" in protected.stdout
    assert "FAIL protected-paths" in protected.stdout


def test_no_implicit_json_protection(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    base = _commit_file(repo, "README.md", "example\n", "base")
    # Exercise the former default pattern even when another rule is active.
    head = _commit_file(repo, "docs/memory-bank/sample.json", "{}\n", "example")
    for args in ([], ["--protected-path", "private/"]):
        result = _run(repo, "--base", base, "--head", head, *args)
        assert result.returncode == 0, result.stdout
        assert "PASS protected-paths" in result.stdout


def test_custom_protected_glob_and_directory_prefix(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    base = _commit_file(repo, "config/prod.json", "{}\n", "base")
    head = _commit_file(repo, "config/prod.json", '{"changed": true}\n', "change")

    by_glob = _run(
        repo,
        "--base",
        base,
        "--head",
        head,
        "--protected-path",
        "config/*.json",
    )
    assert by_glob.returncode == 1
    assert "FAIL protected-paths" in by_glob.stdout

    by_prefix = _run(
        repo,
        "--base",
        base,
        "--head",
        head,
        "--protected-path",
        "config/",
    )
    assert by_prefix.returncode == 1
    assert "FAIL protected-paths" in by_prefix.stdout


@pytest.mark.parametrize("spaced", [" config.json", "config.json ", "config.json\r", "dir/ "])
@pytest.mark.parametrize("change_spaced", [True, False])
def test_exact_path_whitespace(tmp_path: Path, spaced: str, change_spaced: bool) -> None:
    plain = "dir/other" if spaced == "dir/ " else "config.json"
    changed, absent = (spaced, plain) if change_spaced else (plain, spaced)
    repo = _repo_at(tmp_path, "repo ")
    base = _commit_file(repo, "README.md", "base\n", "base")
    head = _commit_file(repo, changed, "{}\n", "change")
    for mode in ([], ["--index"], ["--head", head]):
        args = ["--base", base, *mode]
        ok = _run(repo, *args, "--required-path", changed, "--write-set", changed,
                  "--protected-path", absent)
        assert ok.returncode == 0, ok.stdout + ok.stderr
        failed = _run(repo, *args, "--required-path", absent, "--write-set", absent,
                      "--protected-path", changed)
        assert failed.returncode == 1, failed.stdout + failed.stderr
        for check in ("required-paths", "write-set", "protected-paths"):
            assert f"FAIL {check}" in failed.stdout, failed.stdout


@pytest.mark.parametrize("change_raw", [True, False])
def test_distinct_posix_filename_bytes(tmp_path: Path, change_raw: bool) -> None:
    raw = os.fsdecode(b"config-\xff")
    replacement = "config-\ufffd"
    changed, absent = (raw, replacement) if change_raw else (replacement, raw)
    main = _repo_at(tmp_path, os.fsdecode(b"main-\xff"))
    base = _commit_file(main, "README.md", "base\n", "base")
    repo = tmp_path / "linked"
    _git(main, "worktree", "add", "-q", "--detach", str(repo), base)
    _write(repo, changed, "{}\n")

    def check(*mode: str) -> None:
        cmd = [sys.executable, str(SCRIPT), "--repo", str(repo), "--base", base, *mode]
        ok = subprocess.run(
            [*cmd, "--write-set", changed, "--protected-path", absent, "--required-path", changed],
            capture_output=True, timeout=20,
        )
        assert ok.returncode == 0, (ok.stdout, ok.stderr)
        failed = subprocess.run(
            [*cmd, "--write-set", absent, "--protected-path", changed, "--required-path", absent],
            capture_output=True, timeout=20,
        )
        assert failed.returncode == 1, (failed.stdout, failed.stderr)
        assert b"path outside write-set: " + os.fsencode(changed) in failed.stdout
        assert b"protected path changed: " + os.fsencode(changed) in failed.stdout
        assert b"FAIL required-paths" in failed.stdout

    check()  # Untracked working file.
    _git(repo, "add", "--", changed)
    check()
    check("--index")
    _git(repo, "commit", "-q", "-m", "change")
    check("--head", "HEAD")


def test_write_set_includes_untracked_worktree_path(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _commit_file(repo, "src/allowed.py", "x = 1\n", "base")
    extra = repo / "src" / "extra.py"
    extra.write_text("extra = 1\n", encoding="utf-8")

    failed = _run(repo, "--write-set", "src/allowed.py")
    assert failed.returncode == 1
    assert "path outside write-set: src/extra.py" in failed.stdout

    ok = _run(repo, "--write-set", "src")
    assert ok.returncode == 0, ok.stdout
    assert "PASS write-set" in ok.stdout


def test_diff_check_detects_whitespace_error(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    base = _commit_file(repo, "a.txt", "clean\n", "base")
    head = _commit_file(repo, "a.txt", "clean \n", "trailing whitespace")

    failed = _run(repo, "--base", base, "--head", head)
    assert failed.returncode == 1
    assert "FAIL diff-check" in failed.stdout

    clean = _run(repo, "--base", base, "--head", base)
    assert clean.returncode == 0, clean.stdout
    assert "PASS diff-check" in clean.stdout


# ---------------------------------------------------------------------------
# Extended regression helpers (native-Git/Python oracles; no preflight-PASS
# used as the sole oracle). Tests below cover Spec AC-01..AC-28 / RM-01..RM-24
# within the bounded supported-plain-repository contract.
# ---------------------------------------------------------------------------


def _load_preflight_module():
    name = "sdlc_preflight_under_test"
    spec = importlib.util.spec_from_file_location(name, SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _run_main(module, argv: list[str]) -> tuple[int, str, str]:
    out = io.StringIO()
    err = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = module.main(argv)
    return rc, out.getvalue(), err.getvalue()


def _make_env(overrides: dict[str, str | None] | None = None) -> dict[str, str]:
    env = os.environ.copy()
    for key, value in (overrides or {}).items():
        if value is None:
            env.pop(key, None)
        else:
            env[key] = value
    return env


def _safe_env_dirs(tmp_path: Path) -> tuple[Path, dict[str, str]]:
    base = tmp_path / "safe-env"
    tmp = base / "tmp"
    home = base / "home"
    xdg = base / "xdg"
    for directory in (base, tmp, home, xdg):
        directory.mkdir(parents=True, exist_ok=True)
    return tmp, {"TMPDIR": str(tmp), "TEMP": str(tmp), "TMP": str(tmp), "HOME": str(home), "XDG_CONFIG_HOME": str(xdg)}


def _run_preflight(
    repo: Path,
    *args: str,
    env: dict[str, str | None] | None = None,
    cwd: Path | None = None,
    timeout: int = 60,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--repo", str(repo), *args],
        cwd=str(cwd or repo),
        env=_make_env(env),
        capture_output=True,
        text=True,
        check=False,
        timeout=timeout,
    )


def _run_git(repo: Path, *args: str, env: dict[str, str] | None = None, cwd: Path | None = None, timeout: int = 60) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            "git",
            "-C",
            str(repo),
            "-c",
            "user.name=Preflight Test",
            "-c",
            "user.email=preflight@example.invalid",
            *args,
        ],
        cwd=str(cwd or repo),
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=timeout,
    )


def _git_ok(repo: Path, *args: str, env: dict[str, str] | None = None, cwd: Path | None = None) -> str:
    proc = _run_git(repo, *args, env=env, cwd=cwd)
    assert proc.returncode == 0, f"git {args} failed: {proc.stderr or proc.stdout}"
    return proc.stdout.strip()


def _repo_at(tmp_path: Path, name: str = "repo") -> Path:
    repo = tmp_path / name
    repo.mkdir(parents=True)
    _git_ok(repo, "init", "-q")
    return repo


def _write(repo: Path, rel: str, data: str | bytes) -> Path:
    path = repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, bytes):
        path.write_bytes(data)
    else:
        path.write_text(data, encoding="utf-8")
    return path


def _commit(repo: Path, message: str = "commit") -> str:
    _git_ok(repo, "add", "-A")
    _git_ok(repo, "commit", "-q", "-m", message)
    return _git_ok(repo, "rev-parse", "HEAD")


def _commit_staged(repo: Path, message: str = "commit") -> str:
    _git_ok(repo, "commit", "-q", "-m", message)
    return _git_ok(repo, "rev-parse", "HEAD")


def _snapshot_tree(root: Path) -> dict[str, object]:
    result: dict[str, object] = {}
    root = Path(root)

    def visit(path: Path, rel: str) -> None:
        st = os.lstat(path)
        mode = stat.S_IMODE(st.st_mode)
        if stat.S_ISLNK(st.st_mode):
            result[rel] = ("symlink", mode, st.st_mtime_ns, os.readlink(path))
            return
        if stat.S_ISDIR(st.st_mode):
            result[rel] = ("dir", mode, st.st_mtime_ns)
            for name in sorted(os.listdir(path)):
                visit(path / name, f"{rel}/{name}" if rel else name)
            return
        if stat.S_ISREG(st.st_mode):
            try:
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                result[rel] = ("file", mode, st.st_mtime_ns, st.st_size, digest)
            except PermissionError:
                result[rel] = ("file-unreadable", mode, st.st_mtime_ns, st.st_size)
            return
        result[rel] = ("special", mode, st.st_mtime_ns, stat.S_IFMT(st.st_mode))

    visit(root, ".")
    return result


def _index_state(path: Path) -> tuple[int, tuple[str, ...], str]:
    names = tuple(sorted(os.listdir(path.parent)))
    st = os.lstat(path)
    return st.st_mtime_ns, names, hashlib.sha256(path.read_bytes()).hexdigest()


def _assert_no_ansi(text: str) -> None:
    assert "\x1b" not in text, repr(text)


def _assert_clean_worktree_files(base: Path) -> None:
    leftovers = [p.name for p in Path(base).iterdir() if p.name.startswith(".sdlc-preflight-")]
    assert leftovers == []


def _controlled_git_env(index_file: str, tmp_dir: Path, home: Path, xdg: Path) -> dict[str, str]:
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(
        {
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_ATTR_NOSYSTEM": "1",
            "GIT_NO_LAZY_FETCH": "1",
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "HOME": str(home),
            "XDG_CONFIG_HOME": str(xdg),
            "GIT_INDEX_FILE": index_file,
            "TMPDIR": str(tmp_dir),
            "TEMP": str(tmp_dir),
            "TMP": str(tmp_dir),
            "GIT_PAGER": "cat",
            "PAGER": "cat",
        }
    )
    return env


def _copy_index_for_oracle(repo: Path, scratch_dir: Path) -> str:
    dest = scratch_dir / f"oracle-index-{time.time_ns()}"
    dest.write_bytes((repo / ".git" / "index").read_bytes())
    return str(dest)




def test_environment_permission_precondition_and_dev_null(tmp_path: Path) -> None:
    """Owner/W1 prerequisite: unprivileged UID, /dev/null S_ISCHR, mode-000 EACCES."""
    assert os.getuid() != 0 and os.geteuid() != 0, (
        "BLOCKED: root/capability permission bypass invalidates mandatory mode-000 "
        "unreadable-regular oracle; record BLOCKED rather than weakening"
    )
    st = os.lstat("/dev/null")
    assert stat.S_ISCHR(st.st_mode)
    assert not stat.S_ISDIR(st.st_mode) and not stat.S_ISLNK(st.st_mode)

    repo = _repo_at(tmp_path / "perm", "repo")
    base = _commit_file(repo, "f.txt", "clean\n", "base")
    _write(repo, "f.txt", "defect \n")
    attr = _write(repo, ".gitattributes", "* -whitespace\n")
    os.chmod(attr, 0o000)
    try:
        with pytest.raises(PermissionError):
            attr.read_text(encoding="utf-8")
        safe = tmp_path / "oracle-scratch"
        safe.mkdir()
        tmp_index = _copy_index_for_oracle(repo, safe)
        env = _controlled_git_env(tmp_index, safe, safe, safe)
        proc = subprocess.run(
            [
                "git", "-C", str(repo), "-c", "attr.tree=", "-c", "core.hooksPath=/dev/null",
                "--no-replace-objects", "--no-lazy-fetch", "diff", "--no-color",
                "--no-ext-diff", "--no-textconv", "--no-renames",
                "--ignore-submodules=none", "--check", base,
            ],
            env=env, capture_output=True, text=True, check=False, timeout=10,
        )
        assert proc.returncode == 2, proc.stdout + proc.stderr
        assert proc.stderr.strip()
        assert "warning" in proc.stderr.lower()
        assert "trailing whitespace" in proc.stdout
    finally:
        os.chmod(attr, 0o600)


def test_cli_help_modes_flags_bounded_contract(tmp_path: Path) -> None:
    _tmp, env = _safe_env_dirs(tmp_path)
    help_proc = subprocess.run(
        [sys.executable, str(SCRIPT), "--help"],
        env=_make_env(env), capture_output=True, text=True, check=False, timeout=20,
    )
    assert help_proc.returncode == 0
    help_text = help_proc.stdout
    _assert_no_ansi(help_text)
    for token in (
        "--index", "worktree", "commit", "no-write", "tempfile.gettempdir",
        "/dev/null", "S_ISCHR", "TMPDIR", "FIFO", "outside", "not a universal proof",
        "OI-04", "ls-tree", "--literal-pathspecs", "RR-01", "RR-02",
        "populated submodule", "split", "promisor", "untracked", "EU-14", "EU-15",
        "temporary index copy", "core.hooksPath", "inaccessible",
    ):
        assert token in help_text, token

    repo = _repo_at(tmp_path / "cli", "repo")
    _commit_file(repo, "a.txt", "clean\n", "base")
    conflict = _run_preflight(repo, "--head", "HEAD", "--index", env=env)
    assert conflict.returncode == 2
    assert "--index" in conflict.stderr and "--head" in conflict.stderr
    assert "RESULT:" not in conflict.stdout and "PASS " not in conflict.stdout

    module = _load_preflight_module()
    assert module.__doc__ and "bounded" in module.__doc__.lower()
    assert "tempfile.gettempdir" in module.__doc__
    source_text = SCRIPT.read_text(encoding="utf-8")
    assert "import tempfile" not in source_text
    for token in ("--no-lazy-fetch", "--no-replace-objects", "--literal-pathspecs", "GIT_NO_LAZY_FETCH"):
        assert token in source_text, token
    actions = {tuple(a.option_strings) for a in module.build_parser()._actions}
    long_flags = {opt for opts in actions for opt in opts if opt.startswith("--")}
    assert long_flags == {
        "--help", "--repo", "--base", "--head", "--index", "--artifact", "--object",
        "--required-path", "--report-dir", "--report-name", "--write-set",
        "--protected-path",
    }

    assert "none by default" in " ".join(help_text.split())

    for args, mode_name in (
        ([], "worktree"),
        (["--index"], "index"),
        (["--base", "HEAD", "--head", "HEAD"], "commit"),
    ):
        proc = _run_preflight(repo, *args, env=env)
        assert proc.returncode == 0, proc.stdout + proc.stderr
        assert f"STATE: mode={mode_name}" in proc.stdout
        assert "COVERAGE:" in proc.stdout
        assert "checked state:" in proc.stdout or "target=" in proc.stdout
        assert "bounded supported plain Git repository contract" in proc.stdout
        assert "RESULT: PASS" in proc.stdout
        _assert_no_ansi(proc.stdout)
        _assert_no_ansi(proc.stderr)
    wt = _run_preflight(repo, env=env)
    assert "untracked" in wt.stdout
    assert "does not whitespace-check untracked files" in wt.stdout
    assert "untracked/standard-ignored whitespace not checked" in wt.stdout
    idx = _run_preflight(repo, "--index", env=env)
    assert "staged index content only" in idx.stdout
    commit = _run_preflight(repo, "--base", "HEAD", "--head", "HEAD", env=env)
    assert "--head tree" in commit.stdout


def test_state_modes_staged_only_protected_and_differing_states(tmp_path: Path) -> None:
    tmp, env = _safe_env_dirs(tmp_path)
    repo = _repo_at(tmp_path / "states", "repo")
    _write(repo, "allowed.txt", "allowed\n")
    _write(repo, "head.txt", "v0\n")
    _write(repo, "idx.txt", "v0\n")
    _write(repo, "wt.txt", "v0\n")
    _write(repo, "config/settings.json", "{}\n")
    base = _commit(repo, "base")

    # Staged-only protected change with clean working file.
    _write(repo, "config/settings.json", '{"changed": true}\n')
    _git_ok(repo, "add", "config/settings.json")
    _write(repo, "config/settings.json", "{}\n")
    wt_ok = _run_preflight(repo, "--protected-path", "config/*.json", "--write-set", "allowed.txt", env=env)
    assert wt_ok.returncode == 0, wt_ok.stdout
    assert "PASS protected-paths" in wt_ok.stdout and "PASS write-set" in wt_ok.stdout

    before = _snapshot_tree(repo)
    index_before = _index_state(repo / ".git" / "index")
    idx_fail = _run_preflight(repo, "--protected-path", "config/*.json", "--index", "--write-set", "allowed.txt", env=env)
    after = _snapshot_tree(repo)
    assert idx_fail.returncode == 1
    assert "FAIL write-set" in idx_fail.stdout
    assert "path outside write-set: config/settings.json" in idx_fail.stdout
    assert "FAIL protected-paths" in idx_fail.stdout
    assert "protected path changed: config/settings.json" in idx_fail.stdout
    assert "mode=index" in idx_fail.stdout
    assert before == after
    assert _index_state(repo / ".git" / "index") == index_before
    assert _run_git(repo, "fsck", "--cache", "--no-dangling").returncode == 0
    _assert_clean_worktree_files(tmp)

    commit_ok = _run_preflight(repo, "--protected-path", "config/*.json", "--base", base, "--head", base, env=env)
    assert "PASS protected-paths" in commit_ok.stdout

    # Distinct HEAD/index/worktree states.
    _git_ok(repo, "reset", "-q")
    _write(repo, "head.txt", "v1\n")
    head = _commit(repo, "head commit")
    _write(repo, "idx.txt", "v2\n")
    _git_ok(repo, "add", "idx.txt")
    _write(repo, "idx.txt", "v0\n")
    _write(repo, "wt.txt", "v3\n")

    wt_only = _run_preflight(repo, "--base", head, "--write-set", "wt.txt", env=env)
    assert wt_only.returncode == 0, wt_only.stdout
    assert "PASS write-set" in wt_only.stdout
    wt_cross = _run_preflight(repo, "--base", head, "--write-set", "idx.txt", env=env)
    assert wt_cross.returncode == 1
    assert "path outside write-set: wt.txt" in wt_cross.stdout
    assert "idx.txt" not in wt_cross.stdout.split("FAIL write-set:")[1]

    idx_only = _run_preflight(repo, "--index", "--base", head, "--write-set", "idx.txt", env=env)
    assert idx_only.returncode == 0, idx_only.stdout
    assert "PASS write-set" in idx_only.stdout
    idx_cross = _run_preflight(repo, "--index", "--base", head, "--write-set", "wt.txt", env=env)
    assert idx_cross.returncode == 1
    assert "path outside write-set: idx.txt" in idx_cross.stdout
    assert "wt.txt" not in idx_cross.stdout.split("FAIL write-set:")[1]

    commit_mode = _run_preflight(repo, "--base", base, "--head", head, "--write-set", "head.txt", env=env)
    assert commit_mode.returncode == 0, commit_mode.stdout
    assert "PASS write-set" in commit_mode.stdout
    assert "PASS protected-paths" in commit_mode.stdout


def test_index_staged_whitespace_and_untracked_whitespace_coverage(tmp_path: Path) -> None:
    tmp, env = _safe_env_dirs(tmp_path)
    repo = _repo_at(tmp_path / "ws", "repo")
    base = _commit_file(repo, "a.txt", "clean\n", "base")
    _write(repo, "a.txt", "bad \n")
    _git_ok(repo, "add", "a.txt")
    _write(repo, "a.txt", "clean\n")

    before = _snapshot_tree(repo)
    wt = _run_preflight(repo, env=env)
    after = _snapshot_tree(repo)
    assert wt.returncode == 0, wt.stdout
    assert "PASS diff-check" in wt.stdout
    assert before == after
    idx = _run_preflight(repo, "--index", env=env)
    after_idx = _snapshot_tree(repo)
    assert idx.returncode == 1
    assert "FAIL diff-check" in idx.stdout
    assert "trailing whitespace" in idx.stdout
    assert "mode=index" in idx.stdout
    assert before == after_idx
    assert _run_git(repo, "fsck", "--cache", "--no-dangling").returncode == 0
    _assert_clean_worktree_files(tmp)

    _write(repo, "untracked.txt", "space \n")
    wt_untracked = _run_preflight(repo, env=env)
    assert wt_untracked.returncode == 0, wt_untracked.stdout
    assert "PASS diff-check" in wt_untracked.stdout
    assert "untracked/standard-ignored whitespace not checked" in wt_untracked.stdout
    _git_ok(repo, "add", "untracked.txt")
    idx_untracked = _run_preflight(repo, "--index", env=env)
    assert idx_untracked.returncode == 1
    assert "FAIL diff-check" in idx_untracked.stdout


def test_worktree_metadata_mtime_autorefresh_and_temp_index_isolation(tmp_path: Path) -> None:
    tmp, env = _safe_env_dirs(tmp_path)
    repo = _repo_at(tmp_path / "mtime", "repo")
    _write(repo, "f.txt", "one\n")
    _write(repo, "other.txt", "other\n")
    base = _commit(repo, "base")
    _git_ok(repo, "config", "--local", "diff.autoRefreshIndex", "false")

    new_time = time.time() + 10
    os.utime(repo / "f.txt", (new_time, new_time))
    before = _snapshot_tree(repo)
    index_before = _index_state(repo / ".git" / "index")
    meta_only = _run_preflight(repo, "--base", base, "--write-set", "other.txt", env=env)
    after = _snapshot_tree(repo)
    assert meta_only.returncode == 0, meta_only.stdout
    assert "PASS write-set" in meta_only.stdout
    assert "PASS diff-check" in meta_only.stdout
    assert before == after
    assert _index_state(repo / ".git" / "index") == index_before
    assert _run_git(repo, "fsck", "--cache", "--no-dangling").returncode == 0
    _assert_clean_worktree_files(tmp)

    _write(repo, "f.txt", "two\n")
    content_change = _run_preflight(repo, "--base", base, "--write-set", "other.txt", env=env)
    assert content_change.returncode == 1
    assert "path outside write-set: f.txt" in content_change.stdout
    assert _index_state(repo / ".git" / "index") == index_before


@pytest.mark.parametrize("flag,tag", [("assume-unchanged", "h"), ("skip-worktree", "S")])
def test_worktree_refuses_hidden_edits(tmp_path: Path, flag: str, tag: str) -> None:
    tmp, env = _safe_env_dirs(tmp_path)
    repo = _repo(tmp_path)
    path = "config.json"
    head = _commit_file(repo, path, "{}\n", "base")
    _git(repo, "update-index", f"--{flag}", "--", path)
    _write(repo, path, '{"changed": true} \n')
    assert _git(repo, "ls-files", "-v", "-z") == f"{tag} {path}\0"
    args = ["--base", head, "--protected-path", path, "--write-set", "other.txt"]
    before = _snapshot_tree(repo)
    refused = _run_preflight(repo, *args, env=env)
    assert refused.returncode == 2, refused.stdout + refused.stderr
    assert "FAIL state" in refused.stdout and flag in refused.stdout and path in refused.stdout
    assert "PASS" not in refused.stdout
    assert _snapshot_tree(repo) == before
    for mode in (["--index"], ["--head", head]):
        result = _run_preflight(repo, *args, *mode, env=env)
        assert result.returncode == 0, result.stdout + result.stderr
        assert "PASS protected-paths" in result.stdout
        assert _snapshot_tree(repo) == before
    _assert_clean_worktree_files(tmp)


def test_cache_tree_and_index_integrity_index_mode(tmp_path: Path) -> None:
    tmp, env = _safe_env_dirs(tmp_path)
    repo = _repo_at(tmp_path / "integrity", "repo")
    base = _commit_file(repo, "f.txt", "clean\n", "base")
    _write(repo, ".gitattributes", "f.txt -whitespace\n")
    _write(repo, "f.txt", "bad \n")
    _git_ok(repo, "add", ".gitattributes", "f.txt")
    expected_stage = _run_git(repo, "ls-files", "--stage", "-z").stdout
    before = _snapshot_tree(repo)
    index_before = _index_state(repo / ".git" / "index")
    proc = _run_preflight(repo, "--index", "--base", base, env=env)
    after = _snapshot_tree(repo)
    index_after = _index_state(repo / ".git" / "index")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "PASS diff-check" in proc.stdout
    assert before == after
    assert index_before == index_after
    assert _run_git(repo, "ls-files", "--stage", "-z").stdout == expected_stage
    fsck = _run_git(repo, "fsck", "--cache", "--no-dangling")
    assert fsck.returncode == 0, fsck.stderr
    _assert_clean_worktree_files(tmp)


def test_report_names_state_sources_planning_historical_missing_and_non_directory(tmp_path: Path) -> None:
    tmp, env = _safe_env_dirs(tmp_path)
    repo = _repo_at(tmp_path / "reports", "repo")
    _write(repo, "base.txt", "base\n")
    _write(repo, "reports-file", "not a dir\n")
    base = _commit(repo, "base")
    _write(repo, "reports/historical.md", "hist\n")
    _write(repo, "reports/nested/child.md", "nested\n")
    h1 = _commit(repo, "reports commit")

    # Planning an untracked worktree draft uses filesystem visibility (worktree mode).
    _write(repo, "reports/untracked-draft.md", "draft\n")
    wt_draft = _run_preflight(repo, "--report-dir", "reports", "--report-name", "untracked-draft.md", env=env)
    assert wt_draft.returncode == 1
    assert "collision" in wt_draft.stdout
    assert "working-tree filesystem directory reports" in wt_draft.stdout

    # Index mode only answers index state and cannot see the untracked draft.
    idx_draft = _run_preflight(repo, "--index", "--base", h1, "--report-dir", "reports", "--report-name", "untracked-draft.md", env=env)
    assert idx_draft.returncode == 0, idx_draft.stdout
    assert "PASS report-names" in idx_draft.stdout
    assert "Git index temporary index copy directory reports" in idx_draft.stdout

    # Historical --head checks see committed files and ignore worktree-only drafts.
    commit_hist = _run_preflight(repo, "--base", base, "--head", h1, "--report-dir", "reports", "--report-name", "historical.md", env=env)
    assert commit_hist.returncode == 1
    assert "collision" in commit_hist.stdout
    assert "--head tree" in commit_hist.stdout
    commit_wt_only = _run_preflight(repo, "--base", base, "--head", h1, "--report-dir", "reports", "--report-name", "untracked-draft.md", env=env)
    assert commit_wt_only.returncode == 0, commit_wt_only.stdout
    assert "PASS report-names" in commit_wt_only.stdout

    # Commit-only file still detected when absent from worktree.
    (repo / "reports" / "historical.md").unlink()
    commit_only = _run_preflight(repo, "--base", base, "--head", h1, "--report-dir", "reports", "--report-name", "historical.md", env=env)
    assert commit_only.returncode == 1
    assert "collision" in commit_only.stdout
    wt_absent = _run_preflight(repo, "--base", base, "--report-dir", "reports", "--report-name", "historical.md", env=env)
    assert wt_absent.returncode == 0, wt_absent.stdout
    assert "PASS report-names" in wt_absent.stdout

    # Missing report-dir: empty existing set; planned normalized duplicates still checked.
    missing_ok = _run_preflight(repo, "--report-dir", "docs/changes/new-task", "--report-name", "review-r2.md", env=env)
    assert missing_ok.returncode == 0, missing_ok.stdout
    assert "PASS report-names" in missing_ok.stdout
    missing_dup = _run_preflight(repo, "--report-dir", "docs/changes/new-task", "--report-name", "review-r1.md", "--report-name", "REVIEW-R01.md", env=env)
    assert missing_dup.returncode == 1
    assert "duplicate planned report name" in missing_dup.stdout

    # Two-commit comparison uses final --head state.
    _git_ok(repo, "rm", "-q", "-r", "reports")
    _write(repo, "reports/new.md", "new\n")
    _git_ok(repo, "add", "reports/new.md")
    _git_ok(repo, "commit", "-q", "-m", "replace reports")
    h2 = _git_ok(repo, "rev-parse", "HEAD")
    final_old = _run_preflight(repo, "--base", h1, "--head", h2, "--report-dir", "reports", "--report-name", "historical.md", env=env)
    assert final_old.returncode == 0, final_old.stdout
    final_new = _run_preflight(repo, "--base", h1, "--head", h2, "--report-dir", "reports", "--report-name", "new.md", env=env)
    assert final_new.returncode == 1
    assert "collision" in final_new.stdout

    # Non-directory report-dir fails in all three modes.
    for extra, mode_name in (([], "worktree"), (["--index", "--base", h2], "index"), (["--base", h2, "--head", h2], "commit")):
        proc = _run_preflight(repo, *extra, "--report-dir", "reports-file", "--report-name", "x.md", env=env)
        assert proc.returncode == 1, (mode_name, proc.stdout)
        assert "FAIL report-names" in proc.stdout
        assert "report-dir is not a directory: reports-file" in proc.stdout
        assert "RESULT: FAIL" in proc.stdout

    # Report-dir validation rejects absolute/parent/non-normalized forms.
    for bad in ("/abs", "../up", "./reports", "reports/", "a//b", "a/./b", "a\\b"):
        proc = _run_preflight(repo, "--report-dir", bad, "--report-name", "x.md", env=env)
        assert proc.returncode == 1, (bad, proc.stdout)
        assert "FAIL report-names" in proc.stdout

    # Ignored untracked report files remain visible for worktree planning but not index/head state.
    _write(repo, ".gitignore", "reports-ignored/\n")
    _write(repo, "reports-ignored/secret.md", "ignored\n")
    wt_ignored = _run_preflight(repo, "--report-dir", "reports-ignored", "--report-name", "secret.md", env=env)
    assert wt_ignored.returncode == 1
    assert "collision" in wt_ignored.stdout
    idx_ignored = _run_preflight(repo, "--index", "--base", h2, "--report-dir", "reports-ignored", "--report-name", "secret.md", env=env)
    assert idx_ignored.returncode == 0, idx_ignored.stdout
    commit_ignored = _run_preflight(repo, "--base", h2, "--head", h2, "--report-dir", "reports-ignored", "--report-name", "secret.md", env=env)
    assert commit_ignored.returncode == 0, commit_ignored.stdout
    _assert_clean_worktree_files(tmp)


def test_report_dir_literal_magic_and_oi04_native_git_oracle(tmp_path: Path) -> None:
    tmp, env = _safe_env_dirs(tmp_path)
    repo = _repo_at(tmp_path / "oi04", "repo")
    base = _commit_file(repo, "base.txt", "base\n", "base")
    _write(repo, ":(exclude)reports/a.md", "a\n")
    _write(repo, "(exclude)reports/b.md", "b\n")
    _write(repo, "reports[1]/c.md", "c\n")
    _write(repo, "reports/direct.md", "direct\n")
    _write(repo, "reports/sub/nested.md", "nested\n")
    _write(repo, "reports-file", "file\n")
    (repo / "reports" / "link").symlink_to("direct.md")
    add_literal = _run_git(repo, "--literal-pathspecs", "add", ":(exclude)reports", "(exclude)reports", "reports[1]", "reports", "reports-file")
    assert add_literal.returncode == 0, add_literal.stderr or add_literal.stdout
    _git_ok(repo, "update-index", "--add", "--cacheinfo", f"160000,{base},reports/gitlink")
    _git_ok(repo, "commit", "-q", "-m", "reports fixture")
    head = _git_ok(repo, "rev-parse", "HEAD")

    # Independent native-Git oracle: bare ls-tree returns only tree entry (not sole listing);
    # trailing slash returns direct children with modes/names.
    bare = _run_git(repo, "--literal-pathspecs", "ls-tree", "-z", head, "--", "reports")
    assert bare.returncode == 0
    bare_entries = [rec for rec in bare.stdout.split("\0") if rec]
    assert len(bare_entries) == 1
    assert bare_entries[0].startswith("040000 tree ") and bare_entries[0].endswith("\treports")
    direct = _run_git(repo, "--literal-pathspecs", "ls-tree", "-z", head, "--", "reports/")
    assert direct.returncode == 0
    direct_entries = [rec for rec in direct.stdout.split("\0") if rec]
    direct_paths = {rec.split("\t", 1)[1]: rec.split(" ", 1)[0] for rec in direct_entries}
    assert direct_paths["reports/direct.md"] == "100644"
    assert direct_paths["reports/link"] == "120000"
    assert direct_paths["reports/sub"] == "040000"
    assert direct_paths["reports/gitlink"] == "160000"
    assert "reports/sub/nested.md" not in direct_paths
    literal_index = _run_git(repo, "--literal-pathspecs", "ls-files", "--stage", "-z", "--", ":(exclude)reports")
    assert literal_index.returncode == 0
    assert ":(exclude)reports/a.md" in literal_index.stdout
    assert "reports/direct.md" not in literal_index.stdout

    # Helper commit report-names: direct files/symlinks collide; child tree/nested/gitlink excluded.
    for name, expected_rc in (("direct.md", 1), ("link", 1), ("nested.md", 0), ("sub", 0), ("gitlink", 0)):
        proc = _run_preflight(repo, "--base", base, "--head", head, "--report-dir", "reports", "--report-name", name, env=env)
        assert proc.returncode == expected_rc, (name, proc.stdout)
        if expected_rc == 1:
            assert "collision" in proc.stdout
        else:
            assert "PASS report-names" in proc.stdout

    # Index listing applies the same direct blob/symlink filtering.
    idx_direct = _run_preflight(repo, "--index", "--base", head, "--report-dir", "reports", "--report-name", "direct.md", env=env)
    assert idx_direct.returncode == 1 and "collision" in idx_direct.stdout
    idx_gitlink = _run_preflight(repo, "--index", "--base", head, "--report-dir", "reports", "--report-name", "gitlink", env=env)
    assert idx_gitlink.returncode == 0, idx_gitlink.stdout

    # Literal magic-like / wildcard-like directory names are not interpreted as pathspec magic.
    magic_cases = (
        (":(exclude)reports", "a.md", 1),
        (":(exclude)reports", "b.md", 0),
        ("(exclude)reports", "b.md", 1),
        ("(exclude)reports", "a.md", 0),
        ("reports[1]", "c.md", 1),
        ("reports[1]", "direct.md", 0),
    )
    for report_dir, name, expected_rc in magic_cases:
        proc = _run_preflight(repo, "--base", base, "--head", head, "--report-dir", report_dir, "--report-name", name, env=env)
        assert proc.returncode == expected_rc, (report_dir, name, proc.stdout)
        if expected_rc == 1:
            assert "collision" in proc.stdout
        else:
            assert "PASS report-names" in proc.stdout

    # Missing report dir and non-directory file path.
    missing = _run_preflight(repo, "--base", base, "--head", head, "--report-dir", "no-such-dir", "--report-name", "x.md", env=env)
    assert missing.returncode == 0, missing.stdout
    for args, mode_name in (([], "worktree"), (["--index", "--base", head], "index"), (["--base", base, "--head", head], "commit")):
        non_dir = _run_preflight(repo, *args, "--report-dir", "reports-file", "--report-name", "x.md", env=env)
        assert non_dir.returncode == 1, (mode_name, non_dir.stdout)
        assert "report-dir is not a directory: reports-file" in non_dir.stdout


def test_required_paths_state_specific_and_invalid_head_no_fallback(tmp_path: Path) -> None:
    tmp, env = _safe_env_dirs(tmp_path)
    repo = _repo_at(tmp_path / "required", "repo")
    base = _commit_file(repo, "docs/required.md", "required\n", "base")
    head = _commit_file(repo, "docs/required.md", "required2\n", "head")
    _write(repo, "docs/draft.md", "draft\n")
    _write(repo, "index-only.md", "idx\n")
    _git_ok(repo, "add", "index-only.md")
    (repo / "index-only.md").unlink()
    _write(repo, "reports/local.md", "local\n")

    wt_draft = _run_preflight(repo, "--base", head, "--required-path", "docs/draft.md", env=env)
    assert wt_draft.returncode == 0, wt_draft.stdout
    assert "PASS required-paths" in wt_draft.stdout
    assert "working tree" in wt_draft.stdout
    wt_missing = _run_preflight(repo, "--base", head, "--required-path", "docs/missing.md", env=env)
    assert wt_missing.returncode == 1
    assert "required path missing in worktree" in wt_missing.stdout
    wt_index_only = _run_preflight(repo, "--base", head, "--required-path", "index-only.md", env=env)
    assert wt_index_only.returncode == 1
    assert "required path missing in worktree" in wt_index_only.stdout

    idx_only = _run_preflight(repo, "--index", "--base", head, "--required-path", "index-only.md", env=env)
    assert idx_only.returncode == 0, idx_only.stdout
    assert "PASS required-paths" in idx_only.stdout
    assert "Git index" in idx_only.stdout
    idx_dir = _run_preflight(repo, "--index", "--base", head, "--required-path", "docs", env=env)
    assert idx_dir.returncode == 0, idx_dir.stdout
    assert "PASS required-paths" in idx_dir.stdout
    idx_draft = _run_preflight(repo, "--index", "--base", head, "--required-path", "docs/draft.md", env=env)
    assert idx_draft.returncode == 1
    assert "required path missing in Git index" in idx_draft.stdout

    commit_ok = _run_preflight(repo, "--base", base, "--head", head, "--required-path", "docs/required.md", env=env)
    assert commit_ok.returncode == 0, commit_ok.stdout
    assert "PASS required-paths" in commit_ok.stdout
    assert "commit " in commit_ok.stdout and " tree" in commit_ok.stdout
    commit_missing = _run_preflight(repo, "--base", base, "--head", head, "--required-path", "docs/missing.md", env=env)
    assert commit_missing.returncode == 1
    assert "required path missing at" in commit_missing.stdout

    # Invalid --head must FAIL dependent required/report checks, never fall back to worktree.
    invalid_head = "0" * 40
    bad_req = _run_preflight(repo, "--base", base, "--head", invalid_head, "--required-path", "docs/draft.md", env=env)
    assert bad_req.returncode == 1
    assert "FAIL required-paths" in bad_req.stdout
    assert "PASS required-paths" not in bad_req.stdout
    assert "no fallback" in bad_req.stdout
    bad_report = _run_preflight(repo, "--base", base, "--head", invalid_head, "--report-dir", "reports", "--report-name", "local.md", env=env)
    assert bad_report.returncode == 1
    assert "FAIL report-names" in bad_report.stdout
    assert "PASS report-names" not in bad_report.stdout
    assert "no fallback" in bad_report.stdout
    non_commit = _run_preflight(repo, "--base", base, "--head", f"{head}^{{tree}}", "--required-path", "docs/required.md", env=env)
    assert non_commit.returncode == 1
    assert "FAIL required-paths" in non_commit.stdout
    assert "Traceback" not in non_commit.stdout + non_commit.stderr


def test_attribute_source_isolation_commit_head_vs_worktree(tmp_path: Path) -> None:
    tmp, env = _safe_env_dirs(tmp_path)
    repo = _repo_at(tmp_path / "attrcommit", "repo")
    base = _commit_file(repo, "x.txt", "clean\n", "base")
    _write(repo, ".gitattributes", "x.txt -whitespace\n")
    _write(repo, "x.txt", "bad \n")
    h1 = _commit(repo, "head suppress attr")
    _write(repo, ".gitattributes", "x.txt whitespace\n")
    # Worktree attrs must not leak into commit/range checks.
    leak = _run_preflight(repo, "--base", base, "--head", h1, env=env)
    assert leak.returncode == 0, leak.stdout
    assert "PASS diff-check" in leak.stdout
    native_ok = _run_git(
        repo, "-c", "core.hooksPath=/dev/null", "--no-replace-objects", "--no-lazy-fetch",
        "--attr-source=" + h1, "-c", "attr.tree=", "-c", "core.whitespace=", "diff",
        "--no-ext-diff", "--no-textconv", "--no-renames", "--ignore-submodules=none",
        "--no-color", "--check", base, h1,
        env=_controlled_git_env(str(tmp_path / "native-unused-index"), tmp, tmp, tmp),
    )
    assert native_ok.returncode == 0, native_ok.stdout + native_ok.stderr

    _write(repo, ".gitattributes", "x.txt whitespace\n")
    h2 = _commit(repo, "head defect attr")
    _write(repo, ".gitattributes", "x.txt -whitespace\n")
    leak_fail = _run_preflight(repo, "--base", base, "--head", h2, env=env)
    assert leak_fail.returncode == 1
    assert "FAIL diff-check" in leak_fail.stdout
    assert "trailing whitespace" in leak_fail.stdout
    native_fail = _run_git(
        repo, "-c", "core.hooksPath=/dev/null", "--no-replace-objects", "--no-lazy-fetch",
        "--attr-source=" + h2, "-c", "attr.tree=", "-c", "core.whitespace=", "diff",
        "--no-ext-diff", "--no-textconv", "--no-renames", "--ignore-submodules=none",
        "--no-color", "--check", base, h2,
        env=_controlled_git_env(str(tmp_path / "native-unused-index2"), tmp, tmp, tmp),
    )
    assert native_fail.returncode == 2


def test_index_staged_attributes_disk_isolation_and_deletion(tmp_path: Path) -> None:
    tmp, env = _safe_env_dirs(tmp_path)
    repo = _repo_at(tmp_path / "attrindex", "repo")
    base = _commit_file(repo, "x.txt", "clean\n", "base")
    _write(repo, ".gitattributes", "x.txt -whitespace\n")
    _write(repo, "x.txt", "bad \n")
    _git_ok(repo, "add", ".gitattributes", "x.txt")
    _write(repo, ".gitattributes", "x.txt whitespace\n")  # differing disk attrs
    before = _snapshot_tree(repo)
    idx = _run_preflight(repo, "--index", "--base", base, env=env)
    after = _snapshot_tree(repo)
    assert idx.returncode == 0, idx.stdout
    assert "PASS diff-check" in idx.stdout
    assert "staged/index .gitattributes" in idx.stdout
    assert before == after

    wt = _run_preflight(repo, "--base", base, env=env)
    after_wt = _snapshot_tree(repo)
    assert wt.returncode == 1
    assert "FAIL diff-check" in wt.stdout
    assert before == after_wt
    _assert_clean_worktree_files(tmp)

    # Staged deletion/absence of .gitattributes: default rules apply; disk attrs ignored in index mode.
    repo2 = _repo_at(tmp_path / "attrdel", "repo2")
    base2 = _commit_file(repo2, "x.txt", "clean\n", "base")
    _write(repo2, ".gitattributes", "x.txt -whitespace\n")
    base2 = _commit(repo2, "attrs")
    _git_ok(repo2, "rm", "-q", "--cached", ".gitattributes")
    _write(repo2, "x.txt", "bad \n")
    _git_ok(repo2, "add", "x.txt")
    idx_del = _run_preflight(repo2, "--index", "--base", base2, env=env)
    assert idx_del.returncode == 1
    assert "FAIL diff-check" in idx_del.stdout
    assert "trailing whitespace" in idx_del.stdout
    wt_del = _run_preflight(repo2, "--base", base2, env=env)
    assert wt_del.returncode == 0, wt_del.stdout
    assert "PASS diff-check" in wt_del.stdout

    # Untracked worktree .gitattributes cannot flip index FAIL to PASS.
    repo3 = _repo_at(tmp_path / "attruntrackedleak", "repo3")
    base3 = _commit_file(repo3, "x.txt", "clean\n", "base")
    _write(repo3, "x.txt", "bad \n")
    _git_ok(repo3, "add", "x.txt")
    _write(repo3, ".gitattributes", "x.txt -whitespace\n")
    idx_leak = _run_preflight(repo3, "--index", "--base", base3, env=env)
    assert idx_leak.returncode == 1
    assert "FAIL diff-check" in idx_leak.stdout


def test_attribute_override_neutrality_worktree_index_commit(tmp_path: Path) -> None:
    tmp, env = _safe_env_dirs(tmp_path)
    repo = _repo_at(tmp_path / "overrides", "repo")
    # Base commit with target attributes -text and LF content.
    _write(repo, ".gitattributes", "x.txt -text\n")
    _write(repo, "x.txt", "line\n")
    _write(repo, "other.txt", "other\n")
    base = _commit(repo, "base")
    # Alternate attribute tree that would normalize CRLF to LF (hide raw change).
    alt_attr_file = tmp_path / "altattr1"
    alt_attr_file.write_text("x.txt text eol=lf\n", encoding="utf-8")
    alt_blob = _git_ok(repo, "hash-object", "-w", str(alt_attr_file))
    tree_input = f"100644 blob {alt_blob}\t.gitattributes\n"
    alt_tree = subprocess.run(
        ["git", "-C", str(repo), "mktree"], input=tree_input, text=True,
        capture_output=True, check=True,
    ).stdout.strip()
    alt_commit1 = subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=T", "-c", "user.email=t@e.invalid",
         "commit-tree", alt_tree, "-m", "override1"],
        text=True, capture_output=True, check=True,
    ).stdout.strip()

    # Worktree target -text raw content differs under CRLF; override would hide it.
    (repo / "x.txt").write_bytes(b"line\r\n")
    _git_ok(repo, "config", "--local", "attr.tree", alt_commit1)
    envs = [
        None,
        {"GIT_ATTR_SOURCE": alt_commit1},
        {"GIT_ATTR_SOURCE": ""},
        {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "attr.tree", "GIT_CONFIG_VALUE_0": alt_commit1},
    ]
    for extra in envs:
        merged = dict(env)
        if extra:
            merged.update(extra)
        proc = _run_preflight(repo, "--base", base, "--write-set", "other.txt", env=merged)
        assert proc.returncode == 1, (extra, proc.stdout)
        assert "path outside write-set: x.txt" in proc.stdout
        assert alt_commit1[:12] not in proc.stdout
    # Global/system config attr.tree control for worktree hidden real change.
    _git_ok(repo, "config", "--local", "--unset", "attr.tree")
    wt_ov_home = tmp_path / "wt-ov-home"
    wt_ov_xdg = tmp_path / "wt-ov-xdg"
    wt_ov_home.mkdir(exist_ok=True)
    (wt_ov_xdg / "git").mkdir(parents=True, exist_ok=True)
    wt_ov_body = f"[attr]\n\ttree = {alt_commit1}\n"
    (wt_ov_home / ".gitconfig").write_text(wt_ov_body, encoding="utf-8")
    (wt_ov_xdg / "git" / "config").write_text(wt_ov_body, encoding="utf-8")
    wt_ov_system = tmp_path / "wt-ov-system.gitconfig"
    wt_ov_system.write_text(wt_ov_body, encoding="utf-8")
    wt_global_env = dict(env)
    wt_global_env.update(
        {
            "HOME": str(wt_ov_home),
            "XDG_CONFIG_HOME": str(wt_ov_xdg),
            "GIT_CONFIG_GLOBAL": str(wt_ov_system),
            "GIT_CONFIG_SYSTEM": str(wt_ov_system),
            "GIT_ATTR_SOURCE": alt_commit1,
        }
    )
    proc_global = _run_preflight(repo, "--base", base, "--write-set", "other.txt", env=wt_global_env)
    assert proc_global.returncode == 1, proc_global.stdout
    assert "path outside write-set: x.txt" in proc_global.stdout
    assert alt_commit1[:12] not in proc_global.stdout

    # Reverse direction: target text eol=lf normalizes CRLF to base -> clean;
    # alternate -text override would falsely report change.
    repo2 = _repo_at(tmp_path / "overrides2", "repo2")
    _write(repo2, ".gitattributes", "x.txt text eol=lf\n")
    _write(repo2, "x.txt", "line\n")
    _write(repo2, "other.txt", "other\n")
    base2 = _commit(repo2, "base2")
    alt_attr_file2 = tmp_path / "altattr2"
    alt_attr_file2.write_text("x.txt -text\n", encoding="utf-8")
    alt_blob2 = _git_ok(repo2, "hash-object", "-w", str(alt_attr_file2))
    alt_tree2 = subprocess.run(
        ["git", "-C", str(repo2), "mktree"],
        input=f"100644 blob {alt_blob2}\t.gitattributes\n",
        text=True, capture_output=True, check=True,
    ).stdout.strip()
    alt_commit2 = subprocess.run(
        ["git", "-C", str(repo2), "-c", "user.name=T", "-c", "user.email=t@e.invalid",
         "commit-tree", alt_tree2, "-m", "override2"],
        text=True, capture_output=True, check=True,
    ).stdout.strip()
    (repo2 / "x.txt").write_bytes(b"line\r\n")
    _git_ok(repo2, "config", "--local", "attr.tree", alt_commit2)
    for extra in (
        None,
        {"GIT_ATTR_SOURCE": alt_commit2},
        {"GIT_ATTR_SOURCE": ""},
        {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "attr.tree", "GIT_CONFIG_VALUE_0": alt_commit2},
    ):
        merged = dict(env)
        if extra:
            merged.update(extra)
        proc = _run_preflight(repo2, "--base", base2, "--write-set", "other.txt", env=merged)
        assert proc.returncode == 0, (extra, proc.stdout)
        assert "PASS write-set" in proc.stdout
        assert alt_commit2[:12] not in proc.stdout
    _git_ok(repo2, "config", "--local", "--unset", "attr.tree")
    wt_ov_body2 = f"[attr]\n\ttree = {alt_commit2}\n"
    (wt_ov_home / ".gitconfig").write_text(wt_ov_body2, encoding="utf-8")
    (wt_ov_xdg / "git" / "config").write_text(wt_ov_body2, encoding="utf-8")
    wt_ov_system.write_text(wt_ov_body2, encoding="utf-8")
    wt_global_env2 = dict(wt_global_env)
    wt_global_env2["GIT_ATTR_SOURCE"] = alt_commit2
    proc_global2 = _run_preflight(repo2, "--base", base2, "--write-set", "other.txt", env=wt_global_env2)
    assert proc_global2.returncode == 0, proc_global2.stdout
    assert "PASS write-set" in proc_global2.stdout
    assert alt_commit2[:12] not in proc_global2.stdout

    # Index whitespace attr override neutralization both directions.
    repo3 = _repo_at(tmp_path / "overrides3", "repo3")
    base3 = _commit_file(repo3, "x.txt", "clean\n", "base3")
    alt_attr_file3 = tmp_path / "altattr3"
    alt_attr_file3.write_text("x.txt -whitespace\n", encoding="utf-8")
    alt_blob3 = _git_ok(repo3, "hash-object", "-w", str(alt_attr_file3))
    alt_tree3 = subprocess.run(
        ["git", "-C", str(repo3), "mktree"],
        input=f"100644 blob {alt_blob3}\t.gitattributes\n",
        text=True, capture_output=True, check=True,
    ).stdout.strip()
    alt_commit3 = subprocess.run(
        ["git", "-C", str(repo3), "-c", "user.name=T", "-c", "user.email=t@e.invalid",
         "commit-tree", alt_tree3, "-m", "override3"],
        text=True, capture_output=True, check=True,
    ).stdout.strip()
    _git_ok(repo3, "config", "--local", "attr.tree", alt_commit3)
    _write(repo3, ".gitattributes", "x.txt whitespace\n")
    _write(repo3, "x.txt", "bad \n")
    _git_ok(repo3, "add", ".gitattributes", "x.txt")
    for extra in (None, {"GIT_ATTR_SOURCE": alt_commit3}):
        merged = dict(env)
        if extra:
            merged.update(extra)
        proc = _run_preflight(repo3, "--index", "--base", base3, env=merged)
        assert proc.returncode == 1, (extra, proc.stdout)
        assert "FAIL diff-check" in proc.stdout
        assert alt_commit3[:12] not in proc.stdout


def _assert_fail_closed(
    proc: subprocess.CompletedProcess[str],
    tokens: tuple[str, ...],
) -> None:
    assert proc.returncode == 2, proc.stdout + proc.stderr
    assert "FAIL " in proc.stdout
    assert "RESULT: PASS" not in proc.stdout
    assert "PASS " not in proc.stdout
    lowered = (proc.stdout + proc.stderr).lower()
    assert any(token.lower() in lowered for token in tokens), (tokens, proc.stdout, proc.stderr)


CONFIG_FAIL_CLOSED_CASES = [
    "include-readable",
    "include-if",
    "extensions-worktreeconfig",
    "format-version",
    "promisor-config",
    "partial-clone-filter",
    "promisor-pack",
    "bare-true",
    "sparse-config",
    "sparse-file",
    "untracked-cache",
    "fsmonitor",
    "filter",
    "diff-external",
    "diff-command",
    "diff-textconv",
    "hooks-path",
    "attributes-file",
    "info-attributes",
    "autocrlf-true",
    "autocrlf-input",
    "eol-lf",
    "safecrlf-true",
    "safecrlf-warn",
    "filemode-false",
    "ignorecase-true",
    "symlinks-false",
    "excludes-file",
    "diff-ignore-submodules",
    "submodule-ignore",
    "split-invalid-bool",
    "corrupt-config",
]


@pytest.mark.parametrize("case", CONFIG_FAIL_CLOSED_CASES)
def test_repository_local_config_and_state_fail_closed_matrix(tmp_path: Path, case: str) -> None:
    tmp, env = _safe_env_dirs(tmp_path)
    repo = _repo_at(tmp_path / f"cfg-{case}", "repo")
    _commit_file(repo, "a.txt", "clean\n", "base")
    marker = tmp_path / "external-marker"
    hook_marker = tmp_path / "hook-marker"
    tokens: tuple[str, ...] = ()

    if case == "include-readable":
        include_target = tmp_path / "included.gitconfig"
        include_target.write_text("[safe]\n\tkey = value\n", encoding="utf-8")
        _git_ok(repo, "config", "--local", "include.path", str(include_target))
        tokens = ("include.path", "include")
    elif case == "include-if":
        include_target = tmp_path / "included-if.gitconfig"
        include_target.write_text("[safe]\n\tkey = value\n", encoding="utf-8")
        _git_ok(repo, "config", "--local", "includeIf.gitdir:/nonexistent/.path", str(include_target))
        tokens = ("includeif",)
    elif case == "extensions-worktreeconfig":
        _git_ok(repo, "config", "--local", "extensions.worktreeConfig", "true")
        tokens = ("worktreeconfig", "extension", "repositoryformatversion")
    elif case == "format-version":
        _git_ok(repo, "config", "--local", "core.repositoryformatversion", "1")
        tokens = ("core.repositoryformatversion", "format")
    elif case == "promisor-config":
        _git_ok(repo, "config", "--local", "remote.origin.promisor", "true")
        tokens = ("promisor", "partial-clone")
    elif case == "partial-clone-filter":
        _git_ok(repo, "config", "--local", "remote.origin.partialCloneFilter", "blob:none")
        tokens = ("partialclonefilter", "partial-clone", "promisor")
    elif case == "promisor-pack":
        pack_dir = repo / ".git" / "objects" / "pack"
        pack_dir.mkdir(parents=True, exist_ok=True)
        (pack_dir / "pack-fake.promisor").write_text("", encoding="utf-8")
        tokens = ("promisor", "pack marker", "partial-clone")
    elif case == "bare-true":
        _git_ok(repo, "config", "--local", "core.bare", "true")
        tokens = ("core.bare", "bare")
    elif case == "sparse-config":
        _git_ok(repo, "config", "--local", "core.sparseCheckout", "true")
        tokens = ("sparse",)
    elif case == "sparse-file":
        info = repo / ".git" / "info"
        info.mkdir(parents=True, exist_ok=True)
        (info / "sparse-checkout").write_text("/a.txt\n", encoding="utf-8")
        tokens = ("sparse",)
    elif case == "untracked-cache":
        _git_ok(repo, "config", "--local", "core.untrackedCache", "true")
        tokens = ("untrackedcache", "untracked-cache")
    elif case == "fsmonitor":
        _git_ok(repo, "config", "--local", "core.fsmonitor", "true")
        tokens = ("fsmonitor",)
    elif case == "filter":
        script = tmp_path / "filter.sh"
        script.write_text(f"#!/bin/sh\ntouch {marker}\ncat\n", encoding="utf-8")
        script.chmod(0o755)
        _git_ok(repo, "config", "--local", "filter.evil.clean", str(script))
        _write(repo, ".gitattributes", "a.txt filter=evil\n")
        tokens = ("filter.evil.clean", "filter")
    elif case == "diff-external":
        script = tmp_path / "diff.sh"
        script.write_text(f"#!/bin/sh\ntouch {marker}\nexit 1\n", encoding="utf-8")
        script.chmod(0o755)
        _git_ok(repo, "config", "--local", "diff.external", str(script))
        tokens = ("diff.external",)
    elif case == "diff-command":
        script = tmp_path / "driver.sh"
        script.write_text(f"#!/bin/sh\ntouch {marker}\nexit 1\n", encoding="utf-8")
        script.chmod(0o755)
        _git_ok(repo, "config", "--local", "diff.driver.command", str(script))
        tokens = ("diff.driver.command", "diff driver")
    elif case == "diff-textconv":
        script = tmp_path / "textconv.sh"
        script.write_text(f"#!/bin/sh\ntouch {marker}\ncat \"$1\"\n", encoding="utf-8")
        script.chmod(0o755)
        _git_ok(repo, "config", "--local", "diff.driver.textconv", str(script))
        tokens = ("diff.driver.textconv", "diff driver")
    elif case == "hooks-path":
        hooks = tmp_path / "custom-hooks"
        hooks.mkdir()
        hook = hooks / "post-index-change"
        hook.write_text(f"#!/bin/sh\ntouch {hook_marker}\n", encoding="utf-8")
        hook.chmod(0o755)
        _git_ok(repo, "config", "--local", "core.hooksPath", str(hooks))
        tokens = ("core.hookspath", "core.hookspath")
    elif case == "attributes-file":
        attr_file = tmp_path / "attributes"
        attr_file.write_text("* -whitespace\n", encoding="utf-8")
        _git_ok(repo, "config", "--local", "core.attributesFile", str(attr_file))
        tokens = ("core.attributesfile", "attributesfile")
    elif case == "info-attributes":
        info = repo / ".git" / "info"
        info.mkdir(parents=True, exist_ok=True)
        (info / "attributes").write_text("* -whitespace\n", encoding="utf-8")
        tokens = ("info/attributes",)
    elif case == "autocrlf-true":
        _git_ok(repo, "config", "--local", "core.autocrlf", "true")
        tokens = ("core.autocrlf",)
    elif case == "autocrlf-input":
        _git_ok(repo, "config", "--local", "core.autocrlf", "input")
        tokens = ("core.autocrlf",)
    elif case == "eol-lf":
        _git_ok(repo, "config", "--local", "core.eol", "lf")
        tokens = ("core.eol",)
    elif case == "safecrlf-true":
        _git_ok(repo, "config", "--local", "core.safecrlf", "true")
        tokens = ("core.safecrlf",)
    elif case == "safecrlf-warn":
        _git_ok(repo, "config", "--local", "core.safecrlf", "warn")
        tokens = ("core.safecrlf",)
    elif case == "filemode-false":
        _git_ok(repo, "config", "--local", "core.filemode", "false")
        tokens = ("core.filemode",)
    elif case == "ignorecase-true":
        _git_ok(repo, "config", "--local", "core.ignoreCase", "true")
        tokens = ("core.ignorecase",)
    elif case == "symlinks-false":
        _git_ok(repo, "config", "--local", "core.symlinks", "false")
        tokens = ("core.symlinks",)
    elif case == "excludes-file":
        excludes = tmp_path / "excludes"
        excludes.write_text("ignored.txt\n", encoding="utf-8")
        _git_ok(repo, "config", "--local", "core.excludesFile", str(excludes))
        tokens = ("core.excludesfile",)
    elif case == "diff-ignore-submodules":
        _git_ok(repo, "config", "--local", "diff.ignoreSubmodules", "all")
        tokens = ("diff.ignoresubmodules",)
    elif case == "submodule-ignore":
        _git_ok(repo, "config", "--local", "submodule.other.ignore", "all")
        tokens = ("submodule.other.ignore", "submodule.*.ignore")
    elif case == "split-invalid-bool":
        _git_ok(repo, "config", "--local", "core.splitIndex", "notabool")
        tokens = ("splitindex", "split")
    elif case == "corrupt-config":
        cfg = repo / ".git" / "config"
        cfg.write_text(cfg.read_text(encoding="utf-8") + "[broken\n", encoding="utf-8")
        tokens = ("config", "repository", "not a git worktree")

    before = _snapshot_tree(repo)
    before_entries = set(os.listdir(tmp))
    proc = _run_preflight(repo, env=env)
    after = _snapshot_tree(repo)
    _assert_fail_closed(proc, tokens)
    assert before == after
    assert set(os.listdir(tmp)) == before_entries
    assert not marker.exists(), "external filter/diff command must never execute"
    assert not hook_marker.exists(), "hook marker must never execute"
    if case == "split-invalid-bool":
        assert not list((repo / ".git").glob("sharedindex.*"))
    _assert_clean_worktree_files(tmp)


def test_supported_benign_local_config_and_standard_ignore_coverage(tmp_path: Path) -> None:
    tmp, env = _safe_env_dirs(tmp_path)
    repo = _repo_at(tmp_path / "benign", "repo")
    _write(repo, "allowed.txt", "allowed\n")
    _write(repo, "x.txt", "clean\n")
    _write(repo, ".gitignore", "secret.txt\nreports/ignored.md\n")
    _write(repo, "config/settings.json", "{}\n")
    base = _commit(repo, "base")
    _git_ok(repo, "config", "--local", "attr.tree", base)
    _git_ok(repo, "config", "--local", "core.whitespace", "-trailing-space")
    _git_ok(repo, "config", "--local", "diff.autoRefreshIndex", "false")
    _git_ok(repo, "config", "--local", "color.ui", "always")
    _git_ok(repo, "config", "--local", "color.diff", "always")
    _git_ok(repo, "config", "--local", "core.untrackedCache", "false")
    _git_ok(repo, "config", "--local", "core.fsmonitor", "false")
    _git_ok(repo, "config", "--local", "core.autocrlf", "false")
    _git_ok(repo, "config", "--local", "core.eol", "native")
    _git_ok(repo, "config", "--local", "core.safecrlf", "false")
    _git_ok(repo, "config", "--local", "core.filemode", "true")
    _git_ok(repo, "config", "--local", "core.ignoreCase", "false")
    _git_ok(repo, "config", "--local", "core.symlinks", "true")
    _git_ok(repo, "config", "--local", "core.untrackedCache", "false")
    hook = repo / ".git" / "hooks" / "post-index-change"
    hook.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    hook.chmod(0o755)
    _write(repo, ".git/info/exclude", "config/settings.json\n")
    # Standard ignored untracked paths are omitted from non-ignored untracked coverage.
    _write(repo, "secret.txt", "ignored by gitignore\n")
    _write(repo, "reports/ignored.md", "ignored report\n")
    _write(repo, "config/settings.json", "{}\n")
    runtime_path = repo / "config/settings.json"
    runtime_before = runtime_path.read_bytes()
    native_untracked = _run_git(repo, "ls-files", "--others", "--exclude-standard", "-z")
    assert native_untracked.returncode == 0
    assert "secret.txt" not in native_untracked.stdout
    assert "config/settings.json" not in native_untracked.stdout
    before = _snapshot_tree(repo)
    for args in ([], ["--index"], ["--base", base, "--head", base]):
        proc = _run_preflight(repo, *args, env=env)
        assert proc.returncode == 0, (args, proc.stdout + proc.stderr)
        assert "PASS protected-paths" in proc.stdout
        _assert_no_ansi(proc.stdout)
    after = _snapshot_tree(repo)
    assert before == after
    assert runtime_path.read_bytes() == runtime_before
    # Non-ignored untracked path is still included.
    _write(repo, "extra.txt", "nonignored\n")
    nonignored = _run_preflight(repo, "--write-set", "allowed.txt", env=env)
    assert nonignored.returncode == 1
    assert "path outside write-set: extra.txt" in nonignored.stdout
    # Filesystem planning sees ignored report file; index/head state does not.
    wt_report = _run_preflight(repo, "--report-dir", "reports", "--report-name", "ignored.md", env=env)
    assert wt_report.returncode == 1 and "collision" in wt_report.stdout
    idx_report = _run_preflight(repo, "--index", "--base", base, "--report-dir", "reports", "--report-name", "ignored.md", env=env)
    assert idx_report.returncode == 0, idx_report.stdout
    commit_report = _run_preflight(repo, "--base", base, "--head", base, "--report-dir", "reports", "--report-name", "ignored.md", env=env)
    assert commit_report.returncode == 0, commit_report.stdout

    # .git/info/exclude standard ignore semantics hide untracked protected paths from
    # non-ignored untracked coverage; removing the rule exposes the path.
    hidden_runtime = _write(repo, "config/hidden.json", '{"hidden": true}\n')
    exclude = repo / ".git" / "info" / "exclude"
    exclude.write_text("config/settings.json\nconfig/hidden.json\n", encoding="utf-8")
    native_hidden = _run_git(repo, "ls-files", "--others", "--exclude-standard", "-z")
    assert native_hidden.returncode == 0
    assert "config/hidden.json" not in native_hidden.stdout
    hidden_ok = _run_preflight(repo, "--protected-path", "config/*.json", env=env)
    assert hidden_ok.returncode == 0, hidden_ok.stdout
    assert "PASS protected-paths" in hidden_ok.stdout
    exclude.write_text("config/settings.json\n", encoding="utf-8")
    hidden_exposed = _run_preflight(repo, "--protected-path", "config/*.json", env=env)
    assert hidden_exposed.returncode == 1
    assert "FAIL protected-paths" in hidden_exposed.stdout
    assert "protected path changed: config/hidden.json" in hidden_exposed.stdout


def test_color_global_system_config_attributes_disabled_and_plain_diagnostics(tmp_path: Path) -> None:
    tmp, env = _safe_env_dirs(tmp_path)
    repo = _repo_at(tmp_path / "globalcfg", "repo")
    _commit_file(repo, "x.txt", "clean\n", "base")
    _git_ok(repo, "config", "--local", "color.ui", "always")
    _git_ok(repo, "config", "--local", "color.diff", "always")
    # Alternate attribute tree that would suppress trailing-whitespace detection.
    alt_attr = tmp_path / "altattr"
    alt_attr.write_text("x.txt -whitespace\n", encoding="utf-8")
    alt_blob = _git_ok(repo, "hash-object", "-w", str(alt_attr))
    alt_tree = subprocess.run(
        ["git", "-C", str(repo), "mktree"],
        input=f"100644 blob {alt_blob}\t.gitattributes\n",
        text=True, capture_output=True, check=True,
    ).stdout.strip()
    alt_commit = subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=T", "-c", "user.email=t@e.invalid",
         "commit-tree", alt_tree, "-m", "alt"],
        text=True, capture_output=True, check=True,
    ).stdout.strip()
    fake_home = tmp_path / "fake-home"
    fake_xdg = tmp_path / "fake-xdg"
    fake_home.mkdir(parents=True)
    (fake_xdg / "git").mkdir(parents=True)
    evil_global = tmp_path / "evil-global.gitconfig"
    evil_system = tmp_path / "evil-system.gitconfig"
    evil_content = (
        "[attr]\n\ttree = " + alt_commit + "\n"
        "[core]\n\twhitespace = -trailing-space\n\tsplitIndex = true\n\tfsmonitor = true\n"
        "[color]\n\tui = always\n\tdiff = always\n"
    )
    evil_global.write_text(evil_content, encoding="utf-8")
    evil_system.write_text(evil_content, encoding="utf-8")
    (fake_home / ".gitconfig").write_text(evil_content, encoding="utf-8")
    (fake_xdg / "git" / "config").write_text(evil_content, encoding="utf-8")
    (fake_xdg / "git" / "attributes").write_text("* -whitespace\n", encoding="utf-8")
    merged = dict(env)
    merged.update(
        {
            "HOME": str(fake_home),
            "XDG_CONFIG_HOME": str(fake_xdg),
            "GIT_CONFIG_GLOBAL": str(evil_global),
            "GIT_CONFIG_SYSTEM": str(evil_system),
            "GIT_ATTR_SOURCE": alt_commit,
        }
    )
    _write(repo, "x.txt", "bad \n")
    proc = _run_preflight(repo, env=merged)
    assert proc.returncode == 1, proc.stdout
    assert "FAIL diff-check" in proc.stdout
    assert "trailing whitespace" in proc.stdout
    assert alt_commit[:12] not in proc.stdout
    _assert_no_ansi(proc.stdout)
    _assert_no_ansi(proc.stderr)

    _write(repo, "x.txt", "clean\n")
    clean = _run_preflight(repo, env=merged)
    assert clean.returncode == 0, clean.stdout
    assert "PASS diff-check" in clean.stdout
    _assert_no_ansi(clean.stdout)
    _assert_no_ansi(clean.stderr)


@pytest.mark.parametrize("kind", ["missing", "dir", "fifo", "socket", "regular", "symlink-dir"])
def test_dev_null_prerequisite_matrix_before_any_git(tmp_path: Path, monkeypatch, kind: str) -> None:
    fixture = tmp_path / f"devnull-{kind}"
    sock = None
    if kind == "dir":
        fixture.mkdir()
    elif kind == "regular":
        fixture.write_text("not a device\n", encoding="utf-8")
    elif kind == "fifo":
        os.mkfifo(fixture)
    elif kind == "socket":
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.bind(str(fixture))
    elif kind == "symlink-dir":
        target = tmp_path / "symlink-target"
        target.mkdir()
        fixture.symlink_to(target)

    repo = _repo_at(tmp_path / "devnull-repo", "repo")
    _commit_file(repo, "a.txt", "clean\n", "base")
    safe_tmp = tmp_path / "devnull-safe-tmp"
    safe_tmp.mkdir()
    safe_home = tmp_path / "devnull-home"
    safe_home.mkdir()
    for name, value in (
        ("TMPDIR", str(safe_tmp)),
        ("TEMP", str(safe_tmp)),
        ("TMP", str(safe_tmp)),
        ("HOME", str(safe_home)),
        ("XDG_CONFIG_HOME", str(safe_home)),
    ):
        monkeypatch.setenv(name, value)

    module = _load_preflight_module()
    monkeypatch.setattr(module, "DEV_NULL_PATH", str(fixture))
    git_calls: list[list[str]] = []
    copy_calls: list[tuple[str, str]] = []

    def forbidden_git(argv, *, env, cwd):
        git_calls.append(list(argv))
        raise AssertionError("Git must not be invoked before /dev/null prerequisite validation")

    def forbidden_copy(src, dest):
        copy_calls.append((src, dest))
        raise AssertionError("temporary index copy must not be created before prerequisites")

    monkeypatch.setattr(module, "_subprocess_git", forbidden_git)
    monkeypatch.setattr(module, "_copy_index_file", forbidden_copy)
    before = _snapshot_tree(repo)
    safe_before = set(os.listdir(safe_tmp))
    try:
        rc, out, err = _run_main(module, ["--repo", str(repo)])
    finally:
        if sock is not None:
            sock.close()
    assert rc == 2
    assert "FAIL bootstrap" in out
    assert "/dev/null" in out or str(fixture) in out
    assert "S_ISCHR" in out or "character device" in out
    assert "RESULT:" not in out and "PASS " not in out
    assert git_calls == []
    assert copy_calls == []
    assert _snapshot_tree(repo) == before
    assert set(os.listdir(safe_tmp)) == safe_before
    _assert_no_ansi(out)


def test_scratch_base_boundary_matrix_and_tmpdir_precedence(tmp_path: Path) -> None:
    tmp, env = _safe_env_dirs(tmp_path)
    repo = _repo_at(tmp_path / "scratchrepo", "repo")
    _write(repo, "sub/x.txt", "x\n")
    _commit(repo, "base")

    missing = tmp_path / "missing-base"
    regular_file = tmp_path / "regular-base"
    regular_file.write_text("file\n", encoding="utf-8")
    symlink_inside = tmp_path / "symlink-inside"
    symlink_inside.symlink_to(repo / "sub")

    outer = _repo_at(tmp_path / "outer", "outer")
    _commit_file(outer, "outer.txt", "outer\n", "outer")
    outer_nested = outer / "nested" / "tmptarget"
    outer_nested.mkdir(parents=True)

    barelike = tmp_path / "barelike"
    barelike.mkdir()
    (barelike / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (barelike / "objects").mkdir()

    unrelated = _repo_at(tmp_path / "unrelated", "unrelated")
    _commit_file(unrelated, "u.txt", "u\n", "u")

    failure_cases = [
        ("missing", {"TMPDIR": str(missing), "TEMP": None, "TMP": None}, "does not exist"),
        ("regular", {"TMPDIR": str(regular_file), "TEMP": None, "TMP": None}, "not a directory"),
        ("inside-worktree", {"TMPDIR": str(repo / "sub"), "TEMP": None, "TMP": None}, "inside target repository boundary"),
        ("inside-gitdir", {"TMPDIR": str(repo / ".git"), "TEMP": None, "TMP": None}, "inside target repository boundary"),
        ("relative-inside", {"TMPDIR": "sub", "TEMP": None, "TMP": None}, "inside target repository boundary"),
        ("symlink-inside", {"TMPDIR": str(symlink_inside), "TEMP": None, "TMP": None}, "inside target repository boundary"),
        ("outer-marker", {"TMPDIR": str(outer_nested), "TEMP": None, "TMP": None}, "repository-marker"),
        ("barelike-marker", {"TMPDIR": str(barelike), "TEMP": None, "TMP": None}, "repository-marker"),
        ("unrelated-repo", {"TMPDIR": str(unrelated), "TEMP": None, "TMP": None}, "repository-marker"),
    ]
    for label, overrides, token in failure_cases:
        merged = dict(env)
        merged.update(overrides)
        before = _snapshot_tree(tmp_path)
        proc = _run_preflight(repo, "--base", "HEAD", env=merged, cwd=repo)
        after = _snapshot_tree(tmp_path)
        assert proc.returncode == 2, (label, proc.stdout, proc.stderr)
        assert "FAIL scratch" in proc.stdout, (label, proc.stdout)
        assert token.lower() in proc.stdout.lower(), (label, token, proc.stdout)
        assert "RESULT:" not in proc.stdout and "PASS " not in proc.stdout
        assert before == after, label

    # TEMP used when TMPDIR is empty; unsafe TMP ignored.
    merged = dict(env)
    merged.update({"TMPDIR": "", "TEMP": str(tmp), "TMP": str(repo / "sub")})
    before_repo = _snapshot_tree(repo)
    entries_before = set(os.listdir(tmp))
    proc = _run_preflight(repo, "--base", "HEAD", env=merged)
    assert proc.returncode == 0, proc.stdout
    assert _snapshot_tree(repo) == before_repo
    assert set(os.listdir(tmp)) == entries_before
    assert not list(tmp_path.rglob(".sdlc-preflight-*"))

    # Unset TMPDIR/TEMP/TMP uses POSIX /tmp default.
    tmp_prefix = set(p.name for p in Path("/tmp").glob(".sdlc-preflight-*"))
    merged = dict(env)
    merged.update({"TMPDIR": None, "TEMP": None, "TMP": None})
    proc = _run_preflight(repo, "--base", "HEAD", env=merged)
    assert proc.returncode == 0, proc.stdout
    assert _snapshot_tree(repo) == before_repo
    after_tmp_prefix = set(p.name for p in Path("/tmp").glob(".sdlc-preflight-*"))
    assert after_tmp_prefix - tmp_prefix == set()

    # Valid sibling base containing repositories as descendants is allowed.
    merged = dict(env)
    merged.update({"TMPDIR": str(tmp_path), "TEMP": None, "TMP": None})
    before_repo = _snapshot_tree(repo)
    entries_before = set(os.listdir(tmp_path))
    proc = _run_preflight(repo, "--base", "HEAD", env=merged)
    assert proc.returncode == 0, proc.stdout
    assert _snapshot_tree(repo) == before_repo
    assert set(os.listdir(tmp_path)) == entries_before
    assert not list(tmp_path.rglob(".sdlc-preflight-*"))


def test_bootstrap_scratch_ordering_and_no_tempfile_autoprobe(tmp_path: Path, monkeypatch) -> None:
    tmp, env = _safe_env_dirs(tmp_path)
    repo = _repo_at(tmp_path / "ordering", "repo")
    _commit_file(repo, "a.txt", "clean\n", "base")
    (repo / "unsafe").mkdir()
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("TMPDIR", str(repo / "unsafe"))
    monkeypatch.setenv("TEMP", str(repo / "unsafe"))
    monkeypatch.setenv("TMP", str(repo / "unsafe"))
    module = _load_preflight_module()
    original_subprocess = module._subprocess_git
    git_calls: list[list[str]] = []

    def recording_git(argv, *, env, cwd):
        git_calls.append(list(argv))
        return original_subprocess(argv, env=env, cwd=cwd)

    copy_calls: list[tuple[str, str]] = []

    def recording_copy(src, dest):
        copy_calls.append((src, dest))
        raise AssertionError("copy must not run before boundary validation")

    def recording_layout(root):
        raise AssertionError("scratch layout must not be created before boundary validation")

    monkeypatch.setattr(module, "_subprocess_git", recording_git)
    monkeypatch.setattr(module, "_copy_index_file", recording_copy)
    monkeypatch.setattr(module, "_create_scratch_layout", recording_layout)
    before = _snapshot_tree(repo)
    rc, out, _err = _run_main(module, ["--repo", str(repo)])
    assert rc == 2
    assert "FAIL scratch" in out
    assert "inside target repository boundary" in out
    assert git_calls, "bootstrap no-write discovery/config should run before scratch-base rejection"
    for argv in git_calls:
        assert "core.hooksPath=/dev/null" in argv
        assert "--no-replace-objects" in argv and "--no-lazy-fetch" in argv
        assert all("sdlc-preflight" not in part for part in argv)
    assert copy_calls == []
    assert _snapshot_tree(repo) == before
    assert not list(tmp.rglob(".sdlc-preflight-*"))

    # tempfile auto-probing APIs are never called by the helper.
    clean_repo = _repo_at(tmp_path / "no-probe", "repo")
    _commit_file(clean_repo, "a.txt", "clean\n", "base")
    for name in ("TMPDIR", "TEMP", "TMP"):
        monkeypatch.setenv(name, str(tmp))
    def forbidden_tempfile(*args, **kwargs):
        raise AssertionError("tempfile auto-probing API used")

    monkeypatch.setattr(tempfile, "gettempdir", forbidden_tempfile)
    monkeypatch.setattr(tempfile, "mkdtemp", forbidden_tempfile)
    monkeypatch.setattr(tempfile, "mkstemp", forbidden_tempfile)
    monkeypatch.setattr(tempfile, "NamedTemporaryFile", forbidden_tempfile)
    module2 = _load_preflight_module()
    before_clean = _snapshot_tree(clean_repo)
    rc2, out2, _err2 = _run_main(module2, ["--repo", str(clean_repo)])
    assert rc2 == 0, out2
    assert "RESULT: PASS" in out2
    assert _snapshot_tree(clean_repo) == before_clean
    assert not list(tmp.rglob(".sdlc-preflight-*"))


def test_tempfile_gettempdir_probe_evidence_and_helper_explicit_base(tmp_path: Path) -> None:
    probe_dir = tmp_path / "probe-target"
    probe_dir.mkdir()
    before = _snapshot_tree(probe_dir)
    subprocess.run(
        [sys.executable, "-c", "import tempfile; print(tempfile.gettempdir())"],
        env=_make_env({"TMPDIR": str(probe_dir), "TEMP": None, "TMP": None}),
        capture_output=True, text=True, check=False, timeout=10,
    )
    after = _snapshot_tree(probe_dir)
    assert before["."][2] != after["."][2], (
        "expected Python tempfile.gettempdir() probe to alter directory mtime"
    )
    assert set(before) == set(after)

    repo = _repo_at(tmp_path / "probe-repo", "repo")
    _commit_file(repo, "a.txt", "clean\n", "base")
    before_repo = _snapshot_tree(repo)
    proc = _run_preflight(repo, env={"TMPDIR": str(probe_dir), "TEMP": None, "TMP": None})
    assert proc.returncode == 0, proc.stdout
    assert _snapshot_tree(repo) == before_repo
    assert not list(probe_dir.iterdir())
    assert not list(tmp_path.rglob(".sdlc-preflight-*"))


def test_discovery_redirection_core_worktree_bare_and_common_attributes(tmp_path: Path) -> None:
    tmp, env = _safe_env_dirs(tmp_path)
    repo_a = _repo_at(tmp_path / "redirect", "repoA")
    repo_b = _repo_at(tmp_path / "redirect", "repoB")
    _commit_file(repo_a, "a-only.txt", "a\n", "a")
    _commit_file(repo_b, "b-only.txt", "b\n", "b")
    (repo_b / "sub").mkdir()
    _git_ok(repo_a, "config", "--local", "core.worktree", str(repo_b))
    before_a = _snapshot_tree(repo_a)
    before_b = _snapshot_tree(repo_b)
    merged = dict(env)
    merged.update({"TMPDIR": str(repo_b / "sub"), "TEMP": None, "TMP": None})
    redirect = _run_preflight(repo_a, env=merged)
    assert redirect.returncode == 2
    assert "FAIL state" in redirect.stdout
    assert "core.worktree" in redirect.stdout
    assert str(repo_b) in redirect.stdout
    assert "RESULT:" not in redirect.stdout and "PASS " not in redirect.stdout
    assert _snapshot_tree(repo_a) == before_a
    assert _snapshot_tree(repo_b) == before_b

    _git_ok(repo_a, "config", "--local", "--unset", "core.worktree")
    _git_ok(repo_a, "config", "--local", "core.bare", "true")
    before_a = _snapshot_tree(repo_a)
    bare_cfg = _run_preflight(repo_a, env=env)
    assert bare_cfg.returncode == 2
    assert "core.bare" in bare_cfg.stdout
    assert _snapshot_tree(repo_a) == before_a

    bare_repo = tmp_path / "bare.git"
    _git_ok(tmp_path, "init", "-q", "--bare", str(bare_repo))
    before_bare = _snapshot_tree(bare_repo)
    bare_run = _run_preflight(bare_repo, env=env)
    assert bare_run.returncode == 2
    assert "core.bare" in bare_run.stdout or "bare" in bare_run.stdout.lower()
    assert _snapshot_tree(bare_repo) == before_bare
    assert "RESULT:" not in bare_run.stdout and "PASS " not in bare_run.stdout

    # Linked worktree common/per-worktree info/attributes fail closed.
    main = _repo_at(tmp_path / "infomain", "main")
    _commit_file(main, "f.txt", "base\n", "base")
    linked = tmp_path / "infolinked"
    _git_ok(main, "worktree", "add", "-q", str(linked), "-b", "info-branch")
    common_info = main / ".git" / "info"
    common_info.mkdir(parents=True, exist_ok=True)
    (common_info / "attributes").write_text("* -whitespace\n", encoding="utf-8")
    before_main = _snapshot_tree(main)
    before_linked = _snapshot_tree(linked)
    common_attr = _run_preflight(linked, env=env)
    assert common_attr.returncode == 2
    assert "info/attributes" in common_attr.stdout
    assert _snapshot_tree(main) == before_main
    assert _snapshot_tree(linked) == before_linked
    (common_info / "attributes").unlink()
    linked_git_dir = Path(_git_ok(linked, "rev-parse", "--absolute-git-dir"))
    (linked_git_dir / "info").mkdir(parents=True, exist_ok=True)
    (linked_git_dir / "info" / "attributes").write_text("* -whitespace\n", encoding="utf-8")
    before_main = _snapshot_tree(main)
    before_linked = _snapshot_tree(linked)
    per_wt_attr = _run_preflight(linked, env=env)
    assert per_wt_attr.returncode == 2
    assert "info/attributes" in per_wt_attr.stdout
    assert _snapshot_tree(main) == before_main
    assert _snapshot_tree(linked) == before_linked


def test_linked_worktree_and_subdirectory_supported_and_boundary_rejections(tmp_path: Path) -> None:
    tmp, env = _safe_env_dirs(tmp_path)
    main = _repo_at(tmp_path / "linkedmain", "main")
    _write(main, "sub/file.txt", "sub\n")
    _commit(main, "base")
    linked = tmp_path / "linkedwt"
    other = tmp_path / "otherwt"
    _git_ok(main, "worktree", "add", "-q", str(linked), "-b", "linked-branch")
    _git_ok(main, "worktree", "add", "-q", str(other), "-b", "other-branch")

    # Supported linked commit/range and subdirectory invocation.
    before_main = _snapshot_tree(main)
    before_linked = _snapshot_tree(linked)
    before_other = _snapshot_tree(other)
    commit_ok = _run_preflight(linked, "--base", "HEAD", "--head", "HEAD", "--required-path", "sub/file.txt", env=env)
    assert commit_ok.returncode == 0, commit_ok.stdout
    assert "PASS required-paths" in commit_ok.stdout
    assert _snapshot_tree(main) == before_main
    assert _snapshot_tree(linked) == before_linked
    assert _snapshot_tree(other) == before_other
    subdir_ok = _run_preflight(linked / "sub", "--base", "HEAD", "--required-path", "sub/file.txt", "--write-set", "sub", env=env)
    assert subdir_ok.returncode == 0, subdir_ok.stdout
    assert "PASS required-paths" in subdir_ok.stdout
    assert _snapshot_tree(main) == before_main
    assert _snapshot_tree(linked) == before_linked
    assert _snapshot_tree(other) == before_other

    link_inside = tmp_path / "link-inside-linked"
    link_inside.symlink_to(linked / "sub")
    linked_git_dir = Path(_git_ok(linked, "rev-parse", "--absolute-git-dir"))
    common_git_dir = Path(_git_ok(linked, "rev-parse", "--path-format=absolute", "--git-common-dir"))
    unsafe_targets = [
        ("linked-root", str(linked), linked, "linked"),
        ("linked-subdir", str(linked / "sub"), linked, "linked"),
        ("linked-gitdir", str(linked_git_dir), linked, "linked"),
        ("common-gitdir", str(common_git_dir), linked, "linked"),
        ("main-subdir", str(main / "sub"), linked, "main"),
        ("other-subdir", str(other / "sub"), linked, "other"),
        ("symlink-resolving-inside", str(link_inside), linked, "linked"),
        ("subdir-ancestor-tmpdir", str(linked), linked / "sub", "linked"),
    ]
    for label, tmpdir_value, repo_arg, snapshot_name in unsafe_targets:
        for directory in (main, linked, other):
            if directory == main:
                continue
        merged = dict(env)
        merged.update({"TMPDIR": tmpdir_value, "TEMP": None, "TMP": None})
        before_main = _snapshot_tree(main)
        before_linked = _snapshot_tree(linked)
        before_other = _snapshot_tree(other)
        proc = _run_preflight(repo_arg, "--base", "HEAD", env=merged)
        assert proc.returncode == 2, (label, proc.stdout)
        assert "FAIL scratch" in proc.stdout, (label, proc.stdout)
        assert "RESULT:" not in proc.stdout and "PASS " not in proc.stdout
        assert _snapshot_tree(main) == before_main, label
        assert _snapshot_tree(linked) == before_linked, label
        assert _snapshot_tree(other) == before_other, label
        assert not list(tmp_path.rglob(".sdlc-preflight-*")), label


def test_hooks_suppression_default_linked_and_missing_hooks_dir(tmp_path: Path) -> None:
    tmp, env = _safe_env_dirs(tmp_path)
    repo = _repo_at(tmp_path / "hooks", "repo")
    base = _commit_file(repo, "f.txt", "base\n", "base")
    marker = tmp_path / "post-index-change-marker"
    hook = repo / ".git" / "hooks" / "post-index-change"
    hook.parent.mkdir(parents=True, exist_ok=True)
    hook.write_text(f"#!/bin/sh\ntouch {marker}\n", encoding="utf-8")
    hook.chmod(0o755)
    # mtime-only worktree change causes autoRefreshIndex temp-copy stat refresh;
    # verify an unguarded native command with a temp copy would execute the hook.
    new_time = time.time() + 5
    os.utime(repo / "f.txt", (new_time, new_time))
    control_dir = tmp_path / "hook-control"
    control_dir.mkdir()
    control_index = _copy_index_for_oracle(repo, control_dir)
    control_env = _controlled_git_env(control_index, control_dir, control_dir, control_dir)
    control = subprocess.run(
        [
            "git", "-C", str(repo), "-c", "attr.tree=", "-c", "diff.autoRefreshIndex=true",
            "--no-replace-objects", "--no-lazy-fetch", "diff", "--no-color", "--name-only", base,
        ],
        env=control_env, capture_output=True, text=True, check=False, timeout=20,
    )
    assert control.returncode == 0, control.stderr
    assert marker.exists(), "unguarded control should trigger post-index-change hook on temp copy"
    marker.unlink()
    shutil.rmtree(control_dir, ignore_errors=True)
    before = _snapshot_tree(repo)
    before_index = _index_state(repo / ".git" / "index")
    wt = _run_preflight(repo, "--base", base, env=env)
    idx = _run_preflight(repo, "--index", "--base", base, env=env)
    assert wt.returncode == 0, wt.stdout
    assert idx.returncode == 0, idx.stdout
    assert not marker.exists()
    assert _snapshot_tree(repo) == before
    assert _index_state(repo / ".git" / "index") == before_index
    assert _run_git(repo, "fsck", "--cache", "--no-dangling").returncode == 0
    _assert_clean_worktree_files(tmp)

    # Hooks directory absent/empty must remain supported with no hook execution.
    shutil.rmtree(repo / ".git" / "hooks")
    before_absent = _snapshot_tree(repo)
    proc_absent = _run_preflight(repo, "--base", base, env=env)
    assert proc_absent.returncode == 0, proc_absent.stdout
    assert not marker.exists()
    assert _snapshot_tree(repo) == before_absent

    # Linked worktree common hooks and indexes remain isolated/unchanged.
    main = _repo_at(tmp_path / "hookmain", "main")
    _commit_file(main, "f.txt", "base\n", "base")
    linked = tmp_path / "hooklinked"
    _git_ok(main, "worktree", "add", "-q", str(linked), "-b", "hook-branch")
    common_marker = tmp_path / "linked-hook-marker"
    common_hook = main / ".git" / "hooks" / "post-index-change"
    common_hook.parent.mkdir(parents=True, exist_ok=True)
    common_hook.write_text(f"#!/bin/sh\ntouch {common_marker}\n", encoding="utf-8")
    common_hook.chmod(0o755)
    _write(linked, "f.txt", "linked change\n")
    before_main = _snapshot_tree(main)
    before_linked = _snapshot_tree(linked)
    linked_idx = _run_preflight(linked, "--index", "--base", "HEAD", env=env)
    assert linked_idx.returncode == 0, linked_idx.stdout
    assert not common_marker.exists()
    assert _snapshot_tree(main) == before_main
    assert _snapshot_tree(linked) == before_linked
    assert _run_git(main, "fsck", "--cache", "--no-dangling").returncode == 0
    _assert_clean_worktree_files(tmp)


def test_temp_copy_partial_layout_and_cleanup_failures(tmp_path: Path, monkeypatch) -> None:
    tmp, env = _safe_env_dirs(tmp_path)
    repo = _repo_at(tmp_path / "failrepo", "repo")
    _commit_file(repo, "a.txt", "clean\n", "base")
    for name, value in env.items():
        monkeypatch.setenv(name, value)

    for args in ([], ["--index"]):
        module = _load_preflight_module()

        def fail_copy(src, dest):
            raise OSError("simulated copy failure")

        monkeypatch.setattr(module, "_copy_index_file", fail_copy)
        before = _snapshot_tree(repo)
        entries_before = set(os.listdir(tmp))
        rc, out, _err = _run_main(module, ["--repo", str(repo), *args])
        assert rc == 2, (args, out)
        assert "FAIL isolation" in out
        assert "no fallback" in out
        assert "RESULT: PASS" not in out and "PASS " not in out
        assert _snapshot_tree(repo) == before
        assert set(os.listdir(tmp)) == entries_before
        assert not list(tmp.rglob(".sdlc-preflight-*"))

    # Partial scratch setup failure cleans only partial scratch outside target.
    module = _load_preflight_module()

    def fail_layout(root):
        os.mkdir(os.path.join(root, "home"), 0o700)
        raise OSError("simulated layout failure")

    monkeypatch.setattr(module, "_create_scratch_layout", fail_layout)
    before = _snapshot_tree(repo)
    entries_before = set(os.listdir(tmp))
    rc, out, _err = _run_main(module, ["--repo", str(repo)])
    assert rc == 2
    assert "FAIL scratch" in out
    assert "layout failure" in out or "setup failed" in out
    assert _snapshot_tree(repo) == before
    assert set(os.listdir(tmp)) == entries_before
    assert not list(tmp.rglob(".sdlc-preflight-*"))

    # Cleanup failure makes an otherwise passing invocation deterministically FAIL.
    module = _load_preflight_module()
    original_remove = module._remove_tree

    def failing_cleanup(root):
        err = original_remove(root)
        return err or "simulated cleanup failure"

    monkeypatch.setattr(module, "_remove_tree", failing_cleanup)
    before = _snapshot_tree(repo)
    entries_before = set(os.listdir(tmp))
    rc, out, _err = _run_main(module, ["--repo", str(repo)])
    assert rc == 1, out
    assert "FAIL cleanup: simulated cleanup failure" in out
    assert "RESULT: FAIL" in out
    assert "RESULT: PASS" not in out
    assert _snapshot_tree(repo) == before
    assert set(os.listdir(tmp)) == entries_before
    assert not list(tmp.rglob(".sdlc-preflight-*"))


def test_split_index_refusal_no_mutation_and_commit_range_compatibility(tmp_path: Path) -> None:
    tmp, env = _safe_env_dirs(tmp_path)
    repo = _repo_at(tmp_path / "split", "repo")
    _write(repo, "a.txt", "a\n")
    base = _commit(repo, "base")
    _write(repo, "a.txt", "b\n")
    head = _commit(repo, "head")

    # core.splitIndex=true before a shared index exists: refuse without creating one.
    _git_ok(repo, "config", "--local", "core.splitIndex", "true")
    before = _snapshot_tree(repo)
    for args in ([], ["--index"]):
        proc = _run_preflight(repo, *args, env=env)
        assert proc.returncode == 2, (args, proc.stdout)
        assert "FAIL state" in proc.stdout
        assert "split" in proc.stdout.lower()
        assert "shared-index" in proc.stdout.lower() or "splitindex" in proc.stdout.lower()
        assert "RESULT:" not in proc.stdout and "PASS " not in proc.stdout
        assert _snapshot_tree(repo) == before
        assert not list((repo / ".git").glob("sharedindex.*"))
        assert not list(tmp.rglob(".sdlc-preflight-*"))

    # Existing split index (config unset/false) is refused without sharedindex mutation.
    _git_ok(repo, "config", "--local", "--unset", "core.splitIndex")
    _git_ok(repo, "update-index", "--split-index")
    assert list((repo / ".git").glob("sharedindex.*"))
    before_split = _snapshot_tree(repo)
    for args in ([], ["--index"]):
        proc = _run_preflight(repo, *args, env=env)
        assert proc.returncode == 2, (args, proc.stdout)
        assert "split" in proc.stdout.lower() or "shared-index" in proc.stdout.lower()
        assert _snapshot_tree(repo) == before_split
    _git_ok(repo, "config", "--local", "core.splitIndex", "false")
    before_false = _snapshot_tree(repo)
    false_proc = _run_preflight(repo, "--index", env=env)
    assert false_proc.returncode == 2
    assert "split" in false_proc.stdout.lower()
    assert _snapshot_tree(repo) == before_false

    # Ordinary commit/range and artifact/object checks remain supported under isolated index.
    before_commit = _snapshot_tree(repo)
    commit_ok = _run_preflight(repo, "--base", base, "--head", head, "--write-set", "a.txt", env=env)
    assert commit_ok.returncode == 0, commit_ok.stdout
    assert "PASS write-set" in commit_ok.stdout and "PASS diff-check" in commit_ok.stdout
    object_ok = _run_preflight(
        repo, "--base", base, "--head", head,
        "--object", "HEAD", "--artifact", f"{head}:a.txt",
        env=env,
    )
    assert object_ok.returncode == 0, object_ok.stdout
    assert "PASS objects" in object_ok.stdout and "PASS artifacts" in object_ok.stdout
    assert _snapshot_tree(repo) == before_commit
    fsck = _run_git(repo, "fsck", "--cache", "--no-dangling")
    assert fsck.returncode == 0, fsck.stderr
    _assert_clean_worktree_files(tmp)


def test_explicit_revision_pre_git_colon_and_isolated_composite_normal_and_linked_split(tmp_path: Path) -> None:
    tmp, env = _safe_env_dirs(tmp_path)
    repo = _repo_at(tmp_path / "revsplit", "repo")
    _write(repo, "a.txt", "a\n")
    base = _commit(repo, "base")
    _write(repo, "a.txt", "b\n")
    head = _commit(repo, "head")
    _git_ok(repo, "update-index", "--split-index")
    assert list((repo / ".git").glob("sharedindex.*"))

    colon_cases = [
        ["--base", base, "--head", head, "--object", ":x"],
        ["--base", base, "--head", head, "--object", ":0:x"],
        ["--base", base, "--head", head, "--object", ":missing"],
        ["--base", base, "--head", head, "--object", ":x^{commit}"],
        ["--base", ":x", "--head", head],
        ["--base", base, "--head", ":x"],
        ["--base", base, "--head", head, "--artifact", ":x:docs/a.txt"],
    ]
    for args in colon_cases:
        before = _snapshot_tree(repo)
        proc = _run_preflight(repo, *args, env=env)
        assert proc.returncode == 1, (args, proc.stdout)
        assert "invalid revision argument" in proc.stdout
        assert "rejected before Git" in proc.stdout or "index-dependent" in proc.stdout
        assert "Traceback" not in proc.stdout + proc.stderr
        assert _snapshot_tree(repo) == before
        assert not list(tmp.rglob(".sdlc-preflight-*"))

    composite_forms = [
        "^:x", "^:missing", "^:x^{commit}", "HEAD..:x", "HEAD...:x",
        "HEAD..:missing", "HEAD..:x^{commit}", "@..:x", "HEAD:x..:x",
    ]
    for form in composite_forms:
        before = _snapshot_tree(repo)
        proc = _run_preflight(repo, "--base", base, "--head", head, "--object", form, env=env)
        assert proc.returncode == 1, (form, proc.stdout)
        assert "FAIL objects" in proc.stdout
        assert "Traceback" not in proc.stdout + proc.stderr
        assert _snapshot_tree(repo) == before

    for form in composite_forms:
        before = _snapshot_tree(repo)
        base_proc = _run_preflight(repo, "--base", form, "--head", head, env=env)
        assert base_proc.returncode == 1, (form, base_proc.stdout)
        assert "FAIL protected-paths" in base_proc.stdout and "FAIL diff-check" in base_proc.stdout
        assert "Traceback" not in base_proc.stdout + base_proc.stderr
        assert _snapshot_tree(repo) == before
        head_proc = _run_preflight(repo, "--base", base, "--head", form, env=env)
        assert head_proc.returncode == 1, (form, head_proc.stdout)
        assert "FAIL protected-paths" in head_proc.stdout and "FAIL diff-check" in head_proc.stdout
        assert "Traceback" not in head_proc.stdout + head_proc.stderr
        assert _snapshot_tree(repo) == before

    # Ordinary positive controls under isolated index in split-index repository.
    _git_ok(repo, "tag", "-a", "-m", "tag", "v1", head)
    tree_oid = _git_ok(repo, "rev-parse", f"{head}^{{tree}}")
    blob_oid = _git_ok(repo, "rev-parse", f"{head}:a.txt")
    short_commit = _git_ok(repo, "rev-parse", "--short=12", head)
    short_tree = _git_ok(repo, "rev-parse", "--short=12", tree_oid)
    short_blob = _git_ok(repo, "rev-parse", "--short=12", blob_oid)
    before_pos = _snapshot_tree(repo)
    positives = [
        ("HEAD",),
        ("HEAD^{commit}",),
        ("HEAD^{tree}",),
        ("HEAD:a.txt",),
        (head,),
        (tree_oid,),
        (blob_oid,),
        (short_commit,),
        (short_tree,),
        (short_blob,),
        ("v1",),
        ("v1^{commit}",),
    ]
    args = ["--base", base, "--head", head, "--write-set", "a.txt", "--artifact", f"{head}:a.txt={blob_oid}"]
    for spec in positives:
        args.extend(["--object", spec[0]])
    pos = _run_preflight(repo, *args, env=env)
    assert pos.returncode == 0, pos.stdout
    assert "PASS objects" in pos.stdout and "PASS artifacts" in pos.stdout
    assert "PASS write-set" in pos.stdout and "PASS diff-check" in pos.stdout
    tag_range = _run_preflight(repo, "--base", base, "--head", "v1", "--write-set", "a.txt", env=env)
    assert tag_range.returncode == 0, tag_range.stdout
    assert _snapshot_tree(repo) == before_pos
    fsck = _run_git(repo, "fsck", "--cache", "--no-dangling")
    assert fsck.returncode == 0, fsck.stderr
    _assert_clean_worktree_files(tmp)

    # Linked split-index fixture refusal plus safe commit-mode controls.
    main = _repo_at(tmp_path / "lsplitmain", "main")
    _write(main, "a.txt", "a\n")
    mbase = _commit(main, "base")
    _write(main, "a.txt", "b\n")
    mhead = _commit(main, "head")
    linked = tmp_path / "lsplitlinked"
    _git_ok(main, "worktree", "add", "-q", str(linked), "-b", "split-linked")
    _git_ok(linked, "update-index", "--split-index")
    before_main = _snapshot_tree(main)
    before_linked = _snapshot_tree(linked)
    for args in ([], ["--index"]):
        proc = _run_preflight(linked, *args, env=env)
        assert proc.returncode == 2, (args, proc.stdout)
        assert "split" in proc.stdout.lower() or "shared-index" in proc.stdout.lower()
        assert _snapshot_tree(main) == before_main
        assert _snapshot_tree(linked) == before_linked
    commit_linked = _run_preflight(linked, "--base", mbase, "--head", mhead, "--write-set", "a.txt", env=env)
    assert commit_linked.returncode == 0, commit_linked.stdout
    assert _snapshot_tree(main) == before_main
    assert _snapshot_tree(linked) == before_linked
    linked_colon = _run_preflight(linked, "--base", mbase, "--head", mhead, "--object", ":x", env=env)
    assert linked_colon.returncode == 1
    assert "invalid revision argument" in linked_colon.stdout
    assert _snapshot_tree(main) == before_main
    assert _snapshot_tree(linked) == before_linked
    for form in composite_forms:
        linked_obj = _run_preflight(linked, "--base", mbase, "--head", mhead, "--object", form, env=env)
        assert linked_obj.returncode == 1, (form, linked_obj.stdout)
        assert "FAIL objects" in linked_obj.stdout
        assert "Traceback" not in linked_obj.stdout + linked_obj.stderr
        assert _snapshot_tree(main) == before_main
        assert _snapshot_tree(linked) == before_linked
        linked_base = _run_preflight(linked, "--base", form, "--head", mhead, env=env)
        assert linked_base.returncode == 1, (form, linked_base.stdout)
        assert "FAIL protected-paths" in linked_base.stdout
        assert _snapshot_tree(main) == before_main
        assert _snapshot_tree(linked) == before_linked
        linked_head = _run_preflight(linked, "--base", mbase, "--head", form, env=env)
        assert linked_head.returncode == 1, (form, linked_head.stdout)
        assert "FAIL protected-paths" in linked_head.stdout
        assert _snapshot_tree(main) == before_main
        assert _snapshot_tree(linked) == before_linked
    assert _run_git(main, "fsck", "--cache", "--no-dangling").returncode == 0
    _assert_clean_worktree_files(tmp)


def test_unmerged_index_boundary_and_explicit_checks(tmp_path: Path) -> None:
    tmp, env = _safe_env_dirs(tmp_path)
    repo = _repo_at(tmp_path / "unmerged", "repo")
    _write(repo, "f.txt", "base\n")
    base = _commit(repo, "base")
    _git_ok(repo, "checkout", "-q", "-b", "side")
    _write(repo, "f.txt", "side\n")
    _commit(repo, "side")
    _git_ok(repo, "checkout", "-q", "-")
    _write(repo, "f.txt", "main\n")
    head_main = _commit(repo, "main")
    merge = _run_git(repo, "merge", "side")
    assert merge.returncode != 0
    unmerged_native = _run_git(repo, "ls-files", "-u")
    assert "f.txt" in unmerged_native.stdout

    before = _snapshot_tree(repo)
    proc = _run_preflight(
        repo, "--index", "--base", base,
        "--write-set", "f.txt", "--required-path", "f.txt",
        "--report-dir", "reports", "--report-name", "x.md",
        "--object", "HEAD", "--artifact", f"{head_main}:f.txt",
        env=env,
    )
    assert proc.returncode == 1, proc.stdout
    assert "RESULT: FAIL" in proc.stdout
    assert "unmerged Git index entries are unsupported" in proc.stdout
    assert "paths: f.txt" in proc.stdout
    for name in ("write-set", "protected-paths", "diff-check", "required-paths", "report-names"):
        assert f"FAIL {name}" in proc.stdout, name
    assert "PASS objects" in proc.stdout
    assert "PASS artifacts" in proc.stdout
    assert _snapshot_tree(repo) == before
    _assert_clean_worktree_files(tmp)

    wt = _run_preflight(repo, "--base", base, "--write-set", "f.txt", env=env)
    assert wt.returncode == 1
    assert "FAIL diff-check" in wt.stdout
    assert "leftover conflict marker" in wt.stdout
    assert "mode=worktree" in wt.stdout
    commit_mode = _run_preflight(repo, "--base", base, "--head", "HEAD", "--write-set", "f.txt", env=env)
    assert commit_mode.returncode == 0, commit_mode.stdout
    assert "PASS write-set" in commit_mode.stdout


def test_intent_to_add_native_classification(tmp_path: Path) -> None:
    tmp, env = _safe_env_dirs(tmp_path)
    repo = _repo_at(tmp_path / "ita", "repo")
    base = _commit_file(repo, "base.txt", "base\n", "base")
    _write(repo, "new.txt", "new\n")
    _write(repo, "reports/new.md", "new report\n")
    _git_ok(repo, "add", "-N", "new.txt", "reports/new.md")
    native_stage = _run_git(repo, "ls-files", "--stage", "-z")
    assert "new.txt" in native_stage.stdout
    native_cached = _run_git(repo, "diff", "--cached", "--name-only", "--no-renames", base)
    assert native_cached.returncode == 0
    # Index entry query sees intent-to-add path; diff-based checks follow native staged-diff semantics.
    idx_req = _run_preflight(repo, "--index", "--base", base, "--required-path", "new.txt", "--write-set", "base.txt", env=env)
    assert idx_req.returncode == 0, idx_req.stdout
    assert "PASS required-paths" in idx_req.stdout
    assert "PASS write-set" in idx_req.stdout
    if "new.txt" in native_cached.stdout:
        assert "FAIL write-set" in idx_req.stdout
    else:
        assert "new.txt" not in idx_req.stdout
    idx_report = _run_preflight(repo, "--index", "--base", base, "--report-dir", "reports", "--report-name", "new.md", env=env)
    native_report_entries = _run_git(repo, "--literal-pathspecs", "ls-files", "--stage", "-z", "--", "reports")
    assert "reports/new.md" in native_report_entries.stdout
    assert idx_report.returncode == 1
    assert "collision" in idx_report.stdout


def test_partial_clone_promisor_fail_closed_no_transport_or_object_writes(tmp_path: Path) -> None:
    tmp, env = _safe_env_dirs(tmp_path)
    src = _repo_at(tmp_path / "partialsrc", "src")
    _write(src, "a.txt", "hello\n")
    _commit(src, "initial")
    remote = tmp_path / "partialremote.git"
    clone_bare = _run_git(tmp_path, "clone", "-q", "--bare", str(src), str(remote))
    assert clone_bare.returncode == 0, clone_bare.stderr
    _git_ok(remote, "config", "uploadpack.allowFilter", "true")
    _git_ok(remote, "config", "uploadpack.allowAnySHA1InWant", "true")
    partial = tmp_path / "partial"
    clone_filtered = subprocess.run(
        ["git", "clone", "-q", "--no-checkout", "--filter=blob:none", f"file://{remote}", str(partial)],
        env=_make_env(env), capture_output=True, text=True, check=False, timeout=60,
    )
    assert clone_filtered.returncode == 0, clone_filtered.stderr
    config_text = _git_ok(partial, "config", "--local", "--list")
    assert "remote.origin.promisor=true" in config_text
    assert "partialclonefilter=blob:none" in config_text
    assert list((partial / ".git" / "objects" / "pack").glob("*.promisor"))
    marker = tmp_path / "transport-marker"
    wrapper = tmp_path / "transport-wrapper.sh"
    wrapper.write_text(f"#!/bin/sh\ntouch {marker}\nexit 1\n", encoding="utf-8")
    wrapper.chmod(0o755)
    _git_ok(partial, "config", "--local", "remote.origin.url", str(wrapper))
    before = _snapshot_tree(partial)
    for args in ([], ["--index"], ["--base", "HEAD", "--head", "HEAD"]):
        proc = _run_preflight(partial, *args, env=env)
        assert proc.returncode == 2, (args, proc.stdout)
        assert "FAIL state" in proc.stdout
        lowered = proc.stdout.lower()
        assert "promisor" in lowered or "partial-clone" in lowered or "partialclone" in lowered
        assert "RESULT:" not in proc.stdout and "PASS " not in proc.stdout
        assert not marker.exists()
        assert _snapshot_tree(partial) == before
    _assert_clean_worktree_files(tmp)

    # Edge promisor configuration in format-0 repo also fails closed without mutation.
    edge = _repo_at(tmp_path / "partialedge", "edge")
    _commit_file(edge, "a.txt", "a\n", "base")
    _git_ok(edge, "config", "--local", "remote.origin.promisor", "true")
    before_edge = _snapshot_tree(edge)
    edge_proc = _run_preflight(edge, env=env)
    assert edge_proc.returncode == 2
    assert "promisor" in edge_proc.stdout.lower()
    assert not marker.exists()
    assert _snapshot_tree(edge) == before_edge


def test_gitlink_ignore_neutrality_unpopulated_worktree_and_report_exclusion(tmp_path: Path) -> None:
    tmp, env = _safe_env_dirs(tmp_path)
    subsrc = _repo_at(tmp_path / "subsrc", "src")
    _write(subsrc, "s.txt", "s1\n")
    s1 = _commit(subsrc, "s1")
    _write(subsrc, "s.txt", "s2\n")
    s2 = _commit(subsrc, "s2")

    repo = _repo_at(tmp_path / "super", "super")
    _write(repo, "base.txt", "base\n")
    _commit(repo, "base")
    _write(repo, ".gitmodules", "[submodule \"sub\"]\n\tpath = sub\n\turl = ../subsrc\n")
    _git_ok(repo, "add", ".gitmodules")
    _git_ok(repo, "update-index", "--add", "--cacheinfo", f"160000,{s1},sub")
    _git_ok(repo, "update-index", "--add", "--cacheinfo", f"160000,{s2},reports/gitlink")
    h1 = _commit_staged(repo, "add gitlink")
    _git_ok(repo, "update-index", "--cacheinfo", f"160000,{s2},sub")
    _write(repo, "base.txt", "changed\n")
    _git_ok(repo, "add", "base.txt")
    h2 = _commit_staged(repo, "change gitlink")

    native = _run_git(repo, "diff", "--name-only", "-z", "--no-renames", "--ignore-submodules=none", h1, h2)
    assert native.returncode == 0
    assert "sub" in native.stdout.split("\0")

    commit_gitlink = _run_preflight(repo, "--base", h1, "--head", h2, "--write-set", "base.txt", env=env)
    assert commit_gitlink.returncode == 1, commit_gitlink.stdout
    assert "path outside write-set: sub" in commit_gitlink.stdout
    protected_gitlink = _run_preflight(repo, "--base", h1, "--head", h2, "--protected-path", "sub", env=env)
    assert protected_gitlink.returncode == 1
    assert "protected path changed: sub" in protected_gitlink.stdout

    index_gitlink = _run_preflight(repo, "--index", "--base", h1, "--write-set", "base.txt", env=env)
    assert index_gitlink.returncode == 1
    assert "path outside write-set: sub" in index_gitlink.stdout

    report_gitlink = _run_preflight(repo, "--base", h1, "--head", h2, "--report-dir", "reports", "--report-name", "gitlink", env=env)
    assert report_gitlink.returncode == 0, report_gitlink.stdout
    idx_report_gitlink = _run_preflight(repo, "--index", "--base", h2, "--report-dir", "reports", "--report-name", "gitlink", env=env)
    assert idx_report_gitlink.returncode == 0, idx_report_gitlink.stdout

    # Local submodule ignore overrides fail closed without mutation.
    _git_ok(repo, "config", "--local", "diff.ignoreSubmodules", "all")
    before = _snapshot_tree(repo)
    proc_ignore = _run_preflight(repo, "--base", h1, "--head", h2, env=env)
    assert proc_ignore.returncode == 2
    assert "diff.ignoresubmodules" in proc_ignore.stdout.lower()
    assert _snapshot_tree(repo) == before
    _git_ok(repo, "config", "--local", "--unset", "diff.ignoreSubmodules")
    _git_ok(repo, "config", "--local", "submodule.sub.ignore", "all")
    before = _snapshot_tree(repo)
    proc_sub_ignore = _run_preflight(repo, "--base", h1, "--head", h2, env=env)
    assert proc_sub_ignore.returncode == 2
    assert "submodule.sub.ignore" in proc_sub_ignore.stdout.lower()
    assert _snapshot_tree(repo) == before
    _git_ok(repo, "config", "--local", "--unset", "submodule.sub.ignore")

    # Unpopulated gitlink worktree mode supported with native path oracle.
    unpop = _repo_at(tmp_path / "unpop", "unpop")
    _write(unpop, "base.txt", "base\n")
    _commit(unpop, "base")
    _git_ok(unpop, "update-index", "--add", "--cacheinfo", f"160000,{s1},sub")
    u1 = _commit_staged(unpop, "add gitlink")
    _git_ok(unpop, "update-index", "--cacheinfo", f"160000,{s2},sub")
    _write(unpop, "base.txt", "changed\n")
    _git_ok(unpop, "add", "base.txt")
    _commit_staged(unpop, "change gitlink")
    oracle_scratch = tmp_path / "unpop-oracle"
    oracle_scratch.mkdir()
    temp_index = _copy_index_for_oracle(unpop, oracle_scratch)
    oracle_env = _controlled_git_env(temp_index, tmp, tmp, tmp)
    native_wt = subprocess.run(
        ["git", "-C", str(unpop), "-c", "attr.tree=", "-c", "diff.autoRefreshIndex=true",
         "-c", "core.hooksPath=/dev/null", "--no-replace-objects", "--no-lazy-fetch",
         "diff", "--no-color", "--no-ext-diff", "--no-textconv", "--no-renames",
         "--ignore-submodules=none", "--name-only", "-z", u1],
        env=oracle_env, capture_output=True, text=True, check=False, timeout=20,
    )
    assert native_wt.returncode == 0, native_wt.stderr
    native_wt_paths = set(p for p in native_wt.stdout.split("\0") if p)
    assert "sub" in native_wt_paths and "base.txt" in native_wt_paths
    before_unpop = _snapshot_tree(unpop)
    wt_gitlink = _run_preflight(unpop, "--base", u1, "--write-set", "base.txt", env=env)
    assert wt_gitlink.returncode == 1, wt_gitlink.stdout
    assert "path outside write-set: sub" in wt_gitlink.stdout
    assert _snapshot_tree(unpop) == before_unpop
    _assert_clean_worktree_files(tmp)


def test_populated_submodule_worktree_fail_closed_and_commit_index_safety(tmp_path: Path) -> None:
    tmp, env = _safe_env_dirs(tmp_path)
    subsrc = _repo_at(tmp_path / "pop-src", "subsrc")
    _write(subsrc, ".gitattributes", "s.txt filter=evil\n")
    _write(subsrc, "s.txt", "first\n")
    s1 = _commit(subsrc, "sub1")
    _write(subsrc, "s.txt", "second\n")
    s2 = _commit(subsrc, "sub2")

    super_repo = _repo_at(tmp_path / "pop-super", "super")
    _write(super_repo, "base.txt", "base\n")
    _commit(super_repo, "base")
    add = _run_git(super_repo, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(subsrc), "sub")
    assert add.returncode == 0, add.stderr or add.stdout
    _write(super_repo, "base.txt", "after submodule\n")
    _git_ok(super_repo, "add", "base.txt")
    c1 = _commit_staged(super_repo, "with submodule")
    _git_ok(super_repo, "update-index", "--cacheinfo", f"160000,{s1},sub")
    _write(super_repo, "base.txt", "changed\n")
    _git_ok(super_repo, "add", "base.txt")
    c2 = _commit_staged(super_repo, "change gitlink")
    assert c1 != c2

    filter_marker = tmp_path / "submodule-filter-marker"
    hook_marker = tmp_path / "submodule-hook-marker"
    filter_script = tmp_path / "sub-filter.sh"
    filter_script.write_text(f"#!/bin/sh\ntouch {filter_marker}\ncat\n", encoding="utf-8")
    filter_script.chmod(0o755)
    cfg = _run_git(super_repo / "sub", "config", "filter.evil.clean", str(filter_script))
    assert cfg.returncode == 0, cfg.stderr
    hook = super_repo / ".git" / "modules" / "sub" / "hooks" / "post-index-change"
    hook.parent.mkdir(parents=True, exist_ok=True)
    hook.write_text(f"#!/bin/sh\ntouch {hook_marker}\n", encoding="utf-8")
    hook.chmod(0o755)
    sub_index = super_repo / ".git" / "modules" / "sub" / "index"
    assert sub_index.is_file()
    # Dirty/mtime submodule worktree to maximize chance of recursive recursion if not refused.
    os.utime(super_repo / "sub" / "s.txt", (time.time() + 10, time.time() + 10))

    before = _snapshot_tree(super_repo)
    sub_index_before = _index_state(sub_index)
    wt = _run_preflight(super_repo, "--base", c1, env=env)
    assert wt.returncode == 2, wt.stdout
    assert "populated submodule worktree state is unsupported" in wt.stdout
    assert "use commit/range mode" in wt.stdout
    assert "RESULT:" not in wt.stdout and "PASS " not in wt.stdout
    assert not filter_marker.exists() and not hook_marker.exists()
    assert _snapshot_tree(super_repo) == before
    assert _index_state(sub_index) == sub_index_before
    _assert_clean_worktree_files(tmp)

    commit_ok = _run_preflight(super_repo, "--base", c1, "--head", c2, "--write-set", "base.txt", env=env)
    assert commit_ok.returncode == 1, commit_ok.stdout
    assert "path outside write-set: sub" in commit_ok.stdout
    assert not filter_marker.exists() and not hook_marker.exists()
    assert _snapshot_tree(super_repo) == before
    assert _index_state(sub_index) == sub_index_before

    index_ok = _run_preflight(super_repo, "--index", "--base", c1, "--write-set", "base.txt", env=env)
    assert index_ok.returncode == 1, index_ok.stdout
    assert "path outside write-set: sub" in index_ok.stdout
    assert not filter_marker.exists() and not hook_marker.exists()
    assert _snapshot_tree(super_repo) == before
    assert _index_state(sub_index) == sub_index_before
    _assert_clean_worktree_files(tmp)


def _native_worktree_check(repo: Path, base: str, oracle_dir: Path) -> subprocess.CompletedProcess[str]:
    temp_index = _copy_index_for_oracle(repo, oracle_dir)
    env = _controlled_git_env(temp_index, oracle_dir, oracle_dir, oracle_dir)
    return subprocess.run(
        [
            "git", "-C", str(repo),
            "-c", "core.hooksPath=/dev/null",
            "-c", "attr.tree=",
            "-c", "diff.autoRefreshIndex=true",
            "--no-replace-objects", "--no-lazy-fetch",
            "diff", "--no-color", "--no-ext-diff", "--no-textconv", "--no-renames",
            "--ignore-submodules=none", "--check", base,
        ],
        env=env, capture_output=True, text=True, check=False, timeout=10,
    )


def test_eu14_untracked_gitattributes_native_ignored_and_helper_results(tmp_path: Path) -> None:
    assert os.getuid() != 0 and os.geteuid() != 0, (
        "BLOCKED: root/capability bypass invalidates mandatory mode-000 EU-14 oracle"
    )
    variants = ["none", "regular", "unreadable", "symlink-valid", "symlink-loop", "directory"]
    for variant in variants:
        base_dir = tmp_path / variant
        repo = _repo_at(base_dir, "repo")
        base = _commit_file(repo, "f.txt", "clean\n", "base")
        attr = repo / ".gitattributes"
        if variant == "regular":
            attr.write_text("* -whitespace\n", encoding="utf-8")
        elif variant == "unreadable":
            attr.write_text("* -whitespace\n", encoding="utf-8")
            os.chmod(attr, 0o000)
        elif variant == "symlink-valid":
            (repo / "rules.txt").write_text("* -whitespace\n", encoding="utf-8")
            attr.symlink_to("rules.txt")
        elif variant == "symlink-loop":
            attr.symlink_to(".gitattributes")
        elif variant == "directory":
            attr.mkdir()
        oracle_dir = base_dir / "oracle"
        oracle_dir.mkdir(parents=True, exist_ok=True)
        safe_tmp, safe_env = _safe_env_dirs(base_dir)
        merged = dict(safe_env)
        try:
            if variant == "unreadable":
                with pytest.raises(PermissionError):
                    attr.read_text(encoding="utf-8")
            _write(repo, "f.txt", "bad \n")
            native_defect = _native_worktree_check(repo, base, oracle_dir)
            if variant == "regular":
                assert native_defect.returncode == 0, native_defect.stdout + native_defect.stderr
            else:
                assert native_defect.returncode == 2, (variant, native_defect.stdout, native_defect.stderr)
                assert "trailing whitespace" in native_defect.stdout
            if variant in ("unreadable", "symlink-valid", "symlink-loop"):
                assert "warning" in native_defect.stderr.lower(), native_defect.stderr
            before = _snapshot_tree(repo)
            index_before = _index_state(repo / ".git" / "index")
            helper_defect = _run_preflight(repo, "--base", base, env=merged)
            assert _snapshot_tree(repo) == before, variant
            assert _index_state(repo / ".git" / "index") == index_before, variant
            expected_rc = 0 if native_defect.returncode == 0 else 1
            assert helper_defect.returncode == expected_rc, (variant, helper_defect.stdout, native_defect.stdout)
            if expected_rc == 0:
                assert "PASS diff-check" in helper_defect.stdout
            else:
                assert "FAIL diff-check" in helper_defect.stdout
            assert "mode=worktree" in helper_defect.stdout
            _assert_no_ansi(helper_defect.stdout)
            assert not list(safe_tmp.rglob(".sdlc-preflight-*"))

            _write(repo, "f.txt", "clean\n")
            native_clean = _native_worktree_check(repo, base, oracle_dir)
            assert native_clean.returncode == 0, (variant, native_clean.stdout, native_clean.stderr)
            before_clean = _snapshot_tree(repo)
            helper_clean = _run_preflight(repo, "--base", base, env=merged)
            assert _snapshot_tree(repo) == before_clean, variant
            assert helper_clean.returncode == 0, (variant, helper_clean.stdout)
            assert "PASS diff-check" in helper_clean.stdout
            assert not list(safe_tmp.rglob(".sdlc-preflight-*"))
        finally:
            if variant == "unreadable":
                os.chmod(attr, 0o600)


def test_eu14_untracked_fifo_gitattributes_bounded_native_oracle(tmp_path: Path) -> None:
    safe_tmp, env = _safe_env_dirs(tmp_path)
    repo = _repo_at(tmp_path / "fifoattr", "repo")
    base = _commit_file(repo, "f.txt", "clean\n", "base")
    _write(repo, "f.txt", "bad \n")
    fifo = repo / ".gitattributes"
    os.mkfifo(fifo)
    oracle_dir = tmp_path / "fifo-oracle"
    oracle_dir.mkdir()
    temp_index = _copy_index_for_oracle(repo, oracle_dir)
    oracle_env = _controlled_git_env(temp_index, oracle_dir, oracle_dir, oracle_dir)
    before = _snapshot_tree(repo)
    timed_out = False
    elapsed = 0.0
    try:
        start = time.monotonic()
        try:
            subprocess.run(
                [
                    "git", "-C", str(repo),
                    "-c", "core.hooksPath=/dev/null",
                    "-c", "attr.tree=",
                    "-c", "diff.autoRefreshIndex=true",
                    "--no-replace-objects", "--no-lazy-fetch",
                    "diff", "--no-color", "--no-ext-diff", "--no-textconv", "--no-renames",
                    "--ignore-submodules=none", "--name-only", base,
                ],
                env=oracle_env, capture_output=True, text=True, check=False, timeout=2.5,
            )
        except subprocess.TimeoutExpired:
            timed_out = True
        elapsed = time.monotonic() - start
        after = _snapshot_tree(repo)
        # Outside-guarantee oracle: native Git stalls within the bounded harness timeout;
        # this is not product FIFO support/detection/timeout.
        assert timed_out, "expected native Git to stall on untracked FIFO .gitattributes"
        assert elapsed < 5.0, elapsed
        assert after == before
        st = os.lstat(fifo)
        assert stat.S_ISFIFO(st.st_mode)
        assert not list(safe_tmp.rglob(".sdlc-preflight-*"))
    finally:
        if os.path.lexists(fifo):
            fifo.unlink()
        shutil.rmtree(oracle_dir, ignore_errors=True)


def test_eu15_readable_include_rejected_and_blocking_special_include_bounded_oracle(tmp_path: Path) -> None:
    safe_tmp, env = _safe_env_dirs(tmp_path)
    repo = _repo_at(tmp_path / "incl", "repo")
    _commit_file(repo, "a.txt", "a\n", "base")
    include_file = tmp_path / "include-target.gitconfig"
    include_file.write_text("[safe]\n\tkey = value\n", encoding="utf-8")
    _git_ok(repo, "config", "--local", "include.path", str(include_file))
    bootstrap_env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    bootstrap_env.update(
        {
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_ATTR_NOSYSTEM": "1",
            "GIT_NO_LAZY_FETCH": "1",
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "HOME": "/dev/null",
            "XDG_CONFIG_HOME": "/dev/null",
            "GIT_INDEX_FILE": "/dev/null/index",
            "TMPDIR": "/dev/null",
            "TEMP": "/dev/null",
            "TMP": "/dev/null",
        }
    )
    oracle_cmd = [
        "git", "-C", str(repo),
        "-c", "core.hooksPath=/dev/null",
        "--no-replace-objects", "--no-lazy-fetch",
        "config", "--local", "--no-includes", "--null", "--list",
    ]
    before_native = _snapshot_tree(repo)
    native = subprocess.run(oracle_cmd, env=bootstrap_env, capture_output=True, text=True, check=False, timeout=10)
    assert native.returncode == 0, native.stderr
    assert "include.path" in native.stdout
    assert _snapshot_tree(repo) == before_native

    before = _snapshot_tree(repo)
    helper = _run_preflight(repo, env=env)
    assert helper.returncode == 2
    assert "FAIL config" in helper.stdout
    assert "include.path" in helper.stdout
    assert "RESULT:" not in helper.stdout and "PASS " not in helper.stdout
    assert _snapshot_tree(repo) == before
    assert not list(safe_tmp.rglob(".sdlc-preflight-*"))

    # Replace readable include target with a FIFO: blocking special include target
    # is outside the guaranteed deterministic rejection path (EU-15 bounded oracle).
    include_file.unlink()
    os.mkfifo(include_file)
    before_fifo = _snapshot_tree(repo)
    timed_out = False
    elapsed = 0.0
    try:
        start = time.monotonic()
        try:
            subprocess.run(oracle_cmd, env=bootstrap_env, capture_output=True, text=True, check=False, timeout=2.5)
        except subprocess.TimeoutExpired:
            timed_out = True
        elapsed = time.monotonic() - start
        after_fifo = _snapshot_tree(repo)
        assert timed_out, "expected native Git raw config read to stall on FIFO include target"
        assert elapsed < 5.0, elapsed
        assert after_fifo == before_fifo
        assert stat.S_ISFIFO(os.lstat(include_file).st_mode)
        assert not list(safe_tmp.rglob(".sdlc-preflight-*"))
    finally:
        if os.path.lexists(include_file):
            include_file.unlink()


def test_unrelated_repository_and_runtime_json_preserved(tmp_path: Path) -> None:
    tmp, env = _safe_env_dirs(tmp_path)
    repo = _repo_at(tmp_path / "target", "repo")
    runtime = _write(repo, "config/settings.json", '{"untouched": true}\n')
    _write(repo, "allowed.txt", "allowed\n")
    base = _commit(repo, "base")
    unrelated = _repo_at(tmp_path / "unrelated2", "unrelated")
    _commit_file(unrelated, "u.txt", "u\n", "u")
    runtime_before = runtime.read_bytes()
    before_target = _snapshot_tree(repo)
    before_unrelated = _snapshot_tree(unrelated)
    for args in ([], ["--index"], ["--base", base, "--head", base]):
        proc = _run_preflight(repo, *args, env=env)
        assert proc.returncode == 0, (args, proc.stdout + proc.stderr)
        assert "PASS protected-paths" in proc.stdout
    assert _snapshot_tree(repo) == before_target
    assert _snapshot_tree(unrelated) == before_unrelated
    assert runtime.read_bytes() == runtime_before
    _assert_clean_worktree_files(tmp)


def test_disposable_linked_worktree_compatibility_zero_writes(tmp_path: Path) -> None:
    safe_tmp, env = _safe_env_dirs(tmp_path)
    main = _repo_at(tmp_path, "main")
    _write(main, "AGENTS.md", "Example project\n")
    _write(main, "config/settings.json", "{}\n")
    _commit(main, "base")
    repo = tmp_path / "linked"
    _git_ok(main, "worktree", "add", "--detach", str(repo), "HEAD")
    assert _git_ok(repo, "rev-parse", "--is-inside-work-tree") == "true"
    git_dir = Path(_git_ok(repo, "rev-parse", "--absolute-git-dir"))
    common_dir = Path(_git_ok(repo, "rev-parse", "--path-format=absolute", "--git-common-dir"))
    index_paths = []
    for candidate in (git_dir / "index", common_dir / "index"):
        if candidate.is_file() and candidate not in index_paths:
            index_paths.append(candidate)
    runtime_files = [repo / "config/settings.json"]
    runtime_before = {str(p): p.read_bytes() for p in runtime_files}
    index_before = {
        str(p): (os.lstat(p).st_mtime_ns, p.read_bytes())
        for p in index_paths
    }
    dir_meta_before = (
        os.lstat(git_dir).st_mtime_ns,
        sorted(os.listdir(git_dir)),
        os.lstat(common_dir).st_mtime_ns,
        sorted(os.listdir(common_dir)),
    )
    proc = _run_preflight(
        repo, "--base", "HEAD", "--head", "HEAD",
        "--required-path", "AGENTS.md",
        env=env,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "mode=commit" in proc.stdout
    assert "RESULT: PASS" in proc.stdout
    _assert_no_ansi(proc.stdout)
    index_after = {
        str(p): (os.lstat(p).st_mtime_ns, p.read_bytes())
        for p in index_paths
    }
    dir_meta_after = (
        os.lstat(git_dir).st_mtime_ns,
        sorted(os.listdir(git_dir)),
        os.lstat(common_dir).st_mtime_ns,
        sorted(os.listdir(common_dir)),
    )
    assert index_after == index_before
    assert dir_meta_after == dir_meta_before
    for path in runtime_files:
        assert path.read_bytes() == runtime_before[str(path)]
    assert not list(safe_tmp.rglob(".sdlc-preflight-*"))


def test_commit_range_attribute_overrides_and_core_whitespace_neutralization(tmp_path: Path) -> None:
    tmp, env = _safe_env_dirs(tmp_path)
    repo = _repo_at(tmp_path / "commitoverride", "repo")
    base = _commit_file(repo, "x.txt", "clean\n", "base")
    _write(repo, ".gitattributes", "x.txt -whitespace\n")
    _write(repo, "x.txt", "bad \n")
    h_suppress = _commit(repo, "head suppress")
    # Alternate commit with opposite attribute rule.
    alt_attr = tmp_path / "altattr-defect"
    alt_attr.write_text("x.txt whitespace\n", encoding="utf-8")
    alt_blob = _git_ok(repo, "hash-object", "-w", str(alt_attr))
    alt_tree = subprocess.run(
        ["git", "-C", str(repo), "mktree"],
        input=f"100644 blob {alt_blob}\t.gitattributes\n",
        text=True, capture_output=True, check=True,
    ).stdout.strip()
    alt_defect = subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=T", "-c", "user.email=t@e.invalid",
         "commit-tree", alt_tree, "-m", "alt defect"],
        text=True, capture_output=True, check=True,
    ).stdout.strip()
    _git_ok(repo, "config", "--local", "attr.tree", alt_defect)
    _write(repo, ".gitattributes", "x.txt whitespace\n")  # worktree leak attempt
    override_env = dict(env)
    override_env.update(
        {
            "GIT_ATTR_SOURCE": alt_defect,
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "attr.tree",
            "GIT_CONFIG_VALUE_0": alt_defect,
        }
    )
    empty_source_env = dict(env)
    empty_source_env["GIT_ATTR_SOURCE"] = ""
    for merged in (env, override_env, empty_source_env):
        ok = _run_preflight(repo, "--base", base, "--head", h_suppress, env=merged)
        assert ok.returncode == 0, ok.stdout
        assert "PASS diff-check" in ok.stdout
        assert alt_defect[:12] not in ok.stdout
    # Global/system config attr.tree control (local attr.tree unset).
    _git_ok(repo, "config", "--local", "--unset", "attr.tree")
    ov_home = tmp_path / "commit-ov-home"
    ov_xdg = tmp_path / "commit-ov-xdg"
    ov_home.mkdir(exist_ok=True)
    (ov_xdg / "git").mkdir(parents=True, exist_ok=True)
    global_body = f"[attr]\n\ttree = {alt_defect}\n"
    (ov_home / ".gitconfig").write_text(global_body, encoding="utf-8")
    (ov_xdg / "git" / "config").write_text(global_body, encoding="utf-8")
    ov_system = tmp_path / "commit-ov-system.gitconfig"
    ov_system.write_text(global_body, encoding="utf-8")
    global_env = dict(env)
    global_env.update(
        {
            "HOME": str(ov_home),
            "XDG_CONFIG_HOME": str(ov_xdg),
            "GIT_CONFIG_GLOBAL": str(ov_system),
            "GIT_CONFIG_SYSTEM": str(ov_system),
            "GIT_ATTR_SOURCE": alt_defect,
        }
    )
    ok_global = _run_preflight(repo, "--base", base, "--head", h_suppress, env=global_env)
    assert ok_global.returncode == 0, ok_global.stdout
    assert "PASS diff-check" in ok_global.stdout
    assert alt_defect[:12] not in ok_global.stdout

    _write(repo, ".gitattributes", "x.txt whitespace\n")
    h_defect = _commit(repo, "head defect")
    alt_attr2 = tmp_path / "altattr-suppress"
    alt_attr2.write_text("x.txt -whitespace\n", encoding="utf-8")
    alt_blob2 = _git_ok(repo, "hash-object", "-w", str(alt_attr2))
    alt_tree2 = subprocess.run(
        ["git", "-C", str(repo), "mktree"],
        input=f"100644 blob {alt_blob2}\t.gitattributes\n",
        text=True, capture_output=True, check=True,
    ).stdout.strip()
    alt_suppress = subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=T", "-c", "user.email=t@e.invalid",
         "commit-tree", alt_tree2, "-m", "alt suppress"],
        text=True, capture_output=True, check=True,
    ).stdout.strip()
    _git_ok(repo, "config", "--local", "attr.tree", alt_suppress)
    _write(repo, ".gitattributes", "x.txt -whitespace\n")  # worktree leak attempt
    override_env2 = dict(env)
    override_env2.update(
        {
            "GIT_ATTR_SOURCE": alt_suppress,
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "attr.tree",
            "GIT_CONFIG_VALUE_0": alt_suppress,
        }
    )
    empty_source_env2 = dict(env)
    empty_source_env2["GIT_ATTR_SOURCE"] = ""
    for merged in (env, override_env2, empty_source_env2):
        fail = _run_preflight(repo, "--base", base, "--head", h_defect, env=merged)
        assert fail.returncode == 1, fail.stdout
        assert "FAIL diff-check" in fail.stdout
        assert "trailing whitespace" in fail.stdout
        assert alt_suppress[:12] not in fail.stdout
    _git_ok(repo, "config", "--local", "--unset", "attr.tree")
    global_body2 = f"[attr]\n\ttree = {alt_suppress}\n"
    (ov_home / ".gitconfig").write_text(global_body2, encoding="utf-8")
    (ov_xdg / "git" / "config").write_text(global_body2, encoding="utf-8")
    ov_system.write_text(global_body2, encoding="utf-8")
    global_env2 = dict(global_env)
    global_env2["GIT_ATTR_SOURCE"] = alt_suppress
    fail_global = _run_preflight(repo, "--base", base, "--head", h_defect, env=global_env2)
    assert fail_global.returncode == 1, fail_global.stdout
    assert "FAIL diff-check" in fail_global.stdout
    assert "trailing whitespace" in fail_global.stdout
    assert alt_suppress[:12] not in fail_global.stdout

    # Local core.whitespace=-trailing-space cannot suppress target default rules.
    repo2 = _repo_at(tmp_path / "wwcfg", "repo2")
    base2 = _commit_file(repo2, "x.txt", "clean\n", "base2")
    _git_ok(repo2, "config", "--local", "core.whitespace", "-trailing-space")
    _write(repo2, "x.txt", "bad \n")
    fail2 = _run_preflight(repo2, "--base", base2, env=env)
    assert fail2.returncode == 1
    assert "FAIL diff-check" in fail2.stdout
    assert "trailing whitespace" in fail2.stdout


def test_worktree_indexed_gitattributes_unusable_fail_closed_no_fallback(tmp_path: Path) -> None:
    assert os.getuid() != 0 and os.geteuid() != 0, (
        "BLOCKED: root bypass invalidates unreadable regular .gitattributes oracle"
    )
    tmp, env = _safe_env_dirs(tmp_path)

    # Missing disk .gitattributes while index has suppressing attrs: must FAIL, not PASS via fallback.
    repo = _repo_at(tmp_path / "missingattr", "repo")
    _write(repo, ".gitattributes", "f.txt -whitespace\n")
    base = _commit_file(repo, "f.txt", "clean\n", "base")
    _commit(repo, "attrs")
    _write(repo, "f.txt", "bad \n")
    (repo / ".gitattributes").unlink()
    before = _snapshot_tree(repo)
    missing = _run_preflight(repo, "--base", base, env=env)
    assert missing.returncode == 1, missing.stdout
    assert "FAIL diff-check" in missing.stdout and "FAIL protected-paths" in missing.stdout
    assert "indexed .gitattributes" in missing.stdout
    assert ".gitattributes: absent from working tree" in missing.stdout
    assert "PASS diff-check" not in missing.stdout
    assert _snapshot_tree(repo) == before

    # Disk symlink to readable regular file while indexed entry is regular.
    repo2 = _repo_at(tmp_path / "symlinkattr", "repo2")
    _write(repo2, ".gitattributes", "f.txt -whitespace\n")
    base2 = _commit_file(repo2, "f.txt", "clean\n", "base")
    _commit(repo2, "attrs")
    (repo2 / ".gitattributes").unlink()
    (repo2 / "rules.txt").write_text("f.txt -whitespace\n", encoding="utf-8")
    (repo2 / ".gitattributes").symlink_to("rules.txt")
    _write(repo2, "f.txt", "bad \n")
    before2 = _snapshot_tree(repo2)
    symlink = _run_preflight(repo2, "--base", base2, env=env)
    assert symlink.returncode == 1
    assert "FAIL diff-check" in symlink.stdout
    assert "indexed .gitattributes" in symlink.stdout and "symlink" in symlink.stdout
    assert "PASS diff-check" not in symlink.stdout
    assert _snapshot_tree(repo2) == before2

    # Indexed symlink entry itself is refused (index and worktree checks).
    repo3 = _repo_at(tmp_path / "indexedsymlink", "repo3")
    (repo3 / "rules.txt").write_text("f.txt -whitespace\n", encoding="utf-8")
    (repo3 / ".gitattributes").symlink_to("rules.txt")
    base3 = _commit(repo3, "symlink attrs")
    _write(repo3, "f.txt", "bad \n")
    _git_ok(repo3, "add", "f.txt")
    idx_symlink = _run_preflight(repo3, "--index", "--base", base3, env=env)
    assert idx_symlink.returncode == 1, idx_symlink.stdout
    assert "FAIL diff-check" in idx_symlink.stdout
    assert "indexed .gitattributes" in idx_symlink.stdout
    wt_symlink = _run_preflight(repo3, "--base", base3, env=env)
    assert wt_symlink.returncode == 1
    assert "FAIL diff-check" in wt_symlink.stdout
    assert "indexed .gitattributes" in wt_symlink.stdout

    # Unreadable regular indexed .gitattributes on disk.
    repo4 = _repo_at(tmp_path / "unreadableattr", "repo4")
    _write(repo4, ".gitattributes", "f.txt -whitespace\n")
    base4 = _commit_file(repo4, "f.txt", "clean\n", "base")
    _commit(repo4, "attrs")
    attr4 = repo4 / ".gitattributes"
    os.chmod(attr4, 0o000)
    _write(repo4, "f.txt", "bad \n")
    try:
        with pytest.raises(PermissionError):
            attr4.read_text(encoding="utf-8")
        unreadable = _run_preflight(repo4, "--base", base4, env=env)
        assert unreadable.returncode == 1
        assert "FAIL diff-check" in unreadable.stdout
        assert ".gitattributes: unreadable" in unreadable.stdout
        assert "PASS diff-check" not in unreadable.stdout
    finally:
        os.chmod(attr4, 0o600)

    # Directory replacing indexed .gitattributes is non-regular.
    repo5 = _repo_at(tmp_path / "dirattr", "repo5")
    _write(repo5, ".gitattributes", "f.txt -whitespace\n")
    base5 = _commit_file(repo5, "f.txt", "clean\n", "base")
    _commit(repo5, "attrs")
    (repo5 / ".gitattributes").unlink()
    (repo5 / ".gitattributes").mkdir()
    _write(repo5, "f.txt", "bad \n")
    directory = _run_preflight(repo5, "--base", base5, env=env)
    assert directory.returncode == 1
    assert "FAIL diff-check" in directory.stdout
    assert ".gitattributes: not a regular file" in directory.stdout


def test_revision_syntax_rejections_and_ambiguous_ref(tmp_path: Path) -> None:
    tmp, env = _safe_env_dirs(tmp_path)
    repo = _repo_at(tmp_path / "revsyntax", "repo")
    base = _commit_file(repo, "a.txt", "a\n", "base")
    _write(repo, "a.txt", "b\n")
    head = _commit(repo, "head")
    before = _snapshot_tree(repo)
    invalid_cases = [
        ["--base", base, "--head", head, "--object", ""],
        ["--base", base, "--head", head, "--object=-x"],
        ["--base", base, "--head", head, "--object", "HEAD HEAD"],
        ["--base", "", "--head", head],
        ["--base", base, "--head", ""],
    ]
    for args in invalid_cases:
        proc = _run_preflight(repo, *args, env=env)
        assert proc.returncode == 1, (args, proc.stdout)
        assert "invalid revision argument" in proc.stdout
        assert "Traceback" not in proc.stdout + proc.stderr
        assert _snapshot_tree(repo) == before

    # Ambiguous ref/tag name must fail deterministic resolution, not pick a fallback.
    _git_ok(repo, "branch", "amb", head)
    _git_ok(repo, "tag", "amb", head)
    before_amb = _snapshot_tree(repo)
    ambiguous = _run_preflight(repo, "--base", base, "--head", head, "--object", "amb", env=env)
    assert ambiguous.returncode == 1, ambiguous.stdout
    assert "FAIL objects" in ambiguous.stdout
    assert "Traceback" not in ambiguous.stdout + ambiguous.stderr
    assert _snapshot_tree(repo) == before_amb


def test_in_process_colon_precheck_no_git_and_all_invocations_guarded(tmp_path: Path, monkeypatch) -> None:
    tmp, env = _safe_env_dirs(tmp_path)
    repo = _repo_at(tmp_path / "guard", "repo")
    base = _commit_file(repo, "a.txt", "a\n", "base")
    _write(repo, "a.txt", "b\n")
    head = _commit(repo, "head")
    for name, value in env.items():
        monkeypatch.setenv(name, value)

    for args, needle in (
        (["--base", base, "--head", head, "--object", ":x"], ":x"),
        (["--base", ":x", "--head", head], ":x"),
        (["--base", base, "--head", ":x"], ":x"),
        (["--base", base, "--head", head, "--artifact", ":x:a.txt"], ":x"),
    ):
        module = _load_preflight_module()
        original = module._subprocess_git
        calls: list[list[str]] = []

        def recording(argv, *, env, cwd):
            calls.append(list(argv))
            return original(argv, env=env, cwd=cwd)

        monkeypatch.setattr(module, "_subprocess_git", recording)
        rc, out, _err = _run_main(module, ["--repo", str(repo), *args])
        assert rc == 1, (args, out)
        # The colon-containing user input must never be passed to a Git command.
        assert all(needle not in " ".join(argv) for argv in calls), (args, calls)
        assert "rejected before Git" in out or "FAIL objects" in out or "FAIL artifacts" in out
        assert not list(tmp.rglob(".sdlc-preflight-*"))

    for mode_args, expect_temp_copy in (([], True), (["--index"], True), (["--base", base, "--head", head], False)):
        module = _load_preflight_module()
        original_git = module._subprocess_git
        original_remove = module._remove_tree
        git_records: list[tuple[list[str], dict[str, str]]] = []
        scratch_records: list[dict[str, object]] = []

        def recording_git(argv, *, env, cwd):
            git_records.append((list(argv), dict(env)))
            return original_git(argv, env=env, cwd=cwd)

        def inspecting_remove(root):
            root_path = Path(root)
            if root_path.is_dir():
                hooks = root_path / "hooks"
                isolate = root_path / "isolate"
                index_dir = root_path / "index"
                empty_wt = root_path / "empty-worktree"
                scratch_records.append(
                    {
                        "root": str(root_path),
                        "outside_target": not any(
                            str(root_path) == str(p) or str(root_path).startswith(str(p) + os.sep)
                            for p in (repo, repo / ".git")
                        ),
                        "mode": stat.S_IMODE(os.stat(root_path).st_mode),
                        "hooks_empty": hooks.is_dir() and not list(hooks.iterdir()),
                        "isolate_empty": isolate.is_dir() and not list(isolate.iterdir()),
                        "unavailable_absent": not (isolate / "unavailable").exists(),
                        "empty_worktree_empty": empty_wt.is_dir() and not list(empty_wt.iterdir()),
                        "global_config_size": (root_path / "global.gitconfig").stat().st_size,
                        "index_files": sorted(p.name for p in index_dir.iterdir()) if index_dir.is_dir() else [],
                        "recursive_files": sorted(
                            str(p.relative_to(root_path)) for p in root_path.rglob("*") if p.is_file()
                        ),
                    }
                )
            return original_remove(root)

        monkeypatch.setattr(module, "_subprocess_git", recording_git)
        monkeypatch.setattr(module, "_remove_tree", inspecting_remove)
        before = _snapshot_tree(repo)
        rc, out, _err = _run_main(module, ["--repo", str(repo), *mode_args])
        assert rc == 0, (mode_args, out)
        assert _snapshot_tree(repo) == before
        assert scratch_records, mode_args
        for record in scratch_records:
            assert record["outside_target"] is True
            assert record["mode"] == 0o700
            assert record["hooks_empty"] is True
            assert record["isolate_empty"] is True
            assert record["unavailable_absent"] is True
            assert record["empty_worktree_empty"] is True
            assert record["global_config_size"] == 0
            if expect_temp_copy:
                assert any(name.startswith("index-") for name in record["index_files"])
            else:
                assert record["index_files"] == []
        assert not list(tmp.rglob(".sdlc-preflight-*"))

        assert git_records, mode_args
        scratch_hooks_paths: set[str] = set()
        for argv, child_env in git_records:
            assert "--no-replace-objects" in argv and "--no-lazy-fetch" in argv
            assert child_env.get("GIT_NO_LAZY_FETCH") == "1"
            assert child_env.get("GIT_CONFIG_NOSYSTEM") == "1"
            assert child_env.get("GIT_ATTR_NOSYSTEM") == "1"
            assert child_env.get("GIT_INDEX_FILE")
            if "core.hooksPath=/dev/null" in argv:
                assert child_env["GIT_INDEX_FILE"] == "/dev/null/index"
                assert child_env["GIT_CONFIG_GLOBAL"] == "/dev/null"
                assert child_env["HOME"] == "/dev/null"
                assert child_env["XDG_CONFIG_HOME"] == "/dev/null"
                assert child_env["TMPDIR"] == "/dev/null"
                assert child_env["TEMP"] == "/dev/null"
                assert child_env["TMP"] == "/dev/null"
            else:
                hook_args = [a for a in argv if a.startswith("core.hooksPath=")]
                assert len(hook_args) == 1
                hooks_dir = hook_args[0].split("=", 1)[1]
                assert hooks_dir != "/dev/null"
                assert "sdlc-preflight" in hooks_dir
                assert hooks_dir.endswith("/hooks")
                scratch_hooks_paths.add(hooks_dir)
                index_file = child_env["GIT_INDEX_FILE"]
                assert "sdlc-preflight" in index_file
                assert not index_file.startswith(str(repo) + os.sep)
                if expect_temp_copy and "/isolate/unavailable/index" not in index_file:
                    assert "/index/index-" in index_file
                if not expect_temp_copy:
                    assert "/isolate/unavailable/index" in index_file
        assert scratch_hooks_paths
        assert not list(tmp.rglob(".sdlc-preflight-*"))


def test_commit_range_non_regular_gitattributes_fail_closed(tmp_path: Path) -> None:
    tmp, env = _safe_env_dirs(tmp_path)
    repo = _repo_at(tmp_path / "commitsymlink", "repo")
    base = _commit_file(repo, "f.txt", "clean\n", "base")
    (repo / "rules.txt").write_text("f.txt -whitespace\n", encoding="utf-8")
    (repo / ".gitattributes").symlink_to("rules.txt")
    _write(repo, "f.txt", "bad \n")
    _git_ok(repo, "add", "rules.txt", ".gitattributes", "f.txt")
    head = _commit_staged(repo, "symlink attrs")
    before = _snapshot_tree(repo)
    proc = _run_preflight(repo, "--base", base, "--head", head, "--write-set", "f.txt", env=env)
    assert proc.returncode == 1, proc.stdout
    assert "FAIL write-set" in proc.stdout and "FAIL protected-paths" in proc.stdout
    assert "FAIL diff-check" in proc.stdout
    assert "non-regular .gitattributes" in proc.stdout
    assert "mode 120000" in proc.stdout
    assert "PASS diff-check" not in proc.stdout
    assert _snapshot_tree(repo) == before
    _assert_clean_worktree_files(tmp)


def test_inherited_git_environment_does_not_redirect_state_or_execute_commands(tmp_path: Path) -> None:
    tmp, env = _safe_env_dirs(tmp_path)
    target = _repo_at(tmp_path / "envtarget", "target")
    base = _commit_file(target, "allowed.txt", "allowed\n", "base")
    decoy = _repo_at(tmp_path / "envdecoy", "decoy")
    decoy_head = _commit_file(decoy, "decoy.txt", "decoy\n", "decoy")
    marker = tmp_path / "external-diff-marker"
    ext_script = tmp_path / "ext-diff.sh"
    ext_script.write_text(f"#!/bin/sh\\ntouch {marker}\\nexit 1\\n", encoding="utf-8")
    ext_script.chmod(0o755)
    evil_cfg = tmp_path / "env-evil.gitconfig"
    evil_cfg.write_text(
        "[core]\\n\\twhitespace = -trailing-space\\n\\tsplitIndex = true\\n\\tfsmonitor = true\\n"
        "[attr]\\n\\ttree = " + decoy_head + "\\n",
        encoding="utf-8",
    )
    injected = dict(env)
    injected.update(
        {
            "GIT_DIR": str(decoy / ".git"),
            "GIT_WORK_TREE": str(decoy),
            "GIT_INDEX_FILE": str(decoy / ".git" / "index"),
            "GIT_OBJECT_DIRECTORY": str(decoy / ".git" / "objects"),
            "GIT_ALTERNATE_OBJECT_DIRECTORIES": str(decoy / ".git" / "objects"),
            "GIT_COMMON_DIR": str(decoy / ".git"),
            "GIT_ATTR_SOURCE": decoy_head,
            "GIT_CONFIG_GLOBAL": str(evil_cfg),
            "GIT_CONFIG_SYSTEM": str(evil_cfg),
            "GIT_CONFIG_NOSYSTEM": "0",
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "attr.tree",
            "GIT_CONFIG_VALUE_0": decoy_head,
            "GIT_EXTERNAL_DIFF": str(ext_script),
            "GIT_DIFF_OPTS": "--unified=99",
            "GIT_OPTIONAL_LOCKS": "1",
            "GIT_NO_LAZY_FETCH": "0",
            "GIT_REPLACE_REF_BASE": "refs/replace/",
            "GIT_SHALLOW_FILE": str(tmp_path / "shallow"),
            "GIT_TERMINAL_PROMPT": "1",
        }
    )
    before_target = _snapshot_tree(target)
    before_decoy = _snapshot_tree(decoy)
    wt = _run_preflight(target, "--base", base, env=injected)
    assert wt.returncode == 0, wt.stdout + wt.stderr
    assert "PASS protected-paths" in wt.stdout
    commit = _run_preflight(target, "--base", base, "--head", base, env=injected)
    assert commit.returncode == 0, commit.stdout
    assert not marker.exists()
    assert _snapshot_tree(target) == before_target
    assert _snapshot_tree(decoy) == before_decoy
    # Invalid decoy object input must fail on target state, not resolve via decoy repo.
    missing_in_target = _run_preflight(target, "--base", decoy_head, "--head", decoy_head, env=injected)
    assert missing_in_target.returncode == 1
    assert "commit not found" in missing_in_target.stdout
    assert not marker.exists()
    assert _snapshot_tree(target) == before_target
    assert _snapshot_tree(decoy) == before_decoy
    _assert_clean_worktree_files(tmp)


def test_rename_and_deletion_paths_no_renames_across_modes(tmp_path: Path) -> None:
    tmp, env = _safe_env_dirs(tmp_path)
    repo = _repo_at(tmp_path / "rename", "repo")
    _write(repo, "old.txt", "old\n")
    _write(repo, "gone.txt", "gone\n")
    _write(repo, "keep.txt", "keep\n")
    base = _commit(repo, "base")
    _git_ok(repo, "mv", "old.txt", "new.txt")
    _git_ok(repo, "rm", "-q", "gone.txt")
    head = _commit_staged(repo, "rename and delete")

    native = _run_git(repo, "diff", "--name-only", "-z", "--no-renames", base, head)
    assert native.returncode == 0
    native_paths = {p for p in native.stdout.split("\0") if p}
    assert native_paths == {"old.txt", "new.txt", "gone.txt"}

    commit_fail = _run_preflight(repo, "--base", base, "--head", head, "--write-set", "keep.txt", env=env)
    assert commit_fail.returncode == 1
    for path in ("old.txt", "new.txt", "gone.txt"):
        assert f"path outside write-set: {path}" in commit_fail.stdout
    commit_ok = _run_preflight(
        repo, "--base", base, "--head", head,
        "--write-set", "old.txt", "--write-set", "new.txt", "--write-set", "gone.txt",
        env=env,
    )
    assert commit_ok.returncode == 0, commit_ok.stdout
    assert "PASS write-set" in commit_ok.stdout
    protected = _run_preflight(repo, "--base", base, "--head", head, "--protected-path", "old.txt", env=env)
    assert protected.returncode == 1
    assert "protected path changed: old.txt" in protected.stdout

    # Index and worktree modes also expose both rename endpoints and deletions.
    index_fail = _run_preflight(repo, "--index", "--base", base, "--write-set", "keep.txt", env=env)
    assert index_fail.returncode == 1
    for path in ("old.txt", "new.txt", "gone.txt"):
        assert f"path outside write-set: {path}" in index_fail.stdout
    index_ok = _run_preflight(
        repo, "--index", "--base", base,
        "--write-set", "old.txt", "--write-set", "new.txt", "--write-set", "gone.txt",
        env=env,
    )
    assert index_ok.returncode == 0, index_ok.stdout

    oracle_dir = tmp_path / "rename-oracle"
    oracle_dir.mkdir()
    temp_index = _copy_index_for_oracle(repo, oracle_dir)
    oracle_env = _controlled_git_env(temp_index, oracle_dir, oracle_dir, oracle_dir)
    native_wt = subprocess.run(
        [
            "git", "-C", str(repo), "-c", "core.hooksPath=/dev/null",
            "-c", "attr.tree=", "-c", "diff.autoRefreshIndex=true",
            "--no-replace-objects", "--no-lazy-fetch", "diff", "--no-color",
            "--name-only", "-z", "--no-renames", base,
        ],
        env=oracle_env, capture_output=True, text=True, check=False, timeout=20,
    )
    assert native_wt.returncode == 0, native_wt.stderr
    wt_paths = {p for p in native_wt.stdout.split("\0") if p}
    assert {"old.txt", "new.txt", "gone.txt"}.issubset(wt_paths)
    wt_fail = _run_preflight(repo, "--base", base, "--write-set", "keep.txt", env=env)
    assert wt_fail.returncode == 1
    for path in ("old.txt", "new.txt", "gone.txt"):
        assert f"path outside write-set: {path}" in wt_fail.stdout
    assert _run_git(repo, "fsck", "--cache", "--no-dangling").returncode == 0
    _assert_clean_worktree_files(tmp)


def _make_attr_commit(repo: Path, workdir: Path, content: str, label: str) -> str:
    attr_file = workdir / f"attr-{label}-{time.time_ns()}.txt"
    attr_file.write_text(content, encoding="utf-8")
    blob = _git_ok(repo, "hash-object", "-w", str(attr_file))
    tree_proc = subprocess.run(
        ["git", "-C", str(repo), "mktree"],
        input=f"100644 blob {blob}\t.gitattributes\n",
        text=True, capture_output=True, check=True,
    )
    tree = tree_proc.stdout.strip()
    commit_proc = subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=T", "-c", "user.email=t@e.invalid",
         "commit-tree", tree, "-m", label],
        text=True, capture_output=True, check=True,
    )
    return commit_proc.stdout.strip()


OVERRIDE_CONTROLS = [
    "local",
    "global",
    "env-config-count",
    "git-attr-source",
    "git-attr-source-empty",
]


def _override_control_env(
    repo: Path,
    workdir: Path,
    control: str,
    override_commit: str,
    base_env: dict[str, str],
) -> dict[str, str]:
    env = dict(base_env)
    if control == "local":
        _git_ok(repo, "config", "--local", "attr.tree", override_commit)
    elif control == "global":
        fake_home = workdir / "override-home"
        fake_xdg = workdir / "override-xdg"
        fake_home.mkdir(parents=True, exist_ok=True)
        (fake_xdg / "git").mkdir(parents=True, exist_ok=True)
        content = f"[attr]\n\ttree = {override_commit}\n"
        (fake_home / ".gitconfig").write_text(content, encoding="utf-8")
        (fake_xdg / "git" / "config").write_text(content, encoding="utf-8")
        system_cfg = workdir / "override-system.gitconfig"
        system_cfg.write_text(content, encoding="utf-8")
        env.update(
            {
                "HOME": str(fake_home),
                "XDG_CONFIG_HOME": str(fake_xdg),
                "GIT_CONFIG_GLOBAL": str(system_cfg),
                "GIT_CONFIG_SYSTEM": str(system_cfg),
            }
        )
    elif control == "env-config-count":
        env.update(
            {
                "GIT_CONFIG_COUNT": "1",
                "GIT_CONFIG_KEY_0": "attr.tree",
                "GIT_CONFIG_VALUE_0": override_commit,
            }
        )
    elif control == "git-attr-source":
        env["GIT_ATTR_SOURCE"] = override_commit
    elif control == "git-attr-source-empty":
        env["GIT_ATTR_SOURCE"] = ""
    else:
        raise AssertionError(control)
    return env


def _native_index_git(
    repo: Path,
    workdir: Path,
    args: list[str],
) -> subprocess.CompletedProcess[str]:
    oracle_dir = workdir / "native-index-oracle"
    oracle_dir.mkdir(parents=True, exist_ok=True)
    empty_worktree = oracle_dir / "empty-worktree"
    if not empty_worktree.exists():
        empty_worktree.mkdir()
    temp_index = _copy_index_for_oracle(repo, oracle_dir)
    env = _controlled_git_env(str(temp_index), oracle_dir, oracle_dir, oracle_dir)
    return subprocess.run(
        [
            "git",
            "-c", "core.hooksPath=/dev/null",
            "-c", "attr.tree=",
            "--no-replace-objects",
            "--no-lazy-fetch",
            f"--git-dir={repo / '.git'}",
            f"--work-tree={empty_worktree}",
            *args,
        ],
        cwd=str(empty_worktree),
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )


def _index_debug_times(repo: Path, rels: list[str]) -> dict[str, dict[str, int]]:
    proc = _run_git(repo, "ls-files", "--debug", *rels)
    assert proc.returncode == 0, proc.stderr or proc.stdout
    records: dict[str, dict[str, int]] = {}
    current: str | None = None
    for line in proc.stdout.splitlines():
        if line and not line.startswith((" ", "\t")):
            current = line
            records[current] = {}
        elif current is not None and line.startswith("  ctime:"):
            records[current]["ctime"] = int(line.split(":", 1)[1].strip().split(":")[0])
        elif current is not None and line.startswith("  mtime:"):
            records[current]["mtime"] = int(line.split(":", 1)[1].strip().split(":")[0])
        elif current is not None and line.startswith("  size:"):
            records[current]["size"] = int(line.split(":", 1)[1].strip().split()[0])
    return records


def _make_rv01_same_second_fixture(tmp_path: Path) -> tuple[Path, str, int]:
    for attempt in range(6):
        now = time.time()
        frac = now % 1.0
        if frac > 0.05:
            time.sleep(1.06 - frac)
        second = int(time.time())
        repo = _repo_at(tmp_path / f"rv01-{attempt}", "repo")
        _write(repo, "allowed.txt", "allowed\n")
        _write(repo, "outside.txt", "v0\n")
        _write(repo, "staged.txt", "v0\n")
        _write(repo, "ws.txt", "abcd\n")
        _write(repo, "config/settings.json", '{"a":0}\n')
        _git_ok(
            repo, "add", "allowed.txt", "outside.txt", "staged.txt", "ws.txt",
            "config/settings.json",
        )
        _git_ok(repo, "commit", "-q", "-m", "base")
        base = _git_ok(repo, "rev-parse", "HEAD")
        _write(repo, "staged.txt", "v2\n")
        _git_ok(repo, "add", "staged.txt")
        _write(repo, "staged.txt", "v0\n")
        _write(repo, "outside.txt", "v1\n")
        _write(repo, "ws.txt", "abc \n")
        _write(repo, "config/settings.json", '{"a":1}\n')
        if int(time.time()) != second:
            continue
        rels = ["outside.txt", "staged.txt", "ws.txt", "config/settings.json"]
        debug_times = _index_debug_times(repo, rels)
        ok = True
        for rel in rels:
            st = os.stat(repo / rel)
            rec = debug_times.get(rel, {})
            if (
                int(st.st_mtime) != second
                or int(st.st_ctime) != second
                or rec.get("mtime") != second
                or rec.get("ctime") != second
                or rec.get("size") != st.st_size
            ):
                ok = False
                break
        if not ok:
            continue
        # Move into the next second so a freshly timestamped copied index is
        # not racily clean; old behavior deterministically misses these edits.
        while int(time.time()) <= second:
            time.sleep(0.005)
        return repo, base, second
    pytest.fail("could not establish deterministic same-size/same-second RV-01 fixture")


def test_rv01_worktree_same_size_same_second_detection_is_deterministic(tmp_path: Path) -> None:
    tmp, env = _safe_env_dirs(tmp_path)
    repo, base, second = _make_rv01_same_second_fixture(tmp_path)
    before = _snapshot_tree(repo)
    index_before = _index_state(repo / ".git" / "index")

    # Independent reproduction control: a temp index with a later mtime trusts
    # stat matching and misses these same-size/same-second content edits.
    control_dir = tmp_path / "rv01-control"
    control_dir.mkdir()
    future_index = control_dir / "future-index"
    future_index.write_bytes((repo / ".git" / "index").read_bytes())
    future_ns = (second + 100) * 1_000_000_000
    os.utime(future_index, ns=(future_ns, future_ns))
    control_env = _controlled_git_env(str(future_index), control_dir, control_dir, control_dir)
    future_diff = subprocess.run(
        [
            "git", "-C", str(repo), "-c", "core.hooksPath=/dev/null",
            "-c", "attr.tree=", "-c", "diff.autoRefreshIndex=true",
            "--no-replace-objects", "--no-lazy-fetch", "diff", "--no-color",
            "--no-ext-diff", "--no-textconv", "--no-renames",
            "--ignore-submodules=none", "--name-only", "-z", base,
        ],
        env=control_env, capture_output=True, text=True, check=False, timeout=20,
    )
    assert future_diff.returncode == 0, future_diff.stderr
    future_paths = {p for p in future_diff.stdout.split("\0") if p}
    # Old defect: staged-only path reported while real worktree changes are missed.
    assert future_paths == {"staged.txt"}, future_paths
    assert "outside.txt" not in future_paths
    assert "ws.txt" not in future_paths
    assert "config/settings.json" not in future_paths
    future_check = subprocess.run(
        [
            "git", "-C", str(repo), "-c", "core.hooksPath=/dev/null",
            "-c", "attr.tree=", "-c", "core.whitespace=", "-c", "diff.autoRefreshIndex=true",
            "--no-replace-objects", "--no-lazy-fetch", "diff", "--no-color",
            "--no-ext-diff", "--no-textconv", "--no-renames",
            "--ignore-submodules=none", "--check", base,
        ],
        env=control_env, capture_output=True, text=True, check=False, timeout=20,
    )
    assert future_check.returncode == 0
    assert _snapshot_tree(repo) == before

    # Independent native oracle with an old (racily-clean) temp index copy.
    old_index = control_dir / "old-index"
    old_index.write_bytes((repo / ".git" / "index").read_bytes())
    os.utime(old_index, ns=(1_000_000_000, 1_000_000_000))
    old_env = _controlled_git_env(str(old_index), control_dir, control_dir, control_dir)
    old_diff = subprocess.run(
        [
            "git", "-C", str(repo), "-c", "core.hooksPath=/dev/null",
            "-c", "attr.tree=", "-c", "diff.autoRefreshIndex=true",
            "--no-replace-objects", "--no-lazy-fetch", "diff", "--no-color",
            "--no-ext-diff", "--no-textconv", "--no-renames",
            "--ignore-submodules=none", "--name-only", "-z", base,
        ],
        env=old_env, capture_output=True, text=True, check=False, timeout=20,
    )
    assert old_diff.returncode == 0, old_diff.stderr
    old_paths = {p for p in old_diff.stdout.split("\0") if p}
    assert old_paths == {"outside.txt", "ws.txt", "config/settings.json"}, old_paths
    assert "staged.txt" not in old_paths

    # Helper must deterministically detect write-set, protected-path and whitespace defects.
    proc = _run_preflight(
        repo, "--base", base,
        "--protected-path", "config/*.json",
        "--write-set", "allowed.txt", "--write-set", "staged.txt",
        env=env,
    )
    assert proc.returncode == 1, proc.stdout
    assert "FAIL write-set" in proc.stdout
    assert "path outside write-set: outside.txt" in proc.stdout
    assert "FAIL protected-paths" in proc.stdout
    assert "protected path changed: config/settings.json" in proc.stdout
    assert "FAIL diff-check" in proc.stdout
    assert "ws.txt:1: trailing whitespace" in proc.stdout
    assert "RESULT: FAIL" in proc.stdout
    assert "PASS write-set" not in proc.stdout
    assert "PASS protected-paths" not in proc.stdout
    assert "PASS diff-check" not in proc.stdout
    assert "staged.txt" not in proc.stdout
    _assert_no_ansi(proc.stdout)
    assert _snapshot_tree(repo) == before
    assert _index_state(repo / ".git" / "index") == index_before
    assert _run_git(repo, "fsck", "--cache", "--no-dangling").returncode == 0
    _assert_clean_worktree_files(tmp)

    # Repeat once on unchanged state for determinism.
    proc2 = _run_preflight(
        repo, "--base", base,
        "--protected-path", "config/*.json",
        "--write-set", "allowed.txt", "--write-set", "staged.txt",
        env=env,
    )
    assert proc2.returncode == 1, proc2.stdout
    assert "path outside write-set: outside.txt" in proc2.stdout
    assert "protected path changed: config/settings.json" in proc2.stdout
    assert "ws.txt:1: trailing whitespace" in proc2.stdout
    assert "staged.txt" not in proc2.stdout
    assert _snapshot_tree(repo) == before
    assert _index_state(repo / ".git" / "index") == index_before


@pytest.mark.parametrize("control", OVERRIDE_CONTROLS)
def test_rv02_index_and_commit_path_enumeration_override_neutrality(
    tmp_path: Path, control: str
) -> None:
    tmp, env = _safe_env_dirs(tmp_path)
    repo = _repo_at(tmp_path / "pathov", "repo")
    _write(repo, ".gitattributes", "x.txt -text\n")
    _write(repo, "x.txt", b"line\n")
    _write(repo, "other.txt", "other\n")
    base = _commit(repo, "base")
    _write(repo, "x.txt", b"line\r\n")
    head = _commit(repo, "head")
    override = _make_attr_commit(repo, tmp_path, "x.txt text eol=lf\n", f"path-{control}")

    native_commit = _run_git(
        repo, "-c", "attr.tree=", "diff", "--name-only", "-z", "--no-renames",
        "--no-ext-diff", "--no-textconv", "--color=never", base, head,
    )
    assert native_commit.returncode == 0, native_commit.stderr
    assert "x.txt" in native_commit.stdout.split("\0")
    native_index = _native_index_git(
        repo, tmp_path,
        ["diff", "--cached", "--name-only", "-z", "--no-ext-diff", "--no-textconv",
         "--no-renames", "--ignore-submodules=none", "--no-color", base],
    )
    assert native_index.returncode == 0, native_index.stderr
    assert "x.txt" in native_index.stdout.split("\0")

    merged = _override_control_env(repo, tmp_path, control, override, env)
    index_before = _index_state(repo / ".git" / "index")
    commit_fail = _run_preflight(
        repo, "--base", base, "--head", head, "--write-set", "other.txt", env=merged
    )
    assert commit_fail.returncode == 1, commit_fail.stdout
    assert "path outside write-set: x.txt" in commit_fail.stdout
    assert override[:12] not in commit_fail.stdout
    assert _index_state(repo / ".git" / "index") == index_before
    index_fail = _run_preflight(
        repo, "--index", "--base", base, "--write-set", "other.txt", env=merged
    )
    assert index_fail.returncode == 1, index_fail.stdout
    assert "path outside write-set: x.txt" in index_fail.stdout
    assert override[:12] not in index_fail.stdout
    assert _index_state(repo / ".git" / "index") == index_before

    # Clean target state in both index and commit modes under the same override controls.
    _git_ok(repo, "reset", "-q", "--hard", base)
    clean_env = _override_control_env(repo, tmp_path, control, override, env)
    native_clean_commit = _run_git(
        repo, "-c", "attr.tree=", "diff", "--name-only", "-z", "--no-renames", base, base
    )
    assert native_clean_commit.returncode == 0
    assert native_clean_commit.stdout == ""
    native_clean_index = _native_index_git(
        repo, tmp_path,
        ["diff", "--cached", "--name-only", "-z", "--no-ext-diff", "--no-textconv",
         "--no-renames", "--ignore-submodules=none", "--no-color", base],
    )
    assert native_clean_index.returncode == 0 and native_clean_index.stdout == ""
    index_clean_before = _index_state(repo / ".git" / "index")
    commit_clean = _run_preflight(
        repo, "--base", base, "--head", base, "--write-set", "other.txt", env=clean_env
    )
    assert commit_clean.returncode == 0, commit_clean.stdout
    assert "PASS write-set" in commit_clean.stdout
    index_clean = _run_preflight(
        repo, "--index", "--base", base, "--write-set", "other.txt", env=clean_env
    )
    assert index_clean.returncode == 0, index_clean.stdout
    assert "PASS write-set" in index_clean.stdout
    assert "x.txt" not in index_clean.stdout
    assert override[:12] not in commit_clean.stdout + index_clean.stdout
    assert _index_state(repo / ".git" / "index") == index_clean_before


@pytest.mark.parametrize("control", OVERRIDE_CONTROLS)
def test_rv02_index_whitespace_override_neutrality_both_directions(
    tmp_path: Path, control: str
) -> None:
    tmp, env = _safe_env_dirs(tmp_path)
    repo = _repo_at(tmp_path / "wsov", "repo")
    base = _commit_file(repo, "x.txt", "clean\n", "base")
    override_suppress = _make_attr_commit(
        repo, tmp_path, "x.txt -whitespace\n", f"ws-suppress-{control}"
    )
    override_defect = _make_attr_commit(
        repo, tmp_path, "x.txt whitespace\n", f"ws-defect-{control}"
    )

    # Direction 1: target staged attributes declare whitespace defect; override would suppress it.
    _write(repo, ".gitattributes", "x.txt whitespace\n")
    _write(repo, "x.txt", "bad \n")
    _git_ok(repo, "add", ".gitattributes", "x.txt")
    native_fail = _native_index_git(
        repo, tmp_path,
        ["diff", "--cached", "--check", "--no-ext-diff", "--no-textconv",
         "--no-renames", "--ignore-submodules=none", "--no-color", base],
    )
    assert native_fail.returncode == 2, native_fail.stdout + native_fail.stderr
    assert "trailing whitespace" in native_fail.stdout
    merged = _override_control_env(repo, tmp_path, control, override_suppress, env)
    index_before = _index_state(repo / ".git" / "index")
    helper_fail = _run_preflight(repo, "--index", "--base", base, env=merged)
    assert helper_fail.returncode == 1, helper_fail.stdout
    assert "FAIL diff-check" in helper_fail.stdout
    assert "trailing whitespace" in helper_fail.stdout
    assert override_suppress[:12] not in helper_fail.stdout
    assert _index_state(repo / ".git" / "index") == index_before

    # Direction 2: target staged attributes suppress whitespace; override would report a defect.
    _git_ok(repo, "reset", "-q", "--hard", base)
    _write(repo, ".gitattributes", "x.txt -whitespace\n")
    _write(repo, "x.txt", "bad \n")
    _git_ok(repo, "add", ".gitattributes", "x.txt")
    native_clean = _native_index_git(
        repo, tmp_path,
        ["diff", "--cached", "--check", "--no-ext-diff", "--no-textconv",
         "--no-renames", "--ignore-submodules=none", "--no-color", base],
    )
    assert native_clean.returncode == 0, native_clean.stdout + native_clean.stderr
    merged2 = _override_control_env(repo, tmp_path, control, override_defect, env)
    index_before2 = _index_state(repo / ".git" / "index")
    helper_clean = _run_preflight(repo, "--index", "--base", base, env=merged2)
    assert helper_clean.returncode == 0, helper_clean.stdout
    assert "PASS diff-check" in helper_clean.stdout
    assert override_defect[:12] not in helper_clean.stdout
    assert _index_state(repo / ".git" / "index") == index_before2


def test_rv02_index_literal_magic_and_wildcard_report_dirs_native_expectations(
    tmp_path: Path,
) -> None:
    tmp, env = _safe_env_dirs(tmp_path)
    repo = _repo_at(tmp_path / "idxmagic", "repo")
    _commit_file(repo, "base.txt", "base\n", "base")
    _write(repo, ":(exclude)reports/a.md", "a\n")
    _write(repo, "(exclude)reports/b.md", "b\n")
    _write(repo, "reports[1]/c.md", "c\n")
    _write(repo, "reports*/star.md", "star\n")
    _write(repo, "reports/normal.md", "normal\n")
    add_proc = _run_git(
        repo, "--literal-pathspecs", "add", ":(exclude)reports", "(exclude)reports",
        "reports[1]", "reports*", "reports",
    )
    assert add_proc.returncode == 0, add_proc.stderr or add_proc.stdout
    head = _commit_staged(repo, "literal report dirs")

    expected_literal = {
        ":(exclude)reports": ":(exclude)reports/a.md",
        "(exclude)reports": "(exclude)reports/b.md",
        "reports[1]": "reports[1]/c.md",
        "reports*": "reports*/star.md",
        "reports": "reports/normal.md",
    }
    for report_dir, expected_path in expected_literal.items():
        native = _run_git(
            repo, "--literal-pathspecs", "ls-files", "--stage", "-z", "--", report_dir
        )
        assert native.returncode == 0, native.stderr
        assert expected_path in native.stdout
        for other_path in set(expected_literal.values()) - {expected_path}:
            assert other_path not in native.stdout

    cases = [
        (":(exclude)reports", "a.md", 1),
        (":(exclude)reports", "b.md", 0),
        (":(exclude)reports", "normal.md", 0),
        ("(exclude)reports", "b.md", 1),
        ("(exclude)reports", "a.md", 0),
        ("reports[1]", "c.md", 1),
        ("reports[1]", "normal.md", 0),
        ("reports*", "star.md", 1),
        ("reports*", "normal.md", 0),
        ("reports", "normal.md", 1),
    ]
    for report_dir, name, expected_rc in cases:
        proc = _run_preflight(
            repo, "--index", "--base", head,
            "--report-dir", report_dir, "--report-name", name,
            env=env,
        )
        assert proc.returncode == expected_rc, (report_dir, name, proc.stdout)
        if expected_rc == 1:
            assert "FAIL report-names" in proc.stdout and "collision" in proc.stdout
        else:
            assert "PASS report-names" in proc.stdout
        assert "Git index temporary index copy directory" in proc.stdout
        _assert_clean_worktree_files(tmp)


def test_rv02_linked_worktree_common_modules_populated_submodule_detection(
    tmp_path: Path,
) -> None:
    tmp, env = _safe_env_dirs(tmp_path)
    subsrc = _repo_at(tmp_path / "linked-subsrc", "subsrc")
    _write(subsrc, "s.txt", "sub1\n")
    s1 = _commit(subsrc, "sub1")
    _write(subsrc, "s.txt", "sub2\n")
    s2 = _commit(subsrc, "sub2")

    main = _repo_at(tmp_path / "linked-super", "main")
    _write(main, "base.txt", "base\n")
    _commit(main, "base")
    add = _run_git(
        main, "-c", "protocol.file.allow=always", "submodule", "add", "-q",
        str(subsrc), "sub",
    )
    assert add.returncode == 0, add.stderr or add.stdout
    _write(main, "base.txt", "after submodule\n")
    _git_ok(main, "add", "base.txt")
    c1 = _commit_staged(main, "with submodule")
    _git_ok(main, "update-index", "--cacheinfo", f"160000,{s1},sub")
    _write(main, "base.txt", "changed\n")
    _git_ok(main, "add", "base.txt")
    c2 = _commit_staged(main, "change gitlink")
    assert c1 != c2

    filter_marker = tmp_path / "linked-sub-filter-marker"
    hook_marker = tmp_path / "linked-sub-hook-marker"
    filter_script = tmp_path / "linked-sub-filter.sh"
    filter_script.write_text(f"#!/bin/sh\ntouch {filter_marker}\ncat\n", encoding="utf-8")
    filter_script.chmod(0o755)
    cfg = _run_git(main / "sub", "config", "filter.evil.clean", str(filter_script))
    assert cfg.returncode == 0, cfg.stderr
    hook = main / ".git" / "modules" / "sub" / "hooks" / "post-index-change"
    hook.parent.mkdir(parents=True, exist_ok=True)
    hook.write_text(f"#!/bin/sh\ntouch {hook_marker}\n", encoding="utf-8")
    hook.chmod(0o755)
    sub_index = main / ".git" / "modules" / "sub" / "index"
    assert sub_index.is_file()

    linked = tmp_path / "linked-wt-sub"
    wt_add = _run_git(main, "worktree", "add", "-q", str(linked), "-b", "linked-sub-branch")
    assert wt_add.returncode == 0, wt_add.stderr or wt_add.stdout
    assert (main / ".git" / "modules").is_dir()

    before_main = _snapshot_tree(main)
    before_linked = _snapshot_tree(linked)
    sub_index_before = _index_state(sub_index)
    wt_proc = _run_preflight(linked, "--base", c1, env=env)
    assert wt_proc.returncode == 2, wt_proc.stdout
    assert "populated submodule worktree state is unsupported" in wt_proc.stdout
    assert "common modules directory" in wt_proc.stdout
    assert "RESULT:" not in wt_proc.stdout and "PASS " not in wt_proc.stdout
    assert not filter_marker.exists() and not hook_marker.exists()
    assert _snapshot_tree(main) == before_main
    assert _snapshot_tree(linked) == before_linked
    assert _index_state(sub_index) == sub_index_before
    _assert_clean_worktree_files(tmp)

    # Commit mode on the linked worktree remains available and reports changed gitlink.
    commit_proc = _run_preflight(
        linked, "--base", c1, "--head", c2, "--write-set", "base.txt", env=env
    )
    assert commit_proc.returncode == 1, commit_proc.stdout
    assert "path outside write-set: sub" in commit_proc.stdout
    assert not filter_marker.exists() and not hook_marker.exists()
    assert _snapshot_tree(main) == before_main
    assert _snapshot_tree(linked) == before_linked
    assert _index_state(sub_index) == sub_index_before
    _assert_clean_worktree_files(tmp)


def test_rv01_temp_index_timestamp_setup_failure_fails_closed(
    tmp_path: Path, monkeypatch
) -> None:
    tmp, env = _safe_env_dirs(tmp_path)
    repo = _repo_at(tmp_path / "rv01fail", "repo")
    _commit_file(repo, "a.txt", "clean\n", "base")
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    module = _load_preflight_module()
    original_utime = module.os.utime

    def failing_utime(path, *args, **kwargs):
        if str(path).split(os.sep)[-1].startswith("index-"):
            raise OSError("simulated racy-timestamp setup failure")
        return original_utime(path, *args, **kwargs)

    monkeypatch.setattr(module.os, "utime", failing_utime)
    before = _snapshot_tree(repo)
    entries_before = set(os.listdir(tmp))
    rc, out, _err = _run_main(module, ["--repo", str(repo)])
    assert rc == 2, out
    assert "FAIL isolation" in out
    assert "no fallback" in out
    assert "RESULT:" not in out and "PASS " not in out
    assert _snapshot_tree(repo) == before
    assert set(os.listdir(tmp)) == entries_before
    assert not list(tmp.rglob(".sdlc-preflight-*"))
