"""Load OBJ meshes and analyze them for gate/vent placement."""

from dataclasses import dataclass, field
import numpy as np
import trimesh


@dataclass
class MeshAnalysis:
    """Analysis results for a single pattern mesh."""

    mesh: trimesh.Trimesh
    filepath: str
    bounding_box: np.ndarray  # (2, 3) min/max corners
    volume_mm3: float
    surface_area_mm2: float
    centroid: np.ndarray  # (3,)
    height_mm: float
    gate_candidates: np.ndarray = field(default_factory=lambda: np.empty((0, 3)))
    vent_candidates: np.ndarray = field(default_factory=lambda: np.empty((0, 3)))


def load_and_analyze(filepath: str, scale: float = 1.0) -> MeshAnalysis:
    """Load an OBJ file and compute analysis.

    Args:
        filepath: Path to OBJ file.
        scale: mesh_units_per_mm — multiply mesh coords by this to get mm.
    """
    mesh = trimesh.load(filepath, force="mesh")

    # Apply scale to convert to mm
    if scale != 1.0:
        mesh.apply_scale(scale)

    bounds = mesh.bounds  # (2, 3)
    volume = abs(mesh.volume) if mesh.is_volume else _estimate_volume(mesh)
    sa = mesh.area
    centroid = mesh.centroid.copy()
    height = bounds[1, 2] - bounds[0, 2]

    gate_pts = _find_gate_candidates(mesh)
    vent_pts = _find_vent_candidates(mesh)

    return MeshAnalysis(
        mesh=mesh,
        filepath=filepath,
        bounding_box=bounds,
        volume_mm3=volume,
        surface_area_mm2=sa,
        centroid=centroid,
        height_mm=height,
        gate_candidates=gate_pts,
        vent_candidates=vent_pts,
    )


def _estimate_volume(mesh: trimesh.Trimesh) -> float:
    """Rough volume estimate from bounding box for non-watertight meshes."""
    extents = mesh.bounding_box.extents
    # Assume ~40% fill factor
    return float(np.prod(extents) * 0.4)


def _find_gate_candidates(mesh: trimesh.Trimesh, bottom_fraction: float = 0.2) -> np.ndarray:
    """Find gate attachment candidates in the bottom portion of the mesh.

    Prefers vertices in thick sections facing outward/downward.
    Returns Nx3 array of candidate points.
    """
    verts = mesh.vertices
    z_min = verts[:, 2].min()
    z_max = verts[:, 2].max()
    z_threshold = z_min + (z_max - z_min) * bottom_fraction

    # Bottom vertices
    bottom_mask = verts[:, 2] <= z_threshold
    bottom_verts = verts[bottom_mask]

    if len(bottom_verts) == 0:
        # Fallback: use lowest point
        return verts[np.argmin(verts[:, 2])].reshape(1, 3)

    # Score by wall thickness using raycasting inward
    scores = np.zeros(len(bottom_verts))
    centroid_xy = mesh.centroid[:2]

    for i, v in enumerate(bottom_verts):
        # Direction from centroid toward vertex (outward)
        dir_xy = v[:2] - centroid_xy
        dist_xy = np.linalg.norm(dir_xy)
        if dist_xy < 1e-10:
            continue

        # Prefer lower Z and farther from center (thicker sections, better flow)
        z_score = 1.0 - (v[2] - z_min) / max(1e-10, z_threshold - z_min)
        radial_score = dist_xy / max(1e-10, np.linalg.norm(mesh.bounding_box.extents[:2]) / 2)
        scores[i] = z_score * 0.6 + radial_score * 0.4

    # Select top candidates, clustered with proportional spacing
    extent = max(1e-10, np.linalg.norm(mesh.bounding_box.extents))
    n_candidates = max(1, min(4, len(bottom_verts) // 10))
    candidates = _select_clustered(bottom_verts, scores, n_candidates, min_spacing=extent * 0.08)
    return candidates


def _find_vent_candidates(mesh: trimesh.Trimesh, n_max: int = 6) -> np.ndarray:
    """Find vent placement candidates at true local Z-maxima.

    A local Z-maximum is a vertex that is higher than all of its mesh-connected
    neighbors. These are the points where air would get trapped during casting
    (the fill direction is bottom-up).

    Returns Nx3 array of candidate points.
    """
    verts = mesh.vertices
    n_verts = len(verts)

    if n_verts == 0:
        return np.empty((0, 3))

    # Build vertex adjacency from faces
    # For each vertex, track whether it's higher than all neighbors
    is_local_max = np.ones(n_verts, dtype=bool)

    for face in mesh.faces:
        for j in range(3):
            a, b = face[j], face[(j + 1) % 3]
            # If a has a neighbor b that is higher or equal, a is not a local max
            if verts[b, 2] >= verts[a, 2]:
                is_local_max[a] = False
            if verts[a, 2] >= verts[b, 2]:
                is_local_max[b] = False

    local_max_indices = np.where(is_local_max)[0]

    if len(local_max_indices) == 0:
        # Fallback: highest point
        return verts[np.argmax(verts[:, 2])].reshape(1, 3)

    local_max_pts = verts[local_max_indices]

    # Score by Z-height — higher local maxima are more critical to vent
    z_min, z_max = verts[:, 2].min(), verts[:, 2].max()
    z_range = max(1e-10, z_max - z_min)
    scores = (local_max_pts[:, 2] - z_min) / z_range

    # Cluster with spacing proportional to the mesh size
    extent = max(1e-10, np.linalg.norm(mesh.bounding_box.extents))
    min_spacing = extent * 0.08

    candidates = _select_clustered(local_max_pts, scores, n_max, min_spacing=min_spacing)
    return candidates


def _select_clustered(
    points: np.ndarray, scores: np.ndarray, n: int, min_spacing: float
) -> np.ndarray:
    """Select n high-scoring points with minimum spacing between them."""
    if len(points) == 0:
        return np.empty((0, 3))

    order = np.argsort(-scores)
    selected = []

    for idx in order:
        pt = points[idx]
        # Check spacing against already selected
        too_close = False
        for s in selected:
            if np.linalg.norm(pt - s) < min_spacing:
                too_close = True
                break
        if not too_close:
            selected.append(pt.copy())
        if len(selected) >= n:
            break

    if not selected:
        selected.append(points[order[0]].copy())

    return np.array(selected)


def print_analysis(analysis: MeshAnalysis) -> None:
    """Print a human-readable analysis report."""
    print(f"File: {analysis.filepath}")
    print(f"  Bounding box: {analysis.bounding_box[0]} -> {analysis.bounding_box[1]}")
    print(f"  Height: {analysis.height_mm:.2f} mm")
    print(f"  Volume: {analysis.volume_mm3:.2f} mm^3")
    print(f"  Surface area: {analysis.surface_area_mm2:.2f} mm^2")
    print(f"  Centroid: {analysis.centroid}")
    print(f"  Gate candidates: {len(analysis.gate_candidates)}")
    for i, g in enumerate(analysis.gate_candidates):
        print(f"    [{i}] {g}")
    print(f"  Vent candidates: {len(analysis.vent_candidates)}")
    for i, v in enumerate(analysis.vent_candidates):
        print(f"    [{i}] {v}")
