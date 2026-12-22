"""Reads a SweetPea program back into a GUI design.

The program is interpreted, not executed: only the constructs that the GUI
can show are accepted, and anything else raises :class:`Unsupported` with the
line that caused it.
"""

import ast
from typing import Any, Dict, List, Optional

from sweetpea import AlignmentMode, RepeatMode

from .codegen import DISTRIBUTIONS, RELAXABLE, enumeration_keys, lag, post_order

SAMPLERS = ["CMSGen", "IterateGen", "RandomGen"]
ENUMS = {"RepeatMode": RepeatMode, "AlignmentMode": AlignmentMode}
K_CONSTRAINTS = ["AtMostKInARow", "AtLeastKInARow", "ExactlyKInARow", "ExactlyK"]
# Calls whose only effect is output, which the GUI produces itself.
OUTPUT_CALLS = {"print_experiments", "tabulate_experiments", "save_experiments_csv", "print"}


class Unsupported(Exception):
    def __init__(self, node: Optional[ast.AST], message: str):
        super().__init__(message)
        self.line = getattr(node, "lineno", None)


class FactorRef:
    def __init__(self, name):
        self.name = name


class LevelSpec:
    """A ``Level``, ``DerivedLevel``, or ``ElseLevel`` before its factor exists."""
    def __init__(self, name, weight, window=None, is_else=False):
        self.name, self.weight, self.window, self.is_else = name, weight, window, is_else
        self.factor: Optional[str] = None


class Predicate:
    def __init__(self, params: List[str], body: ast.expr):
        self.params, self.body = params, body


class Sampler:
    def __init__(self, name):
        self.name = name


class Distribution(dict):
    """A built-in distribution, as the model stores it: its type and parameters."""


class Block(dict):
    """A block in the design; a dict, so the model serializes as JSON."""


def _is_constraint(value: Any) -> bool:
    return isinstance(value, dict) and not isinstance(value, (Block, Distribution))


def parse_program(source: str) -> dict:
    try:
        tree = ast.parse(source)
    except SyntaxError as e:
        raise Unsupported(None, "Python syntax error: {}".format(e.msg)) from e
    program = _Program()
    for stmt in tree.body:
        program.statement(stmt)
    return program.model()


def _bind(node: ast.Call, params: List[str], defaults: Dict[str, Any]) -> Dict[str, ast.expr]:
    """Maps a call's positional and keyword arguments onto parameter names."""
    if len(node.args) > len(params) or any(isinstance(a, ast.Starred) for a in node.args):
        raise Unsupported(node, "too many arguments")
    args = dict(zip(params, node.args))
    for kw in node.keywords:
        if kw.arg not in params:
            raise Unsupported(node, "unexpected argument {}".format(kw.arg))
        args[kw.arg] = kw.value
    missing = [p for p in params if p not in args and p not in defaults]
    if missing:
        raise Unsupported(node, "missing argument {}".format(missing[0]))
    return args


def _function_body(node: ast.FunctionDef) -> ast.expr:
    """The boolean expression a predicate function returns."""
    stmts = [s for s in node.body
             if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant))]
    if len(stmts) == 1 and isinstance(stmts[0], ast.Return) and stmts[0].value is not None:
        return stmts[0].value
    if stmts and isinstance(stmts[0], ast.If) and len(stmts) <= 2:
        test = stmts[0]
        then, other = _returned_bool(test.body), _returned_bool(test.orelse or stmts[1:])
        if then is True and other is False:
            return test.test
        if then is False and other is True:
            return ast.UnaryOp(op=ast.Not(), operand=test.test)
    raise Unsupported(node, "the GUI reads predicate functions that only return a condition")


def _returned_bool(stmts: List[ast.stmt]) -> Optional[bool]:
    if len(stmts) == 1 and isinstance(stmts[0], ast.Return) and isinstance(stmts[0].value, ast.Constant):
        return stmts[0].value.value if isinstance(stmts[0].value.value, bool) else None
    return None


def _excerpt(node: ast.AST) -> str:
    text = ast.unparse(node)
    return text if len(text) <= 40 else text[:37] + "..."


