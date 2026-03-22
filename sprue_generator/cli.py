"""CLI entry point for sprue-generator."""

import argparse
import sys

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
        help="OBJ files to process",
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

    args = parser.parse_args()

    # Load and analyze all inputs
    analyses = []
    for path in args.inputs:
        print(f"Loading {path}...")
        try:
            analysis = load_and_analyze(path, scale=args.scale)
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
    )

    print(f"Components: {', '.join(components.keys())}")
    print()

    # Export
    export_auto(components, args.output)


if __name__ == "__main__":
    main()
