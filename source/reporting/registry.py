import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List

from source.definit.project import Project


ROOT_DIR = Path(__file__).resolve().parents[2]
REGISTRY_PATH = ROOT_DIR / "config" / "experiment_registry.json"
EXPECTED_PROJECT_IDS = [f"{i:03}" for i in range(1, 27)]


@dataclass(frozen=True)
class FigurePanel:
    figure_label: str
    panel_id: str
    group_id: str
    ordered_project_ids: List[str]


class ExperimentRegistry:
    def __init__(self, payload: Dict[str, Any]):
        self.payload = payload
        self.settings = {
            row["setting_id"]: row for row in payload.get("settings", [])
        }
        self.tests = {row["test_id"]: row for row in payload.get("tests", [])}
        self.project_groups = {
            row["group_id"]: row for row in payload.get("project_groups", [])
        }
        self.projects_by_setting: Dict[str, Dict[str, Dict[str, Any]]] = {}
        for row in payload.get("projects_master", []):
            self.projects_by_setting.setdefault(row["setting_id"], {})[row["project_id"]] = row
        self.figure_panels = [
            FigurePanel(
                figure_label=row["figure_label"],
                panel_id=str(row["panel_id"]),
                group_id=row["group_id"],
                ordered_project_ids=list(row["ordered_project_ids"]),
            )
            for row in payload.get("figure_panels", [])
        ]
        self.validate()

    def validate(self):
        for setting_id, setting_projects in self.projects_by_setting.items():
            project_ids = sorted(setting_projects.keys())
            if project_ids != EXPECTED_PROJECT_IDS:
                raise ValueError(
                    f"Registry setting {setting_id} must define exactly project ids "
                    f"{EXPECTED_PROJECT_IDS}, got {project_ids}"
                )

        if set(self.projects_by_setting.keys()) != set(self.settings.keys()):
            raise ValueError("Projects and settings must define the same setting ids.")

        for panel in self.figure_panels:
            if panel.figure_label == "fig:sens-optgap" and len(panel.ordered_project_ids) != 6:
                raise ValueError(
                    f"Figure panel {panel.figure_label}/{panel.panel_id} must have 6 projects."
                )
            for setting_id, setting_projects in self.projects_by_setting.items():
                for project_id in panel.ordered_project_ids:
                    if project_id not in setting_projects:
                        raise ValueError(
                            f"Figure panel {panel.figure_label}/{panel.panel_id} refers to "
                            f"unknown project {project_id} in setting {setting_id}."
                        )

    def get_setting(self, setting_id: str) -> Dict[str, Any]:
        try:
            return self.settings[setting_id]
        except KeyError as exc:
            raise ValueError(f"Unknown setting_id: {setting_id}") from exc

    def get_projects_for_setting(self, setting_id: str) -> List[Project]:
        rows = self.get_project_rows(setting_id)
        return [
            Project(
                proj_id=row["project_id"],
                c_down_pay=row["c_down_pay"],
                c_low_b=row["c_low_b"],
                c_high_a=row["c_high_a"],
                d_lambda=row["d_lambda"],
                d_low_l=row["d_low_l"],
                d_high_h=row["d_high_h"],
                discount_rate=row["discount_rate"],
                b_t_enpv=row["b_t_enpv"],
                owner_income=row["owner_income"],
                setting_id=setting_id,
                group_id=row["group_id"],
            )
            for row in rows
        ]

    def get_project_rows(self, setting_id: str) -> List[Dict[str, Any]]:
        self.get_setting(setting_id)
        rows = list(self.projects_by_setting[setting_id].values())
        return sorted(rows, key=lambda row: row["project_id"])

    def get_project_row(self, setting_id: str, project_id: str) -> Dict[str, Any]:
        try:
            return self.projects_by_setting[setting_id][project_id]
        except KeyError as exc:
            raise ValueError(
                f"Unknown project_id={project_id} for setting_id={setting_id}"
            ) from exc

    def get_figure_panels(self, figure_label: str) -> List[FigurePanel]:
        return [panel for panel in self.figure_panels if panel.figure_label == figure_label]


@lru_cache(maxsize=1)
def load_registry() -> ExperimentRegistry:
    with REGISTRY_PATH.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    return ExperimentRegistry(payload)
