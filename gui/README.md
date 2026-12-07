# SweetPea Designer

A browser-based editor for SweetPea designs, aimed at researchers who don't
write Python. The design is built in four steps (Factors → Design →
Constraints → Generate), and a Python pane beside the steps shows the same
design as a SweetPea program. Editing either one updates the other.

## Running

The server needs FastAPI and uvicorn in the environment that has SweetPea:

```bash
pip install -r gui/backend/requirements.txt
```

Build the front end once (Node 18+):

```bash
cd gui/frontend && npm install && npm run build
```

Then start the server, which serves the built front end and opens a browser:

```bash
cd gui/backend && python -m sweetpea_gui
```

For front-end development, run `npm run dev` in `gui/frontend` while the
server is running; Vite forwards `/api` calls to it.

Backend tests: `cd gui/backend && python -m pytest tests`.

## How code and GUI stay in sync

The GUI's state is a JSON *design* (below). The server turns a design into a
program (`codegen.py`) and reads a program back into a design (`parse.py`).

- An edit in the GUI renders the design into the code pane. This rewrites the
  whole program in a standard layout, so comments and formatting in the pane
  are not kept.
- An edit in the code pane is read back into a design after a short pause.
  `parse.py` interprets the program rather than running it, and accepts only
  what the GUI can show. Anything else is reported with its line number, and
  the GUI is locked until the code can be read again.
- Generating trials runs the program that `codegen.py` produces for the
  design (`run.py`), so the GUI samples exactly the code it shows.

`parse.py` reads programs written by hand as well as generated ones: predicate
functions defined with `def` or `lambda`, `if ...: return True else: return
False` bodies, calls from one predicate to another, `in` tests, and
variables for levels, constants, and lists.

The GUI cannot yet show `Window` derivations, `ContinuousFactor`, `Relax`,
sampler objects such as `RandomGen(acceptable_error=3)`, code that uses the
generated trials, or a program with more than one `synthesize_trials` call.

## Design JSON

```jsonc
{
  "factors": [
    {"name": "color", "kind": "basic",
     "levels": [{"name": "red", "weight": 1}, {"name": "blue", "weight": 1}]},
    {"name": "congruency", "kind": "within",          // or "transition"
     "inputs": ["color", "word"],
     "levels": [
       {"name": "con", "weight": 1,
        "rule": {"cmp": "==", "left": {"factor": "color", "at": 0},
                               "right": {"factor": "word", "at": 0}}},
       {"name": "other", "weight": 1, "rule": null}      // ElseLevel
     ]}
  ],
  "block": {
    "type": "cross", "name": "block",
    "design": ["color", "word", "congruency"],
    "crossings": [["color", "word"]],
    "constraints": [{"type": "AtMostKInARow", "k": 3, "factor": "color", "level": null}],
    "requireCompleteCrossing": true, "mode": null, "alignment": null
  },
  "samples": 5,
  "sampler": "CMSGen"
}
```

Factors appear in definition order. A factor that is in no block's design is
allowed, but it appears in no trials.

A **block** is one of the following. `name` is its Python variable name, and
each block carries the `constraints` that apply within it.

- `{"type": "cross", design, crossings, requireCompleteCrossing, mode, alignment}`:
  a `CrossBlock`, or a `MultiCrossBlock` when it has more than one crossing or
  sets `mode` / `alignment`.
- `{"type": "nest", outer, inner, alignment}`: `Nest(outer_block, inner_block)`.
- `{"type": "merge", blocks, mode, alignment}`: `Merge(blocks)`.
- `{"type": "repeat", block}`: `Repeat(block, constraints)`.

`mode` and `alignment` are `null` for SweetPea's default, or the enum's value,
such as `"weight"` or `"post preamble"`.

The program samples the root block. When reading code, the root is the block
passed to `synthesize_trials`, or the last block created if there is none.
Blocks written inline, without a variable, are given names such as
`cross_block_1`.

The server's `check` result gives the trials per sequence, plus the
`trials` and `preamble` of each block by name; the Blocks step draws its
timeline from these.

A **rule** is one of:

- `{"cmp": "==" | "!=", "left": term, "right": term}`
- `{"all": [rule, ...]}`, `{"any": [rule, ...]}`, `{"not": rule}`

A **term** is `{"factor": name, "at": 0 | -lag}` (within a trial `at` is `0`)
or `{"level": value}`. A `"transition"` factor looks `lag` trials back (1 when
absent): lag 1 is written as `Transition`, and a larger lag as
`Window(predicate, factors, lag + 1, 1)`.

A derived factor with `"define": "enumerate"` lists, instead of a rule, the
combinations of its inputs' levels where each level applies:
`{"name": "con", "weight": 1, "rule": null, "combos": [["red", "red"], ...]}`.
A combination has one value per input, in `inputs` order; in a transition each
input gives two values, the earlier trial's and then this trial's. The code
form is `(color, word) in {("red", "red"), ...}`, and a level with no
combinations is `False`. Code that mixes the two forms reads as rules.

In the Designer, rules are typed as the Python expression of the lambda, such
as `color == word` or `color in ("red", "blue") and response[0] != response[-1]`.
The text is parsed in the browser into a rule and never run.

A **continuous factor** has `"kind": "continuous"`, no levels, and a built-in
distribution: `{"name": "rt", "kind": "continuous", "levels": [],
"distribution": {"type": "Gaussian", "params": {"mean": 0.5, "sigma": 0.1}}}`
is `ContinuousFactor("rt", distribution=GaussianDistribution(mean=0.5, sigma=0.1))`.
The types are `Uniform` (`low`, `high`), `Gaussian` and `LogNormal` (`mean`,
`sigma`), and `Exponential` (`rate`). It can be in a block's design but not
crossed, constrained or derived from. `CustomDistribution` is not read.

**Constraints** carry a `type` and the fields of that constraint:
`k` (`AtMostKInARow`, `AtLeastKInARow`, `ExactlyKInARow`, `ExactlyK`),
`factor` and `level` (`level: null` means the whole factor), `index` (`Pin`),
`trials` (`MinimumTrials`), `factors` (`LatinSquare`, `CoverAllCombinations`),
and `optional` (`CoverAllCombinations`). `relax: n` on `AtMostKInARow`,
`AtLeastKInARow`, `ExactlyK` or `LatinSquare` writes it as `Relax(constraint, by=n)`;
a design may relax one constraint. Sampling returns the concessions SweetPea
made as `relaxed`.
