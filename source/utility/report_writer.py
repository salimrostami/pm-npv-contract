import atexit
from datetime import datetime
from pathlib import Path
from typing import List, TextIO

from source.definit.contract import Contract
from source.definit.param import params
from source.definit.project import ExactResults, Project, bestContract


def print_console(text: str):
    print(text)


def log_report(log_file: TextIO, text: str):
    print(text, file=log_file, flush=True)
    log_file.flush()


def print_and_log(log_file: TextIO, text: str):
    print_console(text)
    log_report(log_file, text)


def _require_run_context():
    if params.run_context is None:
        raise RuntimeError("Run context is not initialized.")
    return params.run_context


def _fmt_line(values: List[object]) -> str:
    return "\t".join("" if value is None else f"{value:<10}" for value in values)


def _open_raw_log(
    test_id: str,
    project_scope: str,
    header: List[str],
    append: bool,
) -> TextIO:
    context = _require_run_context()
    path = context.raw_file_path(test_id)
    mode = "a" if append and path.exists() else "w"
    log_file = path.open(mode, encoding="utf-8")
    if mode == "w":
        for line in context.metadata_lines(test_id, project_scope):
            log_report(log_file, line)
        log_report(log_file, _fmt_line(header))
    return log_file


def _metric_columns() -> List[str]:
    columns: List[str] = []
    if params.isSim:
        columns.append("SB_Risk")
    columns.append("B_Risk")
    if params.isSim:
        columns.append("SO_Risk")
    columns.append("O_Risk")
    if params.isSim:
        columns.append("SB_VaR_SF")
    columns.append("B_VaR_SF")
    if params.isSim:
        columns.append("SO_VaR_SF")
    columns.append("O_VaR_SF")
    columns.append("T_VaR_SF")
    if params.isSim:
        columns.append("SB_CVaR_SF")
    columns.append("B_CVaR_SF")
    if params.isSim:
        columns.append("SO_CVaR_SF")
    columns.append("O_CVaR_SF")
    columns.append("T_CVaR_SF")
    return columns


def _metric_values_for_results(proj: Project) -> List[object]:
    rp = params.roundPrecision
    r = round
    values: List[object] = []
    if params.isSim:
        values.append(r(proj.sim_results.builder.risk, rp))
    values.append(r(proj.exact_results.builder.risk, rp))
    if params.isSim:
        values.append(r(proj.sim_results.owner.risk, rp))
    values.append(r(proj.exact_results.owner.risk, rp))
    if params.isSim:
        values.append(r(proj.sim_results.builder.var, rp))
    values.append(r(proj.exact_results.builder.var, rp))
    if params.isSim:
        values.append(r(proj.sim_results.owner.var, rp))
    values.append(r(proj.exact_results.owner.var, rp))
    values.append(r(proj.exact_results.builder.var + proj.exact_results.owner.var, rp))
    if params.isSim:
        values.append(r(proj.sim_results.builder.cvar, rp))
    values.append(r(proj.exact_results.builder.cvar, rp))
    if params.isSim:
        values.append(r(proj.sim_results.owner.cvar, rp))
    values.append(r(proj.exact_results.owner.cvar, rp))
    values.append(r(proj.exact_results.builder.cvar + proj.exact_results.owner.cvar, rp))
    return values


def _metric_values_for_exact_results(res: ExactResults) -> List[object]:
    rp = params.roundPrecision
    r = round
    return [
        r(res.builder.risk, rp),
        r(res.owner.risk, rp),
        r(res.builder.var, rp),
        r(res.owner.var, rp),
        r(res.builder.var + res.owner.var, rp),
        r(res.builder.cvar, rp),
        r(res.owner.cvar, rp),
        r(res.builder.cvar + res.owner.cvar, rp),
    ]


def full_header(proj: Project):
    header = [
        "type",
        "subtype",
        "reward",
        "rate",
        "salary",
        "B_ENPV",
        "O_ENPV",
    ] + _metric_columns()
    print_console(_fmt_line(header))
    return _open_raw_log("full_grid", "base_project_only", header, append=False)


def full_report(proj: Project, cont: Contract, log_file: TextIO):
    rp = params.roundPrecision
    r = round
    row = [
        cont.type,
        cont.subtype,
        r(cont.reward, 4),
        r(cont.rate, 4),
        r(cont.salary, 4),
        r(proj.exact_results.builder.enpv, rp),
        r(proj.exact_results.owner.enpv, rp),
    ] + _metric_values_for_results(proj)
    print_console(_fmt_line(row))
    log_report(log_file, _fmt_line(row))
    atexit.register(log_file.close)


