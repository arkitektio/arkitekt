"""arkitekt: declare an app, run it, and then let your friends run it too.

    from arkitekt import App, Task, run

    app = App("my-app", app_context=Config)

    @app.action
    def measure(x: int, task: Task) -> int:
        ... your code here ...

    run(app, context=Config())

Most exports are usable through ``from arkitekt import ...`` so just import what you need.

Depending on your use case, you may need to install extra dependencies. arkitekt is split into three main parts:
- arkitekt-spec: the declarations and their types, which are used to declare an app and its actions, and to inspect and validate them. This is the only part that is needed to declare an app. It
however does not run an app, and does not connect to services.
- arkitekt-runtime: the runtime that runs an app, connects it to services, and manages its lifecycle. This is needed if you have declared
actions and states and want to run them, or if you want to connect to services. It does however not a transport to give a task to your app.
- arkitekt-fastapi: a transport that serves an app over HTTP, so that other apps can call it.
- rekuest: a transport that runs an app in distributed mode, so that other apps can call it. This is needed if you want to run your app in distributed mode, but not if you just want to run it or connect to services.

"""

from arkitekt_spec.actions import (
    ActionDemandInput,
    ActionDependencyInput,
    AgentDependencyInput,
    ArgPortInput,
    AssetKind,
    BlokDemoInput,
    BlokLocalInput,
    ComponentContext,
    ComponentNodeInput,
    ComponentPropInput,
    DescriptorOperator,
    EffectInput,
    Effects,
    Execution,
    OptimisticInput,
    PlaceRequirementInput,
    PortGroupInput,
    PortKind,
    PortMatchInput,
    ReturnPortInput,
    RouteStateRequirementInput,
    StateDemandInput,
    StateDependencyInput,
    TeachingInput,
    TestTargetInput,
    UtilCallInput,
    ValidatorInput,
)
from arkitekt_spec.blok.bsx import parse_bsx, parse_bsx_with_spans
from arkitekt_spec.blok.catalogs import (
    ORKESTRATOR_CATALOG_ID,
    BlokView,
    base_catalog,
    blok_view,
    checking_catalogs,
    default_view,
    orkestrator_catalog,
    orkestrator_view,
)
from arkitekt_spec.blok.prompt import (
    blok_prompt,
    component_signature,
    function_signature,
)
from arkitekt_spec.blok.vocabulary import BlokError, Finding, Function, load_vocabulary
from arkitekt_spec.declare.actors.policy import (
    CancelOnDisconnect,
    DisconnectPolicy,
    OnDisconnect,
)
from arkitekt_spec.declare.actors.types import Actifier
from arkitekt_spec.declare.agents.connection import (
    ConnectionListener,
    ConnectionState,
    TaskEvent,
    TaskEventKind,
    TaskListener,
)
from arkitekt_spec.declare.agents.errors import NoCallerError
from arkitekt_spec.declare.annotations import (
    Default,
    Description,
    Fits,
    Key,
    Provides,
    Requires,
    Tolerance,
    Units,
)
from arkitekt_spec.declare.app import AppRegistry
from arkitekt_spec.declare.blok.action import ActionBlok
from arkitekt_spec.declare.blok.from_svg import (
    SvgConversionError,
    SvgConversionWarning,
    from_svg,
)
from arkitekt_spec.declare.blok.parser import bsx, parse_util_call
from arkitekt_spec.declare.blok.unparse import to_bsx
from arkitekt_spec.declare.blok.validate import (
    BlokScope,
    check_blok_tree,
    validate_blok,
    validate_bsx,
)
from arkitekt_spec.declare.body import Body
from arkitekt_spec.declare.bundle import Bundle, Entry
from arkitekt_spec.declare.catalogs import (
    BLOK_ARGS_ROOT,
    BlokCheckMode,
    Catalog,
    CatalogView,
    ComponentSpec,
    Diagnostic,
    OperationSpec,
    parse_ui_catalog,
)
from arkitekt_spec.declare.client import client
from arkitekt_spec.declare.coercible_types import ToOptimisticProtocol
from arkitekt_spec.declare.definition.policy import CallPolicy, policy
from arkitekt_spec.declare.errors import (
    AgentLost,
    AppDeclarationError,
    DeniedError,
    DismissedError,
    MemoryFull,
    NonDeterministicWorkflow,
    NotAWorkflowError,
    NotDeclaredError,
    ObjectGone,
    StateChanged,
    StatePreconditionFailed,
)
from arkitekt_spec.declare.geometry import Extent, Pose, Seat, Shell, Within
from arkitekt_spec.declare.interactions import AskMethod, InformMethod, ask, inform
from arkitekt_spec.declare.locks import Lock, locked
from arkitekt_spec.declare.provider import Provider, provider
from arkitekt_spec.declare.register import WrappedFunction
from arkitekt_spec.declare.routes import (
    At,
    MultiRoute,
    Route,
    Slot,
    Slots,
    Taught,
    Teaching,
    Trajectory,
)
from arkitekt_spec.declare.stamps import context, declare, interactions, model, state
from arkitekt_spec.declare.structures.declare import structure
from arkitekt_spec.declare.structures.model import model_field
from arkitekt_spec.declare.structures.types import ManyExpander, Shrinker
from arkitekt_spec.declare.targets import CallTarget, ImplementationTarget
from arkitekt_spec.declare.task import (
    AssignmentHook,
    AssignPrompt,
    Decision,
    HookInput,
    HookKind,
    LogLevel,
    StateRef,
    StateRequirement,
    Task,
    TaskBlok,
    aretry,
    retry,
)
from arkitekt_spec.declare.things import (
    Thing,
    Vendor,
    declare_thing,
    filled,
    thing,
)
from arkitekt_spec.declare.widgets import withEffect, withValidator
from arkitekt_spec.declare.wiring import Require
from arkitekt_spec.manifest import Setting
from fakts.grants.remote.authorizers.device_code import DeviceCodeChallenge
from fakts.mesh import MeshOptions, MeshProxy

