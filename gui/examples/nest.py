"""
Nest: an outer block holds each of its levels for a full run of an inner block.

Each session holds for one run of every color x shape pair, so the sequence
has 2 x 4 = 8 trials.
"""

from sweetpea import (
    synthesize_trials, print_experiments, CrossBlock, Nest,
    Factor, CMSGen,
)

color = Factor("color", ["red", "blue"])
shape = Factor("shape", ["circle", "square"])
session = Factor("session", ["first", "second"])

session_block = CrossBlock(
    design=[session],
    crossing=[session],
    constraints=[],
)

trials = CrossBlock(
    design=[color, shape],
    crossing=[color, shape],
    constraints=[],
)

sessions = Nest(
    outer_block=session_block,
    inner_block=trials,
    constraints=[],
)

experiments = synthesize_trials(sessions, 1, CMSGen)
print_experiments(sessions, experiments)
