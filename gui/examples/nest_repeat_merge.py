"""
Nest, Repeat and Merge together.

- trials: every target x distractor pair once (4 trials).
- trials_twice: those trials run twice (8 trials).
- sessions: the first and second session each hold for trials_twice
  (16 trials); "different" trials never come more than 2 in a row, even
  across the session boundary.
- hands: the response hand is balanced separately over the same trials,
  and the Merge puts the sessions in order.
"""

from sweetpea import (
    synthesize_trials, print_experiments, CrossBlock, Repeat,
    Nest, Merge, Factor, DerivedLevel,
    WithinTrial, MinimumTrials, AtMostKInARow, Sequential,
    CMSGen,
)

target = Factor("target", ["left", "right"])
distractor = Factor("distractor", ["left", "right"])
match = Factor("match", [
    DerivedLevel("same", WithinTrial(lambda target, distractor: target == distractor, [target, distractor])),
    DerivedLevel("different", WithinTrial(lambda target, distractor: target != distractor, [target, distractor])),
])
session = Factor("session", ["first", "second"])
hand = Factor("hand", ["left", "right"])

session_block = CrossBlock(
    design=[session],
    crossing=[session],
    constraints=[],
)

trials = CrossBlock(
    design=[target, distractor, match],
    crossing=[target, distractor],
    constraints=[],
)

trials_twice = Repeat(
    block=trials,
    constraints=[
        MinimumTrials(8),
    ],
)

sessions = Nest(
    outer_block=session_block,
    inner_block=trials_twice,
    constraints=[
        AtMostKInARow(2, (match, "different")),
    ],
)

hands = CrossBlock(
    design=[hand],
    crossing=[hand],
    constraints=[],
)

experiment = Merge(
    blocks=[sessions, hands],
    constraints=[
        Sequential(session),
    ],
)

experiments = synthesize_trials(experiment, 2, CMSGen)
print_experiments(experiment, experiments)
