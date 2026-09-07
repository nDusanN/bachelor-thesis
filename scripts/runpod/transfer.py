#!/usr/bin/env python3
"""Transfer an allowlisted experiment snapshot over an exact RunPod SSH command."""

from __future__ import annotations

import argparse
import base64
import binascii
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
PRIVATE_ALLOWLIST = Path(__file__).with_name("private-artifacts.txt")
GENERATED_PRIVATE_ARTIFACT_NAMES = frozenset({"token_census"})
LOCAL_TOKEN_CENSUS_PATH = (
    REPOSITORY_ROOT
    / "data/dataset/token_census/token-census-v1.json"
)
STOP_GUARD_FILES = (
    Path(__file__).with_name("common.sh"),
    Path(__file__).with_name("arm_stop_watcher.sh"),
    Path(__file__).with_name("cost_deadline.py"),
    Path(__file__).with_name("gpu_attest.sh"),
    Path(__file__).with_name("stop_pod.sh"),
    Path(__file__).with_name("stop_supervisor.sh"),
)
EXCLUDED_TRACKED_PREFIXES = (
    "archive/",
    "data/dataset/internal/archive/",
    "experiments/results/",
)
HOST_KEY_TYPES = frozenset(
    {
        "ecdsa-sha2-nistp256",
        "ecdsa-sha2-nistp384",
        "ecdsa-sha2-nistp521",
        "ssh-ed25519",
        "ssh-rsa",
    }
)
RSYNC_ARCHIVE_FLAGS = (
    "--archive",
    "--no-owner",
    "--no-group",
    "--no-devices",
    "--no-specials",
)


@dataclass(frozen=True)
class SshCommand:
    tokens: tuple[str, ...]
    destination: str
    remote_shell: str
    host: str
    port: int
    identity_file: Path
    known_hosts_file: Path | None = None


def parse_ssh_command(value: str) -> SshCommand:
    tokens = shlex.split(value)
    if not tokens or Path(tokens[0]).name != "ssh":
        raise ValueError("SSH command must start with ssh")
    destination: str | None = None
    identity_file: Path | None = None
    port: int | None = None
    index = 1
    while index < len(tokens):
        token = tokens[index]
        if token in {"-i", "-p"}:
            if index + 1 >= len(tokens):
                raise ValueError(f"SSH option {token} lacks a value")
            option_value = tokens[index + 1]
            if token == "-i":
                if identity_file is not None:
                    raise ValueError("SSH command contains duplicate -i")
                identity_file = Path(option_value)
                if not identity_file.is_absolute():
                    raise ValueError("SSH identity file must be absolute")
            else:
                if port is not None or not option_value.isdigit():
                    raise ValueError("SSH command has an invalid or duplicate port")
                port = int(option_value)
                if not 1 <= port <= 65535:
                    raise ValueError("SSH port is out of range")
            index += 2
            continue
        if token.startswith("-"):
            raise ValueError(f"unsupported SSH option: {token}")
        if destination is not None:
            raise ValueError("SSH command must not contain a remote command")
        destination = token
        index += 1
    if destination is None or identity_file is None or port is None:
        raise ValueError("SSH command requires -i, -p, and one destination")
    destination_match = re.fullmatch(
        r"(?P<user>[A-Za-z0-9._-]+)@(?P<host>[A-Za-z0-9._:-]+)",
        destination,
    )
    if destination_match is None or destination_match.group("user") != "root":
        raise ValueError("SSH destination must be root at a validated host")
    host = destination_match.group("host")
    if host.startswith("-") or ".." in host:
        raise ValueError("SSH host contains unsupported characters")
    canonical = (
        "ssh",
        "-i",
        str(identity_file),
        "-p",
        str(port),
        destination,
    )
    return SshCommand(
        tokens=canonical,
        destination=destination,
        remote_shell=shlex.join(canonical[:-1]),
        host=host,
        port=port,
        identity_file=identity_file,
    )


def _valid_host_keys(value: str, host: str, port: int) -> str:
    expected_endpoint = f"[{host}]:{port}"
    lines: list[str] = []
    for raw_line in value.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        fields = line.split()
        if not fields or fields[0] != expected_endpoint:
            continue
        if len(fields) < 3:
            raise ValueError("ssh-keyscan returned a malformed expected endpoint key")
        if fields[1] not in HOST_KEY_TYPES:
            raise ValueError("ssh-keyscan returned an unsupported key type")
        try:
            base64.b64decode(fields[2], validate=True)
        except (ValueError, binascii.Error) as error:
            raise ValueError("ssh-keyscan returned malformed key data") from error
        lines.append(" ".join(fields[:3]))
    if not lines:
        raise ValueError("ssh-keyscan returned no host keys")
    return "\n".join(sorted(set(lines))) + "\n"


