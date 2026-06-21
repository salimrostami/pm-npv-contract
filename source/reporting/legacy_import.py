import csv
import json
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from source.definit.param import params
from source.reporting.registry import load_registry
from source.reporting.postprocess import postprocess_run
from source.reporting.run_context import create_run_context


ROOT_DIR = Path(__file__).resolve().parents[2]
PAPER_HELPER_DIR = ROOT_DIR / "paper" / "helper_data"


@dataclass(frozen=True)
class LegacySection:
    section_id: str
    helper_dir_name: str
    source_dir: Path
    setting_id: str
    objective: str
    tests_requested: List[str]
    raw_sources: Dict[str, str]
    workbook_source: str
    notes: str
    table_label_suffix: str
    bold_best_labels: bool
    gray_row_labels: List[str]
    table_metric_family: str = "var"


LEGACY_SECTIONS = {
    "section_6_2_medium": LegacySection(
        section_id="section_6_2_medium",
        helper_dir_name="section_6_2_medium",
        source_dir=ROOT_DIR / "reports" / "2. medium I projects",
        setting_id="S2_medium_I",
        objective="total_var",
        tests_requested=["optimality", "full_grid", "tm_sens_rate", "tm_sens_salary"],
        raw_sources={
            "optimality": "~opt_report-final-equal-enpvs.txt",
            "full_grid": "20251019_142741-P001-xFull.txt",
            "tm_sens_rate": "20251019_142722-P001-tm-sens-rate.txt",
            "tm_sens_salary": "20251019_142732-P001-tm-sens-salary.txt",
        },
        workbook_source="Consolidate.xlsx",
        notes="Imported from legacy Section 6.2 report folder.",
        table_label_suffix="optcont",
        bold_best_labels=True,
        gray_row_labels=["CP", "TM"],
    ),
    "section_6_3_large": LegacySection(
        section_id="section_6_3_large",
        helper_dir_name="section_6_3_large",
        source_dir=ROOT_DIR / "reports" / "1. Large I projects",
        setting_id="S1_large_I",
        objective="total_var",
        tests_requested=["optimality", "full_grid", "tm_sens_rate", "tm_sens_salary"],
        raw_sources={
            "optimality": "~opt_report-final-Large-I.txt",
            "full_grid": "20251018_121744-P001-xFull.txt",
            "tm_sens_rate": "20251018_121731-P001-tm-sens-rate.txt",
            "tm_sens_salary": "20251018_121735-P001-tm-sens-salary.txt",
        },
        workbook_source="Consolidate1.xlsx",
        notes="Imported from legacy Section 6.3 report folder.",
        table_label_suffix="optcont2",
        bold_best_labels=False,
        gray_row_labels=[],
    ),
    "section_6_2_medium_cvar_fixed_benpv": LegacySection(
        section_id="section_6_2_medium_cvar_fixed_benpv",
        helper_dir_name="section_6_2_medium_cvar_fixed_benpv",
        source_dir=ROOT_DIR / "reports" / "old results" / "raw manual from old",
        setting_id="S2_medium_I",
        objective="total_cvar",
        tests_requested=["optimality", "full_grid", "tm_sens_rate", "tm_sens_salary"],
        raw_sources={
            "optimality": "~opt_cvar_report.txt",
            "full_grid": "20260604_185222-P001-xFull.txt",
            "tm_sens_rate": "20260604_185222-P001-tm-sens-rate-cvar.txt",
            "tm_sens_salary": "20260604_185222-P001-tm-sens-salary-cvar.txt",
        },
        workbook_source="",
        notes=(
            "Imported from corrected archived CVaR raw files for the fixed B_ENPV "
            "setting (factor = 0)."
        ),
        table_label_suffix="optcont",
        bold_best_labels=True,
        gray_row_labels=["CP", "TM"],
        table_metric_family="cvar",
    ),
}


def _fixed_assumptions():
    return {
        "dist": params.dist,
        "enpvs_factor": params.enpvs_factor,
        "var_alpha": params.varAlpha,
    }


def _copy_legacy_raw(source_path: Path, target_path: Path, metadata_lines: Iterable[str]):
    lines = source_path.read_text(encoding="utf-8").splitlines()
    with target_path.open("w", encoding="utf-8", newline="\n") as handle:
        for line in metadata_lines:
            handle.write(f"{line}\n")
        for line in lines:
            if line.strip():
                handle.write(f"{line.rstrip()}\n")


