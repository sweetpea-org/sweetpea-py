"""Explains design mistakes in the GUI's terms.

``problems`` finds mistakes before SweetPea sees the design, where SweetPea
would otherwise fail with an internal error or report them in code terms.
``explain`` rewords whatever SweetPea still raises.
"""

import re
from typing import Dict, List, Set

from .codegen import DISTRIBUTIONS, RELAXABLE, enumeration_keys, post_order

K_TYPES = {"AtMostKInARow", "AtLeastKInARow", "ExactlyKInARow", "ExactlyK"}
# Exceptions that come from inside SweetPea rather than from its own checks.
INTERNAL = (ZeroDivisionError, TypeError, IndexError, KeyError, AttributeError, AssertionError)
INTERNAL_MESSAGES = re.compile(r"arg is an empty sequence|not enough values to unpack|index out of range")


def _q(name) -> str:
    return "“{}”".format(name)


def _leaves(block: dict) -> List[dict]:
    return [b for b in post_order(block) if b["type"] == "cross"]


def _design(block: dict) -> Set[str]:
    """Every factor a block's trials carry: the union of the designs inside it."""
    return {name for leaf in _leaves(block) for name in leaf["design"]}


# Constraint names as the Constraints step shows them.
LABELS = {
    "AtMostKInARow": "At most {k} in a row", "AtLeastKInARow": "At least {k} in a row",
    "ExactlyKInARow": "Exactly {k} in a row", "ExactlyK": "Exactly {k} times", "Exclude": "Exclude a level",
    "Pin": "Pin trial {index}", "MinimumTrials": "Minimum {trials} trials",
    "CoverAllCombinations": "Cover all combinations", "LatinSquare": "Latin square", "Sequential": "Sequential",
}


def _describe(c: dict) -> str:
    """A constraint as the GUI names it, such as “At most 2 in a row” on “color”."""
    subject = c.get("factor") or ", ".join(c.get("factors") or [])
    label = _q(LABELS.get(c["type"], c["type"]).format(**{k: c.get(k) for k in ("k", "index", "trials")}))
    return "{} on {}".format(label, _q(subject)) if subject else label


def problems(model: dict) -> List[str]:
    """Mistakes in the design, each as a sentence; empty when there are none."""
    factors: Dict[str, dict] = {f["name"]: f for f in model["factors"]}
    found: List[str] = []

    continuous = {f["name"] for f in model["factors"] if f["kind"] == "continuous"}
    for f in model["factors"]:
        if f["kind"] == "continuous":
            found.extend(_distribution_problems(f))
            continue
        for n in [n for n in f.get("inputs", []) if n in continuous]:
            found.append("{} is computed from {}, a continuous factor. Derived factors can only be based on "
                         "factors with levels.".format(_q(f["name"]), _q(n)))
        if f["kind"] == "transition" and not (isinstance(f.get("lag", 1), int) and f.get("lag", 1) >= 1):
            found.append("{} compares across trials, so its lag must be a whole number of trials, "
                         "1 or more.".format(_q(f["name"])))
        if not f["levels"]:
            found.append("{} has no levels. Add at least one level.".format(_q(f["name"])))
        elif f.get("define") == "enumerate":
            found.extend(_enumeration_problems(f, factors))
        elif f["kind"] != "basic":
            otherwise = [l["name"] for l in f["levels"] if l["rule"] is None]
            if len(otherwise) == len(f["levels"]):
                found.append("{} needs at least one level with a condition. An “otherwise” level only "
                             "covers what the other levels don't.".format(_q(f["name"])))
            if len(otherwise) > 1:
                found.append("{} has more than one “otherwise” level ({}). Keep one.".format(
                    _q(f["name"]), ", ".join(map(_q, otherwise))))

    for block in post_order(model["block"]):
        name = _q(block["name"])
        if block["type"] == "cross":
            design = set(block["design"])
            for crossing in block["crossings"]:
                for n in [n for n in crossing if n in continuous]:
                    found.append("Block {} crosses {}, a continuous factor. A continuous factor can be in a "
                                 "block's design, but not crossed.".format(name, _q(n)))
                for missing in [n for n in crossing if n not in design]:
                    found.append("Block {} crosses {} but doesn't include it in its design.".format(name, _q(missing)))
            for derived in [factors[n] for n in block["design"] if n in factors and factors[n]["kind"] in ("within", "transition")]:
                missing = [n for n in derived["inputs"] if n not in design]
                if missing:
                    found.append("Block {} includes {}, which is computed from {}. Add {} to the block's design too."
                                 .format(name, _q(derived["name"]), ", ".join(map(_q, derived["inputs"])),
                                         ", ".join(map(_q, missing))))
        if block["type"] == "nest":
            outer = {n for leaf in _leaves(block["outer"]) for c in leaf["crossings"] for n in c}
            inner = {n for leaf in _leaves(block["inner"]) for c in leaf["crossings"] for n in c}
            for both in sorted(outer & inner):
                found.append("{} is crossed in both the outer and the inner block of nest {}. Cross it in only one of them."
                             .format(_q(both), name))
        found.extend(_constraint_problems(block, factors))
    relaxed = [c for b in post_order(model["block"]) for c in b["constraints"] if c.get("relax")]
    if len(relaxed) > 1:
        found.append("Only one constraint in a design can be loosened, but {} are: {}. Keep one.".format(
            len(relaxed), ", ".join(_describe(c) for c in relaxed)))
    return found


