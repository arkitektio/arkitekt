"""Shared Typer option definitions.

Connection options: `run dev|prod`, `call remote` and `login` take the same fakts
options (`--force` is the agent's, so only a run has it). They describe how a run connects, so they go to the runner
(:func:`arkitekt.connect` / :func:`arkitekt.arun`), never onto the App: the App is
the user's declaration and the command line does not rewrite it.

Defining each once as an `Annotated` alias keeps flags, help, envvars and types
identical across commands; each command still supplies its own default at the call
site (e.g. `url: UrlOption = DEFAULT_ARKITEKT_URL`).
"""

from enum import Enum
from pathlib import Path
from typing import Annotated

import typer

#: The panels `--help` groups the connection options into: where, as whom, with
#: which saved session, and how the agent registers.
SERVER_PANEL = "Server"
LOGIN_PANEL = "Login"
SESSION_PANEL = "Session"
AGENT_PANEL = "Agent"
LOGGING_PANEL = "Logging"


class LogLevel(str, Enum):
    """The logging levels accepted by the run commands."""

    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


#: The fakts endpoint URL. Callers default this to ``DEFAULT_ARKITEKT_URL``.
UrlOption = Annotated[
    str,
    typer.Option(
        "--url",
        "-u",
        help="The Arkitekt server to connect to",
        envvar="FAKTS_URL",
        rich_help_panel=SERVER_PANEL,
    ),
]

#: A pre-issued fakts credential, as ``client_id:refresh_token``.
#: Callers default this to ``None``.
TokenOption = Annotated[
    str | None,
    typer.Option(
        "--token",
        "-t",
        help=(
            "A previously issued credential, as 'client_id:refresh_token'. "
            "Both halves are required: the token endpoint authenticates the "
            "client before it validates the refresh token. To provision a new "
            "app instead, use --mandate-key."
        ),
        envvar="FAKTS_TOKEN",
        rich_help_panel=LOGIN_PANEL,
    ),
]

#: A mandate key used to authenticate. Callers default this to ``None``.
MandateKeyOption = Annotated[
    str | None,
    typer.Option(
        "--mandate-key",
        "-r",
        help="A mandate key: logs this app in without a browser, as whoever issued it",
        envvar="FAKTS_MANDATE_KEY",
        rich_help_panel=LOGIN_PANEL,
    ),
]

#: Force registration, taking over an existing connection. Callers default to ``False``.
ForceOption = Annotated[
    bool,
    typer.Option(
        "--force",
        help="Take over when another instance of this app is already connected (it is disconnected)",
        envvar="ARKITEKT_FORCE",
        rich_help_panel=AGENT_PANEL,
    ),
]

#: ``run dev``'s ``--force``: on by default, the newest dev process is the one wanted.
DevForceOption = Annotated[
    bool,
    typer.Option(
        "--force/--no-force",
        help="Take over when another instance of this app is already connected, e.g. one "
        "left behind by Ctrl+C (on by default in dev)",
        envvar="ARKITEKT_FORCE",
        rich_help_panel=AGENT_PANEL,
    ),
]

#: Run without an interactive UI. Callers default this to ``False``.
HeadlessOption = Annotated[
    bool,
    typer.Option(
        "--headless",
        help="Print the login link instead of opening a browser (the login itself is the same)",
        envvar="ARKITEKT_HEADLESS",
        rich_help_panel=LOGIN_PANEL,
    ),
]

#: Always show the login link as a QR code. Callers default this to ``False``.
QrOption = Annotated[
    bool,
    typer.Option(
        "--qr",
        help="Always show the login link as a QR code, also when the browser opened or the server is local "
        "(only when a login happens: a saved session needs none)",
        rich_help_panel=LOGIN_PANEL,
    ),
]

#: The logging level. Callers default this to ``LogLevel.ERROR``.
LogLevelOption = Annotated[
    LogLevel,
    typer.Option(
        "--log-level",
        "-l",
        help="The logging level to use",
        envvar="ARKITEKT_LOG_LEVEL",
        rich_help_panel=LOGGING_PANEL,
    ),
]

