"""
Path management utility for Materials-MCP.
Centralizes workspace and artifact path resolution to guarantee
reproducible file storage for build123d, Gmsh, and CalculiX.
"""

from datetime import datetime
from pathlib import Path
import re
from typing import Optional

# Anchored to the Materials-MCP project root directory
PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent

# Base directory for all simulation runs & persistent outputs
ARTIFACTS_DIR: Path = PROJECT_ROOT / "artifacts"


def _validate_segment(value: str, label: str) -> str:
    """Reject empty values or path-traversal segments."""
    if not value or "/" in value or "\\" in value or value in {".", ".."} or ".." in value:
        raise ValueError(f"Invalid {label}: {value!r}")
    return value


def _sanitize_object_slug(object_name: str) -> str:
    """Sanitize an object name into a lowercase alphanumeric + underscore slug."""
    if not isinstance(object_name, str):
        raise ValueError(f"Invalid object_name: {object_name!r}")
    _validate_segment(object_name, "object_name")
    slug = re.sub(r"[^a-z0-9]+", "_", object_name.lower()).strip("_")
    if not slug:
        raise ValueError(f"Invalid object_name: {object_name!r}")
    return slug


def _next_semantic_run_id(base_dir: Path, slug: str) -> str:
    """Generate the next YYYYMMDD_NNN_<slug> run ID in base_dir."""
    today = datetime.now().strftime("%Y%m%d")
    pattern = re.compile(rf"^{today}_(\d+)_.+$")
    max_counter = 0
    for entry in base_dir.iterdir():
        if not entry.is_dir():
            continue
        match = pattern.match(entry.name)
        if match:
            max_counter = max(max_counter, int(match.group(1)))
    return f"{today}_{max_counter + 1:03d}_{slug}"


def get_artifacts_dir() -> Path:
    """Return base artifacts directory, ensuring it exists."""
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    return ARTIFACTS_DIR


def _runs_base_dir(user_id: Optional[str] = None) -> Path:
    """Return the parent directory for run folders (optionally scoped by user_id)."""
    base_dir = get_artifacts_dir()
    if user_id is None:
        return base_dir
    safe_user = _validate_segment(user_id, "user_id")
    runs_dir = base_dir / "users" / safe_user / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)
    return runs_dir


def get_run_directory(
    run_id: Optional[str] = None,
    update_latest: bool = True,
    user_id: Optional[str] = None,
    object_name: Optional[str] = None,
) -> Path:
    """
    Creates and returns an isolated directory for a simulation run.

    Args:
        run_id: Custom name for the run folder (e.g. 'run_001', 'latest').
                If None and object_name is provided, uses 'YYYYMMDD_NNN_<slug>'.
                Otherwise defaults to timestamped 'run_YYYYMMDD_HHMMSS_%f'.
        update_latest: If True and run_id != 'latest', updates the 'latest'
                       symlink to point to this new run directory.
        user_id: Optional user identifier for multi-tenant isolation under
                 artifacts/users/{user_id}/runs/.
        object_name: Optional human-readable object name used to generate a
                     semantic Run Package directory (YYYYMMDD_NNN_<object_slug>).

    Returns:
        Path object pointing to the created run directory.
    """
    base_dir = _runs_base_dir(user_id=user_id)

    if run_id is None:
        if object_name is not None:
            slug = _sanitize_object_slug(object_name)
            run_id = _next_semantic_run_id(base_dir, slug)
        else:
            run_id = f"run_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}"
    else:
        run_id = _validate_segment(run_id, "run_id")

    run_dir = base_dir / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    if update_latest and run_id != "latest":
        latest_link = base_dir / "latest"
        try:
            if latest_link.is_symlink() or latest_link.exists():
                latest_link.unlink()
            latest_link.symlink_to(run_dir.resolve(), target_is_directory=True)
        except OSError:
            pass

    return run_dir


def resolve_run_directory(run_id: str, user_id: Optional[str] = None) -> Path:
    """Resolve an existing run directory safely without creating it."""
    safe_run = _validate_segment(run_id, "run_id")
    base_dir = _runs_base_dir(user_id=user_id).resolve()
    run_dir = (base_dir / safe_run).resolve()
    if run_dir.parent != base_dir:
        raise ValueError(f"Invalid run_id path: {run_id!r}")
    if not run_dir.is_dir():
        raise FileNotFoundError(f"Run directory not found: {run_id}")
    return run_dir
