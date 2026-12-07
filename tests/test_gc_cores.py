"""
Test cases enumerating MUSes and MSSes of an unsatisfiable graph colouring instance.
"""

from collections.abc import Mapping, Sequence
from multiprocessing import get_context
from multiprocessing.connection import Connection
from pathlib import Path

import clingo

from musclingo.algorithms import MARCO
from musclingo.algorithms.checkers import check_maximal_satisfiable, check_minimal_unsatisfiable
from musclingo.lattice import AssumptionsLattice
from musclingo.shrink import LinearElimination


def fmt_literals(literals: Sequence[int], lookup: Mapping[int, clingo.Symbol]) -> str:
    """
    Render `literals` as a space separated list of the symbols they stand for.
    """
    return " ".join(str(lookup[z]) for z in literals)


def test_cores() -> None:
    """
    Check that every set MARCO reports on the graph colouring instance is a genuine MUS or MSS.
    """
    program = Path(__file__).parent / "gc_cores.lp"

    ctl = clingo.Control()
    ctl.load(program.as_posix())
    ctl.ground()

    literals = []
    lookup = {}
    for symlit in ctl.symbolic_atoms.by_signature("graph_edge", 2):
        literals.append(symlit.literal)
        lookup[symlit.literal] = symlit.symbol

    literals = [symlit.literal for symlit in ctl.symbolic_atoms.by_signature("graph_edge", 2)]

    lattice = AssumptionsLattice(literals, bias=True)
    strategy = LinearElimination(ctl)

    m = MARCO(lattice, strategy)

    values = set(lookup)

    for type_, set_ in m:
        if type_ == "mus":
            # asserts internally
            check_minimal_unsatisfiable(ctl, list(set_))
        if type_ == "mss":
            mss = list(set_)
            # asserts internally
            check_maximal_satisfiable(ctl, mss, list(values.difference(mss)))


def _shrink_sudoku_core(result: Connection) -> None:
    program = Path(__file__).parent / "sudoku.lp"

    ctl = clingo.Control(["0"])
    ctl.load(program.as_posix())
    ctl.ground()

    literals = []
    lookup = {}
    for symlit in ctl.symbolic_atoms:
        if symlit.match("initial", 3):
            literals.append(symlit.literal)
        if str(symlit.symbol) == "sudoku(1,1,7)":
            literals.append(symlit.literal)
        lookup[symlit.literal] = symlit.symbol

    strategy = LinearElimination(ctl)
    mus, interrupted = strategy.shrink_known(literals, timeout=3.0)
    result.send(([str(lookup[l]) for l in mus], interrupted))
    result.close()


def test_cores_enumerate_all() -> None:
    """
    Check that every set MARCO reports on the graph colouring instance is a genuine MUS or MSS.
    """
    timeout = 3.0
    context = get_context("spawn")
    receive_result, send_result = context.Pipe(duplex=False)
    process = context.Process(target=_shrink_sudoku_core, args=(send_result,))
    process.start()
    send_result.close()
    process.join(timeout)
    timed_out = process.is_alive()
    if timed_out:
        process.kill()
        process.join()
    assert not timed_out, f"shrink_known did not finish within {timeout} seconds"

    assert process.exitcode == 0
    assert receive_result.poll(), "shrink_known exited without returning a result"
    mus, interrupted = receive_result.recv()
    receive_result.close()

    assert not interrupted
    expected = {"sudoku(1,1,7)", "initial(1,4,7)"}
    for literal in mus:
        assert literal in expected
        expected.remove(literal)
    assert not expected


def test_cores_external() -> None:
    """
    Check that every set MARCO reports on the graph colouring instance is a genuine MUS or MSS.
    """
    program = Path(__file__).parent / "sudoku.lp"

    ctl = clingo.Control()
    ctl.load(program.as_posix())
    ctl.add("base", [], "#external invalid.[true] \n :- sudoku(1,1,7), invalid.")
    ctl.ground()

    literals = []
    lookup = {}
    for symlit in ctl.symbolic_atoms:
        if symlit.match("initial", 3):
            literals.append(symlit.literal)
        if str(symlit.symbol) == "sudoku(1,1,7)":
            literals.append(symlit.literal)
        lookup[symlit.literal] = symlit.symbol

    strategy = LinearElimination(ctl)
    mus, interrupted = strategy.shrink_known(literals, timeout=3.0)
    assert not interrupted
    expected = {"sudoku(1,1,7)"}
    for literal in [str(lookup[l]) for l in mus]:
        assert literal in expected
        expected.remove(literal)
    assert not expected  # Interrupted likely because of wrong loop in externals
