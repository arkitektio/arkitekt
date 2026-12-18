"""The failures of a run a user can do something about, each as one line.

A run that fails in one of these ways needs no traceback: it needs to be told
what happened and what to do next. Anything else is a bug and keeps its traceback.
"""

from collections.abc import Callable

from rich.console import Console
from rich.markup import escape

from arkitekt.app.terminal import fail
from arkitekt.cli.ui import command_hint

#: What to say for each, and what to do about it. Matched by class name, over
#: the exception's whole ancestry: the agent's classes are rekuest's, which is an
#: optional extra, and fakts' are deep in its grants.
#: A hint is said as it is, or made when it is said: one that names a command
#: depends on the project it is about.
Hint = str | Callable[[str | None], str] | None

_KNOWN: dict[str, tuple[str, Hint]] = {
    "AgentIsAlreadyBusy": (
        "Another instance of this app is already connected",
        "pass --force to take over",
    ),
    "AgentWasKicked": ("Another instance of this app took over its connection", None),
    "AgentWasBlocked": ("The server blocked this app's agent", None),
    "UserDeniedError": ("The login was declined", None),
    "DeviceCodeExpiredError": ("The login was not approved in time", "run it again"),
    "DeviceCodeTimeoutError": ("The login was not approved in time", "run it again"),
    "NeedsReauthenticationError": (
        "The session is no longer valid",
        lambda work_dir: (
            f"log in again with `{command_hint('login --reauth', work_dir)}`"
        ),
    ),
    "DiscoveryError": ("Could not reach the server", "check --url"),
    "StatefulNeedsAgent": (
        "This action is stateful: it runs on a named agent, not on whichever one provides it",
        "pass --agent with the id of the agent to run it on",
    ),
}


def _server_refusal(error: BaseException) -> str | None:
    """The reason the server gave for refusing a login, if ``error`` came from one.

    fakts raises its refusal from the server's OAuth error response, which
    carries the server's own words: what to fix is in them ("This mandate does
    not authorize the scope(s) …"), and the one line must not hide them.
    """
    seen: set[int] = set()
    cause: BaseException | None = error
    while cause is not None and id(cause) not in seen:
        seen.add(id(cause))
        if type(cause).__name__ == "OAuth2ErrorResponse":
            description = getattr(cause, "description", None)
            return description.rstrip(".") if description else None
        cause = cause.__cause__ or cause.__context__
    return None


def _raised_by_mandate_key(error: BaseException) -> bool:
    """Whether ``error`` was raised logging in with a mandate key.

    A refused key is not fixed by logging in again: whoever holds the key
    needs a new one, or the key's mandate approved for what the app asks now.
    """
    tb = error.__traceback__
    while tb is not None:
        if tb.tb_frame.f_globals.get("__name__", "").endswith(".mandate_key"):
            return True
        tb = tb.tb_next
    return False


def explain(
    error: BaseException, work_dir: str | None = None
) -> tuple[str, str | None] | None:
    """What to say about ``error``, and the hint to give, if it is a known failure."""
    names = [cls.__name__ for cls in type(error).__mro__]
    if "NeedsReauthenticationError" in names and _raised_by_mandate_key(error):
        reason = _server_refusal(error)
        return (
            f"The server refused the mandate key: {reason}"
            if reason
            else "The server refused the mandate key",
            (
                "it was revoked, or the app now asks for more than it was approved for: "
                "the key needs a new approval"
            ),
        )
    if "NeedsReauthenticationError" in names and (reason := _server_refusal(error)):
        message, hint = _KNOWN["NeedsReauthenticationError"]
        return (
            f"{message}: {reason}",
            hint(work_dir) if callable(hint) else hint,
        )
    if "RuntimeNotInstalledError" in names:
        # It already says what to install.
        return (str(error), None)
    if "DefiniteConnectionFail" in names:
        # One class for every way the transport gives up; the message says which.
        text = str(error).lower()
        if "kicked" in text:
            return ("Another instance of this app took over its connection", None)
        if "retries" in text or "flapping" in text:
            return ("Lost the connection to the server and could not get it back", None)
        return None
    for name in names:
        if name in _KNOWN:
            message, hint = _KNOWN[name]
            # A hint that names a command is made now: how it is started depends on the project.
            return (message, hint(work_dir) if callable(hint) else hint)
    return None


def report_failure(
    console: Console, error: BaseException, work_dir: str | None = None
) -> bool:
    """Print the line for ``error`` if it is a known failure. Returns whether it was."""
    known = explain(error, work_dir)
    if known is None:
        return False
    message, hint = known
    fail(console, escape(message), hint)
    return True


__all__ = ["explain", "report_failure"]
