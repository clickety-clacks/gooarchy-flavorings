# Graphical journey steps

Each `*.py` file here is one step that a desktop journey runs after it has installed this package
from a source archive with `make install`. The journey loads the file from the same archive it
installed, so a step always matches the package revision under test.

A step module defines `run(machine, out, restart_session=None)`:

- `machine` is the journey's virtual machine. The step uses `run(script, session=False,
  check=True)`, `wait(what, condition, seconds)`, `keys(combination)` (real key input through
  QEMU, for example `"meta_l+backspace"`), and `shot(name)` (a screenshot in the output folder).
- `out` is the journey's output folder. A step writes its own JSON receipt there.
- `restart_session`, when the journey provides it, starts a fresh graphical login and returns
  what it observed.

`run` returns the step's observations and raises when the behaviour under test is wrong. The
journey records each step as its own result.

| Step | Checks |
| --- | --- |
| `transparency_toggle.py` | The shipped Super+Backspace binding toggles the focused window's transparency, and a second press restores it. Observations come from the compositor state (rendered opacity and transparency override) plus start, toggled and restored screenshots. The receipt is `Flavorings-transparency.json`. |
