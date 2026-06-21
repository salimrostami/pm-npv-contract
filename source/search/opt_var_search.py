from typing import List, Optional, TextIO, Tuple
from source.definit.contract import Contract, calc_salary, calc_reward
from source.definit.initialize import initialize
from source.definit.project import Project, bestContract
from source.evaluate.builder.builder_var import builder_var
from source.evaluate.owner.owner_var import owner_var
from source.definit.param import params
from source.evaluate.simulation import simulate
from source.utility.math_helpers import precise_round, snap_to_interval_endpoint
from source.utility.report_writer import opt_var_header, opt_var_report
from source.evaluate.exact_eval import exact_calculations
from source.evaluate.builder.builder_enpv import builder_enpv
from source.evaluate.owner.owner_enpv import owner_enpv

TM_LOCAL_RATE_STEP = 0.01


def _is_geq(a: float, b: float) -> bool:
    rp = params.roundPrecision
    return precise_round(a, rp) >= precise_round(b, rp)


def _is_leq(a: float, b: float) -> bool:
    rp = params.roundPrecision
    return precise_round(a, rp) <= precise_round(b, rp)


def _is_gt(a: float, b: float) -> bool:
    rp = params.roundPrecision
    return precise_round(a, rp) > precise_round(b, rp)


def _is_lt(a: float, b: float) -> bool:
    rp = params.roundPrecision
    return precise_round(a, rp) < precise_round(b, rp)


def _is_eq(a: float, b: float) -> bool:
    rp = params.roundPrecision
    return precise_round(a, rp) == precise_round(b, rp)


def _var_components(proj: Project, cont: Contract) -> Tuple[float, float, float]:
    benpv = builder_enpv(proj, cont)
    oenpv = owner_enpv(proj, cont)
    bvar = benpv - builder_var(proj, cont, params.varAlpha)
    ovar = oenpv - owner_var(proj, cont, params.varAlpha)
    return bvar, ovar, bvar + ovar


def _local_valley_indices(values: List[float]) -> List[int]:
    n_values = len(values)
    if n_values == 0:
        return []

    if n_values == 1:
        return [0]

    raw: List[int] = []
    if _is_lt(values[0], values[1]):
        raw.append(0)

    for i in range(1, n_values - 1):
        better_than_left = _is_lt(values[i], values[i - 1])
        better_than_right = _is_lt(values[i], values[i + 1])
        if (
            _is_leq(values[i], values[i - 1])
            and _is_leq(values[i], values[i + 1])
            and (better_than_left or better_than_right)
        ):
            raw.append(i)

    if _is_lt(values[-1], values[-2]):
        raw.append(n_values - 1)

    if not raw:
        best_i = min(
            range(n_values),
            key=lambda idx: precise_round(values[idx], params.roundPrecision),
        )
        return [best_i]

    merged: List[int] = []
    run_start = raw[0]
    run_end = raw[0]

    for idx in raw[1:]:
        if idx == run_end + 1:
            run_end = idx
            continue

        best_i = run_start
        for j in range(run_start + 1, run_end + 1):
            if _is_lt(values[j], values[best_i]):
                best_i = j
        merged.append(best_i)
        run_start = idx
        run_end = idx

    best_i = run_start
    for j in range(run_start + 1, run_end + 1):
        if _is_lt(values[j], values[best_i]):
            best_i = j
    merged.append(best_i)

    return merged


def _build_tm_contract_for_rate(
    proj: Project, rate: float
) -> Tuple[Contract, float, float, float]:
    cont = Contract("optcont", 0, 0, 0, "---")
    cont.type = "tm"
    cont.rate = rate
    smax = calc_salary(proj, proj.b_t_enpv, cont.rate, 0)
    smin = max(params.minSafeSalary, 0.01 * smax)
    cont.salary, _ = opt_contract_peakfinder(proj, cont, "lh", smin, smax)
    cont.reward = max(0, calc_reward(proj, proj.b_t_enpv, cont.rate, cont.salary))
    bvar, ovar, tvar = _var_components(proj, cont)
    return cont, bvar, ovar, tvar