def _objective_totals(opt: bestContract):
    tvar = (
        opt.tvar
        if opt.tvar is not None
        else (
            None
            if opt.builder.var is None or opt.owner.var is None
            else opt.builder.var + opt.owner.var
        )
    )
    tcvar = (
        opt.tcvar
        if opt.tcvar is not None
        else (
            None
            if opt.builder.cvar is None or opt.owner.cvar is None
            else opt.builder.cvar + opt.owner.cvar
        )
    )
    return tvar, tcvar


def _optimality_header() -> List[str]:
    return [
        "time",
        "proj_id",
        "cont_type",
        "reward",
        "rate",
        "salary",
        "B_ENPV",
        "O_ENPV",
    ] + _metric_columns()


def _build_optimality_row(proj: Project, opt: bestContract) -> List[object]:
    rp = params.roundPrecision
    r = round
    c = opt.cont
    tvar, tcvar = _objective_totals(opt)
    row = [
        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        proj.proj_id,
        c.type,
        r(c.reward, 4),
        r(c.rate, 4),
        r(c.salary, 4),
        None if opt.builder.enpv is None else r(opt.builder.enpv, rp),
        None if opt.owner.enpv is None else r(opt.owner.enpv, rp),
    ]
    if params.isSim:
        row.append(None if opt.sim_results.builder.risk is None else r(opt.sim_results.builder.risk, rp))
    row.append(None if opt.builder.risk is None else r(opt.builder.risk, rp))
    if params.isSim:
        row.append(None if opt.sim_results.owner.risk is None else r(opt.sim_results.owner.risk, rp))
    row.append(None if opt.owner.risk is None else r(opt.owner.risk, rp))
    if params.isSim:
        row.append(
            None if opt.sim_results.builder.var is None else r(opt.sim_results.builder.var, rp)
        )
    row.append(None if opt.builder.var is None else r(opt.builder.var, rp))
    if params.isSim:
        row.append(
            None if opt.sim_results.owner.var is None else r(opt.sim_results.owner.var, rp)
        )
    row.append(None if opt.owner.var is None else r(opt.owner.var, rp))
    row.append(None if tvar is None else r(tvar, rp))
    if params.isSim:
        row.append(
            None if opt.sim_results.builder.cvar is None else r(opt.sim_results.builder.cvar, rp)
        )
    row.append(None if opt.builder.cvar is None else r(opt.builder.cvar, rp))
    if params.isSim:
        row.append(
            None if opt.sim_results.owner.cvar is None else r(opt.sim_results.owner.cvar, rp)
        )
    row.append(None if opt.owner.cvar is None else r(opt.owner.cvar, rp))
    row.append(None if tcvar is None else r(tcvar, rp))
    return row


def opt_var_header():
    header = _optimality_header()
    print_console(_fmt_line(header))
    return _open_raw_log("optimality", "all_projects", header, append=True)


def opt_var_report(proj: Project, log_file: TextIO):
    for attr in ("lsOpt", "cpOpt", "lhOpt", "tmOpt"):
        opt = getattr(proj, attr)
        line = _build_optimality_row(proj, opt)
        print_console(_fmt_line(line))
        log_report(log_file, _fmt_line(line))
    atexit.register(log_file.close)


def opt_cvar_header():
    return opt_var_header()


def opt_cvar_report(proj: Project, log_file: TextIO):
    return opt_var_report(proj, log_file)


def opt_header():
    return opt_var_header()


def opt_report(proj: Project, log_file: TextIO):
    return opt_var_report(proj, log_file)


def sens_var_header(proj: Project, name: str):
    header = [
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
    ]
    print_console(_fmt_line(header))
    return _open_raw_log(name, "base_project_only", header, append=False)


def sens_cvar_header(proj: Project, name: str):
    return sens_var_header(proj, name)


def sens_var_report(cont: Contract, res: ExactResults, log_file: TextIO):
    rp = params.roundPrecision
    r = round
    row = [
        cont.type,
        r(cont.reward, 4),
        r(cont.rate, 4),
        r(cont.salary, 4),
        r(res.builder.enpv, rp),
        r(res.owner.enpv, rp),
    ] + _metric_values_for_exact_results(res)
    print_console(_fmt_line(row))
    log_report(log_file, _fmt_line(row))
    atexit.register(log_file.close)


def sens_cvar_report(cont: Contract, res: ExactResults, log_file: TextIO):
    return sens_var_report(cont, res, log_file)


def sens_header(proj: Project, name: str):
    return sens_var_header(proj, name)


def sens_report(cont: Contract, res: ExactResults, log_file: TextIO):
    return sens_var_report(cont, res, log_file)
