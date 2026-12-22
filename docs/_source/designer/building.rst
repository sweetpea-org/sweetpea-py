.. _designer_building:

Building a Design
=================

A design is built in four steps, chosen in the top bar: factors, blocks,
constraints, then generating trials. :ref:`guide_factorial_design` explains the
ideas behind each step.


1. Factors
----------

.. figure:: /_static/designer/factors.png
   :alt: Three factor cards: color and size with two levels each, and the
         derived factor volume with a yelling level and an otherwise level.

   The *Simple* example: two factors and a derived factor, *volume*.

**+ Factor** adds a factor. Each factor is a table with one row per level; **+
Level** adds a row, and you click a name to rename it. The weight is how often a
level appears compared with the other levels. **×** removes a level or a factor,
and **▾** hides a factor's levels.

**+ Derived factor** adds a factor whose level follows from other factors, such
as whether a trial is congruent.

- **Based on** lists the factors it depends on.
- **Compare values: Within the same trial (lag = 0)** looks at one trial.
  **Across trials** also looks back: **Lag = 1** is the previous trial, as for
  repeat and switch trials, and **Lag = 2** is two trials back.
- **Define levels by** chooses how each level is decided: **Enumeration** or
  **Expression**. Switching converts the levels from one way to the other.

With **Enumeration**, a table lists every combination of the inputs' levels, and
you choose the level for each. A combination set to *None* never occurs.
Enumeration is offered when there are at most 64 combinations.

With **Expression**, a level set to **When** applies if its condition holds, and
one set to **Otherwise** applies when no other level does. A factor can have one *Otherwise* level.
A condition is written in Python, the same as in the code pane. Suggestions
appear as you type; press Enter to apply it.

- ``color == word``, ``color != "red"``: compare a factor with another factor
  or with a level. Levels go in quotes.
- ``color in ("red", "blue")``: color has one of these levels.
- Across trials, ``response[0]`` is this trial and ``response[-1]`` the trial
  *lag* trials back (``response[-2]`` for lag 2). ``response[0] == response[-1]``
  is a repeat.
- Combine conditions with ``and``, ``or`` and ``not``.

Renaming a factor or a level updates every place that uses it.

**+ Continuous factor** adds a factor that takes a number on every trial,
such as a fixation time. **Drawn from** chooses the distribution: *Uniform*
(between *low* and *high*), *Gaussian (normal)* or *Log-normal* (*mean* and
*sigma*), or *Exponential* (*rate*). A continuous factor can be in a block's
design, but it can't be crossed, constrained, or used by a derived factor. The
Generate step shows its values to three decimals; the CSV has them in full.

A factor only appears in trials if a block includes it. New factors join the
first block; a factor in no block is marked *Not in any block*.


2. Blocks
---------

.. figure:: /_static/designer/blocks.png
   :alt: The Blocks step: a timeline of 16 trials, then a Merge box containing
         the session block, whose Design and Crossing rows have session ticked.

   The Blocks step: the trial timeline, and the first blocks of a design.

A block crosses factors so that every combination of their levels appears. Each
block's box has:

- **Design**: the factors that get a level on every trial.
- **Crossing**: the factors whose combinations are balanced. **+ Crossing**
  adds a second crossing over the same trials.
- **Every combination must appear**: turn this off when constraints rule out
  some combinations.
- **Advanced**: rarely needed settings for crossings of different sizes.
- **Constraints**: rules that apply within each run of the block.

**Arrange…**, at the top of each box, combines blocks:

Nest inside a new outer block
   Adds an outer block. Each of its combinations is held for a full run of the
   inner block, for example two sessions that each run every Stroop trial.
   Choose the outer block's factor under its **Crossing**.

Merge with other blocks
   Runs blocks over the same trials, each balanced on its own. **+ Block** adds a
   block to the Merge; **×** removes one.

Repeat
   Runs the block several times in a row; **Repeats [n] times** sets how many.

Remove this Nest / Merge / Repeat
   Removes the arrangement and keeps the blocks inside it.

A Nest, Merge or Repeat has its own constraints, which apply across everything
inside it. Where you put a constraint decides where it applies. In a nested
design, *at most 2 incongruent in a row* on the Repeat holds within each
session; on the Nest it also holds across the change from one session to the
next.


3. Constraints
--------------

The Constraints step lists each block with its constraints. **+ Constraint…**
adds one.

At most K in a row
   A level, or any level of a factor, never repeats more than K trials in a row.

At least K in a row
   Whenever the level appears, it runs for at least K trials.

Exactly K in a row
   Whenever the level appears, it runs for exactly K trials.

Exactly K times
   The level appears exactly K times in each sequence.

Exclude a level
   The level never appears.

Pin a trial
   The trial at a position always has this level. 0 is the first trial, -1 the
   last.

Minimum trials
   Each sequence has at least this many trials. On a Repeat, the **Repeats [n]
   times** box sets the number of runs; a *Minimum trials* added there as well
   can make the Repeat run more times.

Cover all combinations
   Every combination of these factors' levels appears, and the sequence is
   sized to fit.

Latin square
   With N levels, every N trials include every level of each factor, and each
   run of N trials takes a different combination.

Sequential
   The factor's levels appear in their listed order, starting over after the
   last.

**Allow loosening by** appears on *At most K in a row*, *At least K in a row*,
*Exactly K times* and *Latin square*. If the design has no solution, SweetPea
may loosen that constraint by up to this many steps: K rises for *At most*,
drops for *At least*, and changes to fit for *Exactly K times* when *Cover all
combinations* sizes the block; for a Latin square, that many participants may
leave the pattern. 0 keeps the constraint as written. A design can loosen one
constraint. Except for *Exactly K times*, loosening only happens with the
**IterateGen** sampler, since the others can't tell that a design has no
solution.

A Nest's or Repeat's menu leaves out *Exactly K times*, *Exclude a level* and
*Latin square*. Across everything inside, these either have no solution or are
already decided by the blocks inside.

*Cover all combinations* on a Nest or Repeat covers its combinations across all
runs together. For example, a block that crosses color × word and color × task
can be repeated with *Cover all combinations* of color, word and task: each run
balances its own pairs, and the two runs together hold every color, word and
task combination once.

See :ref:`constraints` for full definitions.


4. Generate
-----------

.. figure:: /_static/designer/generate.png
   :alt: The Generate step with 2 sequences, the CMSGen sampler, and a table of
         trials with color, word, congruency, session and response_hand columns.

   Two generated sequences of the *Stroop sessions* design.

Choose how many **Sequences** to make and a **Sampler**, then press
**Generate**. Each sequence appears as a table of trials. **Download CSV** saves
all sequences in one file, with a sequence and a trial number on each row.

If SweetPea loosened a constraint, a note above the sequences says which one
and by how much.

If no sequence fits the design, the Designer reports that the solver found no
answer (UNSAT). Loosen or remove a constraint and try again. **Solver report**
shows SweetPea's own output.


.. _designer_errors:

When something is wrong
-----------------------

The Designer checks the design after every change:

- Boxes refuse impossible values, such as a name already in use or a K below 1.
- Mistakes in the design, such as a factor with no levels, show as a message at
  the top of the Designer pane, and *Design has a problem* appears in the top
  bar. The message names what is wrong and how to fix it. **Generate** stays
  off until it is fixed.
- Code the Designer cannot read is reported with its line number. See
  :ref:`designer_code`.

Only a design with no solution waits for **Generate**, because only the solver
can find that out.
