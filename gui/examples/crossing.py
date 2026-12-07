"""
Crossing: every combination of color and shape appears once.

Color has three levels and shape two, so the block has 3 x 2 = 6 trials in a
random order.
"""

from sweetpea import (
    synthesize_trials, print_experiments, CrossBlock,
    Factor, CMSGen,
)

color = Factor("color", ["red", "green", "blue"])
shape = Factor("shape", ["circle", "square"])

block = CrossBlock(
    design=[color, shape],
    crossing=[color, shape],
    constraints=[],
)

experiments = synthesize_trials(block, 1, CMSGen)
print_experiments(block, experiments)