STANDARD_HEADERS = {
    "optimality": [
        "time",
        "proj_id",
        "cont_type",
        "reward",
        "rate",
        "salary",
        "B_ENPV",
        "O_ENPV",
        "B_Risk",
        "O_Risk",
        "B_VaR_SF",
        "O_VaR_SF",
        "T_VaR_SF",
        "B_CVaR_SF",
        "O_CVaR_SF",
        "T_CVaR_SF",
    ],
    "full_grid": [
        "type",
        "subtype",
        "reward",
        "rate",
        "salary",
        "B_ENPV",
        "O_ENPV",
        "B_Risk",
        "O_Risk",
        "B_VaR_SF",
        "O_VaR_SF",
        "T_VaR_SF",
        "B_CVaR_SF",
        "O_CVaR_SF",
        "T_CVaR_SF",
    ],
    "tm_sens_rate": [
        "type",
        "reward",
        "rate",
        "salary",
        "B_ENPV",
        "O_ENPV",
        "B_Risk",
        "O_Risk",
        "B_VaR_SF",
        "O_VaR_SF",
        "T_VaR_SF",
        "B_CVaR_SF",
        "O_CVaR_SF",
        "T_CVaR_SF",
    ],
    "tm_sens_salary": [
        "type",
        "reward",
        "rate",
        "salary",
        "B_ENPV",
        "O_ENPV",
        "B_Risk",
        "O_Risk",
        "B_VaR_SF",
        "O_VaR_SF",
        "T_VaR_SF",
        "B_CVaR_SF",
        "O_CVaR_SF",
        "T_CVaR_SF",
    ],
}


LEGACY_COLUMN_ALIASES = {
    "B_VaR_SF": ("B_VaR_SF", "B_VaR"),
    "O_VaR_SF": ("O_VaR_SF", "O_VaR"),
    "T_VaR_SF": ("T_VaR_SF", "T_VaR"),
    "B_CVaR_SF": ("B_CVaR_SF", "B_CVaR"),
    "O_CVaR_SF": ("O_CVaR_SF", "O_CVaR"),
    "T_CVaR_SF": ("T_CVaR_SF", "T_CVaR"),
}


def _read_legacy_table(path: Path):
    lines = path.read_text(encoding="utf-8").splitlines()
    content = [line.rstrip() for line in lines if line.strip()]
    header_index = 0
    while header_index < len(content) and content[header_index].startswith("#"):
        header_index += 1
    if header_index >= len(content):
        raise ValueError(f"No header found in legacy raw file: {path}")
    header = [token.strip() for token in content[header_index].split("\t")]
    rows = []
    for line in content[header_index + 1 :]:
        values = [token.strip() for token in line.split("\t")]
        if len(values) < len(header):
            values.extend([""] * (len(header) - len(values)))
        rows.append(dict(zip(header, values)))
    return rows


def _copy_legacy_raw_standardized(
    source_path: Path,
    target_path: Path,
    metadata_lines: Iterable[str],
    test_id: str,
):
    standard_header = STANDARD_HEADERS[test_id]
    rows = _read_legacy_table(source_path)
    with target_path.open("w", encoding="utf-8", newline="\n") as handle:
        for line in metadata_lines:
            handle.write(f"{line}\n")
        handle.write("\t".join(standard_header) + "\n")
        for row in rows:
            values = []
            for column in standard_header:
                aliases = LEGACY_COLUMN_ALIASES.get(column, (column,))
                value = ""
                used_alias = None
                for alias in aliases:
                    if alias in row and row.get(alias, "") != "":
                        value = row[alias]
                        used_alias = alias
                        break
                if used_alias is not None and used_alias != column and value != "":
                    try:
                        value = str(-float(value))
                    except ValueError:
                        pass
                values.append(value)
            handle.write("\t".join(values) + "\n")


