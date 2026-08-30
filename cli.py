"""Operator CLI for local, reproducible Ollama evaluation."""

from __future__ import annotations

import json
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
from reviewer.reviewer import run_review  # noqa: E402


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


if __name__ == "__main__":
    app()
