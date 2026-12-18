import os
from typing import Annotated, Any

import typer

from arkitekt.cli.completion import complete_flavours
from arkitekt.cli.errors import cli_error
from arkitekt.cli.tty import require_tty
from arkitekt.cli.vars import get_console, get_work_dir
from arkitekt.utils import create_arkitekt_folder

selector = typer.Typer(
    no_args_is_help=True, help="Manage the selectors that place a flavour on hardware"
)

KINDS = "cpu, ram, cuda, rocm, oneapi, label"


def add_selector(
    ctx: typer.Context,
    flavour: Annotated[
        str,
        typer.Argument(
            help="The flavour the selector is added to",
            autocompletion=complete_flavours,
        ),
    ],
    kind: Annotated[
        str | None,
        typer.Option("--kind", "-k", help=f"The kind of selector ({KINDS})"),
    ] = None,
    required: Annotated[
        bool,
        typer.Option(
            "--required/--optional",
            help="Required selectors are hard constraints; optional ones are preferences scored by --weight.",
        ),
    ] = True,
    weight: Annotated[
        int | None,
        typer.Option("--weight", help="Scoring weight of an optional selector."),
    ] = None,
    # cpu
    min_count: Annotated[
        int | None,
        typer.Option("--min-count", help="cpu: the minimum number of CPU cores."),
    ] = None,
    frequency: Annotated[
        float | None,
        typer.Option("--frequency", help="cpu: the minimum CPU frequency, in MHz."),
    ] = None,
    arch: Annotated[
        str | None,
        typer.Option(
            "--arch", help="cpu: the CPU architecture of the image (amd64, arm64, ...)."
        ),
    ] = None,
    # ram
    memory: Annotated[
        int | None,
        typer.Option("--memory", "-m", help="ram: the minimum system memory, in MB."),
    ] = None,
    # cuda
    compute_capability: Annotated[
        str | None,
        typer.Option(
            "--compute-capability",
            help="cuda: the minimum CUDA compute capability (e.g. 8.6).",
        ),
    ] = None,
    cuda_version: Annotated[
        str | None,
        typer.Option(
            "--cuda-version", help="cuda: the minimum CUDA driver/runtime version."
        ),
    ] = None,
    vram: Annotated[
        int | None,
        typer.Option("--vram", help="cuda: the minimum GPU memory (VRAM), in MB."),
    ] = None,
    count: Annotated[
        int | None,
        typer.Option("--count", help="cuda: the number of GPUs required."),
    ] = None,
    # rocm
    api_version: Annotated[
        str | None,
        typer.Option("--api-version", help="rocm: the minimum ROCm API version."),
    ] = None,
    api_thing: Annotated[
        str | None,
        typer.Option(
            "--api-thing", help="rocm: an additional ROCm capability qualifier."
        ),
    ] = None,
    # oneapi
    one_api_version: Annotated[
        str | None,
        typer.Option("--one-api-version", help="oneapi: the minimum oneAPI version."),
    ] = None,
    # label
    key: Annotated[
        str | None,
        typer.Option(
            "--key", help="label: the qualifier key the backend resource must carry."
        ),
    ] = None,
    value: Annotated[
        str | None,
        typer.Option(
            "--value",
            help="label: the qualifier value; omit to only require the key to exist.",
        ),
    ] = None,
) -> None:
    """Add a selector (a hardware/capability placement requirement) to a flavour

    Selectors constrain hardware placement only — a service your app needs is
    a requirement, never a selector.
    """
    import yaml
    from arkitekt_spec import (
        CpuSelector,
        CudaSelector,
        LabelSelector,
        OneApiSelector,
        RamSelector,
        RocmSelector,
    )

    from .types import Flavour

    console = get_console(ctx)
    work_dir = get_work_dir(ctx)
    arkitekt_folder = create_arkitekt_folder(base_dir=work_dir)
    flavour_folder = os.path.join(arkitekt_folder, "flavours", flavour)
    config_file = os.path.join(flavour_folder, "config.yaml")

    if not os.path.exists(config_file):
        flavours_folder = os.path.dirname(flavour_folder)
        known = (
            sorted(os.listdir(flavours_folder))
            if os.path.isdir(flavours_folder)
            else []
        )
        cli_error(
            f"There is no flavour '{flavour}' (no {config_file}). "
            + (
                f"The flavours are: {', '.join(known)}."
                if known
                else "There are no flavours yet."
            )
        )

    if kind is None:
        require_tty(
            "Choosing a selector kind",
            hint="Pass --kind to set it non-interactively.",
        )
        kind = typer.prompt(f"The kind of selector ({KINDS})")

    with open(config_file) as f:
        data = yaml.safe_load(f)

    fl = Flavour(**data)

    # Unset weight is left out so the selector keeps its own default.
    shared: dict[str, Any] = {"required": required}
    if weight is not None:
        shared["weight"] = weight

    # A selector is a union discriminated on `kind`: construct the matching
    # variant with only the fields that variant carries. Aliased fields are
    # passed by alias, the name a type checker knows them by.
    if kind == "cpu":
        new_selector = CpuSelector(
            minCount=min_count, frequency=frequency, arch=arch, **shared
        )
    elif kind == "ram":
        new_selector = RamSelector(min=memory, **shared)
    elif kind == "cuda":
        new_selector = CudaSelector(
            computeCapability=compute_capability,
            cudaVersion=cuda_version,
            memory=vram,
            count=count,
            **shared,
        )
    elif kind == "rocm":
        new_selector = RocmSelector(
            apiVersion=api_version, apiThing=api_thing, **shared
        )
    elif kind == "oneapi":
        new_selector = OneApiSelector(oneapiVersion=one_api_version, **shared)
    elif kind == "label":
        if key is None:
            cli_error("A label selector needs --key")
        new_selector = LabelSelector(key=key, value=value, **shared)
    else:
        cli_error(f"Unknown selector kind '{kind}'. Available: {KINDS}")

    fl.selectors.append(new_selector)

    with open(config_file, "w") as f:
        yaml.dump(fl.model_dump(), f)

    console.print(f"Added selector {new_selector} to flavour [bold]{flavour}[/bold]")


selector.command("add")(add_selector)
