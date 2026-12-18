"""The failures of a run a user can do something about, each as one line.

A run that fails in one of these ways needs no traceback: it needs to be told
what happened and what to do next. Anything else is a bug and keeps its traceback.
"""

import re
import textwrap
from collections.abc import Callable, Iterator
from typing import NamedTuple

from rich.console import Console
from rich.markup import escape

from arkitekt.app.terminal import fail
from arkitekt.cli.ui import command_hint

#: A hint is said as it is, or made when it is said: one that names a command
#: depends on the project it is about.
Hint = str | Callable[[str | None], str] | None

#: In place of a message: the error's own text says it best. Its first line is
#: the line; any further lines are printed under it.
OWN = None

#: What to say for each, and what to do about it. Matched by class name, over
#: the ancestry of every error in the chain that raised it, outermost first: the
#: agent's classes are rekuest's, which is an optional extra, and fakts' are deep
#: in its grants and wrapped on their way out.
_KNOWN: dict[str, tuple[str | None, Hint]] = {
    # The agent's connection.
    "AgentIsAlreadyBusy": (
        "Another instance of this app is already connected",
        "stop it, or pass --force to take over its connection",
    ),
    "AgentWasKicked": (
        "Another instance of this app took over its connection",
        "stop that one first, or start this one with --force to take it back",
    ),
    "AgentWasBlocked": (
        "The server blocked this app's agent",
        "an admin of the organization can unblock it",
    ),
    "StatefulNeedsAgent": (
        "This action is stateful: it runs on a named agent, not on whichever one provides it",
        "pass --agent with the id of the agent to run it on",
    ),
    # Logging in.
    "UserDeniedError": ("The login was declined", None),
    "DeviceCodeExpiredError": ("The login was not approved in time", "run it again"),
    "DeviceCodeTimeoutError": ("The login was not approved in time", "run it again"),
    "DeviceCodeError": (OWN, None),
    "RetrieveError": (OWN, None),
    "NeedsReauthenticationError": (
        "The session is no longer valid",
        lambda work_dir: (
            f"log in again with `{command_hint('login --reauth', work_dir)}`"
        ),
    ),
    "InsecureTransportError": (OWN, None),
    "TransientHTTPError": (
        OWN,
        "the server failed on its side: try again later, or tell whoever runs it",
    ),
    # Reaching the services the app requires. Their texts name every alias tried
    # and how it failed. AliasNotFoundError itself is left out: an unknown key is
    # a bug in the app, and keeps its traceback.
    "CompositionError": (OWN, None),
    "ServiceNotGrantedError": (OWN, None),
    "ServiceUnreachableError": (OWN, None),
    "ChallengeError": (OWN, None),
    "MeshError": (OWN, None),
    # The app itself, as declared.
    "MissingSettingsError": (OWN, None),
    "DependencyCheckError": (OWN, None),
    "ClientBuildError": (OWN, None),
    "ProviderBuildError": (OWN, None),
    "RuntimeNotInstalledError": (OWN, None),
}


class Failure(NamedTuple):
    """What to say about a failure: one line, a hint beside it, and lines under it."""

    message: str
    hint: str | None = None
    details: tuple[str, ...] = ()


def _chain(error: BaseException) -> Iterator[BaseException]:
    """``error``, then what it was raised from, outermost first.

    Only explicit causes (``raise … from e``) are followed: an error raised while
    another was being handled is not about that one, and a bug raised that way
    must keep its traceback. A group of one is the one error in it.
    """
    seen: set[int] = set()
    current: BaseException | None = error
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        if isinstance(current, BaseExceptionGroup) and len(current.exceptions) == 1:
            current = current.exceptions[0]
            continue
        yield current
        current = current.__cause__


