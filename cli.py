"""CLI entry point.

Usage:
  python cli.py review <file.py> --model ... --preprocess raw --prompt zero_shot
  python cli.py run    <config.yaml>
"""
from __future__ import annotations
import json
import sys
from pathlib import Path
import typer
from rich import print as rprint
sys.path.insert(0, str(Path(__file__).parent / "src"))
from reviewer.reviewer import run_review            # noqa: E402
from reviewer.experiment import run_experiment      # noqa: E402

app = typer.Typer(add_completion=False)


@app.command()
def review(
    path: Path,
    model: str = "qwen2.5-coder:7b",
    preprocess: str = "raw",
    prompt: str = "zero_shot",
    temperature: float = 0.0,
):
    """Review a single Python file and print the JSON result."""
    code = path.read_text()
    run = run_review(code, model=model, preprocess=preprocess,
                     prompt=prompt, temperature=temperature)
    if not run.is_valid:
        kind = "JSON" if not run.json_valid else "prediction schema"
        rprint(f"[red]Invalid {kind}.[/red] error={run.error}")
        rprint(run.raw_output)
        raise typer.Exit(1)
    rprint(json.loads(run.result.model_dump_json()))
    rprint(f"[dim]latency={run.latency_s:.2f}s tokens={run.prompt_tokens}->{run.completion_tokens}[/dim]")


@app.command()
def run(config: Path):
    """Run a full experiment from a YAML config."""
    run_experiment(str(config))


if __name__ == "__main__":
    app()
