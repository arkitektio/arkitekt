"""Serving an app over FastAPI: the same runtime as :func:`~arkitekt.run`, another agent.

``serve(app, fastapi_app)`` gives ``fastapi_app`` a lifespan that enters a
:class:`~arkitekt.runtime.Runtime` of ``app`` and provides its offerings over the
HTTP and websocket routes arkitekt-fastapi adds. The agent is the
runtime's: built after the app's clients, bound to the run, driven by it. An app
with no requirements authenticates nothing; one with services builds their
clients as any run does, and its actions are handed them by annotation.
"""

import asyncio
import contextlib
from collections.abc import AsyncIterator, Mapping, Sequence
from typing import TYPE_CHECKING, Any, overload

from arkitekt_spec.declare.app import AppRegistry
from arkitekt_spec.declare.provider import provider
from fakts.grants.remote.authorizers.device_code import DeviceCodeHook
from fakts.mesh import MeshOptions, MeshProxy
from fakts.models import AliasPolicy

from arkitekt.app.app import App, Ctx
from arkitekt.app.options import ConnectionOptions
from arkitekt.app.sources import DISCOVER, Source
from arkitekt.runtime import Runtime

if TYPE_CHECKING:
    from fastapi import FastAPI


@overload
def serve(
    app: App[None],
    fastapi_app: "FastAPI",
    *,
    clients: Sequence[Any] = (),
    settings: Mapping[str, str] | None = None,
    context: None = None,
    url: str | Source = DISCOVER,
    token: str | Source | None = DISCOVER,
    mandate_key: str | Source | None = DISCOVER,
    skip_cache: bool = False,
    reauth: bool | Source = DISCOVER,
    headless: bool = False,
    device_code_hook: DeviceCodeHook | None = None,
    allow_insecure_transport: bool | Source = DISCOVER,
    device_id: str | Source | None = DISCOVER,
    supervisor: str | Source | None = DISCOVER,
    mesh: MeshOptions | MeshProxy | bool | Source | None = DISCOVER,
    alias_policy: AliasPolicy | None = None,
    **fastapi_options: Any,
) -> Runtime[None]: ...
@overload
def serve(
    app: App[Ctx],
    fastapi_app: "FastAPI",
    *,
    clients: Sequence[Any] = (),
    settings: Mapping[str, str] | None = None,
    context: Ctx,
    url: str | Source = DISCOVER,
    token: str | Source | None = DISCOVER,
    mandate_key: str | Source | None = DISCOVER,
    skip_cache: bool = False,
    reauth: bool | Source = DISCOVER,
    headless: bool = False,
    device_code_hook: DeviceCodeHook | None = None,
    allow_insecure_transport: bool | Source = DISCOVER,
    device_id: str | Source | None = DISCOVER,
    supervisor: str | Source | None = DISCOVER,
    mesh: MeshOptions | MeshProxy | bool | Source | None = DISCOVER,
    alias_policy: AliasPolicy | None = None,
    **fastapi_options: Any,
) -> Runtime[Ctx]: ...


