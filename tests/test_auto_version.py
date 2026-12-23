import importlib.util
import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent / "actions" / "auto-version" / "auto_version.py"
spec = importlib.util.spec_from_file_location("auto_version", str(SCRIPT))
av = importlib.util.module_from_spec(spec)
spec.loader.exec_module(av)


@pytest.mark.parametrize("subject, body, level", [
    ("feat: a", "", "minor"), ("feat(x)!: a", "", "major"), ("fix: a", "BREAKING CHANGE: b", "major"),
    ("fix(x): a", "", "patch"), ("refactor: a", "", "patch"), ("docs: a", "", "none"),
    ("build(deps): bump x", "", "none"), ("fix(deps-dev): x", "", "none"), ("Merge things", "", "none"),
])
def test_level(subject, body, level):
    assert av.level_of(subject, body) == level


def test_changelog_keeps_handwritten_notes():
    text = "# Změny\n\n## [Nevydáno]\n\n### Přidáno\n- Věc.\n\n## [1.0.0] – 2026-01-01\n- x\n"
    out = av.update_changelog(text, "1.1.0", "2026-12-23", ["feat: other"])
    assert "## [Nevydáno]\n\n## [1.1.0] – 2026-12-23\n\n### Přidáno\n- Věc.\n\n## [1.0.0]" in out
    assert "other" not in out


def test_changelog_dates_a_pending_version_and_generates_the_rest():
    assert "## [2.2.0] – 2026-12-23\n" in av.update_changelog("## [2.2.0] – nevydáno\n- x\n", "2.2.0", "2026-12-23", [])
    out = av.update_changelog("# C\n\n## [1.0.0] – d\n- x\n", "1.0.1", "2026-12-23", ["fix(a): b", "docs: c"])
    assert out == "# C\n\n## [1.0.1] – 2026-12-23\n\n### Fixed\n- **a:** b\n\n## [1.0.0] – d\n- x\n"


@pytest.fixture
def repo(tmp_path, monkeypatch):
    def run(*args, cwd=tmp_path / "work"):
        return subprocess.run(args, cwd=str(cwd), check=True, stdout=subprocess.PIPE, encoding="utf-8").stdout.strip()

    (tmp_path / "work").mkdir()
    run("git", "init", "-q", "--bare", str(tmp_path / "origin.git"))
    run("git", "init", "-q")
    run("git", "checkout", "-q", "-b", "main")
    for key, value in (("user.name", "t"), ("user.email", "t@example.com"), ("commit.gpgsign", "false")):
        run("git", "config", key, value)
    run("git", "remote", "add", "origin", str(tmp_path / "origin.git"))
    binary = tmp_path / "bin"
    binary.mkdir()
    (binary / "gh").write_text('#!/bin/sh\necho "$@" >> "%s"\n' % (tmp_path / "gh.log"))
    (binary / "gh").chmod(0o755)

    def commit(message, content=None):
        if content:
            (tmp_path / "work" / "v.txt").write_text(content)
            run("git", "add", "v.txt")
        run("git", "commit", "-q", "--allow-empty", "-m", message)

    def release(**env):
        output = tmp_path / "out"
        output.write_text("")
        full = dict(os.environ, IN_FILES="v.txt: version={version}", IN_DISPATCH="release.yml",
                    GITHUB_OUTPUT=str(output), PATH="%s:%s" % (binary, os.environ["PATH"]), **env)
        result = subprocess.run(["python3", str(SCRIPT)], cwd=str(tmp_path / "work"), env=full,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8")
        return result, output.read_text().strip()

    run.commit, run.release, run.root = commit, release, tmp_path
    return run


def test_release_cycle(repo):
    repo.commit("feat: start", "version=1.0.0\n")
    assert repo.release()[1] == "version=1.0.0"  # the first release keeps the version
    assert repo.release()[1] == ""  # nothing new
    repo.commit("docs: text")
    assert repo.release()[1] == ""
    repo.commit("fix: bug")
    assert repo.release()[1] == "version=1.0.1"
    assert (repo.root / "work" / "v.txt").read_text() == "version=1.0.1\n"
    tags = repo("git", "ls-remote", "--tags", "origin")
    assert "v1.0.0" in tags and "v1.0.1" in tags
    assert "workflow run release.yml --ref v1.0.1" in (repo.root / "gh.log").read_text()


def test_manual_version_is_not_raised_again(repo):
    repo.commit("feat: start", "version=1.0.0\n")
    repo.release()
    repo.commit("feat: big", "version=2.0.0\n")
    assert repo.release()[1] == "version=2.0.0"


def test_nothing_is_published_when_branch_moved(repo):
    repo.commit("feat: start", "version=1.0.0\n")
    repo.release()
    base = repo("git", "rev-parse", "HEAD")
    repo.commit("fix: from somebody else")
    repo("git", "push", "-q", "origin", "main")
    repo("git", "reset", "-q", "--hard", base)
    repo.commit("fix: mine")
    result, output = repo.release()
    assert result.returncode != 0 and output == ""
    assert "v1.0.1" not in repo("git", "ls-remote", "--tags", "origin")


def test_different_versions_in_files_fail(repo):
    repo.commit("feat: start", "version=1.0.0\n")
    (repo.root / "work" / "other.txt").write_text("v0.9.0")
    result, _ = repo.release(IN_BUMP="patch", IN_FROM="v.txt: version={version}", IN_SYNC="",
                             TARGET_BRANCH="main")
    assert result.returncode == 0
    with pytest.raises(SystemExit):
        av.write_version(str(repo.root / "work" / "other.txt"), "v{version}", "1.0.0", "1.0.1")