def _opt_tm_contract_with_local_scan(
    proj: Project, log_file: Optional[TextIO] = None
) -> Tuple[float, Contract]:
    step = TM_LOCAL_RATE_STEP
    n_points = int(round(1.0 / step)) + 1
    rates = [i * step for i in range(n_points)]

    scan_cont = Contract("optcont", 0, 0, 0, "---")
    scan_cont.type = "tm"
    coarse_values = [f(proj, scan_cont, "tm", rate) for rate in rates]
    local_idx = _local_valley_indices(coarse_values)

    best_cont: Optional[Contract] = None
    best_tvar: Optional[float] = None

    for idx in local_idx:
        flat_left_idx = idx
        flat_right_idx = idx

        while flat_left_idx > 0 and _is_eq(
            coarse_values[flat_left_idx], coarse_values[flat_left_idx - 1]
        ):
            flat_left_idx -= 1

        while flat_right_idx < (len(rates) - 1) and _is_eq(
            coarse_values[flat_right_idx], coarse_values[flat_right_idx + 1]
        ):
            flat_right_idx += 1

        left_idx = max(0, flat_left_idx - 1)
        right_idx = min(len(rates) - 1, flat_right_idx + 1)
        left = rates[left_idx]
        right = rates[right_idx]

        local_cont = Contract("optcont", 0, 0, 0, "---")
        local_cont.type = "tm"
        nu_opt, _ = opt_contract_peakfinder(proj, local_cont, "tm", left, right)

        refined_cont, _, _, tvar_opt = _build_tm_contract_for_rate(proj, nu_opt)

        if best_tvar is None or _is_lt(tvar_opt, best_tvar):
            best_tvar = tvar_opt
            best_cont = refined_cont

    if best_cont is None or best_tvar is None:
        best_cont, _, _, best_tvar = _build_tm_contract_for_rate(proj, 0.0)

    return best_tvar, best_cont


def f(proj: Project, cont: Contract, contclass: str, x: float) -> float:
    if contclass == "tm":
        cont.rate = x
        smax = calc_salary(proj, proj.b_t_enpv, cont.rate, 0)
        smin = max(params.minSafeSalary, 0.01 * smax)
        _, best_tvar = opt_contract_peakfinder(proj, cont, "lh", smin, smax)
        return best_tvar
    elif contclass == "cp":
        cont.rate = x
    elif contclass == "lh":
        cont.salary = x
    else:
        raise ValueError("Invalid contract class. Choose 'cp', 'lh', or 'tm'.")

    cont.reward = calc_reward(proj, proj.b_t_enpv, cont.rate, cont.salary)
    cont.reward = max(0, cont.reward)
    _, _, tvar = _var_components(proj, cont)
    return tvar


def opt_contract_peakfinder(
    proj: Project, cont: Contract, contclass: str, x_min: float, x_max: float
) -> Tuple[float, float]:
    rp = params.roundPrecision
    if contclass == "lh":
        y_s0 = f(proj, cont, contclass, 0)
        y_smin = f(proj, cont, contclass, x_min)
        if precise_round(y_s0, rp) < precise_round(y_smin, rp):
            return 0, y_s0

    x_left = x_min
    x_right = x_max
    x_center = (x_left + x_right) / 2.0

    y_left = f(proj, cont, contclass, x_left)
    y_right = f(proj, cont, contclass, x_right)
    y_center = f(proj, cont, contclass, x_center)

    while (x_right - x_left) > params.ePrecision and min(
        precise_round(y_left, rp),
        precise_round(y_center, rp),
        precise_round(y_right, rp),
    ) < max(
        precise_round(y_left, rp),
        precise_round(y_center, rp),
        precise_round(y_right, rp),
    ):
        if precise_round(y_center, rp) <= precise_round(y_left, rp) and precise_round(
            y_center, rp
        ) <= precise_round(y_right, rp):
            x_right = x_center + (x_right - x_center) / 2.0
            x_left = x_center - (x_center - x_left) / 2.0
            y_right = f(proj, cont, contclass, x_right)
            y_left = f(proj, cont, contclass, x_left)
        elif precise_round(y_right, rp) <= precise_round(
            y_center, rp
        ) and precise_round(y_center, rp) <= precise_round(y_left, rp):
            if x_right >= x_max:
                x_left = x_center
                x_center = (x_right + x_left) / 2.0
                y_left = y_center
                y_center = f(proj, cont, contclass, x_center)
            else:
                x_left = x_center
                x_right = min(x_max, x_right + (x_right - x_center))
                x_center = (x_right + x_left) / 2.0
                y_left = y_center
                y_right = f(proj, cont, contclass, x_right)
                y_center = f(proj, cont, contclass, x_center)
        elif precise_round(y_left, rp) <= precise_round(y_center, rp) and precise_round(
            y_center, rp
        ) <= precise_round(y_right, rp):
            if precise_round(x_left, rp) <= precise_round(x_min, rp):
                x_right = x_center
                x_center = (x_right + x_left) / 2.0
                y_right = y_center
                y_center = f(proj, cont, contclass, x_center)
            else:
                x_right = x_center
                x_left = max(x_min, x_left - (x_center - x_left))
                x_center = (x_right + x_left) / 2.0
                y_right = y_center
                y_left = f(proj, cont, contclass, x_left)
                y_center = f(proj, cont, contclass, x_center)
        else:
            # print("Unexpected behavior detected.")
            # print(f"x_left: {x_left}, y_left: {y_left}")
            # print(f"x_center: {x_center}, y_center: {y_center}")
            # print(f"x_right: {x_right}, y_right: {y_right}")
            break

    x_center = snap_to_interval_endpoint(x_center, x_min, x_max, params.ePrecision)
    y_center = f(proj, cont, contclass, x_center)
    return x_center, y_center


