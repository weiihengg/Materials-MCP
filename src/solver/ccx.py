"""Headless CalculiX CLI execution manager."""

import os
import subprocess
from pathlib import Path


def run_ccx(inp_path: Path, timeout_sec: int | None = None) -> Path:
    """
    Execute `ccx` on inp_path inside its parent directory and return simulation.dat path.
    Raises RuntimeError on timeout or non-zero exit code.
    """
    if timeout_sec is None:
        timeout_sec = int(os.environ.get("CCX_TIMEOUT_SEC", "120"))

    run_dir = inp_path.parent
    job_name = inp_path.stem
    dat_path = run_dir / f"{job_name}.dat"

    try:
        proc = subprocess.run(
            ["ccx", job_name],
            cwd=str(run_dir),
            capture_output=True,
            text=True,
            timeout=timeout_sec,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"SOLVER_TIMEOUT: ccx exceeded {timeout_sec}s") from exc

    if proc.returncode != 0 or not dat_path.exists():
        raise RuntimeError(
            f"SOLVER_DIVERGENCE: ccx exited with rc={proc.returncode}: {proc.stderr.strip()[:500]}"
        )

    return dat_path
