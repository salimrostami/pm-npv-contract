import csv
import json
from pathlib import Path
from typing import Any, Dict, Iterable, List, Tuple

from source.reporting.registry import load_registry
from source.reporting.run_context import RunContext
from source.reporting.xlsx_writer import write_xlsx


def _read_raw_table(path: Path) -> Tuple[Dict[str, str], List[str], List[Dict[str, str]]]:
    metadata: Dict[str, str] = {}
    header: List[str] = []
    rows: List[Dict[str, str]] = []

    with path.open("r", encoding="utf-8") as handle:
        for raw_line in handle:
            line = raw_line.rstrip("\n")
            if not line:
                continue
            if line.startswith("#"):
                key, _, value = line[1:].partition(":")
                metadata[key.strip()] = value.strip()
                continue
            if not header:
                header = [token.strip() for token in line.split("\t")]
                continue
            values = [token.strip() for token in line.split("\t")]
            if len(values) < len(header):
                values.extend([""] * (len(header) - len(values)))
            rows.append(dict(zip(header, values)))
    if not header:
        raise ValueError(f"No tabular header found in raw file {path}")
    return metadata, header, rows


def _parse_number(value: str) -> Any:
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except ValueError:
        return value
    if number.is_integer():
        return int(number)
    return number


def _normalize_project_id(value: str) -> str:
    if value is None:
        return value
    text = str(value).strip()
    return text.zfill(3) if text.isdigit() else text


def _parse_subtype(subtype: str) -> Tuple[Any, Any]:
    if not subtype or "-" not in subtype:
        return None, None
    left, _, right = subtype.partition("-")
    return _parse_number(left), _parse_number(right)


def _project_metadata(setting_id: str, project_id: str) -> Dict[str, Any]:
    registry = load_registry()
    project = registry.get_project_row(setting_id, project_id)
    enriched = dict(project)
    if project["group_id"] != "base":
        group = registry.project_groups[project["group_id"]]
        raw_value = project[group["parameter_name"]]
        enriched["plot_x_value"] = abs(raw_value) if group.get("plot_absolute") else raw_value
    else:
        enriched["plot_x_value"] = None
    return enriched


def _base_columns(
    context: RunContext,
    test_id: str,
    project_id: str,
) -> Dict[str, Any]:
    project = _project_metadata(context.setting_id, project_id)
    return {
        "run_id": context.run_id,
        "setting_id": context.setting_id,
        "objective": context.objective,
        "test_id": test_id,
        "project_id": project_id,
        "group_id": project["group_id"],
        "c_down_pay": project["c_down_pay"],
        "c_low_b": project["c_low_b"],
        "c_high_a": project["c_high_a"],
        "d_lambda": project["d_lambda"],
        "d_low_l": project["d_low_l"],
        "d_high_h": project["d_high_h"],
        "discount_rate": project["discount_rate"],
        "b_t_enpv": project["b_t_enpv"],
        "owner_income": project["owner_income"],
        "plot_x_value": project["plot_x_value"],
    }


def _read_metric_value(raw_row: Dict[str, str], *column_names: str) -> Any:
    for column_name in column_names:
        if column_name in raw_row and raw_row.get(column_name) not in (None, ""):
            return _parse_number(raw_row.get(column_name))
    return None


def _read_shortfall_value(
    raw_row: Dict[str, str],
    new_name: str,
    legacy_name: str,
) -> Any:
    new_value = _read_metric_value(raw_row, new_name)
    if new_value is not None:
        return new_value

    legacy_value = _read_metric_value(raw_row, legacy_name)
    if legacy_value is None:
        return None
    if isinstance(legacy_value, (int, float)):
        return -legacy_value
    return legacy_value


def _normalize_metric_row(
    context: RunContext,
    test_id: str,
    project_id: str,
    raw_row: Dict[str, str],
) -> Dict[str, Any]:
    row = _base_columns(context, test_id, project_id)
    row.update(
        {
            "contract_type": raw_row.get("cont_type") or raw_row.get("type"),
            "subtype": raw_row.get("subtype"),
            "reward": _parse_number(raw_row.get("reward")),
            "rate": _parse_number(raw_row.get("rate")),
            "salary": _parse_number(raw_row.get("salary")),
            "builder_enpv": _parse_number(raw_row.get("B_ENPV")),
            "owner_enpv": _parse_number(raw_row.get("O_ENPV")),
            "builder_risk": _read_metric_value(raw_row, "B_Risk", "B_Risk%"),
            "owner_risk": _read_metric_value(raw_row, "O_Risk", "O_Risk%"),
            "builder_var": _read_shortfall_value(raw_row, "B_VaR_SF", "B_VaR"),
            "owner_var": _read_shortfall_value(raw_row, "O_VaR_SF", "O_VaR"),
            "total_var": _read_shortfall_value(raw_row, "T_VaR_SF", "T_VaR"),
            "builder_cvar": _read_shortfall_value(raw_row, "B_CVaR_SF", "B_CVaR"),
            "owner_cvar": _read_shortfall_value(raw_row, "O_CVaR_SF", "O_CVaR"),
            "total_cvar": _read_shortfall_value(raw_row, "T_CVaR_SF", "T_CVaR"),
        }
    )
    return row


