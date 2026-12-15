"""High-level assembly: builds the complete sprue tree from analyzed meshes."""

import math
import numpy as np
import trimesh

from .mesh_analysis import MeshAnalysis
from .primitives import tapered_cylinder, funnel, oriented_cylinder
from .sizing import TreeSizing, compute_sizing
from .layout import compute_radial_positions, transform_pattern


def _ray_hit_surface(
    pattern: trimesh.Trimesh,
    origin: np.ndarray,
    direction: np.ndarray,
    penetration: float = 0.0,
) -> np.ndarray | None:
    """Cast a ray and return a point slightly past the surface hit.

    Args:
        penetration: Distance to extend past the surface along the ray direction,
                     so the cylinder overlaps the mesh rather than leaving a gap.

    Returns None if no hit.
    """
    direction = np.asarray(direction, dtype=float)
    length = np.linalg.norm(direction)
    if length < 1e-10:
        return None
    direction_norm = direction / length

    locations, _, _ = pattern.ray.intersects_location(
        ray_origins=[origin],
        ray_directions=[direction_norm],
    )
    if len(locations) == 0:
        return None

    # Return the closest hit to origin, pushed past the surface
    dists = np.linalg.norm(locations - origin, axis=1)
    hit = locations[np.argmin(dists)]
    return hit + direction_norm * penetration