def _read_xlsx_sheet(path: Path, sheet_name: str) -> List[List[str]]:
    spreadsheet_ns = {"a": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    rel_ns = {"r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}
    rel_key = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"

    with ZipFile(path) as archive:
        shared_strings: List[str] = []
        if "xl/sharedStrings.xml" in archive.namelist():
            shared_root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
            for item in shared_root.findall("a:si", spreadsheet_ns):
                text_parts = [node.text or "" for node in item.iterfind(".//a:t", spreadsheet_ns)]
                shared_strings.append("".join(text_parts))

        workbook_root = ET.fromstring(archive.read("xl/workbook.xml"))
        rel_root = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        rel_map = {rel.attrib["Id"]: rel.attrib["Target"] for rel in rel_root}

        target = None
        for sheet in workbook_root.find("a:sheets", spreadsheet_ns):
            if sheet.attrib["name"] == sheet_name:
                target = "xl/" + rel_map[sheet.attrib[rel_key]]
                break
        if target is None:
            raise ValueError(f"Sheet {sheet_name} not found in {path}")

        sheet_root = ET.fromstring(archive.read(target))
        rows: List[List[str]] = []
        for row in sheet_root.findall(".//a:sheetData/a:row", spreadsheet_ns):
            row_values: List[str] = []
            for cell in row.findall("a:c", spreadsheet_ns):
                cell_type = cell.attrib.get("t")
                value_node = cell.find("a:v", spreadsheet_ns)
                if cell_type == "s" and value_node is not None:
                    row_values.append(shared_strings[int(value_node.text)])
                elif value_node is not None:
                    row_values.append(value_node.text or "")
                else:
                    inline_node = cell.find("a:is", spreadsheet_ns)
                    if inline_node is None:
                        row_values.append("")
                    else:
                        text_parts = [
                            node.text or "" for node in inline_node.iterfind(".//a:t", spreadsheet_ns)
                        ]
                        row_values.append("".join(text_parts))
            rows.append(row_values)
        return rows


def _copy_legacy_optimality_from_workbook(
    workbook_path: Path,
    target_path: Path,
    metadata_lines: Iterable[str],
):
    sheet_rows = _read_xlsx_sheet(workbook_path, "OPT")
    trimmed_rows: List[List[str]] = []
    for row in sheet_rows[:105]:
        stripped = [cell.strip() for cell in row]
        if len(stripped) == 13:
            # One archived row in the large-I workbook is truncated. The three trailing
            # values still correspond to the exact builder/owner/total VaR columns, so
            # we reinsert the missing risk/sim-total placeholders to recover the schema.
            stripped = stripped[:10] + ["", ""] + [stripped[10], stripped[11], "", stripped[12]]
        trimmed_rows.append(stripped[:16])
    with target_path.open("w", encoding="utf-8", newline="\n") as handle:
        for line in metadata_lines:
            handle.write(f"{line}\n")
        for row in trimmed_rows:
            if any(cell for cell in row):
                handle.write("\t".join(row) + "\n")


def _read_csv_rows(path: Path) -> List[Dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _write_csv(path: Path, rows: List[Dict[str, object]]):
    if not rows:
        return
    fieldnames = list(rows[0].keys())
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def _parse_float(value: str) -> float:
    return float(value)


def _format_intish(value: float) -> str:
    rounded = round(value)
    if abs(value - rounded) <= 1e-9:
        return str(int(rounded))
    return f"{value:.3f}"


def _format_integer(value: float) -> str:
    return str(int(round(value)))


def _format_rate(value: float) -> str:
    return f"{value:.3f}"


def _format_rate_2(value: float) -> str:
    return f"{value:.2f}"


def _format_risk(value: float) -> str:
    return f"{value:.2f}"


def _format_var(value: float) -> str:
    return f"{value:.2f}"


def _format_var_2(value: float) -> str:
    return f"{value:.2f}"


def _tail_delta(value: float) -> float:
    return abs(value)


def _decorate(content: str, is_bold: bool) -> str:
    return f"\\textbf{{{content}}}" if is_bold else content


def _display_numeric(
    row: Dict[str, str],
    key: str,
    formatter,
    transform=lambda value: value,
) -> float:
    return float(formatter(transform(_parse_float(row[key]))))


def _build_table_rows_tex(
    table_rows: List[Dict[str, str]],
    destination: Path,
    bold_best_labels: bool,
    gray_row_labels: List[str],
    metric_family: str,
):
    ordered_labels = ["LS", "CP", "LH", "TM"]
    rows_by_label = {row["contract_type"].upper(): row for row in table_rows}
    selected_rows = [rows_by_label[label] for label in ordered_labels if label in rows_by_label]
    if not selected_rows:
        return

    total_key = "total_var" if metric_family == "var" else "total_cvar"
    builder_metric_key = "builder_var" if metric_family == "var" else "builder_cvar"
    owner_metric_key = "owner_var" if metric_family == "var" else "owner_cvar"
    total_metric_formatter = _format_var if metric_family == "var" else _format_var_2
    tail_formatter = _format_var if metric_family == "var" else _format_var_2
    best_total_var = min(
        _display_numeric(row, "total_var", _format_var_2, _tail_delta) for row in selected_rows
    )
    best_total_metric = min(
        _display_numeric(row, total_key, total_metric_formatter, _tail_delta)
        for row in selected_rows
    )
    best_builder_risk = min(
        _display_numeric(row, "builder_risk", _format_risk) for row in selected_rows
    )
    best_owner_risk = min(
        _display_numeric(row, "owner_risk", _format_risk) for row in selected_rows
    )
    best_builder_metric = min(
        _display_numeric(row, builder_metric_key, tail_formatter, _tail_delta)
        for row in selected_rows
    )
    best_owner_metric = min(
        _display_numeric(row, owner_metric_key, tail_formatter, _tail_delta)
        for row in selected_rows
    )
    cvar_available_rows = [row for row in selected_rows if row.get("total_cvar") not in (None, "")]
    best_total_cvar = (
        min(_display_numeric(row, "total_cvar", _format_var, _tail_delta) for row in cvar_available_rows)
        if cvar_available_rows
        else None
    )

    lines: List[str] = []
    for row in selected_rows:
        label = row["contract_type"].upper()
        is_best_total = (
            abs(
                _display_numeric(row, total_key, total_metric_formatter, _tail_delta)
                - best_total_metric
            )
            <= 1e-9
        )
        prefix = "\\grayrow" if label in gray_row_labels else ""
        rendered_label = _decorate(label, bold_best_labels and is_best_total)
        if metric_family == "var":
            rendered_cells = [
                rendered_label,
                _format_integer(_parse_float(row["reward"])),
                _format_rate_2(_parse_float(row["rate"])),
                _format_integer(_parse_float(row["salary"])),
                _decorate(
                    _format_risk(_parse_float(row["builder_risk"])),
                    abs(_display_numeric(row, "builder_risk", _format_risk) - best_builder_risk)
                    <= 1e-9,
                ),
                _decorate(
                    _format_risk(_parse_float(row["owner_risk"])),
                    abs(_display_numeric(row, "owner_risk", _format_risk) - best_owner_risk)
                    <= 1e-9,
                ),
                _decorate(
                    (
                        _format_var(_tail_delta(_parse_float(row["total_cvar"])))
                        if row.get("total_cvar") not in (None, "")
                        else ""
                    ),
                    abs(
                        _display_numeric(row, "total_cvar", _format_var, _tail_delta)
                        - best_total_cvar
                    )
                    <= 1e-9
                    if best_total_cvar is not None and row.get("total_cvar") not in (None, "")
                    else False,
                ),
                _decorate(
                    _format_var(_tail_delta(_parse_float(row[builder_metric_key]))),
                    abs(
                        _display_numeric(row, builder_metric_key, _format_var, _tail_delta)
                        - best_builder_metric
                    )
                    <= 1e-9,
                ),
                _decorate(
                    _format_var(_tail_delta(_parse_float(row[owner_metric_key]))),
                    abs(
                        _display_numeric(row, owner_metric_key, _format_var, _tail_delta)
                        - best_owner_metric
                    )
                    <= 1e-9,
                ),
                _decorate(
                    _format_var(_tail_delta(_parse_float(row[total_key]))),
                    is_best_total,
                ),
            ]
        else:
            rendered_cells = [
                rendered_label,
                _format_integer(_parse_float(row["reward"])),
                _format_rate_2(_parse_float(row["rate"])),
                _format_integer(_parse_float(row["salary"])),
                _decorate(
                    _format_risk(_parse_float(row["builder_risk"])),
                    abs(_display_numeric(row, "builder_risk", _format_risk) - best_builder_risk)
                    <= 1e-9,
                ),
                _decorate(
                    _format_risk(_parse_float(row["owner_risk"])),
                    abs(_display_numeric(row, "owner_risk", _format_risk) - best_owner_risk)
                    <= 1e-9,
                ),
                _decorate(
                    _format_var_2(_tail_delta(_parse_float(row["total_var"]))),
                    abs(
                        _display_numeric(row, "total_var", _format_var_2, _tail_delta)
                        - best_total_var
                    )
                    <= 1e-9,
                ),
                _decorate(
                    _format_var_2(_tail_delta(_parse_float(row[builder_metric_key]))),
                    abs(
                        _display_numeric(row, builder_metric_key, _format_var_2, _tail_delta)
                        - best_builder_metric
                    )
                    <= 1e-9,
                ),
                _decorate(
                    _format_var_2(_tail_delta(_parse_float(row[owner_metric_key]))),
                    abs(
                        _display_numeric(row, owner_metric_key, _format_var_2, _tail_delta)
                        - best_owner_metric
                    )
                    <= 1e-9,
                ),
                _decorate(
                    _format_var_2(_tail_delta(_parse_float(row[total_key]))),
                    is_best_total,
                ),
            ]
        line_prefix = f"{prefix} " if prefix else ""
        lines.append(f"{line_prefix}{' & '.join(rendered_cells)} \\\\")

    destination.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _copy_if_exists(source: Path, target: Path):
    if source.exists():
        shutil.copy2(source, target)


def _publish_helper_files(section: LegacySection, context):
    helper_dir = PAPER_HELPER_DIR / section.helper_dir_name
    helper_dir.mkdir(parents=True, exist_ok=True)

    _copy_if_exists(context.processed_path / "results.xlsx", helper_dir / "processed_results.xlsx")
    _copy_if_exists(context.manifest_file, helper_dir / "run_manifest.json")

    exported_names = [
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
    ] + [f"fig_sens_optgap_panel{panel_id}.csv" for panel_id in range(1, 6)]

    for file_name in exported_names:
        _copy_if_exists(context.paper_export_path / file_name, helper_dir / file_name)

    table_rows = _read_csv_rows(helper_dir / "table_optcont.csv")
    _build_table_rows_tex(
        table_rows,
        helper_dir / f"{section.table_label_suffix}_rows.tex",
        bold_best_labels=section.bold_best_labels,
        gray_row_labels=section.gray_row_labels,
        metric_family=section.table_metric_family,
    )

    manifest = {
        "section_id": section.section_id,
        "helper_dir": str(helper_dir),
        "run_id": context.run_id,
        "source_dir": str(section.source_dir),
        "setting_id": section.setting_id,
        "objective": section.objective,
        "tests_requested": section.tests_requested,
    }
    (helper_dir / "helper_manifest.json").write_text(
        json.dumps(manifest, indent=2),
        encoding="utf-8",
    )


def import_legacy_section(section_id: str):
    section = LEGACY_SECTIONS[section_id]
    context = create_run_context(
        setting_id=section.setting_id,
        objective=section.objective,
        tests_requested=section.tests_requested,
        base_project_id="001",
        fixed_assumptions=_fixed_assumptions(),
        run_label=f"legacy-{section.helper_dir_name}",
        notes=section.notes,
    )

    for test_id, file_name in section.raw_sources.items():
        source_path = section.source_dir / file_name
        if not source_path.exists():
            raise FileNotFoundError(f"Legacy file not found: {source_path}")
        metadata_lines = context.metadata_lines(
            test_id,
            "all_projects" if test_id == "optimality" else "base_project_only",
        )
        if test_id == "optimality":
            workbook_path = section.source_dir / section.workbook_source
            if section.workbook_source and workbook_path.exists():
                _copy_legacy_optimality_from_workbook(
                    workbook_path,
                    context.raw_file_path(test_id),
                    metadata_lines,
                )
                continue
        _copy_legacy_raw_standardized(
            source_path,
            context.raw_file_path(test_id),
            metadata_lines,
            test_id,
        )

    postprocess_run(context, export_paper_data=True)
    _publish_helper_files(section, context)
    return context


def import_all_legacy_sections():
    contexts = []
    for section_id in ("section_6_2_medium", "section_6_3_large"):
        contexts.append(import_legacy_section(section_id))
    return contexts


FINAL_HELPER_DIRS = {
    "section_6_2_setting_1": {
        "helper_dir_name": "section_6_2_setting_1",
        "setting_id": "S2_medium_I",
        "sources": {
            "var_run": ROOT_DIR
            / "reports"
            / "runs"
            / "20260604_164830-S2_medium_I-total_var-optimality-full_grid-tm_sens_rate-tm_sens_salary-legacy-section_6_2_medium",
            "cvar_run": ROOT_DIR
            / "reports"
            / "runs"
            / "20260604_213059-S2_medium_I-t_cvar-all-legacy-section_6_2_medium_cvar_fixed_benpv",
        },
    },
    "section_6_3_setting_2": {
        "helper_dir_name": "section_6_3_setting_2",
        "setting_id": "S1_large_I",
        "sources": {
            "cvar_run": ROOT_DIR
            / "reports"
            / "runs"
            / "20260604_204714-S1_large_I-total_cvar-all-cvar_all",
            "var_run": ROOT_DIR
            / "reports"
            / "runs"
            / "20260604_164539-S1_large_I-total_var-optimality-full_grid-tm_sens_rate-tm_sens_salary-legacy-section_6_3_large",
        },
    },
}


def _resolve_run_dir(path: Path) -> Path:
    if path.exists():
        return path
    archived_path = ROOT_DIR / "reports" / "runs" / "Old runs" / path.name
    if archived_path.exists():
        return archived_path
    return path


def _copy_renamed_files(source_dir: Path, target_dir: Path, mapping: Dict[str, str]):
    source_dir = _resolve_run_dir(source_dir)
    for source_name, target_name in mapping.items():
        source_path = source_dir / source_name
        if not source_path.exists():
            raise FileNotFoundError(f"Expected helper source file not found: {source_path}")
        shutil.copy2(source_path, target_dir / target_name)


def _normalize_paper_csv_tail_columns(path: Path):
    tail_columns = {
        "total_var",
        "total_cvar",
        "builder_var",
        "owner_var",
        "builder_cvar",
        "owner_cvar",
        "tm_total_objective",
    }
    rows = _read_csv_rows(path)
    if not rows:
        return
    updated = False
    for row in rows:
        for column in tail_columns.intersection(row.keys()):
            value = row.get(column)
            if value in (None, ""):
                continue
            normalized = str(abs(_parse_float(value)))
            if normalized != value:
                row[column] = normalized
                updated = True
    if updated:
        _write_csv(path, rows)


def _backfill_var_table_cvar_columns(var_table_path: Path, setting_id: str):
    if not var_table_path.exists():
        return
    from source.definit.contract import Contract
    from source.definit.project import Result
    from source.evaluate.exact_eval import exact_calculations

    var_rows = _read_csv_rows(var_table_path)
    if not var_rows:
        return
    project = _project_for_setting(setting_id)
    base_row = next((row for row in var_rows if row["project_id"] == "001"), None)
    if not base_row:
        return
    owner_target_enpv = _parse_float(base_row["owner_enpv"])
    builder_target_enpv = _parse_float(base_row["builder_enpv"])
    project.owner_target_enpv = owner_target_enpv
    project.owner_threshold = owner_target_enpv - builder_target_enpv

    updated = False
    for row in var_rows:
        if row.get("total_cvar") not in (None, ""):
            continue
        reward = _parse_float(row["reward"])
        rate = _parse_float(row["rate"])
        salary = _parse_float(row["salary"])
        contract = Contract(row["contract_type"], reward, rate, salary, row.get("subtype", ""))
        builder = Result()
        owner = Result()
        exact_calculations(project, contract, builder, owner, 0, calc_cvar=True)
        row["builder_cvar"] = str(builder.cvar)
        row["owner_cvar"] = str(owner.cvar)
        row["total_cvar"] = str(builder.cvar + owner.cvar)
        updated = True
    if updated:
        _write_csv(var_table_path, var_rows)


def _project_for_setting(setting_id: str, project_id: str = "001"):
    from source.definit.project import Project

    registry = load_registry()
    row = registry.get_project_row(setting_id, project_id)
    return Project(
        project_id,
        row["c_down_pay"],
        row["c_low_b"],
        row["c_high_a"],
        row["d_lambda"],
        row["d_low_l"],
        row["d_high_h"],
        row["discount_rate"],
        row["b_t_enpv"],
        row["owner_income"],
    )


def _build_cvar_plateau_from_var_exports(
    *,
    setting_id: str,
    table_source: Path,
    var_plateau_source: Path,
    optparam_source: Path,
    x_mode: str,
    destination: Path,
):
    from source.definit.contract import Contract, calc_reward
    from source.definit.project import Result
    from source.evaluate.exact_eval import exact_calculations

    table_rows = _read_csv_rows(table_source)
    base_row = next(row for row in table_rows if row["project_id"] == "001")
    owner_target_enpv = _parse_float(base_row["owner_enpv"])
    builder_target_enpv = _parse_float(base_row["builder_enpv"])

    project = _project_for_setting(setting_id)
    project.owner_target_enpv = owner_target_enpv
    project.owner_threshold = owner_target_enpv - builder_target_enpv

    plateau_rows = _read_csv_rows(var_plateau_source)
    optparam_rows = _read_csv_rows(optparam_source)
    if x_mode == "rate":
        optparam = {
            _parse_float(row["x_value"]): _parse_float(row["optimal_salary_for_nu"])
            for row in optparam_rows
        }
    else:
        optparam = {
            _parse_float(row["x_value"]): _parse_float(row["optimal_nu_for_salary"])
            for row in optparam_rows
        }

    output_rows: List[Dict[str, object]] = []
    for row in plateau_rows:
        x_value = _parse_float(row["x_value"])
        if x_mode == "rate":
            rate = x_value
            salary = optparam[x_value]
        else:
            salary = x_value
            rate = optparam[x_value]

        reward = calc_reward(project, project.b_t_enpv, rate, salary)
        contract = Contract("tm", reward, rate, salary, "")
        builder = Result()
        owner = Result()
        exact_calculations(project, contract, builder, owner, 0, calc_cvar=True)

        output_rows.append(
            {
                "view": x_mode,
                "x_value": x_value,
                "contract_type": row["contract_type"],
                "rate": rate,
                "salary": salary,
                "total_var": builder.var + owner.var,
                "builder_cvar": builder.cvar,
                "owner_cvar": owner.cvar,
                "total_cvar": builder.cvar + owner.cvar,
            }
        )

    _write_csv(destination, output_rows)


def _write_final_helper_manifest(
    helper_dir: Path,
    section_id: str,
    file_names: List[str],
    source_runs: Dict[str, str],
):
    manifest = {
        "section_id": section_id,
        "helper_dir": str(helper_dir),
        "files": sorted(file_names),
        "source_runs": source_runs,
    }
    (helper_dir / "helper_manifest.json").write_text(
        json.dumps(manifest, indent=2),
        encoding="utf-8",
    )


def publish_final_paper_helpers():
    final_medium_dir = PAPER_HELPER_DIR / FINAL_HELPER_DIRS["section_6_2_setting_1"]["helper_dir_name"]
    final_large_dir = PAPER_HELPER_DIR / FINAL_HELPER_DIRS["section_6_3_setting_2"]["helper_dir_name"]

    for helper_dir in (final_medium_dir, final_large_dir):
        if helper_dir.exists():
            shutil.rmtree(helper_dir)
        helper_dir.mkdir(parents=True, exist_ok=True)

    medium_sources = {
        name: _resolve_run_dir(path)
        for name, path in FINAL_HELPER_DIRS["section_6_2_setting_1"]["sources"].items()
    }
    _copy_renamed_files(
        medium_sources["var_run"] / "paper_export",
        final_medium_dir,
        {
            "table_optcont.csv": "table_optcont_var.csv",
            "fig_convcurve_nu.csv": "fig_convcurve_var_rate.csv",
            "fig_convcurve_salary.csv": "fig_convcurve_var_salary.csv",
            "fig_sens_tm_tvar_rate.csv": "fig_tm_objective_var_rate.csv",
            "fig_sens_tm_tvar_salary.csv": "fig_tm_objective_var_salary.csv",
            "fig_sens_tm_optparam_rate.csv": "fig_tm_optparam_var_rate.csv",
            "fig_sens_tm_optparam_salary.csv": "fig_tm_optparam_var_salary.csv",
            "fig_optcont_var_rate.csv": "fig_tm_plateau_var_rate.csv",
            "fig_optcont_var_salary.csv": "fig_tm_plateau_var_salary.csv",
            "fig_optcont_risk_rate.csv": "fig_tm_plateau_risk_rate.csv",
            "fig_optcont_risk_salary.csv": "fig_tm_plateau_risk_salary.csv",
            **{
                f"fig_sens_optgap_panel{panel_id}.csv": f"fig_optgap_var_panel{panel_id}.csv"
                for panel_id in range(1, 6)
            },
        },
    )
    _copy_renamed_files(
        medium_sources["cvar_run"] / "paper_export",
        final_medium_dir,
        {
            "table_optcont.csv": "table_optcont_cvar.csv",
            "fig_convcurve_nu.csv": "fig_convcurve_cvar_rate.csv",
            "fig_convcurve_salary.csv": "fig_convcurve_cvar_salary.csv",
            "fig_sens_tm_tvar_rate.csv": "fig_tm_objective_cvar_rate.csv",
            "fig_sens_tm_tvar_salary.csv": "fig_tm_objective_cvar_salary.csv",
            "fig_sens_tm_optparam_rate.csv": "fig_tm_optparam_cvar_rate.csv",
            "fig_sens_tm_optparam_salary.csv": "fig_tm_optparam_cvar_salary.csv",
            **{
                f"fig_sens_optgap_panel{panel_id}.csv": f"fig_optgap_cvar_panel{panel_id}.csv"
                for panel_id in range(1, 6)
            },
        },
    )
    _backfill_var_table_cvar_columns(final_medium_dir / "table_optcont_var.csv", "S2_medium_I")
    _build_cvar_plateau_from_var_exports(
        setting_id="S2_medium_I",
        table_source=final_medium_dir / "table_optcont_cvar.csv",
        var_plateau_source=medium_sources["var_run"] / "paper_export" / "fig_optcont_var_rate.csv",
        optparam_source=medium_sources["var_run"] / "paper_export" / "fig_sens_tm_optparam_rate.csv",
        x_mode="rate",
        destination=final_medium_dir / "fig_tm_plateau_cvar_rate.csv",
    )
    _build_cvar_plateau_from_var_exports(
        setting_id="S2_medium_I",
        table_source=final_medium_dir / "table_optcont_cvar.csv",
        var_plateau_source=medium_sources["var_run"] / "paper_export" / "fig_optcont_var_salary.csv",
        optparam_source=medium_sources["var_run"] / "paper_export" / "fig_sens_tm_optparam_salary.csv",
        x_mode="salary",
        destination=final_medium_dir / "fig_tm_plateau_cvar_salary.csv",
    )
    _build_table_rows_tex(
        _read_csv_rows(final_medium_dir / "table_optcont_var.csv"),
        final_medium_dir / "optcont_var_rows.tex",
        bold_best_labels=True,
        gray_row_labels=["CP", "TM"],
        metric_family="var",
    )
    _build_table_rows_tex(
        _read_csv_rows(final_medium_dir / "table_optcont_cvar.csv"),
        final_medium_dir / "optcont_cvar_rows.tex",
        bold_best_labels=True,
        gray_row_labels=["CP", "TM"],
        metric_family="cvar",
    )
    medium_files = [path.name for path in final_medium_dir.iterdir() if path.is_file()]
    for file_name in medium_files:
        if file_name.endswith(".csv"):
            _normalize_paper_csv_tail_columns(final_medium_dir / file_name)
    medium_files = [path.name for path in final_medium_dir.iterdir() if path.is_file()]
    _write_final_helper_manifest(
        final_medium_dir,
        "section_6_2_setting_1",
        medium_files,
        {name: str(path) for name, path in medium_sources.items()},
    )

    large_sources = {
        name: _resolve_run_dir(path)
        for name, path in FINAL_HELPER_DIRS["section_6_3_setting_2"]["sources"].items()
    }
    _copy_renamed_files(
        large_sources["var_run"] / "paper_export",
        final_large_dir,
        {
            "table_optcont.csv": "table_optcont_var.csv",
            "fig_convcurve_nu.csv": "fig_convcurve_var_rate.csv",
            "fig_convcurve_salary.csv": "fig_convcurve_var_salary.csv",
            "fig_sens_tm_tvar_rate.csv": "fig_tm_objective_var_rate.csv",
            "fig_sens_tm_tvar_salary.csv": "fig_tm_objective_var_salary.csv",
            "fig_sens_tm_optparam_rate.csv": "fig_tm_optparam_var_rate.csv",
            "fig_sens_tm_optparam_salary.csv": "fig_tm_optparam_var_salary.csv",
            "fig_optcont_var_rate.csv": "fig_tm_plateau_var_rate.csv",
            "fig_optcont_var_salary.csv": "fig_tm_plateau_var_salary.csv",
            "fig_optcont_risk_rate.csv": "fig_tm_plateau_risk_rate.csv",
            "fig_optcont_risk_salary.csv": "fig_tm_plateau_risk_salary.csv",
            **{
                f"fig_sens_optgap_panel{panel_id}.csv": f"fig_optgap_var_panel{panel_id}.csv"
                for panel_id in range(1, 6)
            },
        },
    )
    _copy_renamed_files(
        large_sources["cvar_run"] / "paper_export",
        final_large_dir,
        {
            "table_optcont.csv": "table_optcont_cvar.csv",
            "fig_convcurve_nu.csv": "fig_convcurve_cvar_rate.csv",
            "fig_convcurve_salary.csv": "fig_convcurve_cvar_salary.csv",
            "fig_sens_tm_tvar_rate.csv": "fig_tm_objective_cvar_rate.csv",
            "fig_sens_tm_tvar_salary.csv": "fig_tm_objective_cvar_salary.csv",
            "fig_sens_tm_optparam_rate.csv": "fig_tm_optparam_cvar_rate.csv",
            "fig_sens_tm_optparam_salary.csv": "fig_tm_optparam_cvar_salary.csv",
            **{
                f"fig_sens_optgap_panel{panel_id}.csv": f"fig_optgap_cvar_panel{panel_id}.csv"
                for panel_id in range(1, 6)
            },
        },
    )
    _backfill_var_table_cvar_columns(final_large_dir / "table_optcont_var.csv", "S1_large_I")
    _build_cvar_plateau_from_var_exports(
        setting_id="S1_large_I",
        table_source=final_large_dir / "table_optcont_cvar.csv",
        var_plateau_source=large_sources["var_run"] / "paper_export" / "fig_optcont_var_rate.csv",
        optparam_source=large_sources["var_run"] / "paper_export" / "fig_sens_tm_optparam_rate.csv",
        x_mode="rate",
        destination=final_large_dir / "fig_tm_plateau_cvar_rate.csv",
    )
    _build_cvar_plateau_from_var_exports(
        setting_id="S1_large_I",
        table_source=final_large_dir / "table_optcont_cvar.csv",
        var_plateau_source=large_sources["var_run"] / "paper_export" / "fig_optcont_var_salary.csv",
        optparam_source=large_sources["var_run"] / "paper_export" / "fig_sens_tm_optparam_salary.csv",
        x_mode="salary",
        destination=final_large_dir / "fig_tm_plateau_cvar_salary.csv",
    )
    _build_table_rows_tex(
        _read_csv_rows(final_large_dir / "table_optcont_var.csv"),
        final_large_dir / "optcont_var_rows.tex",
        bold_best_labels=True,
        gray_row_labels=["CP", "TM"],
        metric_family="var",
    )
    _build_table_rows_tex(
        _read_csv_rows(final_large_dir / "table_optcont_cvar.csv"),
        final_large_dir / "optcont_cvar_rows.tex",
        bold_best_labels=True,
        gray_row_labels=["CP", "TM"],
        metric_family="cvar",
    )
    large_files = [path.name for path in final_large_dir.iterdir() if path.is_file()]
    for file_name in large_files:
        if file_name.endswith(".csv"):
            _normalize_paper_csv_tail_columns(final_large_dir / file_name)
    large_files = [path.name for path in final_large_dir.iterdir() if path.is_file()]
    _write_final_helper_manifest(
        final_large_dir,
        "section_6_3_setting_2",
        large_files,
        {name: str(path) for name, path in large_sources.items()},
    )

    return {
        "section_6_2_setting_1": final_medium_dir,
        "section_6_3_setting_2": final_large_dir,
    }
