"""
Constraints: rules on the order and length of a sequence.

- MinimumTrials: at least 12 trials, so each color x shape pair appears twice.
- AtMostKInARow: no color appears more than 2 trials in a row.
- Pin: the first trial is a square.
"""

from sweetpea import (
    synthesize_trials, print_experiments, CrossBlock,
    Factor, MinimumTrials, AtMostKInARow, Pin, CMSGen,
)

color = Factor("color", ["red", "green", "blue"])
shape = Factor("shape", ["circle", "square"])

block = CrossBlock(
    design=[color, shape],
    crossing=[color, shape],
    constraints=[
        MinimumTrials(12),
        AtMostKInARow(2, color),
        Pin(0, (shape, "square")),
    ],
)

experiments = synthesize_trials(block, 1, CMSGen)
print_experiments(block, experiments)
