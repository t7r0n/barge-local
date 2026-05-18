from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel

from barge_local.models import CallScenario, project_root


class ScenarioFile(BaseModel):
    scenarios: list[CallScenario]


def fixture_path() -> Path:
    return project_root() / "fixtures" / "calls.json"


def load_scenarios(path: Path | None = None) -> list[CallScenario]:
    target = path or fixture_path()
    with target.open("r", encoding="utf-8") as handle:
        return ScenarioFile.model_validate(json.load(handle)).scenarios
