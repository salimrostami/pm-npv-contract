from dataclasses import dataclass
from typing import Optional


@dataclass
class Params:
    dist: str = "uni"
    simRounds: int = 100000
    isOptVarSearch: bool = True
    isOptCVaRSearch: bool = False
    isFullSearch: bool = False
    isTmSensRateVar: bool = False
    isTmSensSalaryVar: bool = False
    isTmSensRateCVaR: bool = False
    isTmSensSalaryCVaR: bool = False
    isSim: bool = False
    isDebug: bool = False
    ePrecision: float = 0.00000001
    roundPrecision: int = 8
    minSafeSalary: int = 50
    enpvs_factor: int = 0
    objective: str = "total_var"
    varAlpha: float = 0.05
    run_context: Optional[object] = None
    "o_enpv = enpvs_factor * b_enpv --- when enpvs_factor = 0, then o_enpv independent of b_enpv"


params = Params()

# dist="uni",
# simRounds=100000,
# isSim=False,
# isFullSearch=False,
# isOptVarSearch=True,
# isOptCVaRSearch=False,
# isDebug=False,
# isTmSensRateVar=True,
# isTmSensSalaryVar=False,
# isTmSensRateCVaR=False,
# isTmSensSalaryCVaR=False,
# ePrecision=0.0000001,
# roundPrecision=7,
# minSafeSalary=12,
