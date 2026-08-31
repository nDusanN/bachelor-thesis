from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from types import SimpleNamespace
from pathlib import Path

import pytest
from pydantic import ValidationError

from src.reviewer.config import ContextPolicy, load_experiment_config
from src.reviewer.ollama_client import OllamaClient, OllamaModel
from src.reviewer.preflight import (
    PreflightError,
    _context_exclusions,
    _reconcile_census_eligibility,
    _validate_eligibility_coverage,
    build_schedule,
    preflight_experiment,
)
from src.reviewer.preprocessing import preprocess_code
from src.reviewer.prompting import PROMPT_BUILDERS
from src.reviewer.reviewer import prepare_review
from src.reviewer.schemas.census import (
    TokenCensus,
    TokenCensusEntry,
    TokenCensusModel,
)
from src.reviewer.schemas.run import ModelSnapshot, RequestSnapshot
from src.reviewer.token_census import (
    _expected_request,
    census_exclusions,
    token_census_format_sha256,
    validate_census_models,
)
from src.reviewer.token_census_generation import (
    CENSUS_PREPARATION_RUNTIME_KEYS,
    _count_expected_prompt,
    _preparation_environ,
    generate_token_census,
)


ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATHS = {
    "primary_matrix": ROOT / "experiments/configs/primary_matrix.yaml",
    "stability_subset": ROOT / "experiments/configs/stability_subset.yaml",
    "ablation_context_reduction": (
        ROOT / "experiments/configs/ablation_context_reduction.yaml"
    ),
}
MODEL_TAGS = {
    "model_1": "qwen2.5-coder:7b",
    "model_2": "codellama:7b-instruct",
    "model_3": "llama3.1:8b",
}


def live_runpod_environment() -> dict[str, str]:
    return {
        "OLLAMA_MODEL_1": MODEL_TAGS["model_1"],
        "OLLAMA_MODEL_2": MODEL_TAGS["model_2"],
        "OLLAMA_MODEL_3": MODEL_TAGS["model_3"],
        "CLOUD_PROVIDER": "runpod",
        "CLOUD_REGION": "test-region",
        "CLOUD_VM_SKU": "NVIDIA GeForce RTX 4090",
        "CLOUD_PURCHASE_MODEL": "on-demand",
        "RUNPOD_HOURLY_COST_USD": "0.74",
        "RUNPOD_IMAGE_REF": "runpod/pytorch:test-pinned",
        "RUNPOD_TEMPLATE_ID": "test-template",
        "RUNPOD_NETWORK_VOLUME_ID": "test-volume",
        "OLLAMA_INSTALLER_SHA256": "a" * 64,
        "EXPERIMENT_ENVIRONMENT_ID": "test-runpod-runtime",
        "PROMPT_CONFIG_TEST_INPUT": "retained",
    }


def test_census_prompt_preparation_sanitizes_only_runtime_identity() -> None:
    environment = live_runpod_environment()
    prepared = _preparation_environ(environment)
    assert not CENSUS_PREPARATION_RUNTIME_KEYS & prepared.keys()
    assert prepared["OLLAMA_MODEL_1"] == MODEL_TAGS["model_1"]
    assert prepared["PROMPT_CONFIG_TEST_INPUT"] == "retained"

    result = preflight_experiment(
        ROOT / "experiments/configs/smoke.yaml",
        online=False,
        environ=prepared,
    )
    assert result.runtime.cloud_provider is None
    assert result.runtime.execution_environment_id == "unlabeled-local"

    with pytest.raises(ValidationError, match="GPU fingerprint"):
        preflight_experiment(
            ROOT / "experiments/configs/smoke.yaml",
            online=False,
            environ=environment,
        )


def test_census_records_live_string_envelope_overflow_as_capacity_fact(
    monkeypatch: pytest.MonkeyPatch,
):
    encoded = json.dumps(
        {
            "error": {
                "code": 400,
                "message": (
                    "request (50223 tokens) exceeds the available context size "
                    "(32768 tokens), try increasing it"
                ),
                "type": "exceed_context_size_error",
                "n_prompt_tokens": 50_223,
                "n_ctx": 32_768,
            }
        }
    )

    class Response:
        status_code = 400
        text = ""

        def json(self):
            return {"error": encoded}

    monkeypatch.setattr(
        "src.reviewer.ollama_client.requests.request",
        lambda *_args, **_kwargs: Response(),
    )

    assert _count_expected_prompt(
        OllamaClient("http://127.0.0.1:11434"),
        {
            "model_tag": MODEL_TAGS["model_1"],
            "system": "system",
            "user": "user",
        },
        options={"num_ctx": 8_192},
        schema={"type": "object"},
        probe_context_length=32_768,
        timeout_s=30,
    ) == (50_223, True)


