"""
The interface shared by all core shrinking strategies.
"""

from collections.abc import Iterable
from typing import Protocol

import clingo


class MinimizationStrategy(Protocol):
    """
    Base class for core shrinking strategies.

    It owns the solver, tracks the last core reported by clingo and counts the
    satisfiability checks performed. Subclasses only implement `shrink_known()`.
    """

    ctl: clingo.Control
    core: set[int] | None
    checks: int

    def __init__(self, ctl: clingo.Control) -> None:
        """
        Bind the strategy to `ctl` and reset the core and check counter.
        """
        self.ctl = ctl
        self.core = None
        self.checks = 0

    def on_core(self, core: Iterable[int]) -> None:
        """
        Record the unsatisfiable core reported by the solver.
        """
        self.core = set(core)

    def check(self, seed: Iterable[int]) -> clingo.SolveResult:
        """
        Solve under `seed` as assumptions, updating the check counter and the last core.

        The last core might also include literals for externals, so the recorded core
        is not always a subset of seed.
        """
        self.checks += 1
        with self.ctl.solve(assumptions=list(seed), yield_=True) as sh:
            # Using the solve handle avoids iterating models when we get SAT
            # if the control is setup to enumerate models
            result = sh.get()
            if result.unsatisfiable:
                self.on_core(sh.core())
            return result

    def shrink_known(self, core: Iterable[int]) -> tuple[set[int], bool]:
        """
        Return a MUS contained in `core`, which must be unsatisfiable.
        """
        raise NotImplementedError
