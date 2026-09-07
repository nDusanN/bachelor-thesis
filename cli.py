"""Operator CLI for local, reproducible Ollama evaluation."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import typer
from rich import print as rprint


sys.path.insert(0, str(Path(__file__).parent / "src"))

from reviewer.analysis import analyze_run  # noqa: E402
from reviewer.artifacts import atomic_write_json  # noqa: E402
from reviewer.estimation import estimate_execution_time  # noqa: E402
from reviewer.experiment import run_experiment  # noqa: E402
from reviewer.hardware import hardware_feasibility_report  # noqa: E402
from reviewer.preflight import preflight_experiment  # noqa: E402
from reviewer.posthoc_analysis import (  # noqa: E402
    analyze_fetched_results,
    build_ambiguity_packet,
)
from reviewer.publication import generate_publication  # noqa: E402
from reviewer.result_bundle import verify_fetched_bundle  # noqa: E402
from reviewer.reviewer import run_review  # noqa: E402
from reviewer.thesis_document import (  # noqa: E402
    build_thesis_document,
    validate_thesis_sources,
)


app = typer.Typer(add_completion=False, no_args_is_help=True)


def _print_error(error: BaseException) -> None:
    rprint(f"[red]{type(error).__name__}:[/red] {error}")


@app.command()
def review(
    path: Path,
    model: str = typer.Option(..., "--model", help="Exact installed Ollama tag."),
    preprocess: str = typer.Option("raw", "--preprocess"),
    prompt: str = typer.Option("zero_shot", "--prompt"),
):
    """Review one file; never substitutes a default model tag."""

    try:
        code = path.read_text(encoding="utf-8")
        result = run_review(
            code,
            model=model,
            preprocess=preprocess,
            prompt=prompt,
        )
    except (OSError, ValueError, RuntimeError) as error:
        _print_error(error)
        raise typer.Exit(1) from error
    if not result.is_valid:
        kind = result.error_type or "ReviewFailure"
        rprint(f"[red]{kind}:[/red] {result.error}")
        if result.raw_output:
            rprint(result.raw_output)
        raise typer.Exit(1)
    assert result.result is not None
    rprint(json.dumps(result.result.model_dump(mode="json"), indent=2))
    rprint(
        f"[dim]latency={result.latency_s:.2f}s "
        f"tokens={result.prompt_tokens}->{result.completion_tokens}[/dim]"
    )


@app.command("preflight")
def preflight_command(
    config: Path,
    offline: bool = typer.Option(
        False,
        "--offline",
        help="Validate config, data, prompts, and schedule without contacting Ollama.",
    ),
    allow_dirty: bool = typer.Option(False, "--allow-dirty"),
    output: Path | None = typer.Option(None, "--output"),
):
    """Emit the dataset, hardware, runtime, model, and schedule preflight report."""

    try:
        result = preflight_experiment(
            config,
            online=not offline,
            allow_dirty=allow_dirty,
        )
    except (OSError, ValueError, RuntimeError) as error:
        _print_error(error)
        raise typer.Exit(1) from error
    report = result.report()
    if output is not None:
        atomic_write_json(output, report)
        rprint(f"[green]Wrote preflight report:[/green] {output}")
    rprint(json.dumps(report, indent=2, sort_keys=True))


@app.command("run")
def run_command(
    config: Path,
    run_dir: Path | None = typer.Option(None, "--run-dir"),
    dry_run: bool = typer.Option(False, "--dry-run"),
    resume: bool = typer.Option(False, "--resume"),
    retry_failed: bool = typer.Option(False, "--retry-failed"),
    allow_dirty: bool = typer.Option(False, "--allow-dirty"),
):
    """Run or resume one immutable experiment."""

    rprint("[dim]Validating config, data, prompts, and runtime...[/dim]")
    try:
        outcome = run_experiment(
            config,
            run_dir=run_dir,
            dry_run=dry_run,
            resume=resume,
            retry_failed=retry_failed,
            allow_dirty=allow_dirty,
            progress=(
                None
                if dry_run
                else lambda index, total, status: rprint(
                    f"[{index}/{total}] {status}"
                )
            ),
        )
    except (OSError, ValueError, RuntimeError) as error:
        _print_error(error)
        raise typer.Exit(1) from error
    if dry_run:
        rprint(json.dumps(outcome.preflight.report(), indent=2, sort_keys=True))
        return
    assert outcome.summary is not None and outcome.run_dir is not None
    rprint(f"[green]Run artifacts:[/green] {outcome.run_dir}")
    rprint(json.dumps(outcome.summary.model_dump(mode="json"), indent=2))


@app.command()
def analyze(
    run_dir: Path,
    adjudications: Path | None = typer.Option(None, "--adjudications"),
    resamples: int = typer.Option(10_000, "--resamples", min=1_000),
    seed: int = typer.Option(20260820, "--seed"),
    output: Path | None = typer.Option(None, "--output"),
):
    """Produce final metrics and predeclared paired tests from a complete run."""

    try:
        result = analyze_run(
            run_dir,
            adjudications_path=adjudications,
            resamples=resamples,
            seed=seed,
        )
    except (OSError, ValueError, RuntimeError) as error:
        _print_error(error)
        raise typer.Exit(1) from error
    if output is not None:
        atomic_write_json(output, result)
    rprint(json.dumps(result, indent=2, sort_keys=True))


@app.command()
def estimate(
    smoke_run_dir: Path,
    configs: list[Path] = typer.Argument(...),
    hourly_rate_usd: float | None = typer.Option(None, "--hourly-rate-usd"),
    output: Path | None = typer.Option(None, "--output"),
):
    """Extrapolate target runtime from a completed three-model smoke run."""

    try:
        result = estimate_execution_time(
            smoke_run_dir,
            list(configs),
            hourly_rate_usd=hourly_rate_usd,
        )
    except (OSError, ValueError, RuntimeError) as error:
        _print_error(error)
        raise typer.Exit(1) from error
    if output is not None:
        atomic_write_json(output, result)
    rprint(json.dumps(result, indent=2, sort_keys=True))


@app.command("hardware-report")
def hardware_report(
    run_dirs: list[Path] = typer.Argument(...),
    output: Path | None = typer.Option(None, "--output"),
):
    """Validate matched hardware smoke runs and report capacity/partial offload."""

    try:
        result = hardware_feasibility_report(list(run_dirs))
    except (OSError, ValueError, RuntimeError) as error:
        _print_error(error)
        raise typer.Exit(1) from error
    if output is not None:
        atomic_write_json(output, result)
    rprint(json.dumps(result, indent=2, sort_keys=True))


@app.command("verify-results")
def verify_results(
    fetch_root: Path,
    expected_run_id: str = typer.Option(..., "--expected-run-id"),
    expected_sha256sums_sha256: str | None = typer.Option(
        None,
        "--expected-sha256sums-sha256",
        help="Optional independently recorded SHA-256 of runs/SHA256SUMS.",
    ),
    allow_missing_terminal: bool = typer.Option(
        False,
        "--allow-missing-terminal",
        help="Diagnostic only; strict canonical verification requires terminal.json.",
    ),
    output: Path | None = typer.Option(None, "--output"),
):
    """Verify a fetched canonical bundle without mutating its sealed bytes."""

    try:
        result = verify_fetched_bundle(
            fetch_root,
            expected_run_id=expected_run_id,
            require_terminal=not allow_missing_terminal,
            expected_sha256sums_sha256=expected_sha256sums_sha256,
        )
        if output is not None:
            root = fetch_root.resolve()
            destination = output.resolve()
            if destination == root or destination.is_relative_to(root):
                raise ValueError(
                    "verification output must be outside the sealed fetch root"
                )
            atomic_write_json(output, result)
    except (OSError, ValueError, RuntimeError) as error:
        _print_error(error)
        raise typer.Exit(1) from error
    rprint(json.dumps(result, indent=2, sort_keys=True))


def _reject_sealed_output(fetch_root: Path, output: Path) -> None:
    root = fetch_root.resolve()
    destination = output.resolve()
    if destination == root or destination.is_relative_to(root):
        raise ValueError("derived output must be outside the sealed fetch root")


def _require_private_output(output: Path) -> None:
    repository = Path(__file__).resolve().parent
    destination = output.resolve()
    ignored_results = (repository / "experiments/results").resolve()
    if destination.is_relative_to(repository) and not destination.is_relative_to(
        ignored_results
    ):
        raise ValueError(
            "private ambiguity packets inside the repository must stay under "
            "the ignored experiments/results tree"
        )


@app.command("prepare-adjudications")
def prepare_adjudications(
    fetch_root: Path,
    expected_run_id: str = typer.Option(..., "--expected-run-id"),
    output: Path = typer.Option(..., "--output"),
    samples: Path = typer.Option(
        Path("data/dataset/raw/samples.jsonl"),
        "--samples",
    ),
    references: Path = typer.Option(
        Path("data/dataset/reference/benchmark/reference-v1.jsonl"),
        "--references",
    ),
    expected_sha256sums_sha256: str | None = typer.Option(
        None,
        "--expected-sha256sums-sha256",
    ),
):
    """Write a private, variant-blinded candidate packet without decisions."""

    try:
        _reject_sealed_output(fetch_root, output)
        _require_private_output(output)
        packet = build_ambiguity_packet(
            fetch_root,
            expected_run_id=expected_run_id,
            samples_path=samples,
            references_path=references,
            expected_sha256sums_sha256=expected_sha256sums_sha256,
        )
        atomic_write_json(output, packet, mode=0o600)
    except (OSError, ValueError, RuntimeError) as error:
        _print_error(error)
        raise typer.Exit(1) from error
    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    rprint(
        f"[green]Wrote private ambiguity packet:[/green] {output} "
        f"(candidates={packet['candidate_count']}, sha256={digest})"
    )


@app.command("analyze-results")
def analyze_results(
    fetch_root: Path,
    expected_run_id: str = typer.Option(..., "--expected-run-id"),
    output: Path = typer.Option(..., "--output"),
    adjudications_dir: Path | None = typer.Option(
        None,
        "--adjudications-dir",
    ),
    samples: Path = typer.Option(
        Path("data/dataset/raw/samples.jsonl"),
        "--samples",
    ),
    references: Path = typer.Option(
        Path("data/dataset/reference/benchmark/reference-v1.jsonl"),
        "--references",
    ),
    expected_sha256sums_sha256: str | None = typer.Option(
        None,
        "--expected-sha256sums-sha256",
    ),
):
    """Run failure-aware analysis after all candidate pairs are decided."""

    try:
        _reject_sealed_output(fetch_root, output)
        result = analyze_fetched_results(
            fetch_root,
            expected_run_id=expected_run_id,
            samples_path=samples,
            references_path=references,
            adjudications_dir=adjudications_dir,
            expected_sha256sums_sha256=expected_sha256sums_sha256,
        )
        atomic_write_json(output, result)
    except (OSError, ValueError, RuntimeError) as error:
        _print_error(error)
        raise typer.Exit(1) from error
    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    rprint(
        f"[green]Wrote failure-aware analysis:[/green] {output} "
        f"(sha256={digest})"
    )


@app.command("generate-publication")
def generate_publication_command(
    analysis: Path,
    output_dir: Path = typer.Option(..., "--output-dir"),
):
    """Generate non-identifying thesis tables, figures, and artifact hashes."""

    try:
        manifest = generate_publication(analysis, output_dir)
    except (OSError, ValueError, RuntimeError) as error:
        _print_error(error)
        raise typer.Exit(1) from error
    rprint(
        f"[green]Generated publication artifacts:[/green] {output_dir} "
        f"(files={len(manifest['files'])})"
    )


@app.command("check-thesis")
def check_thesis(
    submission: bool = typer.Option(False, "--submission"),
):
    """Validate thesis sources, references, numbering, figures, and privacy."""

    try:
        report = validate_thesis_sources(submission=submission)
    except (OSError, ValueError, RuntimeError) as error:
        _print_error(error)
        raise typer.Exit(1) from error
    rprint(json.dumps(report, indent=2, sort_keys=True))


@app.command("build-thesis")
def build_thesis(
    output_dir: Path = typer.Option(..., "--output-dir"),
    submission: bool = typer.Option(False, "--submission"),
    export_pdf: bool = typer.Option(True, "--pdf/--no-pdf"),
):
    """Build and verify the ETF-styled DOCX and optional PDF."""

    try:
        manifest = build_thesis_document(
            output_dir,
            submission=submission,
            export_pdf=export_pdf,
        )
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        _print_error(error)
        raise typer.Exit(1) from error
    rprint(json.dumps(manifest, indent=2, sort_keys=True))


if __name__ == "__main__":
    app()
