"""What `arkitekt run dev` reloads when code changes, and what it runs then.

A change is loaded beside the app that is running and checked before it replaces
it: the project's modules are imported anew (so a change in a helper reaches the
module that imported it), the App they declare is validated, and only then is
the old run stopped. A save that does not load changes nothing.
"""

import asyncio
import io
import signal
import sys
from collections.abc import AsyncIterator, Callable, Iterator
from pathlib import Path
from typing import Never

import pytest
from arkitekt_spec.declare.agents.connection import TaskEvent, TaskEventKind
from rich.console import Console

from arkitekt.cli.commands.app.run import dev as dev_module
from arkitekt.cli.commands.app.run.dev import (
    Candidate,
    _start,
    concerns,
    development_modules,
    development_roots,
    load_candidate,
    project_modules,
    run_dev,
)
from arkitekt.cli.running import TaskReporter
from arkitekt.cli.target import Target, parse_target

from ..fakes import RecordedRun, recording_connect

#: What watchfiles' ``awatch`` yields: the changes of a burst, as (change, path).
Changes = set[tuple[int, str]]


def _declare(path: Path, identifier: str, helper: str = "") -> None:
    path.write_text(
        "from arkitekt import App\n"
        + (f"import {helper}\n" if helper else "")
        + f"app = App({identifier!r})\n\n"
        "@app.action\n"
        "def f(x: int) -> int:\n"
        + (f"    return x + {helper}.OFFSET\n" if helper else "    return x\n")
    )


@pytest.fixture()
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """A work dir on the path, whose modules are forgotten again afterwards."""
    monkeypatch.syspath_prepend(str(tmp_path))
    before = set(sys.modules)
    yield tmp_path
    for name in set(sys.modules) - before:
        if str(tmp_path) in (getattr(sys.modules[name], "__file__", None) or ""):
            del sys.modules[name]