def _distribution_problems(factor: dict) -> List[str]:
    """Parameters a built-in distribution can't sample from."""
    d = factor.get("distribution") or {}
    params = d.get("params", {})
    if d.get("type") not in DISTRIBUTIONS or not all(
            isinstance(params.get(p), (int, float)) and not isinstance(params.get(p), bool) for p in DISTRIBUTIONS[d["type"]]):
        return ["{} needs a distribution with a number for each setting.".format(_q(factor["name"]))]
    name = _q(factor["name"])
    if d["type"] == "Uniform" and params["low"] >= params["high"]:
        return ["{}: the uniform distribution's low must be below its high.".format(name)]
    if params.get("sigma", 1) <= 0:
        return ["{}: sigma must be above 0.".format(name)]
    if params.get("rate", 1) <= 0:
        return ["{}: the exponential distribution's rate must be above 0.".format(name)]
    return []


def _enumeration_problems(factor: dict, factors: Dict[str, dict]) -> List[str]:
    """Combinations that name a missing level, or that two levels both claim."""
    found: List[str] = []
    keys = enumeration_keys(factor)
    owner: Dict[tuple, str] = {}
    for level in factor["levels"]:
        for combo in level["combos"]:
            shown = "({})".format(", ".join(map(str, combo)))
            if len(combo) != len(keys):
                found.append("{} lists the combination {}, which doesn't match the factors it is based on."
                             .format(_q(factor["name"]), shown))
                continue
            for (name, _), value in zip(keys, combo):
                if name in factors and value not in [l["name"] for l in factors[name]["levels"]]:
                    found.append("{} lists the combination {}, but {} has no level {}.".format(
                        _q(factor["name"]), shown, _q(name), _q(value)))
            if tuple(combo) in owner:
                found.append("{} puts the combination {} under both {} and {}. Choose one.".format(
                    _q(factor["name"]), shown, _q(owner[tuple(combo)]), _q(level["name"])))
            owner[tuple(combo)] = level["name"]
    return found


