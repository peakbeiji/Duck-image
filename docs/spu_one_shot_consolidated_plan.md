# SPU One-Shot Consolidated Plan

This note consolidates the working conclusion from the various `111.txt` drafts into one canonical version for the current project state.

## Non-Negotiable Constraints

1. Only one-shot image generation is the real production path.
2. Re-generation is reroll, not precise repair.
3. `ControlNet`, `inpainting`, `Anchor + Edit`, and similar precise-edit pipelines are not the core dependency for the current stack.
4. Prompt quality matters, but the real lever is structured prompt compilation, not long natural-language prompting.

## What We Kept From the Candidate Schemes

### 1. Structured Prompt Compiler

Keep the idea that the prompt should be compiled from structured fields:

- `SPU visual master`
- `slot template`
- `SKU content lock`
- `reference roles`
- `negative constraints`

This is the best fit for the current GPT-image2 style one-shot workflow.

### 2. Structural Difference Lock

Hard-lock SKU differences that matter across categories:

- quantity
- set contents
- packaging
- accessories
- color
- style
- SKU-specific product identity

This is especially important for cases like `1 piece` vs `2 pieces`, `single pack` vs `pair`, `set of 2`, and similar structural SKU differences.

### 3. Content Manifest as Single Source of Truth

Use one structured manifest as the source for:

- prompt compilation
- reference image filtering
- QA question generation
- reroll decision making

The manifest should be the source file; prompt should be a compiled artifact.

### 4. VLM QA + Reroll

Because there is no precision editing, QA becomes a first-class part of the pipeline.

Suggested QA layers:

- L1: hard checks for quantity, color, packaging, obvious missing or extra objects
- L2: series consistency checks for background, lighting, composition, and slot alignment
- L3: manual review for subtle defects

Reroll is the retry mechanism, not a fix mechanism.

## Final Priority Order

1. `SKU content lock`
2. `slot / layout lock`
3. `SPU visual master`
4. `SKU-specific subject reference`
5. `public style reference`

If there is a conflict, the higher-priority layer wins.

## Recommended Runtime Shape

### Source Data

Use a structured object that contains:

- SPU master style
- slot definitions
- SKU locks
- reference metadata
- allowed / forbidden terms

### Compile Passes

Recommended passes:

1. Conflict resolution
2. Forbidden-term derivation
3. Reference sanitization
4. Budget trimming
5. Deterministic render
6. Lint

### Render Output

The renderer should output:

- final prompt text
- negative prompt
- reference image list
- slot grouping metadata

The same input should produce byte-stable output.

## Practical Guidance For This Project

1. Keep the existing SPU flow.
2. Strengthen the compiler and manifest structure.
3. Treat public images as style-only references.
4. Treat SKU images as subject truth.
5. Use reroll only when QA fails.
6. Do not depend on精修-style recovery.

## What This Means For Implementation

The most practical version for the current codebase is:

- `SPU master` for shared series consistency
- `SKU content lock` for quantity and set semantics
- `slot lock` for main image / selling point image / size image layout stability
- `reference role separation` for public vs SKU-specific images
- `VLM QA + reroll` for post-generation safety

That is the canonical direction we converged on.

## Execution Rule

Treat this document as the single working reference for the current SPU refactor.

- Do not open a new scheme draft unless this document is explicitly revised.
- Do not keep expanding the方案 before implementation.
- The next step is code landing, using this document as the source of truth.

## Related Implementation Boundary

For the refactor phase, use the shared boundary map here:

- [System Module Boundary Map](./system_module_boundary_map.md)

That document turns the SPU one-shot conclusion into a concrete module split plan, with shared core vs. mode-specific vs. model/provider-specific responsibilities separated.
