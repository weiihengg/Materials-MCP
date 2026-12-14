"""Parse CalculiX .dat output for peak displacement, Von Mises stress, Safety Factor, and Verdict."""

import math
from pathlib import Path
from typing import Any


def parse_dat_results(
    dat_path: Path,
    yield_mpa: float,
    required_sf: float = 2.0,
    elements_by_body: dict[str, list[int]] | None = None,
    yield_by_body: dict[str, float] | None = None,
    bbox_diagonal_mm: float | None = None,
) -> dict[str, Any]:
    """
    Parse simulation.dat and compute Safety Factor = yield_mpa / max_von_mises_mpa.
    Enforces a rigid-body motion displacement guard and computes per-body verdicts
    when elements_by_body and yield_by_body are supplied.
    """
    if not dat_path.exists():
        raise FileNotFoundError(f"Solver output not found: {dat_path}")
    if yield_mpa <= 0:
        raise ValueError(f"yield_mpa must be positive, got {yield_mpa}")

    elem_to_body: dict[int, str] = {}
    max_vm_by_body: dict[str, float] = {}
    if elements_by_body:
        for body_id, eids in elements_by_body.items():
            max_vm_by_body[body_id] = 0.0
            for eid in eids:
                elem_to_body[int(eid)] = body_id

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
                    eid = int(parts[0])
                    sxx, syy, szz = float(parts[2]), float(parts[3]), float(parts[4])
                    sxy, sxz, syz = float(parts[5]), float(parts[6]), float(parts[7])
                    vm = (
                        0.5 * ((sxx - syy) ** 2 + (syy - szz) ** 2 + (szz - sxx) ** 2 + 6.0 * (sxy**2 + sxz**2 + syz**2))
                    ) ** 0.5
                    if vm > max_von_mises:
                        max_von_mises = vm
                    body_id = elem_to_body.get(eid)
                    if body_id is not None and vm > max_vm_by_body[body_id]:
                        max_vm_by_body[body_id] = vm
                except ValueError:
                    pass

    disp_limit_mm = (
        min(10.0 * float(bbox_diagonal_mm), 1e5)
        if bbox_diagonal_mm is not None and bbox_diagonal_mm > 0
        else 1e5
    )
    if not math.isfinite(max_displacement) or max_displacement > disp_limit_mm:
        raise RuntimeError(
            f"RIGID_BODY_MOTION: Peak displacement {max_displacement:.4g} mm exceeds "
            f"sanity limit {disp_limit_mm:.4g} mm (disconnected or under-constrained body)."
        )

    by_body: dict[str, dict[str, Any]] = {}
    if elements_by_body and yield_by_body:
        min_sf = float("inf")
        for body_id in sorted(elements_by_body):
            b_yield = float(yield_by_body.get(body_id, yield_mpa))
            if b_yield <= 0:
                raise ValueError(f"yield_mpa for {body_id} must be positive, got {b_yield}")
            b_vm = max_vm_by_body.get(body_id, 0.0)
            b_sf = b_yield / b_vm if b_vm > 0 else float("inf")
            if b_sf < min_sf:
                min_sf = b_sf
            by_body[body_id] = {
                "max_von_mises_mpa": round(b_vm, 2),
                "yield_mpa": b_yield,
                "safety_factor": round(b_sf, 2) if math.isfinite(b_sf) else float("inf"),
                "verdict": "PASS" if b_sf >= required_sf else "FAIL",
            }
        safety_factor = min_sf
    else:
        safety_factor = float(yield_mpa) / max_von_mises if max_von_mises > 0 else float("inf")

    verdict = "PASS" if safety_factor >= required_sf else "FAIL"

    result: dict[str, Any] = {
        "max_displacement_mm": round(max_displacement, 4),
        "max_von_mises_mpa": round(max_von_mises, 2),
        "yield_mpa": float(yield_mpa),
        "required_safety_factor": float(required_sf),
        "safety_factor": round(safety_factor, 2) if math.isfinite(safety_factor) else float("inf"),
        "verdict": verdict,
    }
    if by_body:
        result["by_body"] = by_body
    return result
