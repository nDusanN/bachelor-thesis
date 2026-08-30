from __future__ import annotations

from scripts.azure.preflight import _quota_available, _quota_record


def test_azure_preflight_finds_total_and_gpu_family_quota():
    usage = [
        {
            "currentValue": 2,
            "limit": 20,
            "name": {
                "value": "cores",
                "localizedValue": "Total Regional vCPUs",
            },
        },
        {
            "currentValue": 0,
            "limit": 4,
            "name": {
                "value": "standardNCASv3_T4Family",
                "localizedValue": "Standard NCASv3_T4 Family vCPUs",
            },
        },
    ]
    total = _quota_record(usage, family=False)
    family = _quota_record(usage, family=True)
    assert _quota_available(total, 4)
    assert _quota_available(family, 4)
    assert not _quota_available(family, 5)
