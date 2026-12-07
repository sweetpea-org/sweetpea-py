"""Renders a GUI design (see ``gui/README.md`` for its JSON shape) as a
SweetPea program."""

import json
import keyword
import re
from typing import Dict, List, Set

from sweetpea._internal.main import __all__ as SWEETPEA_NAMES

RESERVED = {"experiments", "sweetpea"} | set(SWEETPEA_NAMES)
# The parameters of each built-in distribution a continuous factor may draw from.
DISTRIBUTIONS = {"Uniform": ["low", "high"], "Gaussian": ["mean", "sigma"], "Exponential": ["rate"],
                 "LogNormal": ["mean", "sigma"]}
# The constraints SweetPea's Relax accepts.
RELAXABLE = {"AtMostKInARow", "AtLeastKInARow", "ExactlyK", "LatinSquare"}


def generate(model: dict) -> str:
    """The full program: definitions, then synthesis and printing."""
    root = model["block"]["name"]
    run = ("experiments = synthesize_trials({}, {}, {})\n"
           "print_experiments({}, experiments)\n").format(root, model["samples"], model["sampler"], root)
    body = definitions(model) + "\n" + run
    names = [n for n in SWEETPEA_NAMES if re.search(r"\b{}\b".format(n), body)]
    return _imports(names) + "\n" + body


def definitions(model: dict) -> str:
    """Factor and block definitions; the root block is defined last."""
    blocks = post_order(model["block"])
    var = variable_names([f["name"] for f in model["factors"]], {b["name"] for b in blocks})
    factors = "".join(_factor(f, var) + "\n" for f in model["factors"])
    return factors + "".join("\n" + _block(b, var) for b in blocks)


def children(block: dict) -> List[dict]:
    return [block[k] for k in ("outer", "inner", "block") if k in block] + block.get("blocks", [])


def post_order(block: dict) -> List[dict]:
    """Blocks with each one after the blocks it contains."""
    return [b for c in children(block) for b in post_order(c)] + [block]


def variable_names(names: List[str], taken: Set[str] = frozenset()) -> Dict[str, str]:
    """A distinct Python identifier for each factor name, avoiding ``taken``."""
    var: Dict[str, str] = {}
    for name in names:
        base = re.sub(r"\W", "_", name) or "factor"
        if base[0].isdigit():
            base = "f_" + base
        candidate, n = base, 2
        while candidate in RESERVED or candidate in taken or keyword.iskeyword(candidate) \
                or candidate in var.values():
            candidate, n = "{}_{}".format(base, n), n + 1
        var[name] = candidate
    return var


def _list(items: List[str]) -> str:
    return "[{}]".format(", ".join(items))


def _enum(enum: str, value: str) -> str:
    return "{}.{}".format(enum, value.upper().replace(" ", "_"))


def _block(block: dict, var: Dict[str, str]) -> str:
    kind = block["type"]
    factors = lambda names: _list([var[n] for n in names])
    if kind == "cross":
        # CrossBlock takes neither mode nor alignment.
        multi = len(block["crossings"]) != 1 or block["mode"] or block["alignment"]
        args = [("design", factors(block["design"])),
                ("crossings", _list([factors(c) for c in block["crossings"]])) if multi
                else ("crossing", factors(block["crossings"][0]))]
        ctor = "MultiCrossBlock" if multi else "CrossBlock"
    elif kind == "nest":
        ctor, args = "Nest", [("outer_block", block["outer"]["name"]), ("inner_block", block["inner"]["name"])]
    elif kind == "merge":
        ctor, args = "Merge", [("blocks", _list([b["name"] for b in block["blocks"]]))]
    else:
        ctor, args = "Repeat", [("block", block["block"]["name"])]
    constraints = "".join("        {},\n".format(_constraint(c, var)) for c in block["constraints"])
    args.append(("constraints", "[\n{}    ]".format(constraints) if constraints else "[]"))
    if block.get("requireCompleteCrossing") is False:
        args.append(("require_complete_crossing", "False"))
    if block.get("mode"):
        args.append(("mode", _enum("RepeatMode", block["mode"])))
    if block.get("alignment"):
        args.append(("alignment", _enum("AlignmentMode", block["alignment"])))
    return "{} = {}(\n{})\n".format(block["name"], ctor, "".join("    {}={},\n".format(k, v) for k, v in args))


def _imports(names: List[str]) -> str:
    rows = [", ".join(names[i:i + 4]) for i in range(0, len(names), 4)]
    return "from sweetpea import (\n" + "".join("    {},\n".format(r) for r in rows) + ")\n"


def _literal(value) -> str:
    """Strings in double quotes, as in SweetPea's documentation."""
    return json.dumps(value, ensure_ascii=False) if isinstance(value, str) else repr(value)


def _weighted(text: str, weight: int) -> str:
    return text if weight == 1 else "{}, {}".format(text, weight)


def _factor(factor: dict, var: Dict[str, str]) -> str:
    if factor["kind"] == "continuous":
        return "{} = ContinuousFactor({}, distribution={})".format(
            var[factor["name"]], _literal(factor["name"]), _distribution(factor["distribution"]))
    head = "{} = Factor({}, [".format(var[factor["name"]], _literal(factor["name"]))
    if factor["kind"] == "basic":
        return head + ", ".join(_basic_level(l) for l in factor["levels"]) + "])"
    levels = "".join("    {},\n".format(_derived_level(factor, l, var)) for l in factor["levels"])
    return head + "\n" + levels + "])"


def _distribution(d: dict) -> str:
    params = ", ".join("{}={!r}".format(p, d["params"][p]) for p in DISTRIBUTIONS[d["type"]])
    return "{}Distribution({})".format(d["type"], params)


