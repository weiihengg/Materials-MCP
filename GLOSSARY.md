# Materials-MCP

A self-hosted Finite Element Analysis (FEA) domain where an AI agent translates an engineer's or product designer's structural question into verified 3D geometry, boundary conditions, and structural safety verdicts.

## Language

**Run Package**:
An isolated, timestamped directory containing every input, script, model, mesh, solver output, and report produced for a single design evaluation.
_Avoid_: Job folder, session dump, workspace

**Semantic Face**:
A named boundary surface on a 3D part (such as `FACE_MIN_X` or `HOLE_1`) used to anchor supports and loads without referencing unstable internal kernel IDs.
_Avoid_: Face index, OCC ID, topological tag

**Template**:
A reusable parametric part definition within one of the core geometric families, configured by bounded engineering dimensions.
_Avoid_: Preset, macro, widget

**Custom Script**:
A case-by-case parametric CAD script supplied or generated for a specific user design that falls outside standard catalog templates.
_Avoid_: Arbitrary code, raw snippet

**Visual Verification Gate**:
The mandatory Human-in-the-Loop checkpoint between geometry creation and simulation where the user inspects the rendered part and confirms support and load faces.
_Avoid_: Preview step, dry run

**Safety Factor**:
The ratio of a material's yield strength to the peak Von Mises stress computed under the applied load.
_Avoid_: Margin, headroom, factor

**Verdict**:
The formal pass or fail determination returned after simulation, paired with peak stress, peak displacement, and Safety Factor.
_Avoid_: Result, score, status