def _negate(rule: dict) -> dict:
    if "cmp" in rule:
        return dict(rule, cmp="!=" if rule["cmp"] == "==" else "==")
    return {"not": rule}


class _Program:
    def __init__(self):
        self.env: Dict[str, Any] = {name: Sampler(name) for name in SAMPLERS}
        self.factors: Dict[str, dict] = {}
        # The block passed to synthesize_trials, else the last block created.
        self.root: Optional[Block] = None
        self.synthesized = False
        self.samples, self.sampler = 5, "CMSGen"

    def model(self) -> dict:
        if self.root is None:
            raise Unsupported(None, "the program must create a block, such as a CrossBlock")
        blocks = post_order(self.root)
        taken = {b["name"] for b in blocks}
        for b in blocks:
            if b["name"] is None:
                b["name"] = next(n for n in ("{}_block_{}".format(b["type"], i) for i in range(1, len(blocks) + 2))
                                 if n not in taken)
                taken.add(b["name"])
        return dict(factors=list(self.factors.values()), block=self.root,
                    samples=self.samples, sampler=self.sampler)

    # Statements

    def statement(self, stmt: ast.stmt) -> None:
        if isinstance(stmt, (ast.Import, ast.ImportFrom)) \
                or (isinstance(stmt, ast.Expr) and self.ignorable(stmt.value)):
            return
        if isinstance(stmt, ast.FunctionDef):
            self.env[stmt.name] = Predicate([a.arg for a in stmt.args.args], _function_body(stmt))
        elif isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
            value = self.env[stmt.targets[0].id] = self.value(stmt.value)
            if isinstance(value, Block) and value["name"] is None:
                value["name"] = stmt.targets[0].id
        elif isinstance(stmt, ast.Expr):
            self.value(stmt.value)
        else:
            raise Unsupported(stmt, "the GUI can't show a {} statement".format(type(stmt).__name__))

    @staticmethod
    def ignorable(node: ast.expr) -> bool:
        """Docstrings, output calls, and ``sys.path`` setup."""
        if isinstance(node, ast.Constant):
            return True
        func = node.func if isinstance(node, ast.Call) else None
        if isinstance(func, ast.Name):
            return func.id in OUTPUT_CALLS
        return isinstance(func, ast.Attribute) and ast.unparse(func.value) == "sys.path"

    # Values

    def value(self, node: ast.expr) -> Any:
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub) and isinstance(node.operand, ast.Constant):
            return -node.operand.value
        if isinstance(node, ast.Name):
            if node.id not in self.env:
                raise Unsupported(node, "unknown name {}".format(node.id))
            return self.env[node.id]
        if isinstance(node, ast.List):
            return [self.value(e) for e in node.elts]
        if isinstance(node, ast.Tuple):
            return tuple(self.value(e) for e in node.elts)
        if isinstance(node, ast.Lambda):
            return Predicate([a.arg for a in node.args.args], node.body)
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in ENUMS:
            member = getattr(ENUMS[node.value.id], node.attr, None)
            if member is None:
                raise Unsupported(node, "unknown {}".format(_excerpt(node)))
            return member.value
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            handler = getattr(self, "call_" + node.func.id, None)
            if handler is not None:
                return handler(node)
        raise Unsupported(node, "the GUI can't show {}".format(_excerpt(node)))

    def arguments(self, node: ast.Call, params: List[str], **defaults) -> Dict[str, Any]:
        args = _bind(node, params, defaults)
        return dict(defaults, **{p: self.value(v) for p, v in args.items()})

    def factor_name(self, node: ast.AST, value: Any) -> str:
        if not isinstance(value, FactorRef):
            raise Unsupported(node, "expected a factor")
        return value.name

    def factor_names(self, node: ast.AST, values: Any) -> List[str]:
        if not isinstance(values, list):
            raise Unsupported(node, "expected a list of factors")
        return [self.factor_name(node, v) for v in values]

    def level_ref(self, node: ast.AST, value: Any, factor_ok: bool) -> dict:
        if isinstance(value, FactorRef) and factor_ok:
            return {"factor": value.name, "level": None}
        if isinstance(value, tuple) and len(value) == 2 and isinstance(value[0], FactorRef):
            level = value[1].name if isinstance(value[1], LevelSpec) else value[1]
            return {"factor": value[0].name, "level": level}
        if isinstance(value, LevelSpec) and value.factor is not None:
            return {"factor": value.factor, "level": value.name}
        raise Unsupported(node, "expected a (factor, level) pair")

    # Factors and levels

    def call_Level(self, node):
        a = self.arguments(node, ["name", "weight"], weight=1)
        return LevelSpec(a["name"], a["weight"])

    def call_DerivedLevel(self, node):
        a = self.arguments(node, ["name", "window", "weight"], weight=1)
        return LevelSpec(a["name"], a["weight"], window=a["window"])

    def call_ElseLevel(self, node):
        a = self.arguments(node, ["name", "weight"], weight=1)
        return LevelSpec(a["name"], a["weight"], is_else=True)

    def window(self, node, steps, a=None):
        """A derivation looking `steps` trials back: (steps, predicate, factor names)."""
        a = a or self.arguments(node, ["predicate", "factors"])
        if not isinstance(a["predicate"], Predicate):
            raise Unsupported(node, "expected a predicate function")
        return steps, a["predicate"], self.factor_names(node, a["factors"])

    def call_WithinTrial(self, node):
        return self.window(node, 0)

    def call_Transition(self, node):
        return self.window(node, 1)

    def call_Window(self, node):
        a = self.arguments(node, ["predicate", "factors", "width", "stride", "start"], stride=1, start=None)
        if not (isinstance(a["width"], int) and a["width"] >= 2 and a["stride"] == 1 and a["start"] is None):
            raise Unsupported(node, "the GUI reads a Window of width 2 or more, with stride 1 and no start")
        return self.window(node, a["width"] - 1, a)

    def call_Factor(self, node):
        a = self.arguments(node, ["name", "initial_levels"])
        name, levels = a["name"], a["initial_levels"]
        if not isinstance(levels, list):
            raise Unsupported(node, "expected a list of levels")
        if name in self.factors:
            raise Unsupported(node, "factor {} is defined twice".format(name))
        derived = [l for l in levels if isinstance(l, LevelSpec) and (l.window or l.is_else)]
        if derived and len(derived) != len(levels):
            raise Unsupported(node, "factor {} mixes derived and plain levels".format(name))
        self.factors[name] = self.derived_factor(node, name, derived) if derived \
            else {"name": name, "kind": "basic", "levels": [self.basic_level(node, l) for l in levels]}
        return FactorRef(name)

    def call_ContinuousFactor(self, node):
        a = self.arguments(node, ["name", "initial_levels", "distribution"], initial_levels=None, distribution=None)
        if a["initial_levels"] is not None or not isinstance(a["distribution"], Distribution):
            raise Unsupported(node, "the GUI reads a ContinuousFactor with a name and a distribution")
        if a["name"] in self.factors:
            raise Unsupported(node, "factor {} is defined twice".format(a["name"]))
        self.factors[a["name"]] = {"name": a["name"], "kind": "continuous", "distribution": dict(a["distribution"]),
                                   "levels": []}
        return FactorRef(a["name"])

    def distribution(self, node):
        kind = node.func.id[:-len("Distribution")]
        a = self.arguments(node, DISTRIBUTIONS[kind])
        if not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in a.values()):
            raise Unsupported(node, "a distribution's parameters must be numbers")
        return Distribution(type=kind, params=a)

    call_UniformDistribution = call_GaussianDistribution = call_ExponentialDistribution =         call_LogNormalDistribution = distribution

    def call_CustomDistribution(self, node):
        raise Unsupported(node, "the GUI shows the Uniform, Gaussian, Exponential and LogNormal distributions, "
                                "not a CustomDistribution")

    def basic_level(self, node, level):
        if isinstance(level, LevelSpec):
            return {"name": level.name, "weight": level.weight}
        if isinstance(level, tuple) and len(level) == 2:
            return {"name": level[0], "weight": level[1]}
        if isinstance(level, (str, int, float)):
            return {"name": level, "weight": 1}
        raise Unsupported(node, "the GUI can't show this level")

    def derived_factor(self, node, name, levels):
        windows = {(l.window[0], tuple(l.window[2])) for l in levels if l.window}
        if len(windows) != 1:
            raise Unsupported(node, "the levels of {} must share one derivation over the same factors".format(name))
        steps, inputs = windows.pop()
        for level in levels:
            level.factor = name
        factor = {"name": name, "kind": "transition" if steps else "within", "inputs": list(inputs)}
        if steps > 1:
            factor["lag"] = steps
        combos = self.enumeration(factor, levels)
        if combos is not None:
            return dict(factor, define="enumerate", levels=[
                {"name": l.name, "weight": l.weight, "rule": None, "combos": c} for l, c in zip(levels, combos)])
        return dict(factor, levels=[
            {"name": l.name, "weight": l.weight,
             "rule": None if l.is_else else self.rule(node, l.window[1], list(inputs), steps)} for l in levels])

    def enumeration(self, factor: dict, levels: List[LevelSpec]) -> Optional[List[list]]:
        """Each level's combinations when every level is written as
        ``(inputs...) in {(levels...), ...}`` (or ``False`` for none); otherwise None."""
        if any(l.is_else for l in levels):
            return None
        combos = [self.combinations(factor, l.window[1]) for l in levels]
        if any(c is None for c in combos) or not any(combos):
            return None
        return combos

    def combinations(self, factor: dict, predicate: Predicate) -> Optional[list]:
        body = predicate.body
        if isinstance(body, ast.Constant) and body.value is False:
            return []
        if not (isinstance(body, ast.Compare) and len(body.ops) == 1 and isinstance(body.ops[0], ast.In)
                and isinstance(body.left, ast.Tuple) and isinstance(body.comparators[0], ast.Set)):
            return None
        scope = dict(zip(predicate.params, factor["inputs"]))
        try:
            keys = [self.term(e, scope, lag(factor)) for e in body.left.elts]
        except Unsupported:
            return None
        if [(k.get("factor"), k.get("at")) for k in keys] != list(enumeration_keys(factor)):
            return None
        rows = []
        for row in body.comparators[0].elts:
            if not (isinstance(row, ast.Tuple) and len(row.elts) == len(keys)
                    and all(isinstance(v, ast.Constant) for v in row.elts)):
                return None
            rows.append([v.value for v in row.elts])
        return rows

    # Predicates

    def rule(self, node, predicate: Predicate, inputs: List[str], steps: int) -> dict:
        if len(predicate.params) != len(inputs):
            raise Unsupported(node, "the predicate needs one parameter per factor")
        return self.condition(predicate.body, dict(zip(predicate.params, inputs)), steps)

    def condition(self, node: ast.expr, scope: Dict[str, str], steps: int) -> dict:
        if isinstance(node, ast.BoolOp):
            group = "all" if isinstance(node.op, ast.And) else "any"
            return {group: [self.condition(v, scope, steps) for v in node.values]}
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            return _negate(self.condition(node.operand, scope, steps))
        if isinstance(node, ast.Constant) and isinstance(node.value, bool):
            return {"all": []} if node.value else {"any": []}
        if isinstance(node, ast.Compare) and len(node.ops) == 1:
            return self.comparison(node, scope, steps)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) \
                and isinstance(self.env.get(node.func.id), Predicate):
            return self.inline(node, scope, steps)
        raise Unsupported(node, "the GUI can't show the condition {}".format(_excerpt(node)))

    def comparison(self, node: ast.Compare, scope, steps) -> dict:
        op, right = node.ops[0], node.comparators[0]
        if isinstance(node.left, ast.Tuple):
            return self.combination_test(node, scope, steps)
        left = self.term(node.left, scope, steps)
        if isinstance(op, (ast.Eq, ast.NotEq)):
            return {"cmp": "==" if isinstance(op, ast.Eq) else "!=",
                    "left": left, "right": self.term(right, scope, steps)}
        if isinstance(op, (ast.In, ast.NotIn)) and isinstance(right, (ast.List, ast.Tuple, ast.Set)):
            rule = {"any": [{"cmp": "==", "left": left, "right": self.term(e, scope, steps)} for e in right.elts]}
            return rule if isinstance(op, ast.In) else _negate(rule)
        raise Unsupported(node, "the GUI reads ==, !=, and in comparisons")

    def combination_test(self, node: ast.Compare, scope, steps) -> dict:
        """``(a, b) in {(x, y), ...}`` as a condition: one of the listed combinations."""
        op, right = node.ops[0], node.comparators[0]
        if not (isinstance(op, (ast.In, ast.NotIn)) and isinstance(right, (ast.Set, ast.List, ast.Tuple))):
            raise Unsupported(node, "a tuple of factors can only be tested with in")
        keys = [self.term(e, scope, steps) for e in node.left.elts]
        rows = []
        for row in right.elts:
            if not (isinstance(row, ast.Tuple) and len(row.elts) == len(keys)):
                raise Unsupported(row, "each combination needs one level per factor")
            rows.append({"all": [{"cmp": "==", "left": k, "right": self.term(v, scope, steps)}
                                 for k, v in zip(keys, row.elts)]})
        rule = {"any": rows}
        return rule if isinstance(op, ast.In) else _negate(rule)

    def term(self, node: ast.expr, scope, steps) -> dict:
        if isinstance(node, ast.Constant):
            return {"level": node.value}
        if not steps and isinstance(node, ast.Name) and node.id in scope:
            return {"factor": scope[node.id], "at": 0}
        if steps and isinstance(node, ast.Subscript) \
                and isinstance(node.value, ast.Name) and node.value.id in scope:
            at = self.value(node.slice)
            if at in (0, -steps):
                return {"factor": scope[node.value.id], "at": at}
        back = "the previous one" if steps == 1 else "{} trials back".format(steps)
        raise Unsupported(node, "expected a factor or a level, not {}".format(_excerpt(node))
                          + ("; use factor[0] for this trial or factor[-{}] for {}".format(steps, back)
                             if steps else ""))

    def inline(self, node: ast.Call, scope, steps) -> dict:
        """Expands a call to another predicate function."""
        callee: Predicate = self.env[node.func.id]
        if len(node.args) != len(callee.params) or node.keywords \
                or not all(isinstance(a, ast.Name) and a.id in scope for a in node.args):
            raise Unsupported(node, "a predicate may call another only with its own parameters")
        inner = {p: scope[a.id] for p, a in zip(callee.params, node.args)}
        return self.condition(callee.body, inner, steps)

    # Constraints

    def k_constraint(self, node):
        a = self.arguments(node, ["k", "level"])
        return dict(type=node.func.id, k=a["k"], **self.level_ref(node, a["level"], True))

    call_AtMostKInARow = call_AtLeastKInARow = call_ExactlyKInARow = call_ExactlyK = k_constraint

    def call_Relax(self, node):
        a = self.arguments(node, ["constraint", "by"])
        if not (_is_constraint(a["constraint"]) and a["constraint"].get("type") in RELAXABLE):
            raise Unsupported(node, "Relax takes one of {}".format(", ".join(sorted(RELAXABLE))))
        if not (isinstance(a["by"], int) and not isinstance(a["by"], bool) and a["by"] >= 1):
            raise Unsupported(node, "Relax's by must be a whole number, 1 or more")
        return dict(a["constraint"], relax=a["by"])

    def call_Exclude(self, node):
        a = self.arguments(node, ["level"])
        return dict(type="Exclude", **self.level_ref(node, a["level"], False))

    def call_Pin(self, node):
        a = self.arguments(node, ["index", "level"])
        return dict(type="Pin", index=a["index"], **self.level_ref(node, a["level"], False))

    def call_MinimumTrials(self, node):
        return {"type": "MinimumTrials", "trials": self.arguments(node, ["trials"])["trials"]}

    def call_Sequential(self, node):
        a = self.arguments(node, ["factor"])
        return {"type": "Sequential", "factor": self.factor_name(node, a["factor"])}

    def call_LatinSquare(self, node):
        a = self.arguments(node, ["factors"])
        return {"type": "LatinSquare", "factors": self.factor_names(node, a["factors"])}

    def call_CoverAllCombinations(self, node):
        if node.keywords and [k.arg for k in node.keywords] != ["optional"]:
            raise Unsupported(node, "CoverAllCombinations takes factors and optional=[...]")
        optional = self.value(node.keywords[0].value) if node.keywords else []
        return {"type": "CoverAllCombinations",
                "factors": self.factor_names(node, [self.value(a) for a in node.args]),
                "optional": self.factor_names(node, optional)}

    # Block and synthesis

    def new_block(self, node, kind: str, constraints: Any, **fields) -> "Block":
        if not isinstance(constraints, list) or not all(_is_constraint(c) for c in constraints):
            raise Unsupported(node, "expected a list of constraints")
        block = Block(type=kind, name=None, **fields, constraints=constraints)
        if not self.synthesized:
            self.root = block
        return block

    def block_arg(self, node, value: Any) -> "Block":
        if not isinstance(value, Block):
            raise Unsupported(node, "expected a block")
        return value

    def enum_value(self, node, enum: str, value: Optional[str]) -> Optional[str]:
        """An enum member's string value; ``None`` keeps SweetPea's default."""
        if value is None:
            return None
        try:
            return ENUMS[enum](value).value
        except ValueError:
            raise Unsupported(node, "unknown {} {!r}".format(enum, value)) from None

    def call_CrossBlock(self, node):
        a = self.arguments(node, ["design", "crossing", "constraints", "require_complete_crossing"],
                           require_complete_crossing=True)
        return self.new_block(node, "cross", a["constraints"], design=self.factor_names(node, a["design"]),
                              crossings=[self.factor_names(node, a["crossing"])],
                              requireCompleteCrossing=a["require_complete_crossing"], mode=None, alignment=None)

    def call_MultiCrossBlock(self, node):
        a = self.arguments(node, ["design", "crossings", "constraints", "require_complete_crossing", "mode",
                                  "alignment"], require_complete_crossing=True, mode=None, alignment=None)
        if not isinstance(a["crossings"], list):
            raise Unsupported(node, "expected a list of crossings")
        return self.new_block(node, "cross", a["constraints"], design=self.factor_names(node, a["design"]),
                              crossings=[self.factor_names(node, c) for c in a["crossings"]],
                              requireCompleteCrossing=a["require_complete_crossing"],
                              mode=self.enum_value(node, "RepeatMode", a["mode"]),
                              alignment=self.enum_value(node, "AlignmentMode", a["alignment"]))

    def call_Nest(self, node):
        a = self.arguments(node, ["outer_block", "inner_block", "constraints", "alignment"],
                           constraints=[], alignment=None)
        return self.new_block(node, "nest", a["constraints"], outer=self.block_arg(node, a["outer_block"]),
                              inner=self.block_arg(node, a["inner_block"]),
                              alignment=self.enum_value(node, "AlignmentMode", a["alignment"]))

    def call_Merge(self, node):
        a = self.arguments(node, ["blocks", "constraints", "mode", "alignment"],
                           constraints=[], mode=None, alignment=None)
        if not isinstance(a["blocks"], list) or not a["blocks"]:
            raise Unsupported(node, "expected a list of blocks")
        return self.new_block(node, "merge", a["constraints"], blocks=[self.block_arg(node, b) for b in a["blocks"]],
                              mode=self.enum_value(node, "RepeatMode", a["mode"]),
                              alignment=self.enum_value(node, "AlignmentMode", a["alignment"]))

    def call_Repeat(self, node):
        a = self.arguments(node, ["block", "constraints"])
        return self.new_block(node, "repeat", a["constraints"], block=self.block_arg(node, a["block"]))

    def call_synthesize_trials(self, node):
        if self.synthesized:
            raise Unsupported(node, "the GUI shows one experiment per program, so one synthesize_trials call")
        a = self.arguments(node, ["block", "samples", "sampling_strategy"],
                           samples=10, sampling_strategy=Sampler("IterateGen"))
        if not isinstance(a["sampling_strategy"], Sampler):
            raise Unsupported(node, "the GUI offers the samplers {}".format(", ".join(SAMPLERS)))
        self.root, self.synthesized = self.block_arg(node, a["block"]), True
        self.samples, self.sampler = a["samples"], a["sampling_strategy"].name
        return None
