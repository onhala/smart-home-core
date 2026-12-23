#!/usr/bin/env python3
"""Release a repository from CI: next version from Conventional Commits, files, changelog, tag.

Rules: "!" or BREAKING CHANGE = major, feat = minor, fix/perf/refactor/security/revert = patch.
Everything else (docs, test, ci, chore, build, style and dependency updates) waits for the next release.
A repository without tags releases the version it already contains.
"""
import datetime
import os
import re
import subprocess
import sys

COMMIT_RE = re.compile(r"^(\w+)(?:\(([^)]*)\))?(!)?:\s*(.+)$")
BREAKING_RE = re.compile(r"^BREAKING[ -]CHANGE:", re.M)
PATCH_TYPES = ("fix", "perf", "refactor", "security", "revert")
UNRELEASED_RE = re.compile(r"^## \[(?:Nevydáno|Unreleased)\][^\n]*\n(.*?)(?=^## |\Z)", re.M | re.S | re.I)
LEVELS = ["none", "patch", "minor", "major"]


def git(*args):
    return subprocess.run(["git", *args], check=True, stdout=subprocess.PIPE, encoding="utf-8").stdout.strip()


def level_of(subject, body=""):
    match = COMMIT_RE.match(subject)
    if BREAKING_RE.search(body) or (match and match.group(3)):
        return "major"
    if not match:
        return "none"
    kind, scope = match.group(1).lower(), (match.group(2) or "").lower()
    if kind == "feat":
        return "minor"
    if kind in PATCH_TYPES and scope != "deps-dev":
        return "patch"
    return "none"


def bump(version, level):
    major, minor, patch = (int(part) for part in version.split("."))
    return {
        "major": "%d.0.0" % (major + 1),
        "minor": "%d.%d.0" % (major, minor + 1),
        "patch": "%d.%d.%d" % (major, minor, patch + 1),
        "none": version,
    }[level]


def parse_files(text):
    """Return [(path, template)] from lines "path: text with {version}"."""
    result = []
    for line in filter(None, map(str.strip, text.splitlines())):
        path, separator, template = line.partition(": ")
        if not separator or "{version}" not in template:
            raise SystemExit("ERROR: expected 'path: text with {version}', got: " + line)
        result.append((path, template))
    return result


def read_version(path, template):
    before, after = template.split("{version}", 1)
    with open(path, encoding="utf-8") as handle:
        match = re.search(re.escape(before) + r"(\d+\.\d+\.\d+)" + re.escape(after), handle.read())
    if not match:
        raise SystemExit("ERROR: no version like '%s' in %s" % (template, path))
    return match.group(1)


def write_version(path, template, old, new):
    with open(path, encoding="utf-8", newline="") as handle:
        text = handle.read()
    wanted = template.replace("{version}", old)
    if wanted not in text:
        raise SystemExit("ERROR: '%s' not found in %s, versions in the repository differ" % (wanted, path))
    with open(path, "w", encoding="utf-8", newline="") as handle:
        handle.write(text.replace(wanted, template.replace("{version}", new)))


def notes_from(subjects):
    groups = [("Added", ("feat",)), ("Fixed", ("fix", "security")), ("Changed", ("perf", "refactor", "revert"))]
    parts = []
    for title, kinds in groups:
        lines = []
        for subject in subjects:
            match = COMMIT_RE.match(subject)
            if match and match.group(1).lower() in kinds:
                scope = "**%s:** " % match.group(2) if match.group(2) else ""
                lines.append("- %s%s" % (scope, match.group(4)))
        if lines:
            parts.append("### %s\n%s\n" % (title, "\n".join(lines)))
    return "\n".join(parts)


