import pytest

from scripts.run_weekly_academic_pipeline import (
    build_academic_report_command,
    build_phase3_command,
    build_weekly_batch_plan,
    main,
    parse_args,
    validate_args,
)


def test_weekly_batch_plan_maps_two_chunks_to_four_logical_repeats():
    args = parse_args(["--week-date", "2026-06-24", "--run-live"])

    plan = build_weekly_batch_plan(args)

    assert plan.first_batch_name == "phase3-2026-06-24-1"
    assert plan.second_batch_name == "phase3-2026-06-24-2"
    assert plan.first_enrichment_prefix == "phase3-2026-06-24-1"
    assert plan.second_enrichment_prefix == "phase3-2026-06-24-2"
    assert plan.second_repeat_start == 4
    assert plan.logical_repeats == [1, 2, 3, 4]


def test_phase3_command_runs_all_prompts_with_three_plus_one_defaults():
    args = parse_args(["--week-date", "2026-06-24", "--run-live"])
    plan = build_weekly_batch_plan(args)

    first = build_phase3_command(args, plan.first_batch_name, plan.first_repeat)
    second = build_phase3_command(args, plan.second_batch_name, plan.second_repeat)

    assert "run_to_phase3.py" in first[1]
    assert "--all" in first
    assert first[first.index("--batch-name") + 1] == "phase3-2026-06-24-1"
    assert first[first.index("--repeat") + 1] == "3"
    assert second[second.index("--batch-name") + 1] == "phase3-2026-06-24-2"
    assert second[second.index("--repeat") + 1] == "1"
    assert "--run-live" in first
    assert first[first.index("--save") + 1] == "file"
    assert first[first.index("--source-role") + 1] == "both"


def test_academic_report_command_recomputes_faithful_from_weekly_batches():
    args = parse_args(
        [
            "--week-date",
            "2026-06-24",
            "--report-only",
            "--compare-previous",
            "outputs/academic_value_simulation_2026-06-22",
            "--force",
        ]
    )
    plan = build_weekly_batch_plan(args)

    command = build_academic_report_command(args, plan)

    assert "generate_academic_value_simulation.py" in command[1]
    assert "--compute-faithful" in command
    assert "--force" in command
    first_batch = command.index("--batch")
    second_batch = command.index("--batch", first_batch + 1)
    assert command[first_batch + 1:first_batch + 4] == [
        "phase3-2026-06-24-1",
        "1",
        "phase3-2026-06-24-1",
    ]
    assert command[second_batch + 1:second_batch + 4] == [
        "phase3-2026-06-24-2",
        "4",
        "phase3-2026-06-24-2",
    ]
    assert command[command.index("--out") + 1].endswith("academic_value_simulation_2026-06-24")


def test_report_only_does_not_require_run_live():
    args = parse_args(["--week-date", "2026-06-24", "--report-only"])

    validate_args(args)


def test_non_live_pipeline_requires_explicit_mode():
    args = parse_args(["--week-date", "2026-06-24"])

    with pytest.raises(SystemExit):
        validate_args(args)


def test_weekly_pipeline_requires_four_total_logical_repeats():
    args = parse_args(["--week-date", "2026-06-24", "--run-live", "--first-repeat", "2"])

    with pytest.raises(SystemExit):
        validate_args(args)


def test_plan_only_main_does_not_execute_commands():
    assert main(["--week-date", "2026-06-24", "--plan-only"]) == 0