def opt_contract(
    proj: Project, contclass: str, log_file: Optional[TextIO] = None
) -> Tuple[float, Contract]:
    if contclass == "tm":
        return _opt_tm_contract_with_local_scan(proj, log_file)

    cont = Contract("optcont", 0, 0, 0, "---")
    cont.type = contclass
    if contclass == "cp":
        x_min = 0.0
        x_max = 1.0
    elif contclass == "lh":
        x_max = calc_salary(proj, proj.b_t_enpv, cont.rate, 0)
        x_min = max(params.minSafeSalary, 0.01 * x_max)
    else:
        raise ValueError("Invalid contract class. Choose 'cp', 'lh', or 'tm'.")

    x, y = opt_contract_peakfinder(proj, cont, contclass, x_min, x_max)
    if contclass == "cp":
        cont.rate = x
        cont.salary = 0
    elif contclass == "lh":
        cont.salary = x
        cont.rate = 0

    cont.reward = calc_reward(proj, proj.b_t_enpv, cont.rate, cont.salary)
    cont.reward = max(0, cont.reward)
    return y, cont


def opt_print(proj: Project, opt: bestContract):
    r = round
    rp = params.roundPrecision
    print(
        "\t".join(
            [
                str(proj.proj_id),
                str(r(opt.cont.rate, 4)),
                str(r(opt.cont.salary, 4)),
                str(r(opt.cont.reward, 4)),
                str(r(opt.tvar, rp)),
            ]
        )
    )


def opt_var_search(proj: Project):
    log_file = opt_var_header()
    initialize(proj)

    exact_calculations(
        proj,
        proj.lsOpt.cont,
        proj.lsOpt.builder,
        proj.lsOpt.owner,
        0,
        calc_cvar=True,
    )
    proj.lsOpt.tvar = proj.lsOpt.builder.var + proj.lsOpt.owner.var
    proj.lsOpt.tcvar = proj.lsOpt.builder.cvar + proj.lsOpt.owner.cvar
    params.isSim and simulate(proj, proj.lsOpt.cont, proj.lsOpt.sim_results, 0)

    _, proj.cpOpt.cont = opt_contract(proj, "cp")
    params.isSim and simulate(proj, proj.cpOpt.cont, proj.cpOpt.sim_results, 0)
    exact_calculations(
        proj,
        proj.cpOpt.cont,
        proj.cpOpt.builder,
        proj.cpOpt.owner,
        0,
        calc_cvar=True,
    )
    proj.cpOpt.tvar = proj.cpOpt.builder.var + proj.cpOpt.owner.var
    proj.cpOpt.tcvar = proj.cpOpt.builder.cvar + proj.cpOpt.owner.cvar

    _, proj.lhOpt.cont = opt_contract(proj, "lh")
    params.isSim and simulate(proj, proj.lhOpt.cont, proj.lhOpt.sim_results, 0)
    exact_calculations(
        proj,
        proj.lhOpt.cont,
        proj.lhOpt.builder,
        proj.lhOpt.owner,
        0,
        calc_cvar=True,
    )
    proj.lhOpt.tvar = proj.lhOpt.builder.var + proj.lhOpt.owner.var
    proj.lhOpt.tcvar = proj.lhOpt.builder.cvar + proj.lhOpt.owner.cvar

    _, proj.tmOpt.cont = opt_contract(proj, "tm", log_file=log_file)
    params.isSim and simulate(proj, proj.tmOpt.cont, proj.tmOpt.sim_results, 0)
    exact_calculations(
        proj,
        proj.tmOpt.cont,
        proj.tmOpt.builder,
        proj.tmOpt.owner,
        0,
        calc_cvar=True,
    )
    proj.tmOpt.tvar = proj.tmOpt.builder.var + proj.tmOpt.owner.var
    proj.tmOpt.tcvar = proj.tmOpt.builder.cvar + proj.tmOpt.owner.cvar

    opt_var_report(proj, log_file)
