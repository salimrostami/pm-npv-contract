import argparse
from time import process_time

from source.definit.initialize import initialize
from source.definit.param import params
from source.definit.project import Project, projects, set_projects
from source.evaluate.simulation import debug_sim_contract
from source.reporting.legacy_import import (
    LEGACY_SECTIONS,
    import_all_legacy_sections,
    import_legacy_section,
)
from source.reporting.postprocess import postprocess_run
from source.reporting.registry import load_registry
from source.reporting.run_context import create_run_context, load_run_context
from source.search.full_search import full_search
from source.search.opt_cvar_search import opt_cvar_search
from source.search.opt_var_search import opt_var_search
from source.search.sens_search_cvar import tm_sens_rate_cvar, tm_sens_salary_cvar
from source.search.sens_search_var import tm_sens_rate_var, tm_sens_salary_var

VALID_OBJECTIVES = ("total_var", "total_cvar")
VALID_TESTS = ("optimality", "full_grid", "tm_sens_rate", "tm_sens_salary")


def _parse_args():
    parser = argparse.ArgumentParser(
        description="Run contract experiments with run-scoped reporting."
    )
    parser.add_argument(
        "--setting",
        default="S2_medium_I",
        choices=sorted(load_registry().settings.keys()),
        help="Registry setting to execute.",
    )
    parser.add_argument(
        "--objective",
        default="total_var",
        choices=VALID_OBJECTIVES,
        help="Optimization objective for optimality and TM sensitivity tests.",
    )
    parser.add_argument(
        "--tests",
        default="optimality",
        help="Comma-separated subset of optimality,full_grid,tm_sens_rate,tm_sens_salary.",
    )
    parser.add_argument(
        "--run-label",
        default="",
        help="Optional label appended to the run id.",
    )
    parser.add_argument(
        "--export-paper-data",
        action="store_true",
        help="Deprecated: paper-ready CSV exports are now written automatically into paper_export.",
    )
    parser.add_argument(
        "--postprocess-only",
        default="",
        help="Existing run_id to post-process without executing computations.",
    )
    parser.add_argument(
        "--import-legacy-paper-data",
        choices=("all", *sorted(LEGACY_SECTIONS.keys())),
        default="",
        help="Import archived Section 6.2/6.3 report folders into normalized helper data.",
    )
    return parser.parse_args()


def _parse_tests(raw_value: str):
    requested = [test_id.strip() for test_id in raw_value.split(",") if test_id.strip()]
    if not requested:
        raise ValueError("At least one test must be requested.")
    invalid = [test_id for test_id in requested if test_id not in VALID_TESTS]
    if invalid:
        raise ValueError(f"Unknown tests requested: {', '.join(invalid)}")
    deduped = []
    for test_id in requested:
        if test_id not in deduped:
            deduped.append(test_id)
    return deduped


def _fixed_assumptions():
    return {
        "dist": params.dist,
        "enpvs_factor": params.enpvs_factor,
        "var_alpha": params.varAlpha,
    }


def _execute_requested_tests(requested_tests):
    if params.isDebug:
        proj: Project = projects[1]
        initialize(proj)
        debug_sim_contract(proj, 1, 1327.0490291091646, 7500, proj.owner_threshold)
        return

    if "optimality" in requested_tests:
        for proj in projects:
            if params.objective == "total_var":
                opt_var_search(proj)
            else:
                opt_cvar_search(proj)

    base_project = projects[0]
    if "tm_sens_rate" in requested_tests:
        if params.objective == "total_var":
            tm_sens_rate_var(base_project)
        else:
            tm_sens_rate_cvar(base_project)
    if "tm_sens_salary" in requested_tests:
        if params.objective == "total_var":
            tm_sens_salary_var(base_project)
        else:
            tm_sens_salary_cvar(base_project)
    if "full_grid" in requested_tests:
        full_search(base_project)


def main():
    args = _parse_args()

    if args.import_legacy_paper_data:
        if args.import_legacy_paper_data == "all":
            contexts = import_all_legacy_sections()
            for context in contexts:
                print(f"Imported legacy helper data via run {context.run_id}")
        else:
            context = import_legacy_section(args.import_legacy_paper_data)
            print(f"Imported legacy helper data via run {context.run_id}")
        return

    if args.postprocess_only:
        context = load_run_context(args.postprocess_only)
        params.objective = context.objective
        params.run_context = context
        workbook_path = postprocess_run(context, export_paper_data=True)
        print(f"Processed workbook written to {workbook_path}")
        return

    start_cpu = process_time()
    registry = load_registry()
    requested_tests = _parse_tests(args.tests)
    setting = registry.get_setting(args.setting)

    params.objective = args.objective
    context = create_run_context(
        setting_id=args.setting,
        objective=args.objective,
        tests_requested=requested_tests,
        base_project_id=setting["base_project_id"],
        fixed_assumptions=_fixed_assumptions(),
        run_label=args.run_label,
    )
    params.run_context = context

    set_projects(registry.get_projects_for_setting(args.setting))
    _execute_requested_tests(requested_tests)

    workbook_path = postprocess_run(context, export_paper_data=True)
    cpu_elapsed = process_time() - start_cpu
    print(f"Processed workbook written to {workbook_path}")
    print(f"CPU time (process): {cpu_elapsed:.3f} s")


if __name__ == "__main__":
    main()
