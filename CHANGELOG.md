# Changelog

Format: [Keep a Changelog](https://keepachangelog.com). Versions: [Semantic Versioning](https://semver.org).

## [0.2.0] - 2026-12-30

### Added
- MCP plugins: `docs`, `github`, `jira` and `jenkins`, plus your own in `~/.ozka/plugins`.
- The `ticket-to-green` skill: ticket, edit, push, build, fix.
- `publish_branch` and `wait` tools for live sessions.
- Pre-commit hooks, CI, and `dev` → `qa` → `prod` releases.
- Three harder demo tasks.

### Fixed
- The library's own `general-purpose` subagent could still edit files when using NVIDIA models. It is now off.
- Commands and edits can no longer change git's settings or hooks.
- Installing from a built package works: skills are included, and `.env` and logs live in `~/.ozka`.

### Changed
- Ticket, CI and push rules live in the `ticket-to-green` skill and the tool description, not the system prompt.
- `skills/` moved to `ozka/skills/`.

## [0.1.0] - 2026-12-29

First version: one main agent, four read-only subagents, sandboxed shell, live terminal view and full logs.