def _atomic_private_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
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
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _local_known_hosts_path(
    pod_id: str,
    state_root: Path | None,
) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", pod_id):
        raise ValueError("pod ID contains unsupported characters")
    root = (
        state_root
        or Path(
            os.environ.get(
                "RUNPOD_LOCAL_SSH_STATE",
                str(Path.home() / ".runpod" / "ssh"),
            )
        )
    ).expanduser()
    if not root.is_absolute():
        raise ValueError("local SSH state root must be absolute")
    return root / "known_hosts" / pod_id / "known_hosts"


def _strict_ssh_command(ssh: SshCommand, known_hosts: Path) -> SshCommand:
    strict_tokens = (
        "ssh",
        "-i",
        str(ssh.identity_file),
        "-p",
        str(ssh.port),
        "-o",
        f"UserKnownHostsFile={known_hosts}",
        "-o",
        "StrictHostKeyChecking=yes",
        ssh.destination,
    )
    return SshCommand(
        tokens=strict_tokens,
        destination=ssh.destination,
        remote_shell=shlex.join(strict_tokens[:-1]),
        host=ssh.host,
        port=ssh.port,
        identity_file=ssh.identity_file,
        known_hosts_file=known_hosts,
    )


def preview_pinned_ssh(
    ssh: SshCommand,
    pod_id: str,
    *,
    state_root: Path | None = None,
) -> SshCommand:
    return _strict_ssh_command(
        ssh,
        _local_known_hosts_path(pod_id, state_root),
    )


