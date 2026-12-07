"""
Continuous factors: a number drawn from a distribution on every trial.

Color x shape is crossed as usual. Each trial also gets a fixation time drawn
from a uniform distribution and a stimulus duration from a Gaussian one.
Continuous factors are in the design but are never crossed.
"""

from sweetpea import (
    synthesize_trials, print_experiments, CrossBlock,
    Factor, ContinuousFactor, UniformDistribution, GaussianDistribution, CMSGen,
)

color = Factor("color", ["red", "blue"])
shape = Factor("shape", ["circle", "square"])
fixation = ContinuousFactor("fixation", distribution=UniformDistribution(low=0.5, high=1.0))
duration = ContinuousFactor("duration", distribution=GaussianDistribution(mean=0.2, sigma=0.02))

block = CrossBlock(
    design=[color, shape, fixation, duration],
    crossing=[color, shape],
    constraints=[],
)

experiments = synthesize_trials(block, 1, CMSGen)
print_experiments(block, experiments)
