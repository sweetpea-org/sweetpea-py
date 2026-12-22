"""
Derived factors across trials: whether the color repeats or switches.

color_change compares each trial's color with the previous trial's (lag 1).
Crossing color with color_change balances repeats and switches for each
color; the first trial has no previous trial, so it adds one trial.
"""

from sweetpea import (
    synthesize_trials, print_experiments, CrossBlock,
    Factor, DerivedLevel, Transition, CMSGen,
)

color = Factor("color", ["red", "blue"])
shape = Factor("shape", ["circle", "square"])
color_change = Factor("color_change", [
    DerivedLevel("repeat", Transition(lambda color: color[0] == color[-1], [color])),
    DerivedLevel("switch", Transition(lambda color: color[0] != color[-1], [color])),
])

block = CrossBlock(
    design=[color, shape, color_change],
    crossing=[color, color_change],
    constraints=[],
)

experiments = synthesize_trials(block, 1, CMSGen)
print_experiments(block, experiments)