def _constraint_problems(block: dict, factors: Dict[str, dict]) -> List[str]:
    found: List[str] = []
    design = _design(block)
    excluded: Dict[str, Set[str]] = {}
    for c in block["constraints"]:
        where = "The constraint {} in block {}".format(_describe(c), _q(block["name"]))
        named = [c["factor"]] if c.get("factor") else list(c.get("factors") or []) + list(c.get("optional") or [])
        for n in [n for n in named if n not in design]:
            found.append("{}: {} isn't in this block's design. Add it to the block, or move the constraint "
                         "to a block that has it.".format(where, _q(n)))
        level = c.get("level")
        if c.get("factor") in factors and level is not None \
                and level not in [l["name"] for l in factors[c["factor"]]["levels"]]:
            found.append("{}: {} has no level {}. Choose one of its levels.".format(where, _q(c["factor"]), _q(level)))
        for n in [n for n in named if n in factors and factors[n]["kind"] == "continuous"]:
            found.append("{}: {} is a continuous factor, which constraints can't refer to.".format(where, _q(n)))
        if c.get("relax") is not None and not (c["type"] in RELAXABLE and isinstance(c["relax"], int)
                                               and c["relax"] >= 1):
            found.append("{}: it can be loosened by a whole number, 1 or more, and only if it is “At most K in a "
                         "row”, “At least K in a row”, “Exactly K times” or “Latin square”.".format(where))
        if c["type"] in K_TYPES and c.get("k", 1) < 1:
            found.append("{}: K must be at least 1. To rule a level out entirely, use “Exclude a level”.".format(where))
        if c["type"] == "MinimumTrials" and c.get("trials", 1) < 1:
            found.append("{}: the number of trials must be at least 1.".format(where))
        if c["type"] in ("CoverAllCombinations", "LatinSquare") and not c.get("factors"):
            found.append("{}: choose at least one factor.".format(where))
        if c["type"] == "Exclude" and c.get("factor"):
            excluded.setdefault(c["factor"], set()).add(level)
    for name, levels in excluded.items():
        if name in factors and {l["name"] for l in factors[name]["levels"]} <= levels:
            found.append("Every level of {} is excluded in block {}, so no trial is possible.".format(
                _q(name), _q(block["name"])))
    return found


def pin_problems(model: dict, nodes: Dict[str, dict]) -> List[str]:
    """Pins outside their block's trials, which SweetPea would only report as finding no sequences."""
    found: List[str] = []
    for block in post_order(model["block"]):
        trials = nodes[block["name"]]["trials"]
        for c in block["constraints"]:
            if c["type"] == "Pin" and not -trials <= c["index"] < trials:
                found.append("The constraint “Pin trial {}” in block {}: the block has {} trials, so use 0 to {}, "
                             "or -1 for the last.".format(c["index"], _q(block["name"]), trials, trials - 1))
    return found


def concession(message: str) -> str:
    """SweetPea's note on a loosened constraint, with the constraint named as the GUI names it."""
    names = re.compile(r"\b({})\b".format("|".join(LABELS)))
    return names.sub(lambda m: _q(LABELS[m.group(1)].format(k="K", index="", trials="")), message)


def explain(error: Exception, model: dict) -> str:
    """SweetPea's message for a design error, reworded for the GUI."""
    if isinstance(error, INTERNAL) or INTERNAL_MESSAGES.search(str(error)):
        return ("SweetPea couldn't build this design ({}). Look for a factor without levels, a derived factor "
                "with no conditions, or constraints that rule out every trial.".format(error))
    args = error.args
    # SweetPea raises some errors as ("Who", "what went wrong").
    text = "{}: {}".format(*args) if len(args) == 2 and all(isinstance(a, str) for a in args) else str(error)
    text = re.sub(r"Factor<([^>]*)>", lambda m: _q(m.group(1)), text)
    overlap = re.match(r"Factor (.+) matches (.+) and (.+) with assignment \[(.*)\]\.?$", text)
    if overlap:
        factor, first, second, values = overlap.groups()
        derived = next((f for f in model["factors"] if f["name"] == factor), None)
        values = [v.strip(" '\"") for v in values.split(",")]
        when = ", ".join("{} is {}".format(n, v) for n, v in zip(derived["inputs"], values)) if derived else ", ".join(values)
        return ("Levels {} and {} of {} both apply when {}. Each combination must fit exactly one level."
                .format(_q(first), _q(second), _q(factor), when))
    return text