def pin_ssh_host(
    ssh: SshCommand,
    pod_id: str,
    *,
    allow_endpoint_change: bool,
    state_root: Path | None = None,
) -> SshCommand:
    """TOFU-pin one runpodctl endpoint without touching global known_hosts."""

    if ssh.known_hosts_file is not None:
        raise ValueError("SSH command is already pinned")
    if not ssh.identity_file.is_file():
        raise FileNotFoundError(f"SSH identity file does not exist: {ssh.identity_file}")
    known_hosts = _local_known_hosts_path(pod_id, state_root)
    pod_root = known_hosts.parent
    root = pod_root.parents[1]
    endpoint_path = pod_root / "endpoint.json"
    pod_root.mkdir(parents=True, exist_ok=True)
    os.chmod(root, 0o700)
    os.chmod(root / "known_hosts", 0o700)
    os.chmod(pod_root, 0o700)

    try:
        scan = subprocess.run(
            [
                "ssh-keyscan",
                "-T",
                "10",
                "-p",
                str(ssh.port),
                "-t",
                "rsa,ecdsa,ed25519",
                ssh.host,
            ],
            check=False,
            capture_output=True,
            text=True,
            timeout=15,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise RuntimeError("ssh-keyscan could not enroll the RunPod host") from error
    if scan.returncode != 0:
        raise RuntimeError(
            f"ssh-keyscan failed for the validated endpoint (exit {scan.returncode})"
        )
    scanned_keys = _valid_host_keys(scan.stdout, ssh.host, ssh.port)
    endpoint = {"host": ssh.host, "port": ssh.port}

    if known_hosts.exists() != endpoint_path.exists():
        raise ValueError("per-pod host-key state is incomplete")
    if known_hosts.exists():
        saved_endpoint = json.loads(endpoint_path.read_text(encoding="utf-8"))
        if not isinstance(saved_endpoint, dict):
            raise ValueError("per-pod endpoint metadata is invalid")
        saved_host = saved_endpoint.get("host")
        saved_port = saved_endpoint.get("port")
        existing_keys = _valid_host_keys(
            known_hosts.read_text(encoding="utf-8"),
            str(saved_host),
            int(saved_port),
        )
        if saved_endpoint == endpoint:
            if existing_keys != scanned_keys:
                raise ValueError(
                    "RunPod SSH host key changed for the same endpoint"
                )
        elif not allow_endpoint_change:
            raise ValueError(
                "RunPod SSH endpoint changed outside explicit recovery"
            )

    if not known_hosts.exists() or saved_endpoint != endpoint:
        _atomic_private_text(known_hosts, scanned_keys)
        _atomic_private_text(
            endpoint_path,
            json.dumps(endpoint, indent=2, sort_keys=True) + "\n",
        )
    else:
        os.chmod(known_hosts, 0o600)
        os.chmod(endpoint_path, 0o600)

    return _strict_ssh_command(ssh, known_hosts)


def _require_pinned(
    ssh: SshCommand,
    *,
    require_file: bool = True,
) -> None:
    if ssh.known_hosts_file is None:
        raise ValueError("SSH host must be pinned before any connection")
    if require_file and not ssh.known_hosts_file.is_file():
        raise FileNotFoundError("pinned known_hosts file is missing")


def validate_remote_path(value: str) -> str:
    if not re.fullmatch(r"/[A-Za-z0-9._/-]+", value):
        raise ValueError("remote path contains unsupported characters")
    path = PurePosixPath(value)
    if not path.is_absolute() or path.parts[:2] != ("/", "workspace"):
        raise ValueError("remote path must be under /workspace")
    if ".." in path.parts:
        raise ValueError("remote path cannot contain '..'")
    return str(path)


def _run(
    command: list[str],
    *,
    input_text: str | None = None,
    allowed_codes: tuple[int, ...] = (0,),
) -> subprocess.CompletedProcess[str]:
    completed = subprocess.run(
        command,
        input=input_text,
        text=True,
        capture_output=True,
        check=False,
    )
    if completed.returncode not in allowed_codes:
        message = completed.stderr.strip() or completed.stdout.strip()
        raise RuntimeError(
            f"command failed ({completed.returncode}): {shlex.join(command)}\n{message}"
        )
    return completed


def _git(*args: str) -> str:
    return _run(["git", "-C", str(REPOSITORY_ROOT), *args]).stdout.strip()


def _private_paths() -> tuple[str, ...]:
    paths = tuple(
        line.strip()
        for line in PRIVATE_ALLOWLIST.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    )
    if len(paths) != len(set(paths)):
        raise ValueError("private artifact allowlist contains duplicates")
    return paths


def _tracked_paths() -> tuple[str, ...]:
    value = subprocess.run(
        ["git", "-C", str(REPOSITORY_ROOT), "ls-files", "-z"],
        check=True,
        capture_output=True,
    ).stdout
    paths = value.decode("utf-8").split("\0")
    return tuple(
        path
        for path in paths
        if path
        and not any(path.startswith(prefix) for prefix in EXCLUDED_TRACKED_PREFIXES)
    )


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_private_artifacts() -> tuple[str, ...]:
    lock = json.loads(
        (REPOSITORY_ROOT / "experiments/experiment-lock-v1.json").read_text(
            encoding="utf-8"
        )
    )
    locked = {
        artifact["path"]: artifact["sha256"]
        for artifact in lock["private_artifacts"]
        if artifact["name"] not in GENERATED_PRIVATE_ARTIFACT_NAMES
    }
    allowlisted = _private_paths()
    if set(allowlisted) != set(locked):
        raise ValueError("private transfer allowlist differs from experiment lock")
    for relative in allowlisted:
        path = REPOSITORY_ROOT / relative
        if not path.is_file():
            raise FileNotFoundError(f"required private artifact is missing: {relative}")
        expected = locked[relative]
        actual = _sha256(path)
        if expected.startswith("UNRESOLVED_"):
            raise ValueError(f"private artifact hash is unresolved: {relative}")
        if actual != expected:
            raise ValueError(f"private artifact hash differs from lock: {relative}")
    return allowlisted


def _copy_snapshot(stage: Path, paths: tuple[str, ...]) -> None:
    for relative in paths:
        source = REPOSITORY_ROOT / relative
        if source.is_symlink():
            raise ValueError(f"symbolic links are not accepted in transfer: {relative}")
        destination = stage / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)


def _write_hash_manifest(stage: Path, paths: tuple[str, ...], output: Path) -> None:
    lines = [f"{_sha256(stage / relative)}  {relative}\n" for relative in sorted(paths)]
    output.write_text("".join(lines), encoding="utf-8")


