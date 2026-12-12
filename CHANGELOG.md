# Changelog

All notable changes to this project are documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and the project adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Removed
- The "Example PDF" download and the bundled sample PDF: it was a real
  person's meal plan. Known plans can still be imported from their own PDFs.

## [1.0.1] - 2026-12-12

### Added
- Ruff (lint and format) for the backend and Prettier for the frontend, with
  pre-commit hooks and EditorConfig.
- GitHub Actions CI: hooks, backend tests against PostgreSQL, frontend format
  check, type check and build, Docker image build.
- Dependabot for Python, npm, Docker and GitHub Actions dependencies.
- `requirements-dev.txt`: test and development tools are no longer installed
  in the production image.

### Changed
- Code comments, docstrings and log messages translated to English.
- Exceptions raised while handling other exceptions are chained explicitly.
- Codebase formatted with Ruff and Prettier.

## [1.0.0] - 2026-10-10

First release: meal plans, patient diary, progress charts, patient records,
PDF/Excel reports, per-doctor backups, administration and HTTPS deployment.

[Unreleased]: https://github.com/francoparodi/nutriplan/compare/v1.0.1...develop
[1.0.1]: https://github.com/francoparodi/nutriplan/compare/v1.0.0...v1.0.1
[1.0.0]: https://github.com/francoparodi/nutriplan/releases/tag/v1.0.0
