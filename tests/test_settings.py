"""settings= feeds a run that logs in nowhere; a run that logs in refuses it."""

from typing import Annotated

import pytest

from arkitekt import App, Setting
from arkitekt.runtime import connect
from arkitekt.testing import local_app

from .fakes import PictureClient

KEY = Setting(key="openai_api_key", kind="openai", secret=True)


def build_app() -> App[None]:
    app = App("settings-run", "0.1.0")

    @app.action
    def handed(key: Annotated[str, KEY]) -> str:
        """The key it was handed"""
        return key

    return app


def test_a_local_run_hands_its_actions_the_settings() -> None:
    app = build_app()
    with local_app(app, settings={"openai_api_key": "sk-1"}) as rt:
        assert (
            rt.call_local(app.registry.declared_implementations["handed"].function)
            == "sk-1"
        )


def test_a_run_that_logs_in_refuses_settings() -> None:
    app = build_app()

    @app.action
    def uses(pictures: PictureClient) -> str:
        """Needs a client built through fakts"""
        return pictures.name

    with pytest.raises(ValueError, match="logs in"):
        with connect(app, settings={"openai_api_key": "sk-1"}):
            pass
