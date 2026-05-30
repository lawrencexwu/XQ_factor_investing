"""Academic-factor grid research for Taiwan equities (FinMind -> XQ XScript)."""
from .evaluation import run_grid, evaluate_factor, quantile_spread, FactorScore
from .finmind_client import FinMind

__all__ = ["run_grid", "evaluate_factor", "quantile_spread", "FactorScore", "FinMind"]
