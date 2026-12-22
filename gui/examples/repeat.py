"""
Repeat: a block runs several times in a row.

Every color x shape pair appears once per run, and the block runs 3 times:
12 trials.
"""

from sweetpea import (
    synthesize_trials, print_experiments, CrossBlock, Repeat,
    Factor, MinimumTrials, CMSGen,
)

color = Factor("color", ["red", "blue"])
shape = Factor("shape", ["circle", "square"])

trials = CrossBlock(
    design=[color, shape],
    crossing=[color, shape],
    constraints=[],
)

three_runs = Repeat(
    block=trials,
    constraints=[
        MinimumTrials(12),
    ],
)

experiments = synthesize_trials(three_runs, 1, CMSGen)
print_experiments(three_runs, experiments)