@pytest.mark.parametrize("preprocess", ["raw", "context_reduction"])
def test_preexcluded_census_requests_keep_exact_full_prompt(
    preprocess: str,
) -> None:
    code = (
        "def retained():\n"
        "    return 1\n"
        + "".join(
            f"temporary_value_{index} = '{'x' * 40}'\n"
            for index in range(40)
        )
    )
    preprocessed = preprocess_code(preprocess, code)
    prepared = prepare_review(
        code,
        preprocess=preprocess,
        prompt="zero_shot",
        context_policy=ContextPolicy(
            max_source_chars=1_000,
            max_prompt_chars=90_000,
        ),
        preprocessed=preprocessed,
    )
    direct_system, direct_user = PROMPT_BUILDERS["zero_shot"](
        preprocessed.text
    )
    assert prepared.excluded
    assert prepared.exclusion_reason is not None
    assert prepared.exclusion_reason.startswith("source has ")
    assert prepared.system == direct_system
    assert prepared.user == direct_user
    assert prepared.system
    assert prepared.user
    assert prepared.system_sha256 == hashlib.sha256(
        direct_system.encode("utf-8")
    ).hexdigest()
    assert prepared.user_sha256 == hashlib.sha256(
        direct_user.encode("utf-8")
    ).hexdigest()

    request = request_snapshot(
        "REQ-0000000000000001",
        "oversized-sample",
        "model_1_full",
        prepared,
    ).model_copy(
        update={
            "directly_excluded": True,
            "direct_exclusion_reason": prepared.exclusion_reason,
        }
    )
    expected = _expected_request(
        experiment="ablation_context_reduction",
        config_sha256="a" * 64,
        variant=SimpleNamespace(model_slot="model_1"),
        request=request,
        prepared=prepared,
        model_tag=MODEL_TAGS["model_1"],
    )
    assert expected["system"] == direct_system
    assert expected["user"] == direct_user
    assert expected["system_prompt_sha256"] == prepared.system_sha256
    assert expected["user_prompt_sha256"] == prepared.user_sha256

    with pytest.raises(ValueError, match="prompt identity differs"):
        _expected_request(
            experiment="ablation_context_reduction",
            config_sha256="a" * 64,
            variant=SimpleNamespace(model_slot="model_1"),
            request=request.model_copy(
                update={"user_prompt_sha256": "0" * 64}
            ),
            prepared=prepared,
            model_tag=MODEL_TAGS["model_1"],
        )
    blank = replace(
        prepared,
        system="",
        user="",
        system_sha256=hashlib.sha256(b"").hexdigest(),
        user_sha256=hashlib.sha256(b"").hexdigest(),
        prompt_char_count=0,
        prompt_byte_count=0,
    )
    with pytest.raises(ValueError, match="blank rendered prompt"):
        _expected_request(
            experiment="ablation_context_reduction",
            config_sha256="a" * 64,
            variant=SimpleNamespace(model_slot="model_1"),
            request=request,
            prepared=blank,
            model_tag=MODEL_TAGS["model_1"],
        )


def census_models() -> list[TokenCensusModel]:
    return [
        TokenCensusModel(
            slot=slot,
            tag=tag,
            digest=f"digest-{slot}",
            quantization="Q4_K_M",
            advertised_context_length=32_768,
        )
        for slot, tag in MODEL_TAGS.items()
    ]


def request_snapshot(
    request_id: str,
    sample_id: str,
    variant: str,
    prepared,
) -> RequestSnapshot:
    return RequestSnapshot(
        request_id=request_id,
        sample_id=sample_id,
        variant=variant,
        preprocess=prepared.preprocess,
        preprocessor_version=prepared.preprocessed.version,
        prompt=prepared.prompt,
        preprocessed_sha256=prepared.preprocessed.sha256,
        system_prompt_sha256=prepared.system_sha256,
        user_prompt_sha256=prepared.user_sha256,
        source_line_count=prepared.preprocessed.source_line_count,
        source_char_count=prepared.preprocessed.source_char_count,
        included_source_line_count=len(
            prepared.preprocessed.included_source_lines
        ),
        excluded_source_line_ranges=[],
        prompt_char_count=prepared.prompt_char_count,
        prompt_byte_count=prepared.prompt_byte_count,
        preprocessor_metadata=prepared.preprocessed.metadata,
        truncated=False,
        directly_excluded=False,
        direct_exclusion_reason=None,
    )


