"""Deterministic public tables and figures from aggregate posthoc analysis."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402

from .artifacts import atomic_write_json, atomic_write_text
from .posthoc_analysis import POSTHOC_ANALYSIS_VERSION
from .preflight import sha256_file


PUBLICATION_VERSION = "thesis-publication-v1.0.0"
_PRIVATE_IDENTIFIER = re.compile(
    r"(?:asp1-dz1-|TASK-[a-f0-9]|PRED-[0-9]|:PRI-[0-9])"
)
_MODEL_LABELS = {
    "model_1": "Qwen2.5-Coder 7B",
    "model_2": "CodeLlama 7B Instruct",
    "model_3": "Llama 3.1 8B",
}
_MODEL_COLORS = {
    "model_1": "#0072B2",
    "model_2": "#D55E00",
    "model_3": "#009E73",
}
_VARIANT_LABELS = {
    "baseline": "bez primera",
    "few": "sa primerima",
    "static": "stati\u010dka analiza",
    "full": "pun kontekst",
    "reduced": "redukovan kontekst",
    "repeat": "ponovljeno",
}


def _model_slot(variant: str) -> str:
    return "_".join(variant.split("_")[:2])


def _model_label(variant: str) -> str:
    return _MODEL_LABELS.get(_model_slot(variant), variant)


def _condition_label(variant: str) -> str:
    suffix = variant.rsplit("_", 1)[-1]
    return _VARIANT_LABELS.get(suffix, suffix)


def _format_cell(value: object) -> str:
    if value is None:
        return "-"
    if isinstance(value, bool):
        return "da" if value else "ne"
    if isinstance(value, float):
        return f"{value:.6g}"
    if isinstance(value, (dict, list)):
        return json.dumps(value, sort_keys=True, ensure_ascii=False)
    return str(value)


def _markdown_table(rows: Sequence[Mapping[str, object]]) -> str:
    if not rows:
        return "_Nema raspolozivih redova._\n"
    columns = list(rows[0])
    lines = [
        "| " + " | ".join(columns) + " |",
        "|" + "|".join("---" for _ in columns) + "|",
    ]
    for row in rows:
        values = [
            _format_cell(row.get(column)).replace("|", "\\|").replace("\n", " ")
            for column in columns
        ]
        lines.append("| " + " | ".join(values) + " |")
    return "\n".join(lines) + "\n"


def _csv_table(rows: Sequence[Mapping[str, object]]) -> str:
    if not rows:
        return ""
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
    writer.writeheader()
    for row in rows:
        writer.writerow(
            {
                key: (
                    json.dumps(value, sort_keys=True, ensure_ascii=False)
                    if isinstance(value, (dict, list))
                    else value
                )
                for key, value in row.items()
            }
        )
    return stream.getvalue()


def _safe_rows(tables: Mapping[str, Sequence[Mapping[str, object]]]) -> None:
    serialized = json.dumps(tables, sort_keys=True, ensure_ascii=False)
    if _PRIVATE_IDENTIFIER.search(serialized):
        raise ValueError("public tables contain a private sample-level identifier")
    if '"sample_id"' in serialized or '"sample_ids"' in serialized:
        raise ValueError("public tables contain sample identifiers")


def _summary_map(
    contrasts: Sequence[Mapping[str, Any]],
    research_question: str,
) -> dict[str, dict[str, Any]]:
    summaries: dict[str, dict[str, Any]] = {}
    for row in contrasts:
        if row["research_question"] != research_question:
            continue
        summaries[row["first"]] = {
            "summary": row["first_summary"],
            "intervals": row["first_bootstrap_intervals"],
        }
        summaries[row["second"]] = {
            "summary": row["second_summary"],
            "intervals": row["second_bootstrap_intervals"],
        }
    return summaries


def _penalized_map(
    contrasts: Sequence[Mapping[str, Any]],
    research_question: str,
) -> dict[str, float]:
    values: dict[str, float] = {}
    for row in contrasts:
        if row["research_question"] != research_question:
            continue
        values[row["first"]] = row[
            "first_failure_penalized_mean_sample_f1"
        ]
        values[row["second"]] = row[
            "second_failure_penalized_mean_sample_f1"
        ]
    return values


def _comparison_rows(
    rows: Sequence[Mapping[str, Any]],
    research_question: str,
    population: str,
) -> list[dict[str, object]]:
    output = []
    for row in rows:
        if row["research_question"] != research_question:
            continue
        statistics = row["statistics"]
        interval = statistics["paired_mean_f1_difference"]
        wilcoxon = statistics["wilcoxon"]
        effect_interval = statistics["rank_biserial_ci"]
        bounds = row.get("paired_difference_identification_bounds")
        output.append(
            {
                "population": population,
                "comparison": row["name"],
                "n": statistics["paired_sample_count"],
                "mean_f1_difference": interval["estimate"],
                "ci95_lower": interval["lower"],
                "ci95_upper": interval["upper"],
                "wilcoxon_p": wilcoxon["p_value"],
                "holm_p": statistics["holm_adjusted_p_value"],
                "rank_biserial": wilcoxon[
                    "matched_pairs_rank_biserial"
                ],
                "rank_biserial_ci95_lower": effect_interval["lower"],
                "rank_biserial_ci95_upper": effect_interval["upper"],
                "nonzero_pairs": wilcoxon["nonzero_pairs"],
                "identification_lower": (
                    bounds["lower"] if bounds is not None else None
                ),
                "identification_upper": (
                    bounds["upper"] if bounds is not None else None
                ),
            }
        )
    return output


def _platform_rows(report: Mapping[str, Any]) -> list[dict[str, object]]:
    platform = report["measurement_platform"]
    rows = [
        {
            "item": "Izvr\u0161no okru\u017eenje",
            "value": platform["execution_environment_id"],
        },
        {"item": "Oblak", "value": platform["cloud_provider"]},
        {"item": "Lokacija", "value": platform["cloud_region"]},
        {"item": "GPU", "value": platform["accelerator"]},
        {
            "item": "GPU memorija (GiB)",
            "value": (
                platform["accelerator_memory_total_bytes"] / 1024**3
                if platform["accelerator_memory_total_bytes"] is not None
                else None
            ),
        },
        {"item": "GPU drajver", "value": platform["accelerator_driver_version"]},
        {"item": "CUDA", "value": platform["cuda_version"]},
        {"item": "Procesor", "value": platform["processor"]},
        {"item": "Logi\u010dki CPU", "value": platform["logical_cpu_count"]},
        {
            "item": "RAM (GiB)",
            "value": (
                platform["memory_bytes"] / 1024**3
                if platform["memory_bytes"] is not None
                else None
            ),
        },
        {"item": "Operativni sistem", "value": platform["operating_system"]},
        {"item": "Python", "value": platform["python_version"]},
        {"item": "Ollama", "value": platform["ollama_version"]},
        {"item": "Kontejnerska slika", "value": platform["container_image_ref"]},
        {
            "item": "Po\u010detak akvizicije",
            "value": platform["acquisition_started_at"],
        },
        {"item": "Kraj akvizicije", "value": platform["acquisition_completed_at"]},
    ]
    for package, version in sorted(platform["package_versions"].items()):
        rows.append({"item": package, "value": version})
    for slot, model in sorted(platform["models"].items()):
        rows.extend(
            (
                {"item": f"{slot} oznaka", "value": model["tag"]},
                {"item": f"{slot} SHA-256", "value": model["digest"]},
                {"item": f"{slot} kvantizacija", "value": model["quantization"]},
            )
        )
    return rows


def _dataset_rows(report: Mapping[str, Any]) -> list[dict[str, object]]:
    profile = report["dataset_profile"]
    rows: list[dict[str, object]] = []
    dimensions = (
        ("opseg", "scope_counts"),
        ("duzina", "length_band_counts"),
        ("slozenost", "complexity_band_counts"),
        ("akademska_godina", "academic_year_counts"),
        ("specifikacija", "specification_availability_counts"),
        ("status_defekata", "clean_status_counts"),
    )
    for dimension, key in dimensions:
        total = sum(profile[key].values())
        rows.extend(
            {
                "dimension": dimension,
                "category": category,
                "count": count,
                "share": count / total,
            }
            for category, count in profile[key].items()
        )
    return rows


def _reference_rows(report: Mapping[str, Any]) -> list[dict[str, object]]:
    profile = report["dataset_profile"]
    rows = [
        {
            "measure": "accepted_primary_issues",
            "category": "all",
            "count": profile["accepted_primary_issue_count"],
        },
        {
            "measure": "verified_clean_programs",
            "category": "verified_clean",
            "count": profile["clean_status_counts"].get("verified_clean", 0),
        },
        {
            "measure": "maintainability_findings",
            "category": "all",
            "count": profile["maintainability_finding_count"],
        },
    ]
    for key, measure in (
        ("accepted_primary_issues_by_category", "issue_category"),
        ("accepted_primary_issues_by_severity", "issue_severity"),
        ("accepted_primary_issues_by_spec_dependency", "spec_dependency"),
    ):
        rows.extend(
            {"measure": measure, "category": category, "count": count}
            for category, count in profile[key].items()
        )
    return rows


def _annotation_rows(report: Mapping[str, Any]) -> list[dict[str, object]]:
    profile = report["dataset_profile"]
    return [
        {"outcome": key, "count": value}
        for key, value in profile["annotation_action_counts"].items()
    ] + [
        {
            "outcome": f"final_{key}",
            "count": value,
        }
        for key, value in profile["annotation_decision_counts"].items()
    ]


def build_publication_tables(
    report: Mapping[str, Any],
) -> dict[str, list[dict[str, object]]]:
    if report.get("schema_version") != POSTHOC_ANALYSIS_VERSION:
        raise ValueError("unsupported aggregate analysis schema")
    primary = report["runs"]["primary_matrix"]
    complete = primary["contrasts"]["complete_case"]
    penalized = primary["contrasts"]["failure_penalized"]
    operational = {
        row["variant"]: row for row in primary["operational"]
    }

    rq1_summaries = _summary_map(complete, "RQ1")
    rq1_penalized = _penalized_map(penalized, "RQ1")
    rq1 = []
    for variant, item in sorted(rq1_summaries.items()):
        summary = item["summary"]
        interval = item["intervals"]["micro_f1"]
        ops = operational[variant]
        rq1.append(
            {
                "model": _model_label(variant),
                "variant": variant,
                "common_valid_n": summary["sample_count"],
                "micro_precision": summary["micro_precision"],
                "micro_recall": summary["micro_recall"],
                "micro_f1": summary["micro_f1"],
                "micro_f1_ci95_lower": interval["lower"],
                "micro_f1_ci95_upper": interval["upper"],
                "macro_f1": summary["macro_f1"],
                "failure_penalized_mean_sample_f1": rq1_penalized[variant],
                "eligible_n": ops["attempt_count"],
                "failed_outputs": ops["failed_count"],
            }
        )

    rq2_summaries = _summary_map(complete, "RQ2")
    rq2_penalized = _penalized_map(penalized, "RQ2")
    rq2 = []
    for variant, item in sorted(rq2_summaries.items()):
        summary = item["summary"]
        rq2.append(
            {
                "model": _model_label(variant),
                "condition": _condition_label(variant),
                "variant": variant,
                "common_valid_n": summary["sample_count"],
                "micro_precision": summary["micro_precision"],
                "micro_recall": summary["micro_recall"],
                "micro_f1": summary["micro_f1"],
                "macro_f1": summary["macro_f1"],
                "failure_penalized_mean_sample_f1": rq2_penalized[variant],
            }
        )

    rq3_summaries = _summary_map(complete, "RQ3")
    rq3_penalized = _penalized_map(penalized, "RQ3")
    rq3 = []
    for variant, item in sorted(rq3_summaries.items()):
        summary = item["summary"]
        rq3.append(
            {
                "model": _model_label(variant),
                "condition": _condition_label(variant),
                "variant": variant,
                "common_valid_n": summary["sample_count"],
                "micro_precision": summary["micro_precision"],
                "micro_recall": summary["micro_recall"],
                "micro_f1": summary["micro_f1"],
                "macro_f1": summary["macro_f1"],
                "failure_penalized_mean_sample_f1": rq3_penalized[variant],
            }
        )

    ablation = report["runs"]["ablation_context_reduction"]
    ablation_complete = ablation["contrasts"]["complete_case"]
    ablation_penalized = ablation["contrasts"]["failure_penalized"]
    ablation_summaries = _summary_map(ablation_complete, "ABLATION")
    ablation_penalty = _penalized_map(ablation_penalized, "ABLATION")
    ablation_ops = {
        row["variant"]: row for row in ablation["operational"]
    }
    ablation_rows = []
    for variant, item in sorted(ablation_summaries.items()):
        summary = item["summary"]
        ops = ablation_ops[variant]
        ablation_rows.append(
            {
                "condition": _condition_label(variant),
                "variant": variant,
                "common_valid_n": summary["sample_count"],
                "micro_f1": summary["micro_f1"],
                "macro_f1": summary["macro_f1"],
                "failure_penalized_mean_sample_f1": ablation_penalty[variant],
                "mean_prompt_tokens": ops["mean_prompt_tokens"],
                "latency_p50_s": ops["latency_p50_s"],
                "failed_outputs": ops["failed_count"],
            }
        )

    secondary = []
    operations = []
    for run_name, run in sorted(report["runs"].items()):
        for row in run["conditional_valid_output_quality"]["variant_summaries"]:
            secondary.append(
                {
                    "experiment": run_name,
                    "variant": row["variant"],
                    "valid_n": row["sample_count"],
                    "severity_accuracy": row["severity_accuracy"],
                    "localization_accuracy": row["localization_accuracy"],
                    "clean_false_positive_rate": row[
                        "clean_false_positive_rate"
                    ],
                }
            )
        operations.extend(
            {"experiment": run_name, **row} for row in run["operational"]
        )

    stability = report["runs"]["stability_subset"]["stability"]
    stability_rows = [
        {
            "model": _model_label(row["variant"]),
            "variant": row["variant"],
            "eligible_samples": row["eligible_sample_count"],
            "scheduled_repetitions": row["scheduled_repetition_count"],
            "valid_repetitions": row["valid_repetition_count"],
            "failed_repetitions": row["failed_repetition_count"],
            "mean_pairwise_jaccard": row[
                "mean_pairwise_prediction_jaccard"
            ],
            "mean_issue_count_stddev": row[
                "mean_primary_issue_count_stddev"
            ],
            "valid_issue_count_range": row["valid_issue_count_range"],
        }
        for row in stability
    ]

    robustness = []
    for run_name, run in sorted(report["runs"].items()):
        for row in run["contrasts"].get("failure_penalized", []):
            bounds = row["paired_difference_identification_bounds"]
            statistics = row["statistics"]
            robustness.append(
                {
                    "experiment": run_name,
                    "research_question": row["research_question"],
                    "comparison": row["name"],
                    "n": statistics["paired_sample_count"],
                    "failure_as_zero_difference": statistics[
                        "paired_mean_f1_difference"
                    ]["estimate"],
                    "ci95_lower": statistics[
                        "paired_mean_f1_difference"
                    ]["lower"],
                    "ci95_upper": statistics[
                        "paired_mean_f1_difference"
                    ]["upper"],
                    "identification_lower": bounds["lower"],
                    "identification_upper": bounds["upper"],
                }
            )

    tables = {
        "measurement_platform": _platform_rows(report),
        "dataset_profile": _dataset_rows(report),
        "reference_issues": _reference_rows(report),
        "annotation_outcomes": _annotation_rows(report),
        "rq1_model_comparison": rq1,
        "rq1_paired_tests": [
            *_comparison_rows(complete, "RQ1", "valid_output"),
            *_comparison_rows(penalized, "RQ1", "failure_as_zero"),
        ],
        "rq2_prompting": rq2,
        "rq2_paired_tests": [
            *_comparison_rows(complete, "RQ2", "valid_output"),
            *_comparison_rows(penalized, "RQ2", "failure_as_zero"),
        ],
        "rq3_static_context": rq3,
        "rq3_paired_tests": [
            *_comparison_rows(complete, "RQ3", "valid_output"),
            *_comparison_rows(penalized, "RQ3", "failure_as_zero"),
        ],
        "context_ablation": ablation_rows,
        "context_ablation_test": [
            *_comparison_rows(
                ablation_complete,
                "ABLATION",
                "valid_output",
            ),
            *_comparison_rows(
                ablation_penalized,
                "ABLATION",
                "failure_as_zero",
            ),
        ],
        "secondary_quality": secondary,
        "operational": operations,
        "stability": stability_rows,
        "robustness": robustness,
    }
    _safe_rows(tables)
    return tables


def _setup_axes(ax: plt.Axes, title: str, ylabel: str) -> None:
    ax.set_title(title, fontsize=11, fontweight="bold")
    ax.set_ylabel(ylabel)
    ax.grid(axis="y", color="#d9d9d9", linewidth=0.7)
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)


def _save_figure(fig: plt.Figure, path: Path, title: str) -> None:
    fig.savefig(
        path,
        dpi=300,
        bbox_inches="tight",
        facecolor="white",
        metadata={
            "Title": title,
            "Software": f"matplotlib {matplotlib.__version__}",
        },
    )
    plt.close(fig)


def _figure_reference_histogram(
    report: Mapping[str, Any],
    path: Path,
) -> None:
    histogram = report["dataset_profile"]["accepted_issue_count_histogram"]
    x = [int(value) for value in histogram]
    y = [histogram[str(value)] for value in x]
    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    ax.bar(x, y, color="#0072B2", edgecolor="white", width=0.85)
    _setup_axes(ax, "Raspodela broja referentnih defekata", "Broj programa")
    ax.set_xlabel("Broj prihva\u0107enih primarnih defekata")
    ax.set_xticks(x)
    _save_figure(fig, path, "Raspodela broja referentnih defekata")


def _figure_rq1(
    tables: Mapping[str, Sequence[Mapping[str, object]]],
    path: Path,
) -> None:
    rows = tables["rq1_model_comparison"]
    fig, ax = plt.subplots(figsize=(7.4, 4.4))
    positions = list(range(len(rows)))
    estimates = [float(row["micro_f1"]) for row in rows]
    lower = [
        estimate - float(row["micro_f1_ci95_lower"])
        for row, estimate in zip(rows, estimates)
    ]
    upper = [
        float(row["micro_f1_ci95_upper"]) - estimate
        for row, estimate in zip(rows, estimates)
    ]
    colors = [_MODEL_COLORS[_model_slot(str(row["variant"]))] for row in rows]
    ax.errorbar(
        positions,
        estimates,
        yerr=[lower, upper],
        fmt="none",
        ecolor="#444444",
        elinewidth=1.8,
        capsize=4,
    )
    ax.scatter(positions, estimates, color=colors, s=55, zorder=3)
    _setup_axes(
        ax,
        "IP1: mikro F1 na zajedni\u010dkom skupu validnih izlaza",
        "Mikro F1",
    )
    ax.set_xticks(positions, [str(row["model"]) for row in rows], rotation=12)
    ax.set_ylim(bottom=0)
    _save_figure(fig, path, "IP1 mikro F1 sa intervalima poverenja")


def _figure_paired_differences(
    tables: Mapping[str, Sequence[Mapping[str, object]]],
    path: Path,
) -> None:
    rows = tables["rq2_paired_tests"]
    populations = ("valid_output", "failure_as_zero")
    fig, ax = plt.subplots(figsize=(7.6, 4.5))
    y_positions = list(range(3))
    offsets = {"valid_output": -0.11, "failure_as_zero": 0.11}
    markers = {"valid_output": "o", "failure_as_zero": "s"}
    labels = {
        "valid_output": "validni izlazi",
        "failure_as_zero": "otkaz = 0",
    }
    for population in populations:
        selected = [row for row in rows if row["population"] == population]
        estimates = [float(row["mean_f1_difference"]) for row in selected]
        lower = [
            estimate - float(row["ci95_lower"])
            for row, estimate in zip(selected, estimates)
        ]
        upper = [
            float(row["ci95_upper"]) - estimate
            for row, estimate in zip(selected, estimates)
        ]
        positions = [value + offsets[population] for value in y_positions]
        ax.errorbar(
            estimates,
            positions,
            xerr=[lower, upper],
            fmt=markers[population],
            capsize=3,
            label=labels[population],
        )
    ax.axvline(0, color="#555555", linewidth=1, linestyle="--")
    ax.set_yticks(
        y_positions,
        [_model_label(str(row["comparison"])) for row in rows[:3]],
    )
    ax.set_xlabel("Srednja razlika F1 (sa primerima - bez primera)")
    ax.set_title("IP2: uparene razlike i 95 % intervali poverenja")
    ax.grid(axis="x", color="#d9d9d9", linewidth=0.7)
    ax.legend(frameon=False)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    _save_figure(fig, path, "IP2 uparene razlike")


def _figure_precision_recall(
    tables: Mapping[str, Sequence[Mapping[str, object]]],
    path: Path,
) -> None:
    rows = tables["rq3_static_context"]
    fig, ax = plt.subplots(figsize=(6.8, 5.0))
    markers = {"bez primera": "o", "stati\u010dka analiza": "s"}
    for row in rows:
        slot = _model_slot(str(row["variant"]))
        condition = str(row["condition"])
        ax.scatter(
            float(row["micro_recall"]),
            float(row["micro_precision"]),
            color=_MODEL_COLORS[slot],
            marker=markers[condition],
            s=70,
            label=f"{_MODEL_LABELS[slot]} - {condition}",
        )
    ax.set_xlabel("Mikro odziv")
    ax.set_ylabel("Mikro preciznost")
    ax.set_title("IP3: preciznost i odziv na uparenom validnom skupu")
    ax.grid(color="#d9d9d9", linewidth=0.7)
    ax.legend(frameon=False, fontsize=8)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    _save_figure(fig, path, "IP3 preciznost i odziv")


def _figure_ablation(
    tables: Mapping[str, Sequence[Mapping[str, object]]],
    path: Path,
) -> None:
    rows = tables["context_ablation"]
    labels = [str(row["condition"]) for row in rows]
    fig, axes = plt.subplots(1, 2, figsize=(8.4, 3.9))
    axes[0].bar(
        labels,
        [float(row["micro_f1"]) for row in rows],
        color=("#0072B2", "#56B4E9"),
    )
    _setup_axes(axes[0], "Kvalitet validnih izlaza", "Mikro F1")
    axes[1].bar(
        labels,
        [float(row["mean_prompt_tokens"]) for row in rows],
        color=("#0072B2", "#56B4E9"),
    )
    _setup_axes(axes[1], "Velicina ulaza", "Srednji broj tokena")
    fig.suptitle("Ablacija redukcije konteksta", fontsize=12, fontweight="bold")
    fig.tight_layout()
    _save_figure(fig, path, "Ablacija redukcije konteksta")


def _figure_latency(
    tables: Mapping[str, Sequence[Mapping[str, object]]],
    path: Path,
) -> None:
    rows = [
        row
        for row in tables["operational"]
        if row["experiment"] == "primary_matrix"
    ]
    positions = list(range(len(rows)))
    p50 = [float(row["latency_p50_s"]) for row in rows]
    p90 = [float(row["latency_p90_s"]) for row in rows]
    colors = [_MODEL_COLORS[_model_slot(str(row["variant"]))] for row in rows]
    fig, ax = plt.subplots(figsize=(9.2, 4.8))
    ax.bar(positions, p90, color=colors, alpha=0.25, label="p90")
    ax.bar(positions, p50, color=colors, alpha=0.9, label="p50")
    _setup_axes(ax, "Latencija primarne matrice", "Sekunde")
    ax.set_xticks(
        positions,
        [
            f"{_model_label(str(row['variant']))}\n{_condition_label(str(row['variant']))}"
            for row in rows
        ],
        rotation=22,
        ha="right",
        fontsize=8,
    )
    ax.legend(frameon=False)
    _save_figure(fig, path, "Latencija primarne matrice")


def _figure_stability(
    tables: Mapping[str, Sequence[Mapping[str, object]]],
    path: Path,
) -> None:
    rows = tables["stability"]
    labels = [str(row["model"]) for row in rows]
    jaccard = [float(row["mean_pairwise_jaccard"]) for row in rows]
    failure_rate = [
        int(row["failed_repetitions"]) / int(row["scheduled_repetitions"])
        for row in rows
    ]
    x = list(range(len(rows)))
    width = 0.34
    fig, ax = plt.subplots(figsize=(7.6, 4.2))
    ax.bar(
        [value - width / 2 for value in x],
        jaccard,
        width,
        color="#0072B2",
        label="\u017dakarova sli\u010dnost (validni izlazi)",
    )
    ax.bar(
        [value + width / 2 for value in x],
        failure_rate,
        width,
        color="#D55E00",
        label="Udeo otkaza",
    )
    _setup_axes(ax, "Ponovljivost i operativni otkazi", "Udeo")
    ax.set_xticks(x, labels, rotation=12)
    ax.set_ylim(0, 1.05)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda value, _: f"{value:.1f}"))
    ax.legend(frameon=False, fontsize=8)
    _save_figure(fig, path, "Ponovljivost i operativni otkazi")


def _figure_architecture(
    tables: Mapping[str, Sequence[Mapping[str, object]]],
    path: Path,
) -> None:
    del tables
    fig, ax = plt.subplots(figsize=(10.8, 5.8))
    ax.set_xlim(0, 12)
    ax.set_ylim(0, 7)
    ax.axis("off")
    boxes = (
        (0.4, 4.8, 2.1, 1.0, "Privatni uzorci\ni reference", "#F4CCCC"),
        (3.0, 4.8, 2.1, 1.0, "Priprema ulaza\ni upit", "#CFE2F3"),
        (5.6, 4.8, 2.1, 1.0, "Lokalni model\n(Ollama)", "#CFE2F3"),
        (8.2, 4.8, 2.1, 1.0, "Stroga JSON/\n\u0161ema validacija", "#CFE2F3"),
        (8.2, 2.8, 2.1, 1.0, "Atomski zapisi\ni manifest", "#D9EAD3"),
        (5.6, 2.8, 2.1, 1.0, "Deterministi\u010dko\nuparivanje", "#D9EAD3"),
        (3.0, 2.8, 2.1, 1.0, "Failure-aware\nanaliza", "#D9EAD3"),
        (0.4, 2.8, 2.1, 1.0, "Javne agregatne\ntabele i slike", "#D9EAD3"),
        (3.0, 0.8, 2.1, 1.0, "Ugovor prikaza\ni adapter", "#FFF2CC"),
        (5.6, 0.8, 2.1, 1.0, "Spoljni VS Code\nprototip", "#FFF2CC"),
    )
    for x, y, width, height, label, color in boxes:
        patch = plt.Rectangle(
            (x, y),
            width,
            height,
            facecolor=color,
            edgecolor="#333333",
            linewidth=1.2,
            joinstyle="round",
        )
        ax.add_patch(patch)
        ax.text(
            x + width / 2,
            y + height / 2,
            label,
            ha="center",
            va="center",
            fontsize=9,
        )
    arrows = (
        ((2.5, 5.3), (3.0, 5.3)),
        ((5.1, 5.3), (5.6, 5.3)),
        ((7.7, 5.3), (8.2, 5.3)),
        ((9.25, 4.8), (9.25, 3.8)),
        ((8.2, 3.3), (7.7, 3.3)),
        ((5.6, 3.3), (5.1, 3.3)),
        ((3.0, 3.3), (2.5, 3.3)),
        ((1.45, 2.8), (3.85, 1.8)),
        ((5.1, 1.3), (5.6, 1.3)),
    )
    for start, end in arrows:
        ax.annotate(
            "",
            xy=end,
            xytext=start,
            arrowprops={"arrowstyle": "->", "color": "#333333", "lw": 1.4},
        )
    ax.text(
        0.4,
        6.35,
        "Istra\u017eiva\u010dki tok: privatni ulaz ostaje izvan javnih artefakata",
        fontsize=12,
        fontweight="bold",
    )
    ax.text(
        0.4,
        0.2,
        "Proizvodni tok koristi isti validirani ugovor, ali ne ulazi u merenje.",
        fontsize=9,
        color="#444444",
    )
    _save_figure(fig, path, "Arhitektura sistema i granice podataka")


def generate_publication(
    analysis_path: str | Path,
    output_dir: str | Path,
) -> dict[str, Any]:
    """Write public aggregate CSV/Markdown tables, figures, and a hash manifest."""

    source = Path(analysis_path)
    report = json.loads(source.read_text(encoding="utf-8"))
    if not isinstance(report, dict):
        raise ValueError("analysis output must be a JSON object")
    tables = build_publication_tables(report)
    output = Path(output_dir)
    table_dir = output / "tables"
    figure_dir = output / "figures"
    table_dir.mkdir(parents=True, exist_ok=True)
    figure_dir.mkdir(parents=True, exist_ok=True)

    generated: list[Path] = []
    for table_id, rows in sorted(tables.items()):
        csv_path = table_dir / f"{table_id}.csv"
        markdown_path = table_dir / f"{table_id}.md"
        atomic_write_text(csv_path, _csv_table(rows), mode=0o644)
        atomic_write_text(
            markdown_path,
            f"**{table_id}**\n\n{_markdown_table(rows)}",
            mode=0o644,
        )
        generated.extend((csv_path, markdown_path))

    figures = {
        "figure-6-1-system-architecture.png": _figure_architecture,
        "figure-7-1-reference-issue-histogram.png": _figure_reference_histogram,
        "figure-7-2-rq1-quality.png": _figure_rq1,
        "figure-7-3-paired-differences.png": _figure_paired_differences,
        "figure-7-4-static-precision-recall.png": _figure_precision_recall,
        "figure-7-5-context-ablation.png": _figure_ablation,
        "figure-7-6-primary-latency.png": _figure_latency,
        "figure-7-7-stability.png": _figure_stability,
    }
    for name, renderer in figures.items():
        path = figure_dir / name
        if renderer is _figure_reference_histogram:
            renderer(report, path)
        else:
            renderer(tables, path)
        generated.append(path)

    manifest_path = output / "publication-manifest.json"
    manifest = {
        "schema_version": PUBLICATION_VERSION,
        "run_id": report["run_id"],
        "human_audit_status": "not_performed",
        "human_audit_status_scope": "frozen_reference_used_for_scoring",
        "analysis_sha256": sha256_file(source),
        "canonical_identity": report["canonical_identity"],
        "files": {
            path.relative_to(output).as_posix(): sha256_file(path)
            for path in sorted(generated)
        },
    }
    atomic_write_json(manifest_path, manifest, mode=0o644)
    return manifest