#: Neither read nor write the fakts cache. Callers default this to ``False``.
SkipCacheOption = Annotated[
    bool,
    typer.Option(
        "--skip-cache",
        help="Ignore the saved session and save none: log in, for this run only",
        envvar="ARKITEKT_SKIP_CACHE",
        rich_help_panel=SESSION_PANEL,
    ),
]

#: Log in again even when a session is cached, and cache the new one.
ReauthOption = Annotated[
    bool,
    typer.Option(
        "--reauth",
        help=(
            "Log in again and replace the saved session: for a wrong user or "
            "organization. `arkitekt logout` forgets it instead."
        ),
        envvar="ARKITEKT_REAUTH",
        rich_help_panel=SESSION_PANEL,
    ),
]

#: The app that controls this process's lifecycle. Callers default this to ``None``
#: (not passed: the runner looks at ``$ARKITEKT_SUPERVISOR``).
SupervisorOption = Annotated[
    str | None,
    typer.Option(
        "--supervisor",
        help=(
            "The app that controls this process's lifecycle (e.g. plugin_engine), "
            "stated by the agent on registration. Default: $ARKITEKT_SUPERVISOR."
        ),
        rich_help_panel=AGENT_PANEL,
    ),
]

#: This device's identity. Callers default this to ``None`` (not passed: the runner
#: looks at ``$ARKITEKT_DEVICE_ID``, then the machine's id).
DeviceIdOption = Annotated[
    str | None,
    typer.Option(
        "--device-id",
        help="This device's identity. Default: $ARKITEKT_DEVICE_ID, then the machine's id.",
        rich_help_panel=SESSION_PANEL,
    ),
]

#: Reach every service over the mesh, and over nothing else.
ForceMeshOption = Annotated[
    bool,
    typer.Option(
        "--force-mesh",
        help=(
            "Reach every service over the deployment's mesh and nothing else: "
            "addresses that are not on it are not tried. Same as ARKITEKT_MESH=force."
        ),
        rich_help_panel=SESSION_PANEL,
    ),
]

#: Reaches of a service's addresses to try before the hub owner's ranking.
PreferReachOption = Annotated[
    list[str] | None,
    typer.Option(
        "--prefer-reach",
        help=(
            "Try a service's addresses of this reach first (loopback, internal, lan, mesh, "
            "public; repeatable, in order); the hub owner's ranking decides within each. "
            "Default: $FAKTS_ALIAS_PREFER_REACH."
        ),
        rich_help_panel=SESSION_PANEL,
    ),
]

#: Reaches of a service's addresses never to use.
ExcludeReachOption = Annotated[
    list[str] | None,
    typer.Option(
        "--exclude-reach",
        help=(
            "Never use a service's addresses of this reach (loopback, internal, lan, mesh, "
            "public; repeatable). Default: $FAKTS_ALIAS_EXCLUDE_REACH."
        ),
        rich_help_panel=SESSION_PANEL,
    ),
]

#: The app context, as ``module:attr``: an instance of the class the App declared
#: (``App(..., app_context=Config)``), or a zero-argument factory of one.
ContextOption = Annotated[
    str | None,
    typer.Option(
        "--context",
        help=(
            "The app context, as module:attr -- an instance of the class the App "
            "declared with app_context=, or a zero-argument callable returning one."
        ),
    ),
]

#: A YAML or JSON file holding the app context, validated by the declared class.
ContextFileOption = Annotated[
    Path | None,
    typer.Option(
        "--context-file",
        help=(
            "A YAML or JSON file holding the app context; validated by the class "
            "the App declared with app_context=, which must be a pydantic model."
        ),
        exists=True,
        dir_okay=False,
        readable=True,
    ),
]

#: Print the result as JSON. Callers default this to ``False``.
JsonOption = Annotated[
    bool,
    typer.Option(
        "--json",
        help="Print the result as JSON on stdout; what is said along the way, and what "
        "the app prints, goes to stderr",
    ),
]

#: Print JSON between markers, for a program to read out of noisy output.
MachineReadableOption = Annotated[
    bool,
    typer.Option(
        "--machine-readable",
        help="Print the JSON between --START_<KIND>-- and --END_<KIND>-- markers, "
        "for a program to read out of output that may hold other prints",
    ),
]
