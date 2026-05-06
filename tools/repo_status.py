"""Tool: repo_status — Git branch, commit, dirty state, remotes."""
from __future__ import annotations

import sys
from pathlib import Path

from tools._base import REPO_ROOT, result_ok, result_warn, result_error, run_cmd


def run(path: str | None = None) -> dict:
    repo_path = Path(path) if path else REPO_ROOT

    if not (repo_path / ".git").exists():
        return result_error(f"Not a git repo: {repo_path}", "repo_status")

    # Check git is available
    rc_check, _, _ = run_cmd(["git", "--version"])
    if rc_check != 0:
        return result_error("git binary not found", "repo_status")

    def git(*args: str) -> tuple[int, str]:
        rc, out, _ = run_cmd(["git", "-C", str(repo_path)] + list(args))
        return rc, out

    rc, branch = git("rev-parse", "--abbrev-ref", "HEAD")
    branch = branch if rc == 0 else "unknown"

    rc, commit = git("rev-parse", "--short", "HEAD")
    commit = commit if rc == 0 else "unknown"

    rc, commit_full = git("rev-parse", "HEAD")
    commit_full = commit_full if rc == 0 else "unknown"

    rc, commit_msg = git("log", "-1", "--pretty=format:%s")
    commit_msg = commit_msg if rc == 0 else ""

    rc, commit_date = git("log", "-1", "--pretty=format:%ci")
    commit_date = commit_date if rc == 0 else ""

    rc, status_out = git("status", "--porcelain")
    dirty = rc == 0 and bool(status_out.strip())
    changed_files = status_out.strip().splitlines() if status_out.strip() else []

    rc, remote_out = git("remote", "-v")
    remotes: list[str] = []
    seen = set()
    for line in remote_out.splitlines():
        parts = line.split()
        if parts and parts[0] not in seen:
            remotes.append(parts[0] + "\t" + (parts[1] if len(parts) > 1 else ""))
            seen.add(parts[0])

    rc, stash_out = git("stash", "list")
    stash_count = len(stash_out.splitlines()) if stash_out.strip() else 0

    rc, log_out = git("log", "--oneline", "-5")
    recent_commits = log_out.splitlines() if rc == 0 else []

    warnings: list[str] = []
    if dirty:
        warnings.append(f"{len(changed_files)} uncommitted change(s)")
    if stash_count > 0:
        warnings.append(f"{stash_count} stash entrie(s)")

    data = {
        "repo_path": str(repo_path),
        "branch": branch,
        "commit_short": commit,
        "commit_full": commit_full,
        "commit_message": commit_msg,
        "commit_date": commit_date,
        "dirty": dirty,
        "changed_files": changed_files[:20],
        "remotes": remotes,
        "stash_count": stash_count,
        "recent_commits": recent_commits,
    }

    if warnings:
        return result_warn(data, "repo_status", warnings)
    return result_ok(data, "repo_status")


if __name__ == "__main__":
    import json
    path = sys.argv[1] if len(sys.argv) > 1 else None
    print(json.dumps(run(path), indent=2))
