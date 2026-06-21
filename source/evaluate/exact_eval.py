from source.definit.contract import Contract
from source.evaluate.builder.builder_risk import builder_risk
from source.evaluate.builder.builder_var import builder_var
from source.evaluate.builder.builder_cvar import builder_CVaR
from source.evaluate.builder.builder_enpv import builder_enpv
from source.evaluate.owner.owner_enpv import owner_enpv
from source.evaluate.owner.owner_risk import owner_risk
from source.evaluate.owner.owner_var import owner_var
from source.evaluate.owner.owner_cvar import owner_CVaR
from source.definit.project import Project, Result
from source.definit.param import params


def exact_calculations(
    proj: Project,
    cont: Contract,
    b_results: Result,
    o_results: Result,
    builder_threshold_u: int,
    calc_cvar: bool = False,
):
    b_results.enpv = builder_enpv(proj, cont)
    o_results.enpv = owner_enpv(proj, cont)
    b_results.risk = 100 * builder_risk(proj, cont, builder_threshold_u)
    o_results.risk = 100 * owner_risk(proj, cont, proj.owner_threshold)
    b_results.var = b_results.enpv - builder_var(proj, cont, params.varAlpha)
    o_results.var = o_results.enpv - owner_var(proj, cont, params.varAlpha)
    if calc_cvar:
        b_results.cvar = b_results.enpv - builder_CVaR(proj, cont)
        o_results.cvar = o_results.enpv - owner_CVaR(proj, cont)