def build_tree(
    analyses: list[MeshAnalysis],
    scale: float = 1.0,
    metal_density: float = 7.0,
    include_patterns: bool = False,
    cup_diameter_override: float | None = None,
    num_tiers: int = 1,
) -> dict[str, trimesh.Trimesh]:
    """Build the complete sprue tree.

    Args:
        analyses: List of MeshAnalysis objects (already scaled).
        scale: mesh_units_per_mm (already applied during analysis).
        metal_density: Metal density in g/cm^3.
        include_patterns: Whether to include the pattern objects in output.
        cup_diameter_override: Override cup top diameter in mm.
        num_tiers: Number of vertical tiers to arrange patterns on.

    Returns:
        Dict mapping component name to trimesh mesh.
    """
    total_volume = sum(a.volume_mm3 for a in analyses)
    max_height = max(a.height_mm for a in analyses)
    max_width = max(
        float(np.max(a.bounding_box[1, :2] - a.bounding_box[0, :2])) for a in analyses
    )
    total_gates = sum(max(1, len(a.gate_candidates)) for a in analyses)

    sizing = compute_sizing(
        total_volume_mm3=total_volume,
        max_object_height_mm=max_height,
        max_object_width_mm=max_width,
        num_gates=max(1, total_gates // len(analyses)),
        metal_density=metal_density,
        num_objects=len(analyses),
    )

    if cup_diameter_override is not None:
        sizing.cup_diameter = cup_diameter_override
        sizing.cup_height = cup_diameter_override * 0.6

    # Split analyses across tiers
    num_tiers = max(1, min(num_tiers, len(analyses)))
    per_tier = math.ceil(len(analyses) / num_tiers)
    tiers = []
    for t in range(num_tiers):
        start = t * per_tier
        end = min(start + per_tier, len(analyses))
        if start < len(analyses):
            tiers.append(analyses[start:end])

    # Compute tier spacing: just enough for object + gate gap + runner slope drop
    runner_horizontal = (sizing.sprue_diameter_top / 2) + sizing.runner_length
    runner_drop = runner_horizontal * np.tan(np.radians(20))
    gate_gap = sizing.runner_diameter * 0.75
    tier_spacing = max_height + gate_gap + runner_drop
    if len(tiers) > 1:
        tier_spacing += max_height * 0.25

    # Top tier runner is at z=0, each tier below is shifted down
    tier_runner_zs = [0.0 - t * tier_spacing for t in range(len(tiers))]

    # Sprue extends from above the top tier to below the bottom tier
    sprue_top_z = sizing.sprue_height  # cup sits here
    sprue_bottom_z = tier_runner_zs[-1] - sizing.runner_diameter / 2

    components: dict[str, trimesh.Trimesh] = {}

    # Central sprue
    sprue_total_height = sprue_top_z - sprue_bottom_z
    sprue = tapered_cylinder(
        radius_bottom=sizing.sprue_diameter_bottom / 2,
        radius_top=sizing.sprue_diameter_top / 2,
        height=sprue_total_height,
    )
    sprue.apply_translation([0, 0, sprue_bottom_z])
    components["central_sprue"] = sprue

    # Pouring cup at top of sprue
    cup = funnel(
        radius_bottom=sizing.sprue_diameter_top / 2,
        radius_top=sizing.cup_diameter / 2,
        height=sizing.cup_height,
    )
    cup.apply_translation([0, 0, sprue_top_z])
    components["pouring_cup"] = cup

    # Build each tier
    global_idx = 0
    for tier_idx, (tier_analyses, runner_z) in enumerate(zip(tiers, tier_runner_zs)):
        # Stagger alternating tiers by half an angle step for better shell clearance
        n_in_tier = len(tier_analyses)
        angle_offset = (math.pi / n_in_tier) if (tier_idx % 2 == 1 and n_in_tier > 1) else 0.0

        positions = compute_radial_positions(
            tier_analyses, sizing, runner_z=runner_z, angle_offset=angle_offset,
        )

        for i, pos in enumerate(positions):
            analysis = pos["analysis"]
            comp_idx = global_idx + i

            # Gate drop point is where the vertical gate will be
            gate_drop = pos["runner_end"].copy()

            # Runner from sprue edge to far side of gate
            runner_dir = gate_drop - pos["runner_start"]
            runner_dir_norm = runner_dir / np.linalg.norm(runner_dir)

            # Start at sprue edge (pull back from center to surface)
            runner_start = np.array([0.0, 0.0, gate_drop[2]])  # sprue center
            # End extends one gate radius past the drop point (to the far edge)
            runner_end = gate_drop + runner_dir_norm * (sizing.runner_diameter / 2)

            # Slope runners downward at 20 degrees from the sprue to the gate
            r_horizontal = np.linalg.norm(runner_end[:2] - runner_start[:2])
            r_drop = r_horizontal * np.tan(np.radians(20))
            runner_end[2] -= r_drop

            # Transform pattern to its position, shifted down to account for runner slope
            pos_shifted = {**pos, "position": pos["position"].copy()}
            pos_shifted["position"][2] -= r_drop
            pattern_mesh = transform_pattern(analysis, pos_shifted)

            # Penetration depth: push cylinders slightly into the mesh so they overlap
            penetration = np.linalg.norm(pattern_mesh.bounding_box.extents) * 0.03

            runner = oriented_cylinder(
                start=runner_start,
                end=runner_end,
                radius=sizing.runner_diameter / 2,
            )
            components[f"runner_{comp_idx}"] = runner

            # Vertical gate rod going straight down from above the pattern center
            pattern_center_xy = pattern_mesh.centroid[:2]
            gate_top_z = runner_end[2]  # start at the runner end height
            gate_top = np.array([pattern_center_xy[0], pattern_center_xy[1], gate_top_z])
            gate_dir = np.array([0.0, 0.0, -1.0])
            hit = _ray_hit_surface(pattern_mesh, gate_top, gate_dir, penetration)
            gate_bottom = hit if hit is not None else np.array([gate_top[0], gate_top[1], pattern_mesh.bounds[1, 2]])

            gate = oriented_cylinder(
                start=gate_top,
                end=gate_bottom,
                radius=sizing.gate_diameter / 2,
            )
            if len(gate.vertices) > 0:
                components[f"gate_{comp_idx}"] = gate

            # Vents: from pattern surface up into the cup rim
            cup_top_z = sprue_top_z + sizing.cup_height
            cup_rim_radius = sizing.cup_diameter / 2
            vent_candidates = analysis.vent_candidates
            for vi, vent_pt_local in enumerate(vent_candidates):
                original_centroid = analysis.mesh.centroid
                offset = pattern_mesh.centroid - original_centroid
                vent_target = vent_pt_local + offset

                # Aim at the cup rim
                vent_xy = vent_target[:2]
                vent_xy_dist = np.linalg.norm(vent_xy)
                if vent_xy_dist > 1e-10:
                    rim_direction = vent_xy / vent_xy_dist
                else:
                    rim_direction = np.array([1.0, 0.0])
                vent_top = np.array([
                    rim_direction[0] * cup_rim_radius * 0.8,
                    rim_direction[1] * cup_rim_radius * 0.8,
                    cup_top_z,
                ])

                # Raycast from vent_top down toward pattern to find surface hit, with overlap
                vent_dir = vent_target - vent_top
                hit = _ray_hit_surface(pattern_mesh, vent_top, vent_dir, penetration)
                vent_bottom = hit if hit is not None else vent_target

                vent = oriented_cylinder(
                    start=vent_bottom,
                    end=vent_top,
                    radius=sizing.vent_diameter / 2,
                )
                if len(vent.vertices) > 0:
                    components[f"vent_{comp_idx}_{vi}"] = vent

            # Include pattern if requested
            if include_patterns:
                components[f"pattern_{comp_idx}"] = pattern_mesh

        global_idx += len(tier_analyses)

    return components
