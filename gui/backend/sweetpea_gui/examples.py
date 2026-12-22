"""Example programs offered in the GUI's Examples menu."""

from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
GUI_EXAMPLES = REPO / "gui" / "examples"

EXAMPLES = [
    ("Crossing", "Every combination of color and shape once; 6 trials.", "crossing.py"),
    ("Derived factor within a trial", "Whether target and distractor match on the same trial; 4 trials.",
     "derived_within.py"),
    ("Derived factor across trials", "Whether the color repeats or switches from the previous trial; 5 trials.",
     "derived_across.py"),
    ("Constraints", "Minimum trials, at most K in a row and a pinned first trial; 12 trials.", "constraints.py"),
    ("Continuous factors", "A uniform and a Gaussian value on every trial of color × shape; 4 trials.",
     "continuous.py"),
    ("Relax", "A constraint the design can't meet, loosened as far as needed; 8 trials.", "relax.py"),
    ("Nest", "Each session holds for a full run of color × shape; 8 trials.", "nest.py"),
    ("Repeat", "A color × shape block run 3 times; 12 trials.", "repeat.py"),
    ("Merge", "Color × shape and the response hand, balanced separately over the same trials; 4 trials.",
     "merge.py"),
    ("Nest within a Nest", "Days hold sessions, which hold A × B trials; 16 trials.", "nest_within_nest.py"),
    ("Nest, Repeat and Merge", "Two sessions of repeated trials, merged with a balanced response hand; "
     "16 trials.", "nest_repeat_merge.py"),
]

# The repository's study-specific programs, kept for later:
# ("Simple: color × size", ..., REPO / "example_programs" / "Simple.py"),
# ("Stroop", ..., REPO / "example_programs" / "Stroop_simple.py"),
# ("Stroop, congruency balanced", ..., REPO / "example_programs" / "Stroop_congruency_balanced.py"),
# ("Task switching", ..., REPO / "example_programs" / "TaskSwitching_simple.py"),


def list_examples() -> list:
    return [{"title": title, "description": description, "code": (GUI_EXAMPLES / name).read_text(encoding="utf-8")}
            for title, description, name in EXAMPLES]
