"""
Derived factor within a trial: whether the target and the distractor match.

match is computed from target and distractor on the same trial. Crossing
target with distractor gives 4 trials, 2 matching and 2 not.
"""

from sweetpea import (
    synthesize_trials, print_experiments, CrossBlock,
    Factor, DerivedLevel, ElseLevel, WithinTrial, CMSGen,
)

target = Factor("target", ["left", "right"])
distractor = Factor("distractor", ["left", "right"])
match = Factor("match", [
    DerivedLevel("same", WithinTrial(lambda target, distractor: target == distractor, [target, distractor])),
    ElseLevel("different"),
])

block = CrossBlock(
    design=[target, distractor, match],
    crossing=[target, distractor],
    constraints=[],
)

experiments = synthesize_trials(block, 1, CMSGen)
print_experiments(block, experiments)
