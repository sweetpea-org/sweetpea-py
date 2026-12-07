"""
Relax: let a constraint loosen when the design has no solution.

Red appears 3 times for every blue, so red can't be kept to 1 in a row.
Relax lets K rise by up to 2; SweetPea uses the smallest K that works and
reports it. Loosening needs a sampler that can tell there is no solution,
such as IterateGen.
"""

from sweetpea import (
    synthesize_trials, print_experiments, CrossBlock,
    Factor, Level, MinimumTrials, AtMostKInARow, Relax, IterateGen,
)

color = Factor("color", [Level("red", 3), "blue"])
shape = Factor("shape", ["circle", "square"])

block = CrossBlock(
    design=[color, shape],
    crossing=[color, shape],
    constraints=[
        Relax(AtMostKInARow(1, (color, "red")), by=2),
    ],
)

experiments = synthesize_trials(block, 1, IterateGen)
print_experiments(block, experiments)
