"""Radial layout of pattern objects around central sprue."""

import math
import numpy as np
import trimesh

from .mesh_analysis import MeshAnalysis
from .sizing import TreeSizing


def compute_radial_positions(
    analyses: list[MeshAnalysis],
    sizing: TreeSizing,
    clearance: float | None = None,
    runner_z: float = 0.0,
    angle_offset: float = 0.0,
) -> list[dict]:
    """Compute position and orientation for each object around the sprue.

    Args:
        analyses: List of MeshAnalysis for this tier.
        sizing: Tree sizing parameters.
        clearance: Minimum clearance between objects.
        runner_z: Z height where runners connect to the sprue for this tier.
        angle_offset: Radial angle offset in radians (to stagger tiers).

    Returns list of dicts with keys:
        - 'angle': radial angle in radians
        - 'position': (x, y, z) center of the object in the tree
        - 'runner_start': (x, y, z) where runner meets the sprue
        - 'runner_end': (x, y, z) where runner meets the object region
        - 'analysis': the MeshAnalysis
    """
    n = len(analyses)
    angles = np.linspace(0, 2 * np.pi, n, endpoint=False) + angle_offset

    sprue_radius = sizing.sprue_diameter_top / 2
    if clearance is None:
        clearance = sizing.runner_diameter

    positions = []
    for i, (angle, analysis) in enumerate(zip(angles, analyses)):
        cos_a = math.cos(angle)
        sin_a = math.sin(angle)

        # Runner length from sprue to the gate drop point
        runner_length = sizing.runner_length

        # Object center is past the runner end, offset by half its width
        obj_half_width = (analysis.bounding_box[1, 0] - analysis.bounding_box[0, 0]) / 2
        gate_drop_dist = sprue_radius + runner_length
        obj_dist = gate_drop_dist  # object centered under the gate drop

        obj_x = obj_dist * cos_a
        obj_y = obj_dist * sin_a

        # Object hangs below the runner with a gap for the gate rod
        gate_gap = sizing.runner_diameter * 0.75
        obj_z = runner_z - analysis.height_mm - gate_gap

        # Runner starts at sprue center, ends at gate drop point (above object)
        runner_start = np.array([0.0, 0.0, runner_z])
        runner_end = np.array([gate_drop_dist * cos_a, gate_drop_dist * sin_a, runner_z])

        positions.append({
            "angle": angle,
            "position": np.array([obj_x, obj_y, obj_z]),
            "runner_start": runner_start,
            "runner_end": runner_end,
            "analysis": analysis,
        })

    return positions


def transform_pattern(analysis: MeshAnalysis, position: dict) -> trimesh.Trimesh:
    """Move and orient a pattern mesh to its layout position.

    Centers the mesh at the layout position, with its top at the runner Z level.
    """
    mesh = analysis.mesh.copy()

    # Center mesh at origin first
    current_centroid = mesh.centroid.copy()
    mesh.apply_translation(-current_centroid)

    # Place at the layout position
    target = position["position"].copy()
    bounds = mesh.bounds
    mesh_top_z = bounds[1, 2]
    # Shift so the mesh top is at position Z + height (position already accounts for gap)
    target[2] = position["position"][2] - bounds[0, 2]

    mesh.apply_translation(target)
    return mesh
