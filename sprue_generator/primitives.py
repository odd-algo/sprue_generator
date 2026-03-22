"""Watertight mesh primitive builders for sprue tree components."""

import numpy as np
import trimesh


def cylinder(radius: float, height: float, sections: int = 32) -> trimesh.Trimesh:
    """Create a watertight cylinder centered at origin, extending along +Z."""
    mesh = trimesh.creation.cylinder(radius=radius, height=height, sections=sections)
    # trimesh centers cylinders at origin; shift so bottom is at z=0
    mesh.apply_translation([0, 0, height / 2])
    return mesh


def tapered_cylinder(
    radius_bottom: float,
    radius_top: float,
    height: float,
    sections: int = 32,
) -> trimesh.Trimesh:
    """Create a watertight tapered cylinder (truncated cone), bottom at z=0."""
    # Build as a surface of revolution
    angles = np.linspace(0, 2 * np.pi, sections, endpoint=False)
    cos_a = np.cos(angles)
    sin_a = np.sin(angles)

    # Bottom ring, top ring, bottom center, top center
    verts_bottom = np.column_stack([radius_bottom * cos_a, radius_bottom * sin_a, np.zeros(sections)])
    verts_top = np.column_stack([radius_top * cos_a, radius_top * sin_a, np.full(sections, height)])
    center_bottom = np.array([[0, 0, 0]])
    center_top = np.array([[0, 0, height]])

    vertices = np.vstack([verts_bottom, verts_top, center_bottom, center_top])
    # Indices: bottom ring 0..s-1, top ring s..2s-1, bottom center 2s, top center 2s+1
    s = sections
    cb = 2 * s
    ct = 2 * s + 1

    faces = []
    for i in range(s):
        j = (i + 1) % s
        # Side quads as two triangles
        faces.append([i, j, s + j])
        faces.append([i, s + j, s + i])
        # Bottom cap
        faces.append([cb, j, i])
        # Top cap
        faces.append([ct, s + i, s + j])

    return trimesh.Trimesh(vertices=vertices, faces=np.array(faces), process=True)


def funnel(
    radius_bottom: float,
    radius_top: float,
    height: float,
    lip_height: float | None = None,
    sections: int = 32,
) -> trimesh.Trimesh:
    """Create a funnel/pouring cup shape: flared cylinder with optional lip.

    Bottom at z=0. radius_top > radius_bottom for a standard funnel shape.
    If lip_height is given, a short straight section is added at the top.
    """
    if lip_height is None:
        lip_height = height * 0.1

    flare_height = height - lip_height

    angles = np.linspace(0, 2 * np.pi, sections, endpoint=False)
    cos_a = np.cos(angles)
    sin_a = np.sin(angles)

    # Three rings: bottom, flare-top, lip-top
    verts_bottom = np.column_stack(
        [radius_bottom * cos_a, radius_bottom * sin_a, np.zeros(sections)]
    )
    verts_flare = np.column_stack(
        [radius_top * cos_a, radius_top * sin_a, np.full(sections, flare_height)]
    )
    verts_lip = np.column_stack(
        [radius_top * cos_a, radius_top * sin_a, np.full(sections, height)]
    )
    center_bottom = np.array([[0, 0, 0]])
    center_top = np.array([[0, 0, height]])

    vertices = np.vstack([verts_bottom, verts_flare, verts_lip, center_bottom, center_top])
    s = sections
    cb = 3 * s
    ct = 3 * s + 1

    faces = []
    for i in range(s):
        j = (i + 1) % s
        # Lower flare section
        faces.append([i, j, s + j])
        faces.append([i, s + j, s + i])
        # Upper lip section
        faces.append([s + i, s + j, 2 * s + j])
        faces.append([s + i, 2 * s + j, 2 * s + i])
        # Bottom cap
        faces.append([cb, j, i])
        # Top cap
        faces.append([ct, 2 * s + i, 2 * s + j])

    return trimesh.Trimesh(vertices=vertices, faces=np.array(faces), process=True)


def oriented_cylinder(
    start: np.ndarray,
    end: np.ndarray,
    radius: float,
    sections: int = 16,
) -> trimesh.Trimesh:
    """Create a cylinder between two 3D points."""
    start = np.asarray(start, dtype=float)
    end = np.asarray(end, dtype=float)
    direction = end - start
    length = np.linalg.norm(direction)
    if length < 1e-10:
        return trimesh.Trimesh()

    mesh = cylinder(radius, length, sections)

    # Rotate from +Z to direction
    z_axis = np.array([0, 0, 1.0])
    direction_norm = direction / length

    # Rotation matrix from z to direction
    if np.allclose(direction_norm, z_axis):
        rotation = np.eye(4)
    elif np.allclose(direction_norm, -z_axis):
        rotation = trimesh.transformations.rotation_matrix(np.pi, [1, 0, 0])
    else:
        axis = np.cross(z_axis, direction_norm)
        axis = axis / np.linalg.norm(axis)
        angle = np.arccos(np.clip(np.dot(z_axis, direction_norm), -1, 1))
        rotation = trimesh.transformations.rotation_matrix(angle, axis)

    mesh.apply_transform(rotation)
    mesh.apply_translation(start)
    return mesh
