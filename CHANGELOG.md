# Changelog

All notable changes to SonicForge will be documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).

---

## [Unreleased]

### Added
- `.antigravity/` agent coordination folder with AGENT_GUIDELINES, DISCOVERY_NOTES, V1_SPEC, DECISIONS, PROGRESS_LOG
- Root project scaffold: README, DEVELOPMENT_PLAN, CHANGELOG, TECH_STACK docs
- `apps/web/` — React + TypeScript + Vite + Tailwind frontend shell
- `apps/api/` — Python FastAPI backend shell
- `docs/ARCHITECTURE.md` and `docs/TECH_STACK.md`
- `scripts/setup.ps1` and `scripts/dev.ps1`
- `pnpm-workspace.yaml` monorepo config
- `.gitignore` and `.env.example`
- Verified audio import, source-path protection, timeline trimming, project BPM persistence, and project JSON synchronization
- Added 10-second undo for permanent project deletion

### Fixed
- Prevented asset path traversal through prefix-collision paths
- Rejected invalid or non-decodable uploaded audio
- Corrected left/right clip trim source offsets
- Synchronized project BPM changes with playback and persisted project settings

### Added
- AI provider and model registry for local MusicGen/MAGNeT and Hugging Face API providers
- Model installation progress, resource checks, cache management, and retryable download failures
- Backend settings API and functional provider/model settings interface
- Explicit external-provider disclosure for remote generation
- Generation job history, SSE progress subscriptions, cancel/retry controls, and automatic timeline insertion
- Per-track mixing, master volume, clip fades, clip volume, and basic volume envelopes
- Real multitrack WAV/MP3/FLAC/OGG export with progress and downloadable output
- Production Docker Compose deployment with persistent project, model, database, and Redis volumes
- Verified production container build, service startup, persistent project storage, and audio import-to-export workflow

### Fixed
- Queue dispatch failures no longer leave generation jobs permanently queued
- Docker build context no longer excludes the backend models package
- Audio import uses the shared upload-size limit without runtime attribute errors

---

## [0.0.1] — 2026-11-19

### Added
- Initial repository created
- Product discovery completed
- V1 specification approved