from .app.app import App
from .app.sources import DISCOVER, Source
from .checks import DemandFinding, DependencyCheckError, UnmetDependency, check_apps
from .connected import Connected
from .inspect import inspect
from .runtime import (
    DetachedRun,
    MissingSettingsError,
    RunningApps,
    Runtime,
    arun,
    arun_all,
    connect,
    has_stored_login,
    logout,
    providing,
    run,
    run_all,
    run_detached,
)
from .serve import serve

__all__ = [
    # the app and its runs
    "App",
    "Bundle",
    "Entry",
    "AppDeclarationError",
    "Source",
    "DISCOVER",
    "Runtime",
    "arun",
    "arun_all",
    "check_apps",
    "DemandFinding",
    "DependencyCheckError",
    "UnmetDependency",
    "connect",
    "providing",
    "RunningApps",
    "run",
    "run_all",
    "serve",
    # beside a program with a life of its own
    "run_detached",
    "DetachedRun",
    "ConnectionState",
    "ConnectionListener",
    "TaskEvent",
    "TaskEventKind",
    "TaskListener",
    "DeviceCodeChallenge",
    "has_stored_login",
    "logout",
    "Connected",
    "inspect",
    # how a run reaches services on the deployment's mesh
    "MeshOptions",
    "MeshProxy",
    # what goes inside a declaration
    "AppRegistry",
    "AssetKind",
    "client",
    "Require",
    "Setting",
    "MissingSettingsError",
    "structure",
    "ManyExpander",
    "Shrinker",
    "model",
    "state",
    "context",
    "declare",
    "interactions",
    # physical things an action depends on (RFC-2)
    "Thing",
    "thing",
    "declare_thing",
    "filled",
    "At",
    "Body",
    "Extent",
    "Pose",
    "Seat",
    "Shell",
    "Within",
    "MultiRoute",
    "Route",
    "Slot",
    "Slots",
    "Lock",
    "locked",
    "Trajectory",
    "Teaching",
    "Taught",
    "Vendor",
    "provider",
    "Provider",
    "WrappedFunction",
    "Actifier",
    # the task an action runs as
    "Task",
    "LogLevel",
    "AssignmentHook",
    "AssignPrompt",
    "Decision",
    "TaskBlok",
    # the bloks an action asks through or shows, declared (`@app.interactions`)
    "ask",
    "inform",
    "AskMethod",
    "InformMethod",
    "DismissedError",
    "NotDeclaredError",
    "HookInput",
    "HookKind",
    "CallTarget",
    "ImplementationTarget",
    "NoCallerError",
    # what a workflow uses when a step is lost or the world moved
    "AgentLost",
    "DeniedError",
    "NonDeterministicWorkflow",
    "NotAWorkflowError",
    "StateChanged",
    "StateRef",
    # what a call says the agent's state must hold
    "StateRequirement",
    "StatePreconditionFailed",
    "ObjectGone",
    "MemoryFull",
    "aretry",
    "retry",
    "policy",
    "CallPolicy",
    # what @app.action takes
    "PortGroupInput",
    "EffectInput",
    "Effects",
    "Execution",
    "ValidatorInput",
    "UtilCallInput",
    "TestTargetInput",
    "OptimisticInput",
    "PlaceRequirementInput",
    "RouteStateRequirementInput",
    "TeachingInput",
    "ToOptimisticProtocol",
    "PortKind",
    # bloks, catalogs and modules
    "AgentDependencyInput",
    "ActionDependencyInput",
    "StateDependencyInput",
    "ActionDemandInput",
    "StateDemandInput",
    "PortMatchInput",
    "ArgPortInput",
    "ReturnPortInput",
    "ComponentNodeInput",
    "ComponentPropInput",
    "validate_blok",
    "validate_bsx",
    "BlokScope",
    "check_blok_tree",
    "parse_bsx",
    "parse_bsx_with_spans",
    "BlokView",
    "BlokDemoInput",
    "BlokLocalInput",
    "parse_ui_catalog",
    "blok_view",
    "default_view",
    "ORKESTRATOR_CATALOG_ID",
    "base_catalog",
    "orkestrator_catalog",
    "orkestrator_view",
    "checking_catalogs",
    "BlokError",
    "Finding",
    "load_vocabulary",
    "Function",
    "BLOK_ARGS_ROOT",
    "Diagnostic",
    "BlokCheckMode",
    "Catalog",
    "CatalogView",
    "ComponentSpec",
    "OperationSpec",
    "model_field",
    "ActionBlok",
    "bsx",
    "to_bsx",
    "blok_prompt",
    "component_signature",
    "function_signature",
    "from_svg",
    "ComponentContext",
    "SvgConversionError",
    "SvgConversionWarning",
    "parse_util_call",
    "withValidator",
    "withEffect",
    "Description",
    "Key",
    "Fits",
    "Requires",
    "Provides",
    "DescriptorOperator",
    "Units",
    "Tolerance",
    "Default",
    "DisconnectPolicy",
    "CancelOnDisconnect",
    "OnDisconnect",
]
