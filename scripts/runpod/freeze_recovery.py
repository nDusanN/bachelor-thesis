#!/usr/bin/env python3
"""Derive and recover the preflight/freeze state from durable artifacts."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path


LOCK_COMMIT_MESSAGE = "Freeze experiment lock on RunPod"
LOCK_COMMIT_TRAILER = (
    "Co-authored-by: Copilot App <223556219+Copilot@users.noreply.github.com>"
)


def _run(
    command: list[str],
    *,
    cwd: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
    )


def _unresolved_values(value: object) -> list[str]:
    unresolved: list[str] = []

    def inspect(nested: object, path: str) -> None:
        if isinstance(nested, str) and (
            nested.startswith("UNRESOLVED_") or nested.startswith("${")
        ):
            unresolved.append(path)
        elif isinstance(nested, dict):
            for key, item in nested.items():
                inspect(item, f"{path}.{key}")
        elif isinstance(nested, list):
            for index, item in enumerate(nested):
                inspect(item, f"{path}[{index}]")

    inspect(value, "lock")
    return unresolved


def _tracked_status(repo: Path) -> list[str]:
    output = _run(
        ["git", "status", "--porcelain=v1", "--untracked-files=no"],
        cwd=repo,
    ).stdout
    return [line for line in output.splitlines() if line]


def inspect_lock_state(repo: Path, lock_path: Path) -> str:
    """Classify a clean template or recoverable frozen lock state."""

    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    if not isinstance(lock, dict):
        raise ValueError("experiment lock must be a JSON object")
    status = lock.get("status")
    unresolved = _unresolved_values(lock)
    tracked = _tracked_status(repo)
    relative_lock = lock_path.resolve().relative_to(repo.resolve()).as_posix()

    if status == "template":
        if tracked:
            raise ValueError(
                "template lock recovery requires a clean tracked tree: "
                + ", ".join(tracked)
            )
        if len(unresolved) != 14:
            raise ValueError(
                f"template lock must contain exactly 14 placeholders, found {len(unresolved)}"
            )
        return "template"

    if status != "frozen":
        raise ValueError(f"unsupported experiment lock status: {status!r}")
    if unresolved:
        raise ValueError("frozen experiment lock contains unresolved placeholders")

    if tracked:
        changed_paths = {
            line[3:].split(" -> ")[-1]
            for line in tracked
            if len(line) >= 4
        }
        if changed_paths != {relative_lock}:
            raise ValueError(
                "frozen-lock recovery permits only the lock file to differ: "
                + ", ".join(tracked)
            )
        return "frozen-uncommitted"

    head_lock = _run(
        ["git", "show", f"HEAD:{relative_lock}"],
        cwd=repo,
    ).stdout
    if head_lock.encode("utf-8") != lock_path.read_bytes():
        raise ValueError("clean tree does not contain the frozen lock at HEAD")
    return "frozen-committed"


def _manifest_source_commit(manifest: Path) -> str:
    try:
        value = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"smoke manifest is unreadable: {manifest}") from error
    commit = (
        value.get("git", {}).get("commit_sha")
        if isinstance(value, dict) and isinstance(value.get("git"), dict)
        else None
    )
    if not isinstance(commit, str) or not re.fullmatch(r"[a-f0-9]{40,64}", commit):
        raise ValueError(f"smoke manifest lacks a valid Git commit: {manifest}")
    return commit


def _sync_directory(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def run_mode(
    run_dir: Path,
    *,
    retry_failed: bool = False,
    repo: Path | None = None,
) -> str:
    """Return new, resume, archive-new, or complete for a smoke directory."""

    if not run_dir.exists():
        return "new"
    if not run_dir.is_dir():
        raise ValueError(f"smoke path is not a directory: {run_dir}")
    entries = list(run_dir.iterdir())
    if not entries:
        return "new"
    manifest = run_dir / "manifest.json"
    summary = run_dir / "summary.json"
    if not manifest.is_file():
        raise ValueError(f"non-empty smoke directory lacks manifest: {run_dir}")
    if summary.is_file():
        if not retry_failed:
            return "complete"
        try:
            summary_value = json.loads(summary.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise ValueError(f"smoke summary is unreadable: {summary}") from error
        failed_tasks = (
            summary_value.get("failed_tasks")
            if isinstance(summary_value, dict)
            else None
        )
        if type(failed_tasks) is not int or failed_tasks < 0:
            raise ValueError(
                f"smoke summary lacks a valid failed_tasks count: {summary}"
            )
        if not failed_tasks:
            return "complete"
    if retry_failed and repo is not None:
        source_commit = _manifest_source_commit(manifest)
        current_commit = _run(["git", "rev-parse", "HEAD"], cwd=repo).stdout.strip()
        if source_commit != current_commit:
            return "archive-new"
    return "resume"


def archive_smoke_run(run_dir: Path, archive_root: Path) -> Path:
    """Atomically preserve an incompatible smoke run before a clean retry."""

    if not run_dir.is_dir():
        raise ValueError(f"smoke run does not exist: {run_dir}")
    manifest = run_dir / "manifest.json"
    _manifest_source_commit(manifest)
    digest = hashlib.sha256(manifest.read_bytes()).hexdigest()[:16]
    archive_root.mkdir(parents=True, exist_ok=True)
    target = archive_root / f"{run_dir.name}-{digest}"
    if target.exists():
        raise ValueError(f"smoke archive already exists: {target}")
    os.replace(run_dir, target)
    _sync_directory(archive_root)
    _sync_directory(run_dir.parent)
    return target


def commit_frozen_lock(repo: Path, lock_path: Path) -> str:
    """Commit an interrupted finalized lock, or return its existing commit."""

    state = inspect_lock_state(repo, lock_path)
    if state == "template":
        raise ValueError("cannot commit an unresolved lock template")
    if state == "frozen-uncommitted":
        relative_lock = lock_path.resolve().relative_to(repo.resolve()).as_posix()
        _run(["git", "add", "--", relative_lock], cwd=repo)
        _run(
            [
                "git",
                "-c",
                "user.name=RunPod Experiment",
                "-c",
                "user.email=runpod-experiment@localhost",
                "commit",
                "-m",
                LOCK_COMMIT_MESSAGE,
                "-m",
                LOCK_COMMIT_TRAILER,
            ],
            cwd=repo,
        )
    if inspect_lock_state(repo, lock_path) != "frozen-committed":
        raise ValueError("experiment lock commit did not produce a clean frozen state")
    return _run(["git", "rev-parse", "HEAD"], cwd=repo).stdout.strip()


def _atomic_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=path.parent,
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        directory = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        temporary.unlink(missing_ok=True)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def publish_bundle(
    repo: Path,
    lock_path: Path,
    bundle_path: Path,
    hash_path: Path,
    commit_path: Path,
) -> str:
    """Atomically publish a verified bundle for the committed frozen lock."""

    if inspect_lock_state(repo, lock_path) != "frozen-committed":
        raise ValueError("bundle publication requires a committed frozen lock")
    commit = _run(["git", "rev-parse", "HEAD"], cwd=repo).stdout.strip()
    bundle_path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{bundle_path.name}.",
        suffix=".tmp",
        dir=bundle_path.parent,
    )
    os.close(descriptor)
    temporary = Path(temporary_name)
    temporary.unlink()
    try:
        _run(["git", "bundle", "create", str(temporary), "HEAD"], cwd=repo)
        with temporary.open("rb") as stream:
            os.fsync(stream.fileno())
        _run(["git", "bundle", "verify", str(temporary)], cwd=repo)
        os.replace(temporary, bundle_path)
        _atomic_text(hash_path, f"{_sha256(bundle_path)}  {bundle_path.name}\n")
        _atomic_text(commit_path, f"{commit}\n")
    finally:
        temporary.unlink(missing_ok=True)
    return commit


def main() -> int:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="operation", required=True)

    inspect_parser = subparsers.add_parser("inspect")
    inspect_parser.add_argument("--repo", type=Path, required=True)
    inspect_parser.add_argument("--lock", type=Path, required=True)

    mode_parser = subparsers.add_parser("run-mode")
    mode_parser.add_argument("--run-dir", type=Path, required=True)
    mode_parser.add_argument("--retry-failed", action="store_true")
    mode_parser.add_argument("--repo", type=Path)

    archive_parser = subparsers.add_parser("archive-run")
    archive_parser.add_argument("--run-dir", type=Path, required=True)
    archive_parser.add_argument("--archive-root", type=Path, required=True)

    commit_parser = subparsers.add_parser("commit-lock")
    commit_parser.add_argument("--repo", type=Path, required=True)
    commit_parser.add_argument("--lock", type=Path, required=True)

    bundle_parser = subparsers.add_parser("publish-bundle")
    bundle_parser.add_argument("--repo", type=Path, required=True)
    bundle_parser.add_argument("--lock", type=Path, required=True)
    bundle_parser.add_argument("--bundle", type=Path, required=True)
    bundle_parser.add_argument("--hash", type=Path, required=True)
    bundle_parser.add_argument("--commit", type=Path, required=True)

    args = parser.parse_args()
    if args.operation == "inspect":
        print(inspect_lock_state(args.repo, args.lock))
    elif args.operation == "run-mode":
        print(
            run_mode(
                args.run_dir,
                retry_failed=args.retry_failed,
                repo=args.repo,
            )
        )
    elif args.operation == "archive-run":
        print(archive_smoke_run(args.run_dir, args.archive_root))
    elif args.operation == "commit-lock":
        print(commit_frozen_lock(args.repo, args.lock))
    else:
        print(
            publish_bundle(
                args.repo,
                args.lock,
                args.bundle,
                args.hash,
                args.commit,
            )
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