def _normalize_optimality(context: RunContext) -> List[Dict[str, Any]]:
    path = context.raw_file_path("optimality")
    if not path.exists():
        return []
    _, _, rows = _read_raw_table(path)
    normalized = [
        _normalize_metric_row(context, "optimality", _normalize_project_id(raw_row["proj_id"]), raw_row)
        for raw_row in rows
    ]
    if len(normalized) != 104:
        raise ValueError(f"Expected 104 optimality rows, got {len(normalized)}")
    return normalized


def _normalize_full_grid(context: RunContext) -> List[Dict[str, Any]]:
    path = context.raw_file_path("full_grid")
    if not path.exists():
        return []
    _, _, rows = _read_raw_table(path)
    normalized: List[Dict[str, Any]] = []
    for raw_row in rows:
        row = _normalize_metric_row(context, "full_grid", context.base_project_id, raw_row)
        nu_value, s_fraction = _parse_subtype(raw_row.get("subtype", ""))
        row["nu"] = nu_value
        row["s_fraction"] = s_fraction
        normalized.append(row)
    if len(normalized) != 10201:
        raise ValueError(f"Expected 10201 full-grid rows, got {len(normalized)}")
    return normalized


def _normalize_tm_sens(context: RunContext, test_id: str) -> List[Dict[str, Any]]:
    path = context.raw_file_path(test_id)
    if not path.exists():
        return []
    _, _, rows = _read_raw_table(path)
    normalized: List[Dict[str, Any]] = []
    for raw_row in rows:
        row = _normalize_metric_row(context, test_id, context.base_project_id, raw_row)
        if test_id == "tm_sens_rate":
            row["nu"] = row["rate"]
            row["optimal_salary_for_nu"] = row["salary"]
            row["salary_fraction"] = None
            row["optimal_nu_for_salary"] = None
        else:
            row["nu"] = None
            row["optimal_salary_for_nu"] = None
            row["salary_fraction"] = None
            row["optimal_nu_for_salary"] = row["rate"]
        normalized.append(row)
    if test_id == "tm_sens_rate" and len(normalized) not in {101, 10001}:
        raise ValueError(f"Expected 101 or 10001 tm_sens_rate rows, got {len(normalized)}")
    if test_id == "tm_sens_salary" and len(normalized) > 101:
        raise ValueError(f"Expected at most 101 tm_sens_salary rows, got {len(normalized)}")

    if test_id == "tm_sens_salary" and normalized:
        max_salary = max(
            float(row["salary"]) for row in normalized if row["salary"] is not None
        )
        for row in normalized:
            salary = row["salary"]
            row["salary_fraction"] = None if salary is None or max_salary == 0 else salary / max_salary
    return normalized


def _objective_value(context: RunContext, row: Dict[str, Any]) -> Any:
    return row["total_var"] if context.objective == "total_var" else row["total_cvar"]


def _positive_tail(value: Any) -> Any:
    if value is None or value == "":
        return value
    return abs(float(value))