def install_returned_token_census(
    local_output: Path,
    *,
    target: Path = LOCAL_TOKEN_CENSUS_PATH,
) -> None:
    source = local_output / "frozen-token-census.json"
    actual = _sha256(source)
    expected: set[str] = set()
    for name in (
        "primary_matrix",
        "stability_subset",
        "ablation_context_reduction",
    ):
        manifest = json.loads(
            (
                local_output / "runs" / name / "manifest.json"
            ).read_text(encoding="utf-8")
        )
        value = manifest["contracts"].get("token_census_sha256")
        if not isinstance(value, str):
            raise ValueError(f"{name} manifest lacks token census SHA-256")
        expected.add(value)
    if expected != {actual}:
        raise ValueError("returned token census differs from run manifests")
    if target.exists():
        if _sha256(target) != actual:
            raise ValueError("local canonical token census differs from return")
        os.chmod(target, 0o600)
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{target.name}.",
        suffix=".tmp",
        dir=target.parent,
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(source.read_bytes())
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, 0o600)
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)


def _ssh_script(
    ssh: SshCommand,
    script: str,
    *args: str,
    allowed_codes: tuple[int, ...] = (0,),
) -> subprocess.CompletedProcess[str]:
    _require_pinned(ssh)
    return _run(
        [*ssh.tokens, "bash", "-s", "--", *args],
        input_text=script,
        allowed_codes=allowed_codes,
    )


def install_stop_guard(ssh: SshCommand, state_root: str) -> str:
    """Install the minimal cost guard before any long-running setup."""

    _require_pinned(ssh)
    guard_root = validate_remote_path(f"{state_root}/guard")
    with tempfile.TemporaryDirectory(prefix="runpod-stop-guard-") as temporary:
        manifest = Path(temporary) / "SHA256SUMS"
        manifest.write_text(
            "".join(
                f"{_sha256(path)}  {path.name}\n" for path in STOP_GUARD_FILES
            ),
            encoding="utf-8",
        )
        _ssh_script(
            ssh,
            (
                "set -eu\n"
                "command -v curl >/dev/null\n"
                "command -v awk >/dev/null\n"
                "command -v nvidia-smi >/dev/null\n"
                "command -v python3 >/dev/null\n"
                "command -v sha256sum >/dev/null\n"
                'mkdir -p "$1"\n'
                'chmod 700 "$1"\n'
            ),
            guard_root,
        )
        _run(
            [
                "rsync",
                *RSYNC_ARCHIVE_FLAGS,
                "-e",
                ssh.remote_shell,
                "--",
                *(str(path) for path in STOP_GUARD_FILES),
                str(manifest),
                f"{ssh.destination}:{guard_root}/",
            ]
        )
        _ssh_script(
            ssh,
            'set -eu\ncd "$1"\nsha256sum --check SHA256SUMS\nsync\n',
            guard_root,
        )
    return guard_root


def attest_gpu(ssh: SshCommand, guard_root: str, state_root: str) -> None:
    """Require exact on-pod RTX 4090/24GB facts before private transfer."""

    _require_pinned(ssh)
    guard = validate_remote_path(guard_root)
    output = validate_remote_path(f"{state_root}/gpu-attestation.txt")
    _ssh_script(
        ssh,
        'set -eu\ncd "$1"\nbash gpu_attest.sh "$2"\n',
        guard,
        output,
    )
    print("Remote NVIDIA GeForce RTX 4090 24GB attestation succeeded")


