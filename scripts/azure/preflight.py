"""Read-only Azure quota/capacity preflight for the approved GPU fallback."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPOSITORY_ROOT))

from src.reviewer.artifacts import atomic_write_json


def _az_json(arguments: list[str]) -> object:
    try:
        result = subprocess.run(
            ["az", *arguments, "--output", "json"],
            capture_output=True,
            text=True,
            timeout=120,
            check=True,
        )
    except FileNotFoundError as error:
        raise RuntimeError("Azure CLI 'az' is not installed") from error
    except subprocess.CalledProcessError as error:
        detail = error.stderr.strip() or error.stdout.strip()
        raise RuntimeError(f"az {' '.join(arguments)} failed: {detail}") from error
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise RuntimeError(f"az {' '.join(arguments)} returned invalid JSON") from error


def _normalized_name(record: dict[str, object]) -> str:
    name = record.get("name")
    values: list[str] = []
    if isinstance(name, dict):
        values.extend(
            value for value in name.values() if isinstance(value, str)
        )
    local_name = record.get("localName")
    if isinstance(local_name, str):
        values.append(local_name)
    return re.sub(r"[^a-z0-9]", "", " ".join(values).casefold())


def _quota_record(
    usage: list[dict[str, object]],
    *,
    family: bool,
) -> dict[str, object] | None:
    for record in usage:
        normalized = _normalized_name(record)
        if family and "ncas" in normalized and "t4" in normalized:
            return record
        if not family and (
            normalized == "cores"
            or "totalregionalvcpus" in normalized
            or "totalregionalcores" in normalized
        ):
            return record
    return None


def _quota_available(record: dict[str, object] | None, required: int) -> bool:
    if record is None:
        return False
    current = record.get("currentValue")
    limit = record.get("limit")
    return (
        isinstance(current, int)
        and isinstance(limit, int)
        and limit - current >= required
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Read-only quota/capacity report. This script never creates Azure resources."
        )
    )
    parser.add_argument("--subscription", required=True)
    parser.add_argument("--location", default="westeurope")
    parser.add_argument("--sku", default="Standard_NC4as_T4_v3")
    parser.add_argument("--required-vcpus", type=int, default=4)
    parser.add_argument("--hourly-rate-usd", type=float, default=0.658)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("experiments/results/azure-preflight.json"),
    )
    args = parser.parse_args()
    if args.required_vcpus < 1 or args.hourly_rate_usd <= 0:
        raise SystemExit("required-vcpus and hourly-rate-usd must be positive")

    account = _az_json(
        ["account", "show", "--subscription", args.subscription]
    )
    versions = _az_json(["version"])
    usage_raw = _az_json(
        [
            "vm",
            "list-usage",
            "--subscription",
            args.subscription,
            "--location",
            args.location,
        ]
    )
    sku_raw = _az_json(
        [
            "vm",
            "list-skus",
            "--location",
            args.location,
            "--size",
            args.sku,
            "--all",
            "--subscription",
            args.subscription,
        ]
    )
    if not isinstance(usage_raw, list) or not all(
        isinstance(record, dict) for record in usage_raw
    ):
        raise RuntimeError("Azure usage response has an unexpected shape")
    if not isinstance(sku_raw, list) or not all(
        isinstance(record, dict) for record in sku_raw
    ):
        raise RuntimeError("Azure SKU response has an unexpected shape")

    usage: list[dict[str, object]] = usage_raw
    skus: list[dict[str, object]] = sku_raw
    total = _quota_record(usage, family=False)
    family = _quota_record(usage, family=True)
    matching_skus = [record for record in skus if record.get("name") == args.sku]
    restrictions = [
        restriction
        for record in matching_skus
        for restriction in (
            record.get("restrictions")
            if isinstance(record.get("restrictions"), list)
            else []
        )
    ]
    checks = {
        "total_regional_vcpu_quota": _quota_available(total, args.required_vcpus),
        "ncast4_vcpu_family_quota": _quota_available(
            family, args.required_vcpus
        ),
        "sku_listed": bool(matching_skus),
        "sku_has_no_subscription_restrictions": not restrictions,
    }
    report = {
        "schema_version": "azure-preflight-v1.0.0",
        "created_at": datetime.now(UTC).isoformat(),
        "read_only": True,
        "provisions_resources": False,
        "subscription": account,
        "azure_cli_versions": versions,
        "location": args.location,
        "sku": args.sku,
        "required_vcpus": args.required_vcpus,
        "quota": {
            "total_regional": total,
            "ncast4_family": family,
        },
        "sku_records": matching_skus,
        "restrictions": restrictions,
        "checks": checks,
        "ready": all(checks.values()),
        "author_supplied_hourly_rate_usd": args.hourly_rate_usd,
        "price_warning": (
            "Recheck live PAYG retail pricing and billing currency before provisioning."
        ),
    }
    atomic_write_json(args.output, report)
    print(json.dumps(report, indent=2, sort_keys=True))
    if not report["ready"]:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