def _build_optcont_table(optimality_rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [row for row in optimality_rows if row["project_id"] == "001"]


def _build_sens_optgap(context: RunContext, optimality_rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    if not optimality_rows:
        return []
    registry = load_registry()
    grouped: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for row in optimality_rows:
        grouped.setdefault(row["project_id"], {})[row["contract_type"]] = row

    output: List[Dict[str, Any]] = []
    for panel in registry.get_figure_panels("fig:sens-optgap"):
        for order_index, project_id in enumerate(panel.ordered_project_ids, start=1):
            project_rows = grouped[project_id]
            tm_row = project_rows["tm"]
            tm_value = float(_objective_value(context, tm_row))
            scale = abs(tm_value) if tm_value != 0 else 1.0

            def gap(contract_type: str) -> float:
                contract_value = float(_objective_value(context, project_rows[contract_type]))
                return 100.0 * (contract_value - tm_value) / scale

            output.append(
                {
                    "panel_id": panel.panel_id,
                    "group_id": panel.group_id,
                    "plot_order": order_index,
                    "project_id": project_id,
                    "x_value": _project_metadata(context.setting_id, project_id)["plot_x_value"],
                    "owner_enpv": tm_row["owner_enpv"],
                    "tm_total_objective": tm_value,
                    "cp_gap_pct": gap("cp"),
                    "lh_gap_pct": gap("lh"),
                    "ls_gap_pct": gap("ls"),
                    "best_gap_pct": min(gap("cp"), gap("lh"), gap("ls")),
                }
            )
    return output


def _build_convcurve_rows(full_grid_rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    output: List[Dict[str, Any]] = []
    for row in full_grid_rows:
        contract_type = row["contract_type"]
        if contract_type == "cp":
            output.append(
                {
                    "view": "rate",
                    "x_value": row["rate"],
                    "total_var": _positive_tail(row["total_var"]),
                    "total_cvar": _positive_tail(row["total_cvar"]),
                }
            )
        elif contract_type == "lh":
            output.append(
                {
                    "view": "salary",
                    "x_value": row["salary"],
                    "total_var": _positive_tail(row["total_var"]),
                    "total_cvar": _positive_tail(row["total_cvar"]),
                }
            )
    return output


def _build_tm_tvar_rows(rate_rows: List[Dict[str, Any]], salary_rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    output: List[Dict[str, Any]] = []
    for row in rate_rows:
        output.append(
            {
                "view": "rate",
                "x_value": row["nu"],
                "total_var": _positive_tail(row["total_var"]),
                "total_cvar": _positive_tail(row["total_cvar"]),
            }
        )
    for row in salary_rows:
        output.append(
            {
                "view": "salary",
                "x_value": row["salary"],
                "total_var": _positive_tail(row["total_var"]),
                "total_cvar": _positive_tail(row["total_cvar"]),
            }
        )
    return output


def _build_tm_optparam_rows(rate_rows: List[Dict[str, Any]], salary_rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    output: List[Dict[str, Any]] = []
    for row in rate_rows:
        output.append(
            {
                "view": "rate",
                "x_value": row["nu"],
                "optimal_salary_for_nu": row["optimal_salary_for_nu"],
            }
        )
    for row in salary_rows:
        output.append(
            {
                "view": "salary",
                "x_value": row["salary"],
                "optimal_nu_for_salary": row["optimal_nu_for_salary"],
            }
        )
    return output


def _build_tm_plateau_rows(
    context: RunContext,
    rate_rows: List[Dict[str, Any]],
    salary_rows: List[Dict[str, Any]],
    include: str,
) -> List[Dict[str, Any]]:
    output: List[Dict[str, Any]] = []
    for view, rows in (("rate", rate_rows), ("salary", salary_rows)):
        if not rows:
            continue
        best_value = min(float(_objective_value(context, row)) for row in rows)
        for row in rows:
            value = float(_objective_value(context, row))
            if abs(value - best_value) > 1e-4:
                continue
            common = {
                "view": view,
                "x_value": row["nu"] if view == "rate" else row["salary"],
                "contract_type": row["contract_type"],
            }
            if include == "var":
                common.update(
                    {
                        "builder_var": _positive_tail(row["builder_var"]),
                        "owner_var": _positive_tail(row["owner_var"]),
                    }
                )
            else:
                common.update(
                    {
                        "builder_risk": row["builder_risk"],
                        "owner_risk": row["owner_risk"],
                    }
                )
            output.append(common)
    return output


def _build_tm_plateau_cvar_rows(
    context: RunContext,
    rate_rows: List[Dict[str, Any]],
    salary_rows: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    output: List[Dict[str, Any]] = []
    for view, rows, x_key in (
        ("rate", rate_rows, "rate"),
        ("salary", salary_rows, "salary"),
    ):
        if not rows:
            continue
        best_value = min(float(_objective_value(context, row)) for row in rows)
        for row in rows:
            value = float(_objective_value(context, row))
            if abs(value - best_value) > 1e-4:
                continue
            output.append(
                {
                    "view": view,
                    "x_value": row[x_key],
                    "contract_type": row["contract_type"],
                    "rate": row["rate"],
                    "salary": row["salary"],
                    "total_var": _positive_tail(row["total_var"]),
                    "builder_cvar": _positive_tail(row["builder_cvar"]),
                    "owner_cvar": _positive_tail(row["owner_cvar"]),
                    "total_cvar": _positive_tail(row["total_cvar"]),
                }
            )
    return output


def _rows_to_sheet(rows: List[Dict[str, Any]]) -> List[List[Any]]:
    if not rows:
        return [["no_data"]]
    header = list(rows[0].keys())
    return [header] + [[row.get(column) for column in header] for row in rows]


def _write_csv(path: Path, rows: List[Dict[str, Any]]):
    if not rows:
        return
    fieldnames = list(rows[0].keys())
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def _write_export_manifest(path: Path, manifest: Dict[str, List[str]]):
    path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def _clear_managed_paper_exports(paper_export_path: Path):
    managed_names = [
        "table_optcont.csv",
        "fig_convcurve.csv",
        "fig_convcurve_nu.csv",
        "fig_convcurve_salary.csv",
        "fig_sens_tm_tvar_rate.csv",
        "fig_sens_tm_tvar_salary.csv",
        "fig_sens_tm_optparam_rate.csv",
        "fig_sens_tm_optparam_salary.csv",
        "fig_optcont_var_rate.csv",
        "fig_optcont_var_salary.csv",
        "fig_optcont_risk_rate.csv",
        "fig_optcont_risk_salary.csv",
        "fig_optcont_cvar_rate.csv",
        "fig_optcont_cvar_salary.csv",
        "fig_optcont_cvar_profile.csv",
        "fig_optcont_cvar_profile_salary.csv",
        "paper_export_manifest.json",
    ] + [f"fig_sens_optgap_panel{panel_id}.csv" for panel_id in range(1, 6)]
    for file_name in managed_names:
        path = paper_export_path / file_name
        if path.exists():
            path.unlink()


def _export_paper_data(
    context: RunContext,
    paper_table_optcont: List[Dict[str, Any]],
    paper_fig_sens_optgap: List[Dict[str, Any]],
    paper_fig_convcurve: List[Dict[str, Any]],
    paper_fig_sens_tm_tvar: List[Dict[str, Any]],
    paper_fig_sens_tm_optparam: List[Dict[str, Any]],
    paper_fig_optcont_var: List[Dict[str, Any]],
    paper_fig_optcont_risk: List[Dict[str, Any]],
    paper_fig_optcont_cvar: List[Dict[str, Any]],
):
    _clear_managed_paper_exports(context.paper_export_path)
    requested = set(context.tests_requested)
    export_manifest: Dict[str, List[str]] = {}

    def register(test_id: str, file_name: str, rows: List[Dict[str, Any]]):
        if test_id not in requested or not rows:
            return
        _write_csv(context.paper_export_path / file_name, rows)
        export_manifest.setdefault(test_id, []).append(file_name)

    register("optimality", "table_optcont.csv", paper_table_optcont)
    if "optimality" in requested:
        for panel_id in sorted({row["panel_id"] for row in paper_fig_sens_optgap}):
            panel_rows = [row for row in paper_fig_sens_optgap if row["panel_id"] == panel_id]
            register("optimality", f"fig_sens_optgap_panel{panel_id}.csv", panel_rows)

    register(
        "full_grid",
        "fig_convcurve_nu.csv",
        [row for row in paper_fig_convcurve if row["view"] == "rate"],
    )
    register(
        "full_grid",
        "fig_convcurve_salary.csv",
        [row for row in paper_fig_convcurve if row["view"] == "salary"],
    )

    register(
        "tm_sens_rate",
        "fig_sens_tm_tvar_rate.csv",
        [row for row in paper_fig_sens_tm_tvar if row["view"] == "rate"],
    )
    register(
        "tm_sens_rate",
        "fig_sens_tm_optparam_rate.csv",
        [row for row in paper_fig_sens_tm_optparam if row["view"] == "rate"],
    )
    register(
        "tm_sens_rate",
        "fig_optcont_var_rate.csv",
        [row for row in paper_fig_optcont_var if row["view"] == "rate"],
    )
    register(
        "tm_sens_rate",
        "fig_optcont_risk_rate.csv",
        [row for row in paper_fig_optcont_risk if row["view"] == "rate"],
    )
    register(
        "tm_sens_rate",
        "fig_optcont_cvar_rate.csv",
        [row for row in paper_fig_optcont_cvar if row["view"] == "rate"],
    )

    register(
        "tm_sens_salary",
        "fig_sens_tm_tvar_salary.csv",
        [row for row in paper_fig_sens_tm_tvar if row["view"] == "salary"],
    )
    register(
        "tm_sens_salary",
        "fig_sens_tm_optparam_salary.csv",
        [row for row in paper_fig_sens_tm_optparam if row["view"] == "salary"],
    )
    register(
        "tm_sens_salary",
        "fig_optcont_var_salary.csv",
        [row for row in paper_fig_optcont_var if row["view"] == "salary"],
    )
    register(
        "tm_sens_salary",
        "fig_optcont_risk_salary.csv",
        [row for row in paper_fig_optcont_risk if row["view"] == "salary"],
    )
    register(
        "tm_sens_salary",
        "fig_optcont_cvar_salary.csv",
        [row for row in paper_fig_optcont_cvar if row["view"] == "salary"],
    )

    _write_export_manifest(
        context.paper_export_path / "paper_export_manifest.json",
        {
            "run_id": [context.run_id],
            "tests_requested": list(context.tests_requested),
            **{test_id: sorted(file_names) for test_id, file_names in sorted(export_manifest.items())},
        },
    )


def postprocess_run(context: RunContext, export_paper_data: bool = False) -> Path:
    registry = load_registry()
    optimality_rows = _normalize_optimality(context)
    full_grid_rows = _normalize_full_grid(context)
    tm_rate_rows = _normalize_tm_sens(context, "tm_sens_rate")
    tm_salary_rows = _normalize_tm_sens(context, "tm_sens_salary")

    paper_table_optcont = _build_optcont_table(optimality_rows)
    paper_fig_sens_optgap = _build_sens_optgap(context, optimality_rows)
    paper_fig_convcurve = _build_convcurve_rows(full_grid_rows)
    paper_fig_sens_tm_tvar = _build_tm_tvar_rows(tm_rate_rows, tm_salary_rows)
    paper_fig_sens_tm_optparam = _build_tm_optparam_rows(tm_rate_rows, tm_salary_rows)
    paper_fig_optcont_var = _build_tm_plateau_rows(
        context, tm_rate_rows, tm_salary_rows, include="var"
    )
    paper_fig_optcont_risk = _build_tm_plateau_rows(
        context, tm_rate_rows, tm_salary_rows, include="risk"
    )
    paper_fig_optcont_cvar = _build_tm_plateau_cvar_rows(
        context, tm_rate_rows, tm_salary_rows
    )

    sheets = [
        ("run_info", _rows_to_sheet([context.__dict__])),
        ("settings", _rows_to_sheet([registry.get_setting(context.setting_id)])),
        ("project_groups", _rows_to_sheet(list(registry.project_groups.values()))),
        ("projects", _rows_to_sheet(registry.get_project_rows(context.setting_id))),
        ("optimal_contracts", _rows_to_sheet(optimality_rows)),
        ("full_grid", _rows_to_sheet(full_grid_rows)),
        ("tm_sens_rate", _rows_to_sheet(tm_rate_rows)),
        ("tm_sens_salary", _rows_to_sheet(tm_salary_rows)),
        ("paper_table_optcont", _rows_to_sheet(paper_table_optcont)),
        ("paper_fig_sens_optgap", _rows_to_sheet(paper_fig_sens_optgap)),
        ("paper_fig_convcurve", _rows_to_sheet(paper_fig_convcurve)),
        ("paper_fig_sens_tm_tvar", _rows_to_sheet(paper_fig_sens_tm_tvar)),
        ("paper_fig_sens_tm_optparam", _rows_to_sheet(paper_fig_sens_tm_optparam)),
        ("paper_fig_optcont_var", _rows_to_sheet(paper_fig_optcont_var)),
        ("paper_fig_optcont_risk", _rows_to_sheet(paper_fig_optcont_risk)),
        ("paper_fig_optcont_cvar", _rows_to_sheet(paper_fig_optcont_cvar)),
    ]

    workbook_path = context.processed_path / "results.xlsx"
    write_xlsx(workbook_path, sheets)

    if export_paper_data:
        _export_paper_data(
            context,
            paper_table_optcont,
            paper_fig_sens_optgap,
            paper_fig_convcurve,
            paper_fig_sens_tm_tvar,
            paper_fig_sens_tm_optparam,
            paper_fig_optcont_var,
            paper_fig_optcont_risk,
            paper_fig_optcont_cvar,
        )

    return workbook_path
