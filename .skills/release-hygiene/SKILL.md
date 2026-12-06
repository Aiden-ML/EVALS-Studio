---
name: release-hygiene
description: Pre-release quality gate verifying zero debug residues, clean lockfiles, no leaked build artifacts, and zero upstream brand traces.
---

# Release Hygiene Skill

When invoked via `/release-hygiene`, verify:

1. No leftover `console.log`, `print()`, `pdb`, or temporary scratch files in committed code.
2. Dependency lockfiles (`uv.lock`, `package-lock.json`) are up to date with zero wildcard (`*`/`latest`) versions.
3. No `.env`, local databases (`*.db`), compiled binaries, or temporary test reports are tracked in Git.
4. All user-facing docs, UI labels, and comments consistently reflect the project's own brand and license.
