# State, not getters

An action that only reads something back is an antipattern:

```python
@app.action
def get_position() -> Position:  # don't
    return stage.position()
```

Whoever calls it gets a value that is already old, has to call again to see it
change, and pays a task for every look. A UI polls it, a workflow assigns it
between its real steps, and two callers never agree on what they saw.

Publish it instead. A **state** is a class whose instances the platform keeps in
front of everyone who watches: the UI shows it live, another app reads it or
reacts to it, and nobody asks.

```python
@app.state
class Stage:
    """Where the stage is, in micrometers."""

    x_um: float = 0.0
    y_um: float = 0.0
    moving: bool = False


@app.startup
def connect_stage() -> Stage:
    return Stage(*driver.position())
```

## Keep it in sync

A published state is only worth watching if it is true. Two things change the
world, and both write the state:

**The action that changed it** takes the state by annotation and writes what it
did. Assigning a field publishes it; nothing else is needed.

```python
@app.action
def move_to(stage: Stage, x_um: float, y_um: float) -> None:
    """Moves the stage and waits until it arrives."""
    stage.moving = True
    driver.move(x_um, y_um)
    stage.x_um, stage.y_um, stage.moving = x_um, y_um, False
```

**Whatever changes it outside arkitekt** -- a joystick, the instrument's own
software, drift -- writes it too. The object your startup hook returned *is* the
published state: keep it, and assign to it from wherever the change is noticed,
on any thread.

```python
@app.startup
def connect_stage() -> Stage:
    stage = Stage(*driver.position())
    driver.on_moved(lambda x, y: (setattr(stage, "x_um", x), setattr(stage, "y_um", y)))
    return stage
```

If the device cannot tell you, ask it in a background hook. An unchanged value
publishes nothing, so asking once a second costs one read, not one message.

```python
@app.background
def follow(stage: Stage) -> None:
    while True:
        stage.x_um, stage.y_um = driver.position()
        koil.sleep(1)
```

A reading that is never twice the same (a position that jitters, a temperature)
would publish every time all the same. Say how far it may drift first:

```python
@app.state
class Stage:
    x_um: Annotated[float, Tolerance(0.05)] = 0.0  # from arkitekt import Tolerance
```

Only the publishing is held back; the state your app reads is always exact. The
distance is measured from the value last published, so a slow drift is seen once it
adds up, and what an action leaves behind is published exactly when it ends.

## A state is a tree

What a state holds is in it once. Storing one part of it somewhere else
(`stage.selected = stage.points[1]`) stores a copy, and an item taken out of a list
is yours again: changing it no longer changes the state.

## What an action returns

What it *made*, never what could be read from state. An acquisition returns the
image; a move returns nothing, because where the stage is now is the state.

| Instead of | Declare |
| --- | --- |
| `get_position()` | `x_um`, `y_um` on a state |
| `is_laser_on()` | `laser_on: bool` on a state |
| `get_exposure()` / `set_exposure()` | `exposure_ms` on a state, and `set_exposure()` writing it |
| `list_objectives()` | `objectives: list[str]` on a state, and `withStateChoices("self.<state>.objectives")` on the parameter that picks one |
| `move_to() -> Position` | `move_to() -> None`, writing the state |

The last row of choices is worth its own line: what an installation *has* (its
objectives, its channels, its pumps) is state too, and a parameter annotated
with `withStateChoices` is a dropdown of it. No enum has to be built for it.

## How long a memory structure lives

An object too big or too fast to upload (a camera frame, a mask) stays in the app's
memory, and others get a reference to it. It lives as long as the workflow it was made
in, and is dropped when that ends. An action started by hand is its own workflow: what it
returned goes when it ends. Using it after that fails, saying that the object is gone.

A state cannot contain one; declaring such a state is refused. An app that has a
"current frame" keeps it in its context and returns it from an action: the frame then
belongs to the workflow that asked for it.

A workflow that makes many drops each when it is done with it:

```python
@app.workflow
def count_all(microscope: Microscope, counter: Counter, task: Task) -> int:
    total = 0
    for _ in range(1000):
        frame = microscope.capture()
        total += counter.count_cells(frame)
        task.collect(frame)
    return total
```

If the app that holds an object is restarted, the object is gone. A workflow that resumes
then still gets the reference its first run recorded, and the next step that uses it raises
`ObjectGone`. Retrying that step cannot help. Make the object again, if a second one will do:

```python
frame = microscope.capture()
try:
    cells = counter.count_cells(frame)
except ObjectGone:
    frame = microscope.capture()
    cells = counter.count_cells(frame)
```

With several copies of an app running, a call goes to the copy that holds the object it is
given. Objects held by different copies cannot go into one call.

So use memory structures for steps you can afford to repeat. What must survive a restart (an
image of a sample that has moved on or bleached) belongs in mikro first: the workflow then
resumes from there.

An app can limit what it holds, in MiB or as a share of its machine's memory:

```python
app = App("microscope", memory_limit="agent.memory_mib * 0.5")
app.memory_structure(np.ndarray)
app.memory_structure(Stack, size=lambda stack: stack.pixels.nbytes)
```

An action whose result does not fit fails with `MemoryFull`, which names the workflow that
holds the most. The action did run, and its result is thrown away: a workflow can
`task.collect` what it no longer needs and call it again, if running it twice will do.

`size` says how many bytes one takes; without it, its `nbytes` is used, and an object that
has neither is not counted.

See `examples/microscope_stage.py` and `examples/embedded_host.py`.