def serve(
    app: App[Any],
    fastapi_app: "FastAPI",
    *,
    clients: Sequence[Any] = (),
    settings: Mapping[str, str] | None = None,
    context: object = None,
    url: str | Source = DISCOVER,
    token: str | Source | None = DISCOVER,
    mandate_key: str | Source | None = DISCOVER,
    skip_cache: bool = False,
    reauth: bool | Source = DISCOVER,
    headless: bool = False,
    device_code_hook: DeviceCodeHook | None = None,
    allow_insecure_transport: bool | Source = DISCOVER,
    device_id: str | Source | None = DISCOVER,
    supervisor: str | Source | None = DISCOVER,
    mesh: MeshOptions | MeshProxy | bool | Source | None = DISCOVER,
    alias_policy: AliasPolicy | None = None,
    **fastapi_options: Any,
) -> Runtime[Any]:
    """Provide ``app``'s offerings over ``fastapi_app`` for as long as it runs.

    ::

        fastapi_app = FastAPI()
        serve(app, fastapi_app, context=config)
        uvicorn.run(fastapi_app)

    Args:
        app: The app to serve.
        fastapi_app: The FastAPI app to add the agent's routes and lifespan to.
        context: The app context: an instance of the class the app declared
            (``App(..., app_context=Config)``); required then, nothing otherwise.
        url: The fakts server, when the app has requirements. Defaults to
            ``"discover"``: ``--url``, ``$FAKTS_URL``, then the public deployment.
        token: A previously issued credential, ``client_id:refresh_token``.
            Defaults to ``"discover"``: ``--token``, then ``$FAKTS_TOKEN``.
        mandate_key: A mandate key to log the app in with. Defaults to
            ``"discover"``: ``--mandate-key``, then ``$FAKTS_MANDATE_KEY``.
        skip_cache: Neither read nor write the fakts cache: log in, and keep the
            session in memory only.
        reauth: Log in again even when a session is cached, and cache the new
            one. Defaults to ``"discover"``: ``--reauth``, then
            ``$ARKITEKT_REAUTH``, else off.
        headless: Print the device-code prompt instead of opening a browser.
        device_code_hook: Called with the login to approve -- a
            :class:`~arkitekt.DeviceCodeChallenge` carrying the code and the link --
            instead of the terminal prompt.
        allow_insecure_transport: Talk plain http to a server that is not on this
            machine. Off, such a server is refused. Defaults to ``"discover"``:
            ``--allow-insecure-transport``, then ``$FAKTS_ALLOW_INSECURE_TRANSPORT``,
            else off.
        device_id: This device's identity. Defaults to ``"discover"``:
            ``--device-id``, then ``$ARKITEKT_DEVICE_ID``, then the machine's id;
            ``None`` states none.
        supervisor: The app that controls this process's lifecycle (e.g.
            ``plugin_engine``), stated by its agent on every Register. Defaults to
            ``"discover"``: ``--supervisor``, then ``$ARKITEKT_SUPERVISOR``;
            ``None`` states none.
        alias_policy: This run's own say over which aliases it uses, on top of the
            hub owner's ranking (``fakts.AliasPolicy``); ``None``: ``$FAKTS_ALIAS_*``.
        mesh: How to reach services only on the deployment's mesh:
            ``MeshOptions()`` or ``True`` runs a node in this process,
            ``MeshProxy(url=...)`` goes through a running proxy, ``False`` is off.
            ``None`` too. Defaults to ``"discover"``: ``--mesh``, then
            ``$ARKITEKT_MESH_PROXY`` / ``$ARKITEKT_MESH``, else the mesh when it is
            available (see :func:`arkitekt.app.fakts.mesh_from_env`).
        **fastapi_options: Passed on to
            :func:`arkitekt_fastapi.configure_fastapi` (``db_file``,
            ``expand_user_from_request``, the route paths, ...). The files the app
            registered with ``register_asset`` are served at ``/assets/<name>``
            (``add_assets``, ``assets_path``).

    Returns:
        The runtime, not yet entered: the lifespan enters it. It is what the
        served agent belongs to, and what ``inspect`` reads.

    Raises:
        AppContextError: If ``context`` is not what the app declared; here, not
            when the server starts.
    """
    app.require_app_context(context)
    from arkitekt_fastapi import FastApiAgent
    from arkitekt_fastapi.routes import configure_fastapi
    from rath.task import task_scope

    @provider()
    def fastapi_agent(registry: AppRegistry) -> FastApiAgent:
        """The agent serving the run's snapshot over ``fastapi_app``."""
        agent = configure_fastapi(
            fastapi_app, app_registry=registry, lifespan=False, **fastapi_options
        )
        # The runtime core knows no client library; rath's scope is what makes the
        # clients an action is handed attribute their requests to its task.
        agent.task_scopes.append(task_scope)
        return agent

    runtime = Runtime(
        app=app,
        handed=list(clients),
        handed_settings=dict(settings or {}),
        options=ConnectionOptions(
            url=url,
            token=token,
            mandate_key=mandate_key,
            skip_cache=skip_cache,
            reauth=reauth,
            headless=headless,
            device_code_hook=device_code_hook,
            allow_insecure_transport=allow_insecure_transport,
            device_id=device_id,
            supervisor=supervisor,
            mesh=mesh,
            alias_policy=alias_policy,
        ),
        provider=fastapi_agent,
    )

    @contextlib.asynccontextmanager
    async def lifespan(_: "FastAPI") -> AsyncIterator[None]:
        async with runtime:
            providing = asyncio.create_task(runtime.arun(context=context))
            try:
                yield
            finally:
                providing.cancel()
                await asyncio.gather(providing, return_exceptions=True)

    fastapi_app.router.lifespan_context = lifespan
    return runtime


__all__ = ["serve"]
