"""Parse CalculiX .dat output for peak displacement, Von Mises stress, Safety Factor, and Verdict."""

from pathlib import Path
from typing import Any


def parse_dat_results(
    dat_path: Path,
    yield_mpa: float,
    required_sf: float = 2.0,
) -> dict[str, Any]:
    """
    Parse simulation.dat and compute Safety Factor = yield_mpa / max_von_mises_mpa.
    """
    if not dat_path.exists():
        raise FileNotFoundError(f"Solver output not found: {dat_path}")
    if yield_mpa <= 0:
        raise ValueError(f"yield_mpa must be positive, got {yield_mpa}")

    max_displacement = 0.0
    max_von_mises = 0.0
    in_displacements = False
    in_stresses = False

    for line in dat_path.read_text(encoding="utf-8", errors="replace").splitlines():
        lower = line.lower()
        if "displacements" in lower and "for set" in lower:
            in_displacements = True
            in_stresses = False
            continue
        if "stresses" in lower and "for set" in lower:
            in_stresses = True
            in_displacements = False
            continue

        if in_displacements and not line.strip().startswith("*"):
            parts = line.split()
            if len(parts) >= 4:
                try:
                    ux, uy, uz = float(parts[1]), float(parts[2]), float(parts[3])
                    mag = (ux * ux + uy * uy + uz * uz) ** 0.5
                    if mag > max_displacement:
                        max_displacement = mag
                except ValueError:
                    pass

        if in_stresses and not line.strip().startswith("*"):
            parts = line.split()
            if len(parts) >= 8:
                try:
                    sxx, syy, szz = float(parts[2]), float(parts[3]), float(parts[4])
                    sxy, sxz, syz = float(parts[5]), float(parts[6]), float(parts[7])
                    vm = (
                        0.5 * ((sxx - syy) ** 2 + (syy - szz) ** 2 + (szz - sxx) ** 2 + 6.0 * (sxy**2 + sxz**2 + syz**2))
                    ) ** 0.5
                    if vm > max_von_mises:
                        max_von_mises = vm
                except ValueError:
                    pass

    safety_factor = float(yield_mpa) / max_von_mises if max_von_mises > 0 else float("inf")
    verdict = "PASS" if safety_factor >= required_sf else "FAIL"

    return {
        "max_displacement_mm": round(max_displacement, 4),
        "max_von_mises_mpa": round(max_von_mises, 2),
        "yield_mpa": float(yield_mpa),
        "required_safety_factor": float(required_sf),
        "safety_factor": round(safety_factor, 2),
        "verdict": verdict,
    }
