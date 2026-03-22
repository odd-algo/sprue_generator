# sprue_generator

A Python CLI tool that automatically generates sprue/gating systems for investment casting from OBJ mesh files. Given one or more 3D pattern files, it analyzes the geometry, computes engineering-appropriate dimensions, and outputs a complete sprue tree ready for 3D printing or mold manufacturing.

## Features

- Analyzes input meshes for volume, surface area, wall thickness, and optimal gate/vent locations
- Computes all component dimensions proportionally — scales from tiny jewelry to large castings
- Arranges multiple patterns radially around a central sprue
- Places gates at thick, bottom-facing sections and vents at local Z-maxima where air traps
- Exports to OBJ (with named component groups) or STL

## Installation

Requires Python >= 3.11.

```bash
# Using uv (recommended)
uv sync

# Or pip
pip install -e .

# With optional boolean mesh merging support
pip install -e ".[boolean]"

# With dev tools (pytest, black, ruff)
pip install -e ".[dev]"
```

## Usage

```bash
# Basic — single pattern, outputs sprue_tree.obj
sprue-generator pattern.obj

# Multiple patterns arranged radially
sprue-generator part1.obj part2.obj part3.obj

# Output as STL
sprue-generator pattern.obj -o output.stl

# Scale input (e.g. mesh is in cm, convert to mm)
sprue-generator pattern.obj --scale 10.0

# Set metal density in g/cm³ (default 7.0 for bronze)
sprue-generator pattern.obj --metal-density 8.9

# Include original pattern meshes in the output
sprue-generator pattern.obj --include-patterns

# Analyze geometry without generating a tree
sprue-generator pattern.obj --analyze-only
```

### CLI Options

| Option | Default | Description |
|---|---|---|
| `inputs` (positional) | — | One or more OBJ files to process |
| `-o`, `--output` | `sprue_tree.obj` | Output file path (`.obj` or `.stl`) |
| `--scale` | `1.0` | Scale factor (mesh units per mm) |
| `--metal-density` | `7.0` | Metal density in g/cm³ |
| `--include-patterns` | off | Include original patterns in output |
| `--analyze-only` | off | Print mesh analysis and exit |

## How It Works

1. **Load & Analyze** — Each OBJ file is loaded, scaled to mm, and analyzed for bounding box, volume, surface area, centroid, and candidate gate/vent attachment points.
2. **Sizing** — Component dimensions (sprue diameter, runner, gates, vents, pouring cup) are computed proportionally based on total casting volume, geometry, and metal density.
3. **Layout** — Patterns are arranged in a radial layout around the central sprue.
4. **Tree Generation** — Geometric primitives (tapered sprue, funnel cup, runners, gates, vents) are created and positioned. Raycasting ensures gates and vents properly intersect pattern surfaces.
5. **Export** — All components are written to OBJ (with named groups per component) or STL.

## Output Components

The generated sprue tree contains:

- **central_sprue** — Tapered conical channel
- **pouring_cup** — Funnel at the top of the sprue
- **runner_N** — Horizontal channels from sprue to each pattern
- **gate_N** — Vertical channels from runners into each pattern
- **vent_N_V** — Air escape channels from pattern surfaces upward
- **pattern_N** — Original patterns (when `--include-patterns` is used)

## Dependencies

| Package | Purpose |
|---|---|
| numpy >= 1.24 | Numerical computing |
| trimesh >= 4.0 | 3D mesh loading and geometry |
| scipy >= 1.10 | Scientific computing |
| rtree >= 1.0 | Spatial indexing |
| manifold3d >= 2.3 *(optional)* | Boolean mesh union for watertight export |
