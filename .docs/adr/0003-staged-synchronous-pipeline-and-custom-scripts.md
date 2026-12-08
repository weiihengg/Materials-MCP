# Step-by-Step Synchronous Pipeline and Case-by-Case `custom_script` Support

Stage 2 (`meshing` -> `deck` -> `solver` -> `results` -> `reporting`) will run synchronously with a configurable `CCX_TIMEOUT_SEC` timeout, structured as modular sequential stages so it can be converted to step-by-step asynchronous execution if system load demands it later. Stage 1 retains `custom_script` (`build123d` Python) alongside templates because user structural requests are often custom on a case-by-case basis.

## Consequences

- Keeps V0.1.0/V1 simple without a background job queue or polling protocol while preserving clean module boundaries for future async scaling.
- Supporting `custom_script` on a hostable server introduces an arbitrary code execution surface; `custom_script` execution must be isolated (sandboxed subprocess/container) before untrusted multi-tenant exposure.