def _own(error: BaseException, hint: str | None = None) -> Failure:
    """The error's own text: its first line as the line, the rest under it."""
    first, *rest = str(error).strip().splitlines() or [type(error).__name__]
    details = textwrap.dedent("\n".join(line for line in rest if line.strip()))
    return Failure(first.strip(), hint, tuple(details.splitlines()))


def _server_refusal(error: BaseException) -> str | None:
    """The reason the server gave for refusing a login, if ``error`` came from one.

    fakts raises its refusal from the server's OAuth error response, which
    carries the server's own words: what to fix is in them ("This mandate does
    not authorize the scope(s) …"), and the one line must not hide them.
    """
    for cause in _chain(error):
        if type(cause).__name__ == "OAuth2ErrorResponse":
            description = getattr(cause, "description", None)
            return description.rstrip(".") if description else None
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


#: How fakts says the well-known document came back with an error status.
_DISCOVERY_STATUS = re.compile(r"answered with status code (\d{3})")


def _discovery(error: BaseException) -> Failure:
    """The server could not be found: its own words, and a hint by what went wrong.

    A 5xx means the address is right and something behind it is down, so "check
    the URL" would send the user the wrong way.
    """
    found = _DISCOVERY_STATUS.search(str(error))
    if found and found.group(1).startswith("5"):
        hint = (
            "the server is reachable, but a service behind it is down: "
            "try again later, or tell whoever runs it"
        )
    else:
        hint = "check the address: --url, or $FAKTS_URL"
    return _own(error, hint)


def _explain_one(error: BaseException, work_dir: str | None) -> Failure | None:
    """What to say about this one error of the chain, if it is a known failure."""
    names = [cls.__name__ for cls in type(error).__mro__]
    if "NeedsReauthenticationError" in names and _raised_by_mandate_key(error):
        reason = _server_refusal(error)
        return Failure(
            f"The server refused the mandate key: {reason}"
            if reason
            else "The server refused the mandate key",
            "it was revoked, or the app now asks for more than it was approved for: "
            "the key needs a new approval",
        )
    if "NeedsReauthenticationError" in names and (reason := _server_refusal(error)):
        message, hint = _KNOWN["NeedsReauthenticationError"]
        return Failure(
            f"{message}: {reason}", hint(work_dir) if callable(hint) else hint
        )
    if "DiscoveryError" in names:
        return _discovery(error)
    if "DefiniteConnectionFail" in names:
        # One class for every way the transport gives up; the message says which.
        text = str(error).lower()
        if "kicked" in text:
            message, hint = _KNOWN["AgentWasKicked"]
            return Failure(str(message), hint if isinstance(hint, str) else None)
        if "retries" in text or "flapping" in text:
            return Failure(
                "Lost the connection to the server and could not get it back",
                "check that the server is up, then start the app again",
            )
        return None
    for name in names:
        if name in _KNOWN:
            message, hint = _KNOWN[name]
            # A hint that names a command is made now: how it is started depends on the project.
            said = hint(work_dir) if callable(hint) else hint
            return _own(error, said) if message is None else Failure(message, said)
    return None


def explain(error: BaseException, work_dir: str | None = None) -> Failure | None:
    """What to say about ``error``, if it or what it was raised from is a known failure.

    The outermost known error wins: a wrapper that is itself known says it in its
    own terms, and one that is not (fakts wraps a failed discovery in a plain
    grant error) lets the error it wraps speak.
    """
    for link in _chain(error):
        if (failure := _explain_one(link, work_dir)) is not None:
            return failure
    return None


def report_failure(
    console: Console, error: BaseException, work_dir: str | None = None
) -> bool:
    """Print the line for ``error`` if it is a known failure. Returns whether it was."""
    failure = explain(error, work_dir)
    if failure is None:
        return False
    fail(
        console,
        escape(failure.message),
        escape(failure.hint) if failure.hint else None,
    )
    for line in failure.details:
        console.print(f"  [dim]{escape(line)}[/]", highlight=False)
    return True


__all__ = ["Failure", "explain", "report_failure"]