def push(ssh: SshCommand, remote_root: str, state_root: str, dry_run: bool) -> None:
    _require_pinned(ssh, require_file=not dry_run)
    tracked = _tracked_paths()
    private = _private_paths() if dry_run else validate_private_artifacts()
    source_commit = _git("rev-parse", "HEAD")
    if _git("status", "--porcelain", "--untracked-files=no"):
        raise ValueError("tracked worktree must be clean before transfer")
    print(f"source commit: {source_commit}")
    print(f"tracked files: {len(tracked)}")
    print(f"private allowlisted files: {len(private)}")
    print("excluded tracked prefixes: " + ", ".join(EXCLUDED_TRACKED_PREFIXES))
    print(f"destination: {ssh.destination}:{remote_root}")
    if dry_run:
        missing = [
            relative for relative in private if not (REPOSITORY_ROOT / relative).is_file()
        ]
        if missing:
            print("missing private artifacts: " + ", ".join(missing))
        print(f"rsync remote shell: {ssh.remote_shell}")
        return

    with tempfile.TemporaryDirectory(prefix="runpod-transfer-") as temporary:
        temporary_path = Path(temporary)
        stage = temporary_path / "snapshot"
        stage.mkdir()
        selected = tuple(dict.fromkeys((*tracked, *private)))
        _copy_snapshot(stage, selected)
        manifest = temporary_path / "transfer-manifest.sha256"
        _write_hash_manifest(stage, selected, manifest)

        _ssh_script(
            ssh,
            """
set -eu
remote_root=$1
state_root=$2
if [ -e "$remote_root" ] &&
   [ -n "$(find "$remote_root" -mindepth 1 -maxdepth 1 -print -quit)" ]; then
  echo "remote repository destination is not empty: $remote_root" >&2
  exit 1
fi
mkdir -p "$remote_root" "$state_root/transfer"
chmod 700 "$state_root"
""",
            remote_root,
            state_root,
        )
        _run(
            [
                "rsync",
                *RSYNC_ARCHIVE_FLAGS,
                "-e",
                ssh.remote_shell,
                "--",
                f"{stage}/",
                f"{ssh.destination}:{remote_root}/",
            ]
        )
        _run(
            [
                "rsync",
                *RSYNC_ARCHIVE_FLAGS,
                "-e",
                ssh.remote_shell,
                "--",
                str(manifest),
                f"{ssh.destination}:{state_root}/transfer/transfer-manifest.sha256",
            ]
        )
        _ssh_script(
            ssh,
            """
set -eu
remote_root=$1
state_root=$2
source_commit=$3
cd "$remote_root"
sha256sum --check "$state_root/transfer/transfer-manifest.sha256"
git init -q -b runpod-source
git add -A
git -c user.name='RunPod Experiment' \
    -c user.email='runpod-experiment@localhost' \
    commit -q -m "Import experiment source $source_commit"
git diff --quiet --
git diff --cached --quiet --
printf '%s\n' "$source_commit" > "$state_root/transfer/local-source-commit.txt"
git rev-parse HEAD > "$state_root/transfer/pod-source-commit.txt"
sync
""",
            remote_root,
            state_root,
            source_commit,
        )
    print("transfer and remote SHA-256 verification succeeded")


def fetch(
    ssh: SshCommand,
    remote_root: str,
    state_root: str,
    runs_root: str,
    run_id: str,
    local_output: Path,
    dry_run: bool,
    recover_hashes: bool = False,
) -> None:
    _require_pinned(ssh, require_file=not dry_run)
    if not re.fullmatch(r"[A-Za-z0-9._-]+", run_id):
        raise ValueError("run ID contains unsupported characters")
    print(f"source: {ssh.destination}:{runs_root}/{run_id}")
    print(f"destination: {local_output}")
    if dry_run:
        return
    if local_output.exists() and any(local_output.iterdir()):
        raise FileExistsError(f"local output must be empty: {local_output}")
    local_output.mkdir(parents=True, exist_ok=True)
    remote_state = f"{state_root}/runs/{run_id}"
    verify = _ssh_script(
        ssh,
        """
set -u
remote_root=$1
runs_root=$2
state_root=$3
run_id=$4
recover_hashes=$5
cd "$remote_root"
if [ "$recover_hashes" = true ]; then
  .venv/bin/python scripts/runpod/verify_outputs.py \
    --runs-root "$runs_root/$run_id" --write-hashes
else
  .venv/bin/python scripts/runpod/verify_outputs.py \
    --runs-root "$runs_root/$run_id"
fi
status=$?
set -e
mkdir -p "$state_root/runs/$run_id"
git bundle create "$state_root/runs/$run_id/frozen-lock.bundle" HEAD
(
  cd "$state_root/runs/$run_id"
  sha256sum frozen-lock.bundle > frozen-lock.bundle.sha256
)
sync
exit "$status"
""",
        remote_root,
        runs_root,
        state_root,
        run_id,
        "true" if recover_hashes else "false",
        allowed_codes=(0, 2),
    )
    nonfinal = verify.returncode == 2
    for remote, local in (
        (f"{runs_root}/{run_id}/", local_output / "runs"),
        (f"{remote_state}/", local_output / "state"),
        (f"{state_root}/runtime-manifest.json", local_output / "runtime-manifest.json"),
        (
            f"{state_root}/frozen-token-census.json",
            local_output / "frozen-token-census.json",
        ),
    ):
        _run(
            [
                "rsync",
                *RSYNC_ARCHIVE_FLAGS,
                "--partial",
                "--checksum",
                "-e",
                ssh.remote_shell,
                "--",
                f"{ssh.destination}:{remote}",
                str(local),
            ]
        )
    _run(
        [
            sys.executable,
            str(Path(__file__).with_name("verify_outputs.py")),
            "--runs-root",
            str(local_output / "runs"),
            "--expected-run-id",
            run_id,
        ],
        allowed_codes=(0, 2),
    )
    bundle = local_output / "state/frozen-lock.bundle"
    expected = (
        local_output / "state/frozen-lock.bundle.sha256"
    ).read_text(encoding="utf-8").split()[0]
    if _sha256(bundle) != expected:
        raise ValueError("frozen-lock.bundle hash verification failed")
    install_returned_token_census(local_output)
    print("return sync and local SHA-256 verification succeeded")
    if nonfinal:
        print("warning: outputs are complete but non-final due to task failures")


