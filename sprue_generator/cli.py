"""CLI entry point for sprue-generator."""

import argparse
import sys
from pathlib import Path

from .mesh_analysis import load_and_analyze, print_analysis
from .sprue_tree import build_tree
from .export import export_auto


def main():
    parser = argparse.ArgumentParser(
        prog="sprue-generator",
        description="Generate sprue/gating systems for investment casting from OBJ meshes.",
    )
    parser.add_argument(
        "inputs",
        nargs="+",
        help="OBJ/STL files or directories containing them",
    )
    parser.add_argument(
        "--scale",
        type=float,
        default=1.0,
        help="Scale factor: mesh_units_per_mm (default: 1.0, meaning mesh is already in mm)",
    )
    parser.add_argument(
        "-o", "--output",
        default="sprue_tree.obj",
        help="Output file path (.obj or .stl)",
    )
    parser.add_argument(
        "--metal-density",
        type=float,
        default=7.0,
        help="Metal density in g/cm^3 (default: 7.0 for bronze)",
    )
    parser.add_argument(
        "--include-patterns",
        action="store_true",
        help="Include the original pattern objects in the output",
    )
    parser.add_argument(
        "--analyze-only",
        action="store_true",
        help="Only print mesh analysis, don't generate tree",
    )
    parser.add_argument(
        "--cup-diameter",
        type=float,
        default=None,
        help="Override pouring cup top diameter in mm (e.g. 165.1 for 6.5 inches)",
    )
    parser.add_argument(
        "--copies",
        type=int,
        default=1,
        help="Number of copies of each input pattern (default: 1)",
    )
    parser.add_argument(
        "--tiers",
        type=int,
        default=1,
        help="Number of vertical tiers to arrange patterns on (default: 1)",
    )
    parser.add_argument(
        "--exclude",
        nargs="+",
        default=[],
        metavar="TYPE",
        help="Component types to exclude (e.g. vent gate runner central_sprue pouring_cup pattern)",
    )

    args = parser.parse_args()

    # Expand directories into individual mesh files
    mesh_extensions = {".obj", ".stl"}
    file_paths = []
    for input_path in args.inputs:
        p = Path(input_path)
        if p.is_dir():
            found = sorted(f for f in p.iterdir() if f.suffix.lower() in mesh_extensions)
            if not found:
                print(f"No OBJ/STL files found in {p}", file=sys.stderr)
                sys.exit(1)
            file_paths.extend(found)
        else:
            file_paths.append(p)

    # Multiply file list if --copies > 1
    if args.copies > 1:
        file_paths = file_paths * args.copies

    # Load and analyze all inputs
    analyses = []
    for path in file_paths:
        print(f"Loading {path}...")
        try:
            analysis = load_and_analyze(str(path), scale=args.scale)
            analyses.append(analysis)
        except Exception as e:
            print(f"  Error loading {path}: {e}", file=sys.stderr)
            sys.exit(1)

    # Print analysis
    print()
    for a in analyses:
        print_analysis(a)
        print()

    if args.analyze_only:
        return

    # Build tree
    print("Building sprue tree...")
    components = build_tree(
        analyses,
        scale=args.scale,
        metal_density=args.metal_density,
        include_patterns=args.include_patterns,
        cup_diameter_override=args.cup_diameter,
        num_tiers=args.tiers,
    )

    print(f"Components: {', '.join(components.keys())}")
    print()

    # Filter out excluded component types
    if args.exclude:
        excluded = {t.lower() for t in args.exclude}
        components = {
            name: mesh for name, mesh in components.items()
            if not any(name.startswith(prefix) for prefix in excluded)
        }
        if excluded:
            print(f"Excluded types: {', '.join(sorted(excluded))}")
            print(f"Remaining components: {', '.join(components.keys())}")
            print()

    # Calculate total volume
    total_volume_mm3 = sum(
        abs(m.volume) if m.is_volume else 0.0 for m in components.values()
    )
    total_volume_cm3 = total_volume_mm3 / 1000.0
    total_volume_in3 = total_volume_cm3 / 16.387
    metal_weight_g = total_volume_cm3 * args.metal_density
    metal_weight_oz = metal_weight_g / 28.3495

    print(f"Total tree volume: {total_volume_mm3:.1f} mm³ ({total_volume_cm3:.2f} cm³ / {total_volume_in3:.2f} in³)")
    print(f"Estimated metal weight: {metal_weight_g:.1f} g ({metal_weight_oz:.2f} oz) at {args.metal_density} g/cm³")
    print()

    # Export
    export_auto(components, args.output)


if __name__ == "__main__":
    main()
