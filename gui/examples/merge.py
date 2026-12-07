"""
Merge: blocks run over the same trials, each balanced on its own.

color x shape is balanced in one block, and the response hand in another.
Both cover the same 4 trials.
"""

from sweetpea import (
    synthesize_trials, print_experiments, CrossBlock, Merge,
    Factor, CMSGen,
)

color = Factor("color", ["red", "blue"])
shape = Factor("shape", ["circle", "square"])
hand = Factor("hand", ["left", "right"])

stimuli = CrossBlock(
    design=[color, shape],
    crossing=[color, shape],
    constraints=[],
)

hands = CrossBlock(
    design=[hand],
    crossing=[hand],
    constraints=[],
)

merged = Merge(
    blocks=[stimuli, hands],
    constraints=[],
)

experiments = synthesize_trials(merged, 1, CMSGen)
print_experiments(merged, experiments)