def _basic_level(level: dict) -> str:
    if level["weight"] == 1:
        return _literal(level["name"])
    return "Level({}, {})".format(_literal(level["name"]), level["weight"])


def _derived_level(factor: dict, level: dict, var: Dict[str, str]) -> str:
    enumerated = factor.get("define") == "enumerate"
    if level["rule"] is None and not enumerated:
        return "ElseLevel({})".format(_weighted(_literal(level["name"]), level["weight"]))
    params = ", ".join(var[n] for n in factor["inputs"])
    condition = _enumeration(factor, level, var) if enumerated else render_rule(level["rule"], factor["kind"], var)
    window = _window(factor, "lambda {}: {}, [{}]".format(params, condition, params))
    return "DerivedLevel({})".format(_weighted("{}, {}".format(_literal(level["name"]), window), level["weight"]))


def lag(factor: dict) -> int:
    """How many trials back a derived factor looks: 0 within a trial, 1 for the previous trial."""
    return factor.get("lag", 1) if factor["kind"] == "transition" else 0


def _window(factor: dict, predicate: str) -> str:
    if lag(factor) == 0:
        return "WithinTrial({})".format(predicate)
    if lag(factor) == 1:
        return "Transition({})".format(predicate)
    # The window spans lag + 1 trials: the current one back to the one `lag` trials earlier.
    return "Window({}, {}, 1)".format(predicate, lag(factor) + 1)


def enumeration_keys(factor: dict) -> List[tuple]:
    """What each column of an enumerated factor's table holds, as (factor, trial):
    0 is the current trial and -lag the trial that many back."""
    if lag(factor):
        return [(n, at) for n in factor["inputs"] for at in (-lag(factor), 0)]
    return [(n, 0) for n in factor["inputs"]]


def _tuple(items: List[str]) -> str:
    return "({},)".format(items[0]) if len(items) == 1 else "({})".format(", ".join(items))


def _enumeration(factor: dict, level: dict, var: Dict[str, str]) -> str:
    """An enumerated level: the inputs, as a tuple, are one of the level's combinations."""
    if not level["combos"]:
        return "False"
    keys = [var[n] if factor["kind"] == "within" else "{}[{}]".format(var[n], at) for n, at in enumeration_keys(factor)]
    combos = ", ".join(_tuple([_literal(v) for v in combo]) for combo in level["combos"])
    return "{} in {{{}}}".format(_tuple(keys), combos)


def render_rule(rule: dict, kind: str, var: Dict[str, str]) -> str:
    """A rule as a Python boolean expression over the lambda's parameters."""
    if "cmp" in rule:
        return "{} {} {}".format(_term(rule["left"], kind, var), rule["cmp"], _term(rule["right"], kind, var))
    if "not" in rule:
        listed = _membership(rule["not"], kind, var)
        return "{} not in {}".format(*listed) if listed else "not " + _nested(rule["not"], kind, var)
    listed = _membership(rule, kind, var)
    if listed:
        return "{} in {}".format(*listed)
    group = "all" if "all" in rule else "any"
    parts = [_nested(r, kind, var) for r in rule[group]]
    if not parts:
        return "True" if group == "all" else "False"
    return (" and " if group == "all" else " or ").join(parts)


def _membership(rule: dict, kind: str, var: Dict[str, str]):
    """(factor, levels) when the rule says one factor has one of two or more levels, else None."""
    members = rule.get("any", [])
    refs = [(json.dumps(m["left"], sort_keys=True), m["right"]["level"]) for m in members
            if m.get("cmp") == "==" and "factor" in m["left"] and "level" in m["right"]]
    if len(members) < 2 or len(refs) != len(members) or len({r for r, _ in refs}) != 1:
        return None
    return _term(members[0]["left"], kind, var), _tuple([_literal(level) for _, level in refs])


def _nested(rule: dict, kind: str, var: Dict[str, str]) -> str:
    text = render_rule(rule, kind, var)
    # A one-member group renders as its member, which needs no parentheses.
    group = rule.get("all", rule.get("any"))
    return "({})".format(text) if group is not None and len(group) > 1 and not _membership(rule, kind, var) else text


def _term(term: dict, kind: str, var: Dict[str, str]) -> str:
    if "level" in term:
        return _literal(term["level"])
    if kind == "within":
        return var[term["factor"]]
    return "{}[{}]".format(var[term["factor"]], term["at"])


def _level_ref(ref: dict, var: Dict[str, str]) -> str:
    if ref["level"] is None:
        return var[ref["factor"]]
    return "({}, {})".format(var[ref["factor"]], _literal(ref["level"]))


def _constraint(c: dict, var: Dict[str, str]) -> str:
    text = _bare_constraint(c, var)
    return "Relax({}, by={})".format(text, c["relax"]) if c.get("relax") else text


def _bare_constraint(c: dict, var: Dict[str, str]) -> str:
    kind = c["type"]
    if kind in ("AtMostKInARow", "AtLeastKInARow", "ExactlyKInARow", "ExactlyK"):
        return "{}({}, {})".format(kind, c["k"], _level_ref(c, var))
    if kind == "Exclude":
        return "Exclude({})".format(_level_ref(c, var))
    if kind == "Pin":
        return "Pin({}, {})".format(c["index"], _level_ref(c, var))
    if kind == "MinimumTrials":
        return "MinimumTrials({})".format(c["trials"])
    if kind == "Sequential":
        return "Sequential({})".format(var[c["factor"]])
    if kind == "LatinSquare":
        return "LatinSquare([{}])".format(", ".join(var[n] for n in c["factors"]))
    optional = ", optional=[{}]".format(", ".join(var[n] for n in c["optional"])) if c["optional"] else ""
    return "CoverAllCombinations({}{})".format(", ".join(var[n] for n in c["factors"]), optional)