def census_entry(
    *,
    experiment: str,
    config_sha: str,
    request: RequestSnapshot,
    model_slot: str,
    prompt_tokens: int,
) -> TokenCensusEntry:
    return TokenCensusEntry(
        experiment=experiment,
        config_source_sha256=config_sha,
        request_id=request.request_id,
        sample_id=request.sample_id,
        variant=request.variant,
        model_slot=model_slot,
        model_tag=MODEL_TAGS[model_slot],
        system_prompt_sha256=request.system_prompt_sha256,
        user_prompt_sha256=request.user_prompt_sha256,
        prompt_tokens=prompt_tokens,
        probe_context_overflow=False,
        eligible=prompt_tokens <= 6_656,
    )


def complete_census(entries: list[TokenCensusEntry]) -> TokenCensus:
    return TokenCensus(
        schema_version="token-census-v1.0.0",
        status="complete",
        created_at="2026-08-31T00:00:00+00:00",
        git_commit_sha="a" * 40,
        ollama_version="0.33.2",
        truncate=False,
        probe_context_lengths={
            "primary_matrix": 16_384,
            "ablation_context_reduction": 32_768,
        },
        probe_output_tokens=1,
        final_context_length=8_192,
        final_output_tokens=1_536,
        input_budget_tokens=6_656,
        format_schema_sha256=token_census_format_sha256(),
        models=census_models(),
        entries=entries,
    )


def test_census_model_validation_allows_the_slots_used_by_one_experiment() -> None:
    census = complete_census(
        [
            TokenCensusEntry(
                experiment=experiment,
                config_source_sha256="b" * 64,
                request_id=f"REQ-{index:016x}",
                sample_id=f"sample-{index}",
                variant=f"variant_{index}",
                model_slot="model_1",
                model_tag=MODEL_TAGS["model_1"],
                system_prompt_sha256="c" * 64,
                user_prompt_sha256="d" * 64,
                prompt_tokens=100,
                probe_context_overflow=False,
                eligible=True,
            )
            for index, experiment in enumerate(
                (
                    "primary_matrix",
                    "ablation_context_reduction",
                ),
                start=1,
            )
        ]
    )
    selected = census.models[0]
    validate_census_models(
        census,
        ollama_version=census.ollama_version,
        models=[
            ModelSnapshot(
                slot=selected.slot,
                requested_tag=selected.tag,
                resolved_tag=selected.tag,
                digest=selected.digest,
                digest_exposed=True,
                modified_at=None,
                family=None,
                parameter_size=None,
                quantization_level=selected.quantization,
                model_context_length=selected.advertised_context_length,
                vram_fit_assessment="unknown",
            )
        ],
    )


def test_census_is_content_free_and_eligibility_is_derived():
    prepared = prepare_review(
        "value = 1\n",
        preprocess="raw",
        prompt="zero_shot",
    )
    entries = [
        census_entry(
            experiment=experiment,
            config_sha=character * 64,
            request=request_snapshot(
                f"REQ-{index:016x}",
                f"sample-{index}",
                {
                    "primary_matrix": "model_1_baseline",
                    "ablation_context_reduction": "model_1_full",
                }[experiment],
                prepared,
            ),
            model_slot="model_1",
            prompt_tokens=6_000,
        )
        for index, (experiment, character) in enumerate(
            (
                ("primary_matrix", "a"),
                ("ablation_context_reduction", "c"),
            ),
            start=1,
        )
    ]
    census = complete_census(entries)
    serialized = census.model_dump(mode="json")
    assert set(serialized["entries"][0]) == {
        "experiment",
        "config_source_sha256",
        "request_id",
        "sample_id",
        "variant",
        "model_slot",
        "model_tag",
        "system_prompt_sha256",
        "user_prompt_sha256",
        "prompt_tokens",
        "probe_context_overflow",
        "eligible",
    }
    tampered = census.model_dump(mode="json")
    tampered["entries"][0]["eligible"] = False
    with pytest.raises(ValidationError, match="eligibility"):
        TokenCensus.model_validate(tampered)
    tampered = census.model_dump(mode="json")
    tampered["entries"][0]["raw_prompt"] = "forbidden"
    with pytest.raises(ValidationError, match="Extra inputs"):
        TokenCensus.model_validate(tampered)