def arm_stop_watcher(
    ssh: SshCommand,
    scripts_root: str,
    state_root: str,
    api_key: str,
    pod_id: str,
    max_seconds: int,
    dry_run: bool,
) -> None:
    _require_pinned(ssh, require_file=not dry_run)
    if not api_key:
        raise ValueError("RUNPOD_API_KEY must be supplied via environment")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", pod_id):
        raise ValueError("RUNPOD_POD_ID must be supplied via environment")
    if not 1 <= max_seconds <= 24 * 60 * 60:
        raise ValueError("max seconds must be between 1 and 86400")
    print(
        f"Would arm a detached stop watcher at {ssh.destination} "
        f"with a {max_seconds}-second deadline."
    )
    print("The API key is sent on standard input and is never written or printed.")
    if dry_run:
        return
    command = (
        f"cd {shlex.quote(scripts_root)} && "
        f"RUNPOD_STATE_ROOT={shlex.quote(state_root)} "
        f"bash arm_stop_watcher.sh {max_seconds}"
    )
    _run(
        [*ssh.tokens, command],
        input_text=f"{api_key}\n{pod_id}\n",
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--ssh-command",
        required=True,
        help="Exact ssh command copied from `runpodctl ssh info`.",
    )
    parser.add_argument("--pod-id", required=True)
    parser.add_argument("--allow-endpoint-change", action="store_true")
    parser.add_argument("--local-ssh-state", type=Path)
    parser.add_argument("--remote-root", default="/workspace/bachelor-thesis")
    parser.add_argument("--state-root", default="/workspace/runpod-state")
    parser.add_argument("--dry-run", action="store_true")
    subparsers = parser.add_subparsers(dest="operation", required=True)
    subparsers.add_parser("push")
    fetch_parser = subparsers.add_parser("fetch")
    fetch_parser.add_argument("--run-id", required=True)
    fetch_parser.add_argument("--runs-root", default="/workspace/thesis-runs")
    fetch_parser.add_argument("--local-output", type=Path, required=True)
    fetch_parser.add_argument(
        "--recover-hashes",
        action="store_true",
        help="Explicitly rebuild a missing hash manifest before fetch.",
    )
    arm_parser = subparsers.add_parser("arm-stop")
    arm_parser.add_argument("--max-seconds", type=int, default=64800)
    args = parser.parse_args()

    raw_ssh = parse_ssh_command(args.ssh_command)
    ssh = (
        preview_pinned_ssh(
            raw_ssh,
            args.pod_id,
            state_root=args.local_ssh_state,
        )
        if args.dry_run
        else pin_ssh_host(
            raw_ssh,
            args.pod_id,
            allow_endpoint_change=args.allow_endpoint_change,
            state_root=args.local_ssh_state,
        )
    )
    remote_root = validate_remote_path(args.remote_root)
    state_root = validate_remote_path(args.state_root)
    print(f"Pinned SSH: {shlex.join(ssh.tokens)}")
    if args.operation == "push":
        push(ssh, remote_root, state_root, args.dry_run)
    elif args.operation == "fetch":
        fetch(
            ssh,
            remote_root,
            state_root,
            validate_remote_path(args.runs_root),
            args.run_id,
            args.local_output,
            args.dry_run,
            args.recover_hashes,
        )
    else:
        arm_stop_watcher(
            ssh,
            validate_remote_path(f"{remote_root}/scripts/runpod"),
            state_root,
            os.environ.get("RUNPOD_API_KEY", ""),
            args.pod_id,
            args.max_seconds,
            args.dry_run,
        )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        print(f"{type(error).__name__}: {error}", file=sys.stderr)
        raise SystemExit(1) from error