def test_a_reload_runs_the_new_app_with_the_same_connection_flags(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The App is looked up again after a reload; the flags go to the runner each time."""
    runs = []
    monkeypatch.setattr("arkitekt.runtime.connect", recording_connect(runs))
    entry = project / "devreloaded.py"
    _declare(entry, "before")
    target = parse_target("devreloaded", str(project))
    console = Console(file=io.StringIO())

    async def scenario() -> None:
        await _start(console, load_candidate(target, []), {"url": "http://x"})
        # A different length, so the bytecode cache cannot mistake it for the old file.
        _declare(entry, "after the change")
        await _start(
            console,
            load_candidate(target, project_modules(str(project))),
            {"url": "http://x"},
        )

    asyncio.run(scenario())

    assert [app.identifier for app, _ in runs] == ["before", "after the change"]
    assert runs[0][0] is not runs[1][0]
    assert all(options == {"url": "http://x"} for _, options in runs)


def test_a_change_in_a_helper_reaches_the_app_that_imports_it(project: Path) -> None:
    (project / "devhelper.py").write_text("OFFSET = 1\n")
    _declare(project / "devwithhelper.py", "helped", helper="devhelper")
    target = parse_target("devwithhelper", str(project))

    first = load_candidate(target, [])
    assert first.module.f(1) == 2
    assert {"devhelper", "devwithhelper"} <= set(project_modules(str(project)))

    (project / "devhelper.py").write_text("OFFSET = 100  # changed\n")
    second = load_candidate(target, project_modules(str(project)))

    assert second.module.f(1) == 101
    assert first.module.f(1) == 2, "the code that was running keeps the modules it had"


@pytest.mark.parametrize(
    ("broken", "said"),
    [
        ("from arkitekt import App\napp = App('x'\n", "never closed"),
        (
            "from arkitekt import App\napp = App('x')\n@app.action\ndef f(x) -> int:\n    return 1\n",
            "type hint",
        ),
        ("import nothing_of_that_name\n", "nothing_of_that_name"),
        ("x = 1\n", "App"),
    ],
)
def test_a_change_that_does_not_load_leaves_everything_as_it_was(
    project: Path, broken: str, said: str
) -> None:
    entry = project / "devbroken.py"
    _declare(entry, "working")
    target = parse_target("devbroken", str(project))
    working = load_candidate(target, [])

    entry.write_text(broken)
    with pytest.raises(Exception, match=said):
        load_candidate(target, project_modules(str(project)))

    assert sys.modules["devbroken"] is working.module


def test_the_project_is_what_lives_in_the_folder_outside_an_environment(
    project: Path,
) -> None:
    (project / ".venv" / "lib").mkdir(parents=True)
    (project / ".venv" / "lib" / "devvendored.py").write_text("X = 1\n")
    (project / "devmine.py").write_text("X = 1\n")
    sys.path.insert(0, str(project / ".venv" / "lib"))
    try:
        import devmine  # noqa: F401  # pyright: ignore[reportMissingImports] -- written above
        import devvendored  # noqa: F401  # pyright: ignore[reportMissingImports] -- written above

        mine = project_modules(str(project))
    finally:
        sys.path.remove(str(project / ".venv" / "lib"))
        sys.modules.pop("devvendored", None)

    assert "devmine" in mine
    assert "devvendored" not in mine
    assert "pytest" not in mine


def test_deep_follows_packages_that_live_outside_the_project_and_any_environment(
    project: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    elsewhere = tmp_path_factory.mktemp("checkout")
    (elsewhere / "devlinked").mkdir()
    (elsewhere / "devlinked" / "__init__.py").write_text("X = 1\n")
    sys.path.insert(0, str(elsewhere))
    baseline = frozenset(sys.modules)
    try:
        import devlinked  # noqa: F401  # pyright: ignore[reportMissingImports] -- written above

        roots = development_roots(str(project), baseline)
        modules = development_modules(str(project), baseline)
    finally:
        sys.path.remove(str(elsewhere))
        sys.modules.pop("devlinked", None)

    assert roots == [str(elsewhere / "devlinked")]
    assert modules == ["devlinked"]


def test_what_was_loaded_before_the_app_is_never_reloaded(project: Path) -> None:
    """The SDK the CLI runs on may live in the folder, or be a checkout: it is not the app's."""
    (project / "devsdk.py").write_text("X = 1\n")
    import devsdk  # noqa: F401  # pyright: ignore[reportMissingImports] -- written above

    baseline = frozenset(sys.modules)
    (project / "devappmodule.py").write_text("X = 1\n")
    import devappmodule  # noqa: F401  # pyright: ignore[reportMissingImports] -- written above

    assert project_modules(str(project), baseline) == ["devappmodule"]
    # arkitekt itself is a checkout outside any environment here, and stays put.
    assert "arkitekt" not in development_modules(str(project), baseline)


def test_only_a_change_to_what_the_app_is_made_of_concerns_it(project: Path) -> None:
    made_of = {str(project / "app.py"), str(project / "helper.py")}

    assert concerns({(1, str(project / "helper.py"))}, made_of)
    assert not concerns({(1, str(project / "another_script.py"))}, made_of)
    # An app that did not load is made of nothing known: any change may be the fix.
    assert concerns({(1, str(project / "another_script.py"))}, None)


def _watching(
    *bursts: Callable[[], object], changed: list[Path]
) -> Callable[..., AsyncIterator[Changes]]:
    """A stand-in for watchfiles' ``awatch``: runs each burst's ``before``, then yields a
    change to each of the ``changed`` files."""

    async def awatch(*roots: str | Path, **options: object) -> AsyncIterator[Changes]:
        for before in bursts:
            await asyncio.sleep(0.01)  # the run that was started gets to run
            before()
            yield {(1, str(path)) for path in changed}

    return awatch


def test_a_broken_save_keeps_the_last_working_version_running(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runs = []
    stopped = []

    async def forever(run: RecordedRun) -> None:
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            stopped.append(run.app.identifier)
            raise

    monkeypatch.setattr(
        "arkitekt.runtime.connect", recording_connect(runs, during=forever)
    )
    entry = project / "devkept.py"
    _declare(entry, "first")
    target = parse_target("devkept", str(project))
    out = io.StringIO()

    def break_it() -> None:
        assert [app.identifier for app, _ in runs] == ["first"]
        entry.write_text("from arkitekt import App\napp = App('second'\n")

    def fix_it() -> None:
        # The broken save neither stopped the first run nor started another.
        assert [app.identifier for app, _ in runs] == ["first"]
        assert stopped == []
        _declare(entry, "third, fixed")

    monkeypatch.setattr(
        dev_module, "awatch", _watching(break_it, fix_it, changed=[entry])
    )

    async def scenario() -> None:
        await run_dev(Console(file=out, width=200), target, str(project))
        await asyncio.sleep(0.01)
        for task in asyncio.all_tasks() - {asyncio.current_task()}:
            task.cancel()

    asyncio.run(scenario())

    assert [app.identifier for app, _ in runs] == ["first", "third, fixed"]
    assert stopped[0] == "first"
    said = out.getvalue()
    assert "SyntaxError" in said
    assert "still running the last working version" in said
    assert "Traceback" not in said


def test_ctrl_c_stops_the_app_before_the_dev_run_ends(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The dev loop stops its app itself, and says so: nothing is left to the closing loop."""
    events = []

    async def forever(run: RecordedRun) -> None:
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            events.append("app stopped")
            raise

    async def awatch(*roots: str | Path, **options: object) -> AsyncIterator[Changes]:
        await asyncio.sleep(0.01)  # the run that was started gets to run
        signal.raise_signal(signal.SIGINT)
        await asyncio.Event().wait()
        yield set()

    monkeypatch.setattr(
        "arkitekt.runtime.connect", recording_connect([], during=forever)
    )
    monkeypatch.setattr(dev_module, "awatch", awatch)
    _declare(project / "devstopped.py", "stopped")
    target = parse_target("devstopped", str(project))
    out = io.StringIO()

    async def scenario() -> None:
        try:
            await run_dev(Console(file=out, width=200), target, str(project))
        finally:
            events.append("dev run ended")

    with pytest.raises(KeyboardInterrupt):
        asyncio.run(scenario())

    assert events == ["app stopped", "dev run ended"]
    assert "Ctrl+C again to force" in out.getvalue()


def test_an_app_that_never_loaded_starts_once_it_does(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runs = []
    monkeypatch.setattr("arkitekt.runtime.connect", recording_connect(runs))
    entry = project / "devlate.py"
    entry.write_text("this is not python\n")
    target = parse_target("devlate", str(project))
    out = io.StringIO()
    monkeypatch.setattr(
        dev_module,
        "awatch",
        _watching(lambda: _declare(entry, "at last"), changed=[entry]),
    )

    async def scenario() -> None:
        await run_dev(Console(file=out, width=200), target, str(project))
        await asyncio.sleep(0.01)

    asyncio.run(scenario())

    assert [app.identifier for app, _ in runs] == ["at last"]
    assert "The app does not load" in out.getvalue()


def test_the_dev_run_reports_its_tasks_and_a_plain_run_does_not(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = []

    async def note(run: RecordedRun) -> None:
        seen.append(run.task_listener)

    monkeypatch.setattr("arkitekt.runtime.connect", recording_connect([], during=note))
    _declare(project / "devtasks.py", "tasks")
    target = parse_target("devtasks", str(project))
    console = Console(file=io.StringIO())

    async def scenario() -> None:
        from arkitekt.cli.running import arun_app

        candidate = load_candidate(target, [])
        await _start(console, candidate, {})
        await arun_app(console, candidate.app, {})

    asyncio.run(scenario())

    assert isinstance(seen[0], TaskReporter)
    assert seen[1] is None


def test_a_task_is_one_line_when_it_arrives_and_one_when_it_ends() -> None:
    out = io.StringIO()
    reporter = TaskReporter(Console(file=out, width=200))

    async def scenario() -> None:
        await reporter(
            TaskEvent(
                "t1", "add", TaskEventKind.ASSIGNED, arguments={"a": 1, "b": "x" * 80}
            )
        )
        await reporter(TaskEvent("t1", "add", TaskEventKind.PROGRESS, progress=50))
        await reporter(TaskEvent("t1", "add", TaskEventKind.DONE))
        await reporter(TaskEvent("t2", "boom", TaskEventKind.ASSIGNED))
        await reporter(
            TaskEvent("t2", "boom", TaskEventKind.FAILED, error="nope [really]")
        )

    asyncio.run(scenario())

    lines = out.getvalue().splitlines()
    assert len(lines) == 4
    assert "add" in lines[0] and "a=1" in lines[0] and "…" in lines[0]
    assert "add" in lines[1] and "ms" in lines[1]
    assert "boom failed" in lines[3] and "nope [really]" in lines[3]


def test_a_failure_the_user_can_act_on_is_one_line_in_the_dev_loop(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    errors = pytest.importorskip("rekuest.agents.transport.errors")

    async def busy(run: RecordedRun) -> Never:
        raise errors.AgentIsAlreadyBusy("busy")

    monkeypatch.setattr("arkitekt.runtime.connect", recording_connect([], during=busy))
    _declare(project / "devbusy.py", "busy-app")
    target = parse_target("devbusy", str(project))
    out = io.StringIO()
    console = Console(file=out, width=200)

    async def scenario() -> None:
        run = _start(console, load_candidate(target, []), {})
        await asyncio.wait([run])
        await asyncio.sleep(0)  # the done-callback reports

    asyncio.run(scenario())

    assert "Another instance of this app is already connected" in out.getvalue()
    assert "--force" in out.getvalue()
    assert "Traceback" not in out.getvalue()


def test_a_candidate_is_the_module_its_app_and_its_context(project: Path) -> None:
    _declare(project / "devcandidate.py", "candidate")
    candidate = load_candidate(parse_target("devcandidate", str(project)), [])

    assert isinstance(candidate, Candidate)
    assert candidate.app.identifier == "candidate"
    assert candidate.context is None


def test_dev_hands_the_explicit_flags_to_the_loop(
    app_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from typer.testing import CliRunner

    from arkitekt.cli.main import cli_app

    seen = {}

    async def fake_run_dev(
        console: Console,
        target: Target,
        work_dir: str,
        options: dict[str, object] | None = None,
        deep: bool = False,
        context: str | None = None,
        context_file: Path | None = None,
    ) -> None:
        seen.update(
            target=target,
            work_dir=work_dir,
            options=options,
            deep=deep,
            context=context,
        )

    monkeypatch.setattr(dev_module, "run_dev", fake_run_dev)

    result = CliRunner().invoke(
        cli_app,
        [
            "--work-dir",
            str(app_dir),
            "run",
            "dev",
            "app.py",
            "--url",
            "http://u",
            "--reauth",
            "-l",
            "INFO",
        ],
    )

    assert result.exit_code == 0, result.output
    assert seen["target"].module == "app"
    assert seen["work_dir"] == str(app_dir)
    assert seen["options"] == {"force": True, "url": "http://u", "reauth": True}
    assert seen["context"] is None


def test_dev_force_mesh_reaches_the_runner_as_the_mesh_it_stands_for(
    app_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """--force-mesh is no connection keyword of its own: the runner gets the
    mesh configuration it means -- a node of our own, or the proxy the
    environment names -- with nothing else to fall back to."""
    from fakts.mesh import MeshOptions, MeshProxy
    from typer.testing import CliRunner

    from arkitekt.cli.main import cli_app

    seen = {}

    async def fake_run_dev(
        console: Console,
        target: Target,
        work_dir: str,
        options: dict[str, object] | None = None,
        **kwargs: object,
    ) -> None:
        seen.update(options=options)

    monkeypatch.setattr(dev_module, "run_dev", fake_run_dev)
    monkeypatch.delenv("ARKITEKT_MESH_PROXY", raising=False)

    def run_dev(*flags: str) -> dict[str, object]:
        result = CliRunner().invoke(
            cli_app, ["--work-dir", str(app_dir), "run", "dev", "app.py", *flags]
        )
        assert result.exit_code == 0, result.output
        return seen["options"]

    assert run_dev() == {"force": True}, "unpassed, the mesh is the runtime's to decide"
    assert run_dev("--no-force") == {"force": False}
    assert run_dev("--force-mesh") == {"force": True, "mesh": MeshOptions(force=True)}
    monkeypatch.setenv("ARKITEKT_MESH_PROXY", "http://localhost:1055")
    assert run_dev("--force-mesh") == {
        "force": True,
        "mesh": MeshProxy(url="http://localhost:1055", force=True),
    }


@pytest.mark.parametrize("flag", ["--version", "-v"])
def test_the_run_commands_no_longer_override_the_version(
    app_dir: Path, flag: str
) -> None:
    from typer.testing import CliRunner

    from arkitekt.cli.main import cli_app

    for command in ("dev", "prod"):
        result = CliRunner().invoke(
            cli_app, ["--work-dir", str(app_dir), "run", command, flag, "9.9.9"]
        )
        assert result.exit_code != 0
        assert "No such option" in result.output


def test_a_save_to_a_file_the_app_does_not_import_restarts_nothing(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runs = []

    async def forever(run: RecordedRun) -> None:
        await asyncio.Event().wait()

    monkeypatch.setattr(
        "arkitekt.runtime.connect", recording_connect(runs, during=forever)
    )
    _declare(project / "devfocused.py", "focused")
    other = project / "devunrelated.py"
    other.write_text("X = 1\n")
    target = parse_target("devfocused", str(project))
    out = io.StringIO()
    monkeypatch.setattr(
        dev_module,
        "awatch",
        _watching(lambda: other.write_text("X = 2\n"), changed=[other]),
    )

    async def scenario() -> None:
        await run_dev(Console(file=out, width=200), target, str(project))
        await asyncio.sleep(0.01)
        for task in asyncio.all_tasks() - {asyncio.current_task()}:
            task.cancel()

    asyncio.run(scenario())

    assert [app.identifier for app, _ in runs] == ["focused"]
    assert "devunrelated" not in out.getvalue()


def test_a_save_to_a_bsx_file_the_app_reads_reloads_it(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runs = []

    async def forever(run: RecordedRun) -> None:
        await asyncio.Event().wait()

    monkeypatch.setattr(
        "arkitekt.runtime.connect", recording_connect(runs, during=forever)
    )
    panel = project / "panel.bsx"
    panel.write_text('<Blok kind="agent" context="panel"><Text text="one" /></Blok>')
    (project / "devbsx.py").write_text(
        "from pathlib import Path\n"
        "from arkitekt import App\n"
        "app = App('bsx')\n"
        f"app.blok('panel', Path({str(panel)!r}))\n"
    )
    target = parse_target("devbsx", str(project))
    monkeypatch.setattr(
        dev_module,
        "awatch",
        _watching(
            lambda: panel.write_text(
                '<Blok kind="agent" context="panel"><Text text="two" /></Blok>'
            ),
            changed=[panel],
        ),
    )

    async def scenario() -> None:
        await run_dev(Console(file=io.StringIO(), width=200), target, str(project))
        await asyncio.sleep(0.01)
        for task in asyncio.all_tasks() - {asyncio.current_task()}:
            task.cancel()

    asyncio.run(scenario())

    assert [app.identifier for app, _ in runs] == ["bsx", "bsx"]