def test_census_exclusions_are_model_specific_then_pairing_aware():
    config = load_experiment_config(CONFIG_PATHS["primary_matrix"])
    prepared = prepare_review(
        "value = 1\n",
        preprocess="raw",
        prompt="zero_shot",
    )
    request = request_snapshot(
        "REQ-0000000000000001",
        "sample-one",
        "model_1_baseline",
        prepared,
    )
    entries = [
        census_entry(
            experiment="primary_matrix",
            config_sha="a" * 64,
            request=request,
            model_slot="model_1",
            prompt_tokens=7_220,
        ),
        census_entry(
            experiment="ablation_context_reduction",
            config_sha="c" * 64,
            request=request.model_copy(
                update={
                    "request_id": "REQ-0000000000000003",
                    "variant": "model_1_full",
                }
            ),
            model_slot="model_1",
            prompt_tokens=6_000,
        ),
    ]
    census = complete_census(entries)
    direct = census_exclusions(
        census,
        config=config,
        config_source_sha256="a" * 64,
        requests=[request],
        prepared={("model_1_baseline", "sample-one"): prepared},
        model_tags=MODEL_TAGS,
    )
    assert direct == {
        ("model_1_baseline", "sample-one"): (
            "frozen token census: 7220 tokens exceed "
            "6656 input-token budget"
        )
    }

    sample = SimpleNamespace(sample_id="sample-one", length_band="long")
    prepared_all = {
        (variant.name, "sample-one"): prepared
        for variant in config.variants
    }
    assert _context_exclusions(
        config,
        [sample],
        prepared_all,
        direct,
    ) == {
        ("model_1_baseline", "sample-one"): (
            "direct context exclusion: frozen token census: "
            "7220 tokens exceed 6656 input-token budget"
        )
    }

    stability = load_experiment_config(CONFIG_PATHS["stability_subset"])
    stability_prepared = {
        (variant.name, "sample-one"): prepared
        for variant in stability.variants
    }
    stability_request = request.model_copy(
        update={
            "request_id": "REQ-0000000000000002",
            "variant": "model_1_repeat",
        }
    )
    stability_direct = census_exclusions(
        census,
        config=stability,
        config_source_sha256="b" * 64,
        requests=[stability_request],
        prepared={("model_1_repeat", "sample-one"): prepared},
        model_tags=MODEL_TAGS,
        primary_config_source_sha256="a" * 64,
    )
    assert stability_direct == {
        ("model_1_repeat", "sample-one"): (
            "frozen primary-baseline token census: 7220 tokens exceed "
            "6656 input-token budget"
        )
    }
    paired = _context_exclusions(
        stability,
        [sample],
        stability_prepared,
        stability_direct,
    )
    assert set(paired) == {
        (variant.name, "sample-one") for variant in stability.variants
    }
    with pytest.raises(PreflightError, match="fewer than two"):
        _validate_eligibility_coverage(config, [sample], {})


