"""Tool: inspect_outputs — count files, sizes, empty files, recent outputs."""
from __future__ import annotations

import os
import sys
from pathlib import Path
from datetime import datetime, timezone

from tools._base import REPO_ROOT, result_ok, result_warn, result_error


def _stat_file(p: Path) -> dict:
    try:
        st = p.stat()
        mtime = datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).isoformat()
        return {
            "path": str(p),
            "name": p.name,
            "size_bytes": st.st_size,
            "empty": st.st_size == 0,
            "modified": mtime,
        }
    except Exception as e:
        return {"path": str(p), "error": str(e)}


def run(path: str | None = None) -> dict:
    if path:
        target = Path(path)
    else:
        target = REPO_ROOT / "workloads"

    if not target.exists():
        return result_error(f"Path does not exist: {target}", "inspect_outputs")

    all_files: list[dict] = []
    for root, _dirs, files in os.walk(target):
        for fname in files:
            fp = Path(root) / fname
            all_files.append(_stat_file(fp))

    total = len(all_files)
    empty = [f for f in all_files if f.get("empty", False)]
    errors = [f for f in all_files if "error" in f]

    # Sort by modification time, most recent first
    valid = [f for f in all_files if "modified" in f]
    valid.sort(key=lambda x: x["modified"], reverse=True)
    recent = valid[:10]

    total_size = sum(f.get("size_bytes", 0) for f in all_files if "size_bytes" in f)

    warnings: list[str] = []
    if total == 0:
        warnings.append(f"No files found in {target}")
    if empty:
        warnings.append(f"{len(empty)} empty file(s) found")

    data = {
        "path": str(target),
        "total_files": total,
        "empty_files": len(empty),
        "error_files": len(errors),
        "total_size_bytes": total_size,
        "total_size_mb": round(total_size / 1e6, 2),
        "recent_files": recent,
        "empty_file_paths": [f["path"] for f in empty],
    }

    if warnings:
        return result_warn(data, "inspect_outputs", warnings)
    return result_ok(data, "inspect_outputs")


if __name__ == "__main__":
    import json
    path = sys.argv[1] if len(sys.argv) > 1 else None
    print(json.dumps(run(path), indent=2))
