#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Check, apply, or revert PixelOS 17 patches and source overlays for Redmi K30 Ultra (cezanne)."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git_apply_check(repo_dir: Path, patch_file: Path, reverse: bool = False) -> tuple[bool, str]:
    cmd = ["git", "-C", str(repo_dir), "apply", "--check"]
    if reverse:
        cmd.append("--reverse")
    cmd.append(str(patch_file))
    proc = subprocess.run(cmd, capture_output=True, text=True)
    return proc.returncode == 0, (proc.stderr or proc.stdout).strip()


def git_apply(repo_dir: Path, patch_file: Path, reverse: bool = False) -> None:
    cmd = ["git", "-C", str(repo_dir), "apply"]
    if reverse:
        cmd.append("--reverse")
    cmd.append(str(patch_file))
    subprocess.run(cmd, check=True)


def list_overlay_files(overlay_root: Path) -> list[Path]:
    return sorted(p for p in overlay_root.rglob("*") if p.is_file())


def target_mode(src_file: Path, rel: Path) -> int:
    if rel.suffix == ".sh" or os.access(src_file, os.X_OK):
        return 0o755
    return 0o644


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        required=True,
        type=Path,
        help="Path to the synced PixelOS 17 source root directory",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--check",
        action="store_true",
        help="Read-only preflight check (default)",
    )
    mode.add_argument(
        "--apply",
        action="store_true",
        help="Apply all patches and copy all source overlay files",
    )
    mode.add_argument(
        "--revert",
        action="store_true",
        help="Revert all applied patches and remove copied overlay files",
    )
    parser.add_argument(
        "--force-overlay",
        action="store_true",
        help="Overwrite existing differing overlay files during --apply",
    )
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent.parent
    src_root = args.root.resolve(strict=True)
    meta = json.loads((repo_root / "UPSTREAMS.json").read_text(encoding="utf-8"))
    overlay_root = repo_root / "overlay"
    overlay_files = list_overlay_files(overlay_root)

    if args.revert:
        errors = []
        for entry in meta["patches"]:
            target_dir = src_root / entry["path"]
            patch_file = repo_root / entry["patch"]
            if not target_dir.is_dir():
                print(f"[SKIP] Missing repo: {entry['path']}")
                continue
            can_revert, _ = git_apply_check(target_dir, patch_file, reverse=True)
            if can_revert:
                git_apply(target_dir, patch_file, reverse=True)
                print(f"[REVERTED] {entry['path']}")
            else:
                can_apply, msg = git_apply_check(target_dir, patch_file, reverse=False)
                if can_apply:
                    print(f"[CLEAN] Already clean: {entry['path']}")
                else:
                    errors.append(f"{entry['path']}: neither cleanly applied nor clean ({msg})")
        removed = 0
        for src_file in overlay_files:
            rel = src_file.relative_to(overlay_root)
            dst_file = src_root / rel
            if dst_file.is_file():
                dst_file.unlink()
                removed += 1
                parent = dst_file.parent
                while parent != src_root and parent.is_dir():
                    try:
                        parent.rmdir()
                        parent = parent.parent
                    except OSError:
                        break
        print(f"[OVERLAY] Removed {removed} overlay files.")
        if errors:
            for e in errors:
                print(f"[ERROR] {e}", file=sys.stderr)
            return 1
        print("REVERT_OK")
        return 0

    # Preflight check for --check and --apply
    patch_actions = []
    errors = []
    for entry in meta["patches"]:
        rel_path = entry["path"]
        target_dir = src_root / rel_path
        patch_file = repo_root / entry["patch"]
        if not patch_file.is_file():
            errors.append(f"Missing patch file in bundle: {entry['patch']}")
            continue
        if not target_dir.is_dir():
            errors.append(f"Missing target repository in source tree: {rel_path}")
            continue
        can_apply, err_apply = git_apply_check(target_dir, patch_file, reverse=False)
        if can_apply:
            patch_actions.append(("APPLY", rel_path, target_dir, patch_file))
            continue
        can_revert, _ = git_apply_check(target_dir, patch_file, reverse=True)
        if can_revert:
            patch_actions.append(("ALREADY_APPLIED", rel_path, target_dir, patch_file))
            continue
        errors.append(f"Patch conflict in {rel_path} ({entry['patch']}):\n{err_apply}")

    overlay_actions = []
    for src_file in overlay_files:
        rel = src_file.relative_to(overlay_root)
        dst_file = src_root / rel
        if not dst_file.exists():
            overlay_actions.append(("COPY", rel, src_file, dst_file))
        elif dst_file.is_file() and sha256_file(dst_file) == sha256_file(src_file):
            overlay_actions.append(("IDENTICAL", rel, src_file, dst_file))
        elif args.force_overlay:
            overlay_actions.append(("OVERWRITE", rel, src_file, dst_file))
        else:
            errors.append(f"Overlay target exists with different content: {rel} (use --force-overlay to overwrite)")

    for action, rel_path, _, _ in patch_actions:
        print(f"[PATCH:{action:15s}] {rel_path}")

    counts = {"COPY": 0, "IDENTICAL": 0, "OVERWRITE": 0}
    for action, _, _, _ in overlay_actions:
        counts[action] += 1
    print(
        f"[OVERLAY] total={len(overlay_actions)} "
        f"copy={counts['COPY']} identical={counts['IDENTICAL']} overwrite={counts['OVERWRITE']}"
    )

    if errors:
        print("\nPreflight failed with the following errors:", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 1

    if not args.apply:
        print("PREFLIGHT_PASS (dry-run only; pass --apply to apply changes)")
        return 0

    for action, rel_path, target_dir, patch_file in patch_actions:
        if action == "APPLY":
            git_apply(target_dir, patch_file, reverse=False)
            print(f"[APPLIED] {rel_path}")

    for action, rel, src_file, dst_file in overlay_actions:
        if action in ("COPY", "OVERWRITE"):
            dst_file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_file, dst_file)
            dst_file.chmod(target_mode(src_file, rel))

    print("APPLY_AND_VERIFY_PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