def test_validated_census_eligibility_overrides_only_coarse_exclusion():
    config = load_experiment_config(CONFIG_PATHS["primary_matrix"])
    variant = next(
        candidate
        for candidate in config.variants
        if candidate.name == "model_3_baseline"
    )
    sample = SimpleNamespace(
        sample_id="asp1-dz1-2020-014",
        length_band="medium",
    )
    full_prompt = prepare_review(
        "value = 1\n",
        preprocess=variant.preprocess,
        prompt=variant.prompt,
    )
    coarse = replace(
        full_prompt,
        excluded=True,
        exclusion_reason="source has 20072 characters; limit is 18000",
    )
    request = request_snapshot(
        "REQ-0000000000000001",
        sample.sample_id,
        variant.name,
        coarse,
    ).model_copy(
        update={
            "directly_excluded": True,
            "direct_exclusion_reason": coarse.exclusion_reason,
        }
    )
    key = (variant.name, sample.sample_id)
    context_config = SimpleNamespace(
        variants=[variant],
        research_question="PRIMARY",
    )
    original_identity = (
        request.request_id,
        request.system_prompt_sha256,
        request.user_prompt_sha256,
        request.prompt_char_count,
        request.prompt_byte_count,
    )

    assert key in _context_exclusions(
        context_config,
        [sample],
        {key: coarse},
        None,
    )
    census = complete_census(
        [
            census_entry(
                experiment="primary_matrix",
                config_sha="a" * 64,
                request=request,
                model_slot=variant.model_slot,
                prompt_tokens=6_488,
            ),
            census_entry(
                experiment="ablation_context_reduction",
                config_sha="b" * 64,
                request=request.model_copy(
                    update={
                        "request_id": "REQ-0000000000000002",
                        "variant": "model_1_full",
                    }
                ),
                model_slot="model_1",
                prompt_tokens=6_000,
            ),
        ]
    )
    validated_token_exclusions = census_exclusions(
        census,
        config=config,
        config_source_sha256="a" * 64,
        requests=[request],
        prepared={key: coarse},
        model_tags=MODEL_TAGS,
    )
    assert validated_token_exclusions == {}
    reconciled, reconciled_requests = _reconcile_census_eligibility(
        {key: coarse},
        {key: request},
        validated_token_exclusions,
    )
    assert not reconciled[key].excluded
    assert reconciled[key].exclusion_reason is None
    assert not reconciled_requests[key].directly_excluded
    assert reconciled_requests[key].direct_exclusion_reason is None
    assert (
        reconciled_requests[key].request_id,
        reconciled_requests[key].system_prompt_sha256,
        reconciled_requests[key].user_prompt_sha256,
        reconciled_requests[key].prompt_char_count,
        reconciled_requests[key].prompt_byte_count,
    ) == original_identity
    assert _context_exclusions(
        context_config,
        [sample],
        reconciled,
        validated_token_exclusions,
    ) == {}

    minimal_config = SimpleNamespace(
        variants=[variant],
        execution=SimpleNamespace(
            order="sequential",
            order_seed=1,
            repetitions=1,
            warmup_runs=0,
        ),
        diagnostic_context_overflow_bands=[],
        score_predictions=True,
    )
    schedule = build_schedule(
        minimal_config,
        [sample],
        reconciled_requests,
        {variant.model_slot: MODEL_TAGS[variant.model_slot]},
        validated_token_exclusions,
    )
    assert len(schedule) == 1
    assert schedule[0].included_in_metrics
    assert not schedule[0].excluded

    drifted_value = census.model_dump(mode="json")
    drifted_value["entries"][0]["user_prompt_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="identity drift"):
        census_exclusions(
            TokenCensus.model_validate(drifted_value),
            config=config,
            config_source_sha256="a" * 64,
            requests=[request],
            prepared={key: coarse},
            model_tags=MODEL_TAGS,
        )
    assert coarse.excluded

    token_reason = (
        "frozen token census: 7000 tokens exceed 6656 input-token budget"
    )
    token_prepared, token_requests = _reconcile_census_eligibility(
        {key: coarse},
        {key: request},
        {key: token_reason},
    )
    assert token_prepared[key].excluded
    assert token_prepared[key].exclusion_reason == token_reason
    assert token_requests[key].directly_excluded
    assert token_requests[key].direct_exclusion_reason == token_reason
    assert _context_exclusions(
        context_config,
        [sample],
        token_prepared,
        {key: token_reason},
    )[key] == f"direct context exclusion: {token_reason}"


def test_census_generation_resumes_without_storing_prompt_content(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    from src.reviewer import token_census_generation

    source = "secret_source_value = 1\n" + "".join(
        f"value_{index} = '{'x' * 40}'\n" for index in range(40)
    )
    prepared = prepare_review(
        source,
        preprocess="raw",
        prompt="zero_shot",
        context_policy=ContextPolicy(
            max_source_chars=1_000,
            max_prompt_chars=90_000,
        ),
    )
    assert prepared.excluded
    assert prepared.system and prepared.user
    configs = {
        name: load_experiment_config(path)
        for name, path in CONFIG_PATHS.items()
    }
    fake_results = {}
    for index, (name, config) in enumerate(configs.items(), start=1):
        variant = config.variants[0]
        request = request_snapshot(
            f"REQ-{index:016x}",
            f"sample-{index}",
            variant.name,
            prepared,
        )
        fake_results[path := CONFIG_PATHS[name].resolve()] = SimpleNamespace(
            config=config,
            requests=[request],
            prepared={(variant.name, request.sample_id): prepared},
            config_source_sha256=f"{index:x}" * 64,
        )
    monkeypatch.setattr(
        token_census_generation,
        "git_snapshot",
        lambda: SimpleNamespace(dirty=False, commit_sha="a" * 40),
    )
    preparation_environments: list[dict[str, str]] = []

    def fake_preflight(path, **kwargs):
        preparation_environments.append(kwargs["environ"])
        return fake_results[Path(path).resolve()]

    monkeypatch.setattr(
        token_census_generation,
        "preflight_experiment",
        fake_preflight,
    )

    class FakeCensusClient:
        def __init__(
            self,
            fail_after: int | None = None,
            *,
            unstable_counts: bool = False,
        ):
            self.calls = 0
            self.fail_after = fail_after
            self.unstable_counts = unstable_counts
            self.probe_contexts: list[int] = []
            self.prompts: list[tuple[str, str]] = []

        def version(self):
            return "0.33.2"

        def inspect_model(self, tag):
            slot = next(
                (
                    slot_name
                    for slot_name, value in MODEL_TAGS.items()
                    if value == tag
                ),
                None,
            )
            if tag == "qwen2.5-coder:7b-alternate":
                slot = "model_1"
            assert slot is not None
            return OllamaModel(
                name=tag,
                digest=f"digest-{slot}",
                size=1,
                modified_at=None,
                family="test",
                parameter_size="7B",
                quantization_level="Q4_K_M",
                context_length=32_768,
            )

        def count_prompt_tokens(self, *_args, **kwargs):
            self.calls += 1
            assert _args[1].strip()
            assert _args[2].strip()
            self.prompts.append((_args[1], _args[2]))
            self.probe_contexts.append(kwargs["probe_context_length"])
            if self.fail_after is not None and self.calls > self.fail_after:
                raise RuntimeError("interrupted")
            return 6_000 + self.calls if self.unstable_counts else 6_001

    output = tmp_path / "census.json"
    progress = tmp_path / "progress.json"
    environment = live_runpod_environment()
    with pytest.raises(ValueError, match="cache-sensitive"):
        generate_token_census(
            tmp_path / "unstable.json",
            tmp_path / "unstable-progress.json",
            client=FakeCensusClient(unstable_counts=True),
            environ=environment,
        )
    with pytest.raises(RuntimeError, match="interrupted"):
        generate_token_census(
            output,
            progress,
            client=FakeCensusClient(fail_after=3),
            environ=environment,
        )
    progress_value = json.loads(progress.read_text(encoding="utf-8"))
    assert len(progress_value["entries"]) == 1
    assert "secret_source_value" not in progress.read_text(encoding="utf-8")

    resumed_client = FakeCensusClient()
    census = generate_token_census(
        output,
        progress,
        client=resumed_client,
        environ=environment,
    )
    assert len(census.entries) == 2
    assert set(resumed_client.probe_contexts) == {16_384, 32_768}
    assert set(resumed_client.prompts) == {(prepared.system, prepared.user)}
    assert not progress.exists()
    raw_output = output.read_text(encoding="utf-8")
    assert "secret_source_value" not in raw_output
    assert all("system" not in entry for entry in json.loads(raw_output)["entries"])
    assert all(
        not CENSUS_PREPARATION_RUNTIME_KEYS & prepared_environment.keys()
        for prepared_environment in preparation_environments
    )
    assert all(
        prepared_environment["OLLAMA_MODEL_1"] == MODEL_TAGS["model_1"]
        and prepared_environment["PROMPT_CONFIG_TEST_INPUT"] == "retained"
        for prepared_environment in preparation_environments
    )
    assert "test-runpod-runtime" not in raw_output
    assert "test-volume" not in raw_output

    alternate_environment = dict(environment)
    alternate_environment["OLLAMA_MODEL_1"] = "qwen2.5-coder:7b-alternate"
    alternate = generate_token_census(
        tmp_path / "alternate-census.json",
        tmp_path / "alternate-progress.json",
        client=FakeCensusClient(),
        environ=alternate_environment,
    )
    assert next(
        model for model in alternate.models if model.slot == "model_1"
    ).tag == "qwen2.5-coder:7b-alternate"
    assert {
        entry.model_tag
        for entry in alternate.entries
        if entry.model_slot == "model_1"
    } == {"qwen2.5-coder:7b-alternate"}
