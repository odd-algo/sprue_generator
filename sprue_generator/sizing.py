"""Casting engineering rules for sizing sprue tree components."""

from dataclasses import dataclass
import math


@dataclass
class TreeSizing:
    """All dimensions in mm."""

    sprue_diameter_bottom: float
    sprue_diameter_top: float
    sprue_height: float
    runner_diameter: float
    runner_length: float
    gate_diameter: float
    gate_length: float
    vent_diameter: float
    vent_length: float
    cup_diameter: float
    cup_height: float


def compute_sizing(
    total_volume_mm3: float,
    max_object_height_mm: float,
    max_object_width_mm: float,
    num_gates: int = 2,
    metal_density: float = 7.0,
    num_objects: int = 1,
) -> TreeSizing:
    """Compute sprue tree dimensions from casting parameters.

    All sizes are proportional to the object — no absolute minimums that
    would dwarf small patterns.

    Args:
        total_volume_mm3: Total volume of all pattern objects in mm^3.
        max_object_height_mm: Height of tallest object in mm.
        max_object_width_mm: Max XY extent of any object in mm.
        num_gates: Number of gates per object.
        metal_density: Metal density in g/cm^3 (default 7.0 for bronze-ish).
        num_objects: Number of pattern objects.
    """
    h = max_object_height_mm
    w = max_object_width_mm
    characteristic = max(h, w)

    # Sprue diameter: ~25% of object width, or volume-based, whichever is larger
    casting_weight_g = total_volume_mm3 * 1e-3 * metal_density
    sprue_d_volume = 1.0 * math.sqrt(max(0.001, casting_weight_g / metal_density))
    sprue_d_proportional = characteristic * 0.15
    sprue_d = max(sprue_d_volume, sprue_d_proportional)

    # Taper: 15% wider at top
    sprue_d_top = sprue_d * 1.15
    sprue_d_bottom = sprue_d

    # Sprue height: just tall enough above the runner for the cup
    sprue_height = sprue_d * 1.0

    # Runner: 70% of sprue diameter, length ~ quarter object width
    runner_d = sprue_d * 0.7
    runner_length = max(w * 0.5, sprue_d * 1.25)

    # Gate: choke area from runner
    runner_area = math.pi * (runner_d / 2) ** 2
    gate_area = runner_area / max(1, num_gates)
    gate_d = 2.0 * math.sqrt(gate_area / math.pi)
    gate_length = gate_d * 2.0

    # Vent: 30% of gate diameter
    vent_d = gate_d * 0.3
    vent_length = h * 0.5

    # Pouring cup: 2.5x sprue top diameter
    cup_d = sprue_d_top * 2.5
    cup_height = cup_d * 0.6

    return TreeSizing(
        sprue_diameter_bottom=sprue_d_bottom,
        sprue_diameter_top=sprue_d_top,
        sprue_height=sprue_height,
        runner_diameter=runner_d,
        runner_length=runner_length,
        gate_diameter=gate_d,
        gate_length=gate_length,
        vent_diameter=vent_d,
        vent_length=vent_length,
        cup_diameter=cup_d,
        cup_height=cup_height,
    )