def update_changelog(text, version, day, subjects):
    """Prefer the hand-written notes (section Nevydáno/Unreleased), otherwise list the commits."""
    pending = re.compile(r"^(## \[%s\]) [–—-] *(?:nevydáno|unreleased) *$" % re.escape(version), re.M | re.I)
    if pending.search(text):
        return pending.sub(r"\1 – " + day, text, count=1)
    if re.search(r"^## \[%s\]" % re.escape(version), text, re.M):
        return text
    unreleased = UNRELEASED_RE.search(text)
    if unreleased and unreleased.group(1).strip():
        heading = text[unreleased.start():unreleased.start(1)]
        return (text[:unreleased.start()] + heading + "\n## [%s] – %s\n" % (version, day)
                + text[unreleased.start(1):])
    section = "## [%s] – %s\n\n%s\n" % (version, day, notes_from(subjects))
    at = unreleased.end() if unreleased else next((m.start() for m in re.finditer(r"^## ", text, re.M)), len(text))
    return text[:at].rstrip("\n") + "\n\n" + section + text[at:]


def last_tag():
    tags = git("tag", "--merged", "HEAD", "--list", "v[0-9]*", "--sort=-v:refname").splitlines()
    return next((tag for tag in tags if re.match(r"^v\d+\.\d+\.\d+$", tag)), None)


def main():
    env = os.environ.get
    files = parse_files(env("IN_FILES", ""))
    source = parse_files(env("IN_FROM", "")) or files
    if not source:
        raise SystemExit("ERROR: set files or version-from")
    current = read_version(*source[0])
    tag = last_tag()
    log = git("log", "--no-merges", "--format=%s%x1f%b%x1e", *(["%s..HEAD" % tag] if tag else ["-n", "50"]))
    commits = [record.strip("\n").split("\x1f") for record in log.split("\x1e") if record.strip()]
    level = max((level_of(*commit) for commit in commits), key=LEVELS.index, default="none")
    wanted = env("IN_BUMP", "auto") or "auto"
    if wanted != "auto":
        level = wanted
    if tag is None and wanted == "auto":
        new = current
    elif level == "none":
        print("Nothing to release since %s." % tag)
        return
    elif tag and tag != "v" + current:
        # The version was raised by hand and is not released yet.
        if tuple(map(int, current.split("."))) < tuple(map(int, tag[1:].split("."))):
            raise SystemExit("ERROR: version %s is lower than the last tag %s" % (current, tag))
        new = current
    else:
        new = bump(current, level)
    print("Last tag: %s, current version: %s, change: %s, new version: %s" % (tag, current, level, new))
    if env("IN_DRY_RUN") == "true":
        return

    for path, template in files:
        write_version(path, template, current, new)
    if env("IN_SYNC"):
        subprocess.run(["bash", "-euo", "pipefail", "-c", env("IN_SYNC")], check=True,
                       env=dict(os.environ, NEW_VERSION=new))
    changelog = env("IN_CHANGELOG")
    if changelog:
        with open(changelog, encoding="utf-8") as handle:
            text = handle.read()
        text = update_changelog(text, new, datetime.date.today().isoformat(), [commit[0] for commit in commits])
        with open(changelog, "w", encoding="utf-8") as handle:
            handle.write(text)

    branch = env("TARGET_BRANCH") or git("rev-parse", "--abbrev-ref", "HEAD")
    git("add", "--update")
    # Repository hooks run tests for developers, CI has already done that.
    bot = ["-c", "core.hooksPath=/dev/null", "-c", "user.name=github-actions[bot]",
           "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com"]
    if git("status", "--porcelain", "--untracked-files=no"):
        git(*bot, "commit", "-m", "chore(release): v%s" % new)
    refs = ["HEAD:refs/heads/" + branch]
    target = branch
    if env("IN_TAG", "true") != "false":
        target = "v" + new
        git(*bot, "tag", "-a", target, "-m", target)
        refs.append("refs/tags/" + target)
    # Atomic: when somebody pushed meanwhile, neither the commit nor the tag is published.
    git(*bot, "push", "--atomic", "origin", *refs)
    for workflow in (env("IN_DISPATCH") or "").split():
        subprocess.run(["gh", "workflow", "run", workflow, "--ref", target], check=True)
    if env("GITHUB_OUTPUT"):
        with open(env("GITHUB_OUTPUT"), "a", encoding="utf-8") as handle:
            handle.write("version=%s\n" % new)


if __name__ == "__main__":
    sys.exit(main())
