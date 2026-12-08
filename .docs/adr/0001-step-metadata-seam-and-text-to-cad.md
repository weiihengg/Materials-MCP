# Decouple CAD and FEA Behind `geometry.step` + `metadata.json` and Integrate `text-to-cad`

`earthtojake/text-to-cad` uses `build123d` + OpenCASCADE under the hood (matching our existing kernel) and exports `.step` files. We will integrate `text-to-cad` directly on top of our `build123d` architecture and decouple Stage 1 (`cad/`) from Stage 2 (`preview/`, `meshing/`, `deck/`, `solver/`) behind an explicit `geometry.step` + `metadata.json` contract (face centroids, normals, areas, and bounds).

## Consequences

- `meshing/` and `preview/` do not depend on how a `.step` file was produced, allowing both catalog templates and `text-to-cad` scripts to share the exact same FEA pipeline.
- OpenCASCADE/Gmsh face renumbering on STEP export/import is resolved deterministically by matching Gmsh faces against `metadata.json` geometric descriptors.
- `earthtojake/text-to-cad` targets Python 3.11+, so runtime/CI alignment with Python 3.11+ should be planned when integrating its skills package.
