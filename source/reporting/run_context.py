import json
import os
import re
import subprocess
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path, PureWindowsPath
from typing import Any, Dict, List, Optional


ROOT_DIR = Path(__file__).resolve().parents[2]
RUNS_DIR = ROOT_DIR / "reports" / "runs"
ARCHIVED_RUNS_DIR = RUNS_DIR / "Old runs"

RAW_FILE_NAMES = {
    "optimality": "optimality_all_projects.txt",
    "full_grid": "full_grid_base_project.txt",
    "tm_sens_rate": "tm_sens_rate_base_project.txt",
    "tm_sens_salary": "tm_sens_salary_base_project.txt",
}


@dataclass
class RunContext:
    run_id: str
    created_at: str
    setting_id: str
    objective: str
    tests_requested: List[str]
    base_project_id: str
    fixed_assumptions: Dict[str, Any]
    source_code_version: str
    notes: str = ""
    root_dir: str = field(default_factory=str)
    run_dir: str = field(default_factory=str)
    raw_dir: str = field(default_factory=str)
    processed_dir: str = field(default_factory=str)
    paper_export_dir: str = field(default_factory=str)
    logs_dir: str = field(default_factory=str)
    manifest_path: str = field(default_factory=str)

    def __post_init__(self):
        for attr in (
            "root_dir",
            "run_dir",
            "raw_dir",
            "processed_dir",
            "paper_export_dir",
            "logs_dir",
            "manifest_path",
        ):
            value = getattr(self, attr, "")
            if value:
                setattr(self, attr, _normalize_path_string(value))

    @property
    def run_path(self) -> Path:
        return Path(self.run_dir)

    @property
    def raw_path(self) -> Path:
        return Path(self.raw_dir)

    @property
    def processed_path(self) -> Path:
        return Path(self.processed_dir)

    @property
    def paper_export_path(self) -> Path:
        return Path(self.paper_export_dir)

    @property
    def logs_path(self) -> Path:
        return Path(self.logs_dir)

    @property
    def manifest_file(self) -> Path:
        return Path(self.manifest_path)

    def raw_file_path(self, test_id: str) -> Path:
        return self.raw_path / RAW_FILE_NAMES[test_id]

    def metadata_lines(self, test_id: str, project_scope: str) -> List[str]:
        return [
            f"# run_id: {self.run_id}",
            f"# created_at: {self.created_at}",
            f"# setting_id: {self.setting_id}",
            f"# objective: {self.objective}",
            f"# test_id: {test_id}",
            f"# project_scope: {project_scope}",
            f"# base_project_id: {self.base_project_id}",
        ]


def _sanitize_fragment(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", value.strip())
    return cleaned.strip("-") or "run"


def _normalize_path_string(value: str) -> str:
    text = str(value)
    if os.name == "nt":
        match = re.match(r"^/mnt/([A-Za-z])(\/.*)?$", text)
        if match:
            drive = match.group(1).upper()
            remainder = (match.group(2) or "").lstrip("/")
            if not remainder:
                return f"{drive}:\\"
            return str(PureWindowsPath(f"{drive}:\\", *remainder.split("/")))
        return text

    if re.match(r"^[A-Za-z]:[\\/]", text):
        windows_path = PureWindowsPath(text)
        drive = windows_path.drive.rstrip(":").lower()
        parts = list(windows_path.parts[1:])
        return str(Path("/mnt") / drive / Path(*parts))
    return text


def _detect_git_revision() -> str:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
            cwd=ROOT_DIR,
        )
    except Exception:
        return "unknown"
    return result.stdout.strip() or "unknown"


def create_run_context(
    setting_id: str,
    objective: str,
    tests_requested: List[str],
    base_project_id: str,
    fixed_assumptions: Dict[str, Any],
    run_label: Optional[str] = None,
    notes: str = "",
) -> RunContext:
    created_at = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    tests_fragment = "-".join(_sanitize_fragment(test_id) for test_id in tests_requested)
    run_id_parts = [timestamp, setting_id, objective, tests_fragment]
    if run_label:
        run_id_parts.append(_sanitize_fragment(run_label))
    run_id = "-".join(run_id_parts)

    run_dir = RUNS_DIR / run_id
    raw_dir = run_dir / "raw"
    processed_dir = run_dir / "processed"
    paper_export_dir = run_dir / "paper_export"
    logs_dir = run_dir / "logs"
    for path in (raw_dir, processed_dir, paper_export_dir, logs_dir):
        path.mkdir(parents=True, exist_ok=False)

    context = RunContext(
        run_id=run_id,
        created_at=created_at,
        setting_id=setting_id,
        objective=objective,
        tests_requested=list(tests_requested),
        base_project_id=base_project_id,
        fixed_assumptions=dict(fixed_assumptions),
        source_code_version=_detect_git_revision(),
        notes=notes,
        root_dir=str(ROOT_DIR),
        run_dir=str(run_dir),
        raw_dir=str(raw_dir),
        processed_dir=str(processed_dir),
        paper_export_dir=str(paper_export_dir),
        logs_dir=str(logs_dir),
        manifest_path=str(run_dir / "run_manifest.json"),
    )
    write_manifest(context)
    return context


def write_manifest(context: RunContext):
    context.manifest_file.parent.mkdir(parents=True, exist_ok=True)
    context.manifest_file.write_text(
        json.dumps(asdict(context), indent=2),
        encoding="utf-8",
    )


def load_run_context(run_id: str) -> RunContext:
    manifest_path = RUNS_DIR / run_id / "run_manifest.json"
    if not manifest_path.exists():
        archived_manifest = ARCHIVED_RUNS_DIR / run_id / "run_manifest.json"
        if archived_manifest.exists():
            manifest_path = archived_manifest
        else:
            raise ValueError(f"Run manifest not found for run_id={run_id}")
    if not manifest_path.exists():
        raise ValueError(f"Run manifest not found for run_id={run_id}")
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    actual_run_dir = manifest_path.parent
    payload["run_dir"] = str(actual_run_dir)
    payload["raw_dir"] = str(actual_run_dir / "raw")
    payload["processed_dir"] = str(actual_run_dir / "processed")
    payload["paper_export_dir"] = str(actual_run_dir / "paper_export")
    payload["logs_dir"] = str(actual_run_dir / "logs")
    payload["manifest_path"] = str(manifest_path)
    return RunContext(**payload)
