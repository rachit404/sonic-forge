# SonicForge — Progress Log

> **Last Updated:** 2026-11-19  
> **Status:** Step 2 & Step 3 Foundation Complete

---

## Log Entries

### 2026-11-19 — Project Initialized
- Created `.antigravity/` agent communication folder
- Files created: `AGENT_GUIDELINES.md`, `DISCOVERY_NOTES.md`, `DECISIONS.md`, `PROGRESS_LOG.md`
- Repo state confirmed: single `README.md`, otherwise empty
- Step 1 Product Discovery interview completed and V1 Spec approved

### 2026-11-19 — Step 5: Music Workspace Complete (Ponytail Principles)
- Implemented `apps/web/src/utils/grid.ts`: Snap-to-beat utilities supporting 1 Bar (4b), 1/1, 1/2, 1/4 beat, and Free/Off.
- Built `apps/web/src/components/timeline/ClipBlock.tsx`:
  - Native pointer event handling for horizontal clip moving with grid snapping.
  - Left edge trim (adjusts clip start boundary and non-destructive trim offset).
  - Right edge trim (adjusts clip duration).
  - Visual selection, hover actions (Duplicate, Split at Playhead, Delete).
- Enhanced `apps/web/src/stores/projectStore.ts`:
  - Added `moveClip` (moving within or across tracks).
  - Added `duplicateClip` (copies clip placed directly adjacent).
  - Added `splitClip` (splits clip into two independent parts at playhead beat).
  - Added `deleteTrack`.
- Enhanced `apps/web/src/components/timeline/Timeline.tsx`:
  - Snap selector in timeline toolbar.
  - Track deletion with quick controls.
  - Global hotkeys: `Delete`/`Backspace` to remove selected clip, `Ctrl+D` to duplicate, `S` to split at playhead.
- Verified: Full TypeScript typecheck (`tsc --noEmit`) and Vite production build passed cleanly.

### 2026-11-28 — Steps 4 and 5 Verification and Hardening
- Verified the existing audio import, waveform, Tone.js playback, timeline, track, and clip implementation.
- Streamed uploaded audio to disk instead of reading the complete upload into memory.
- Added project existence checks and resolved-boundary asset path validation.
- Invalid, unsupported, or non-decodable audio imports now fail visibly and remove partial files.
- Corrected left/right clip trims to update non-destructive source offsets.
- Playback now uses project BPM and clip trim offsets.
- Added project BPM persistence from the transport and synchronized BPM changes with playback.
- Track create, update, and delete now resynchronize `project.json`.
- Project deletion now removes database records, project JSON, and project assets after a 10-second undo window in the dashboard.
- Added backend audio path-security and project/track persistence regression tests.
- Verification: 11 backend tests passed; frontend typecheck passed; frontend production build passed.

### 2026-11-29 — Step 6: AI Model Integration
- Completed a provider registry for MusicGen Small, MAGNeT Small, and Hugging Face API providers.
- Added model installation status, download progress, cache state, resource checks, license metadata, and retry behavior.
- Added CPU-only local provider availability checks based on installed dependencies and cached weights.
- Added backend model and settings endpoints for provider status, installation, model cache configuration, project storage configuration, and Hugging Face API key configuration.
- Replaced the Settings placeholder with model/resource cards and backend settings controls.
- Added explicit external-provider disclosure to the AI generation UI.
- Added provider, availability, resource, registry, and remote-key tests.
- Verification: 18 backend tests passed; frontend typecheck passed; frontend production build passed.

### 2026-11-29 — Step 7: AI Music Generation
- Added generation job history loading and provider/job payload normalization in the frontend.
- Frontend now subscribes to generation SSE progress streams for queued and running jobs.
- Dispatch failures now mark the persisted SQLite job failed and return an explicit queue-unavailable error.
- Added cancel and retry API operations with terminal cancelled state and Celery revoke support.
- Added project and provider validation before generation dispatch.
- Completed successful generated audio clips are automatically added to the first available track.
- Added job workflow tests for dispatch failure, cancellation, and retry.
- Verification: 21 backend tests passed; frontend typecheck passed; frontend production build passed.

### 2026-11-29 — Step 9: Export and Self-Hosting (verified)
- Replaced the silent export placeholder with timeline-aware multitrack mixdown from persisted track and clip data.
- Applied beat-based clip placement, trims, clip fades and volume envelopes, track volume/pan/mute/solo, and project master volume.
- Added WAV, MP3, FLAC, and OGG output with configurable sample rate and supported bit depth.
- Added asynchronous export status/progress, failure reporting, safe download endpoint, and an export settings dialog.
- Added production API/web Dockerfiles, Nginx SPA fallback, Compose API/worker/Redis/web services, and persistent database/project/model volumes.
- Added optional AI dependency image build setting and deployment guidance; local development scripts remain unchanged.
- Fixed Docker context filtering so the backend SQLAlchemy `models` package is included in the API image, and fixed audio uploads to read the shared size limit correctly.
- Verification: 35 backend tests passed; frontend typecheck/build, Compose configuration, and all Docker image builds passed. All Compose services started; API/Redis reported healthy and web/API HTTP checks passed. Project data survived API restart; container import-to-WAV-export/download passed and `ffprobe` confirmed `pcm_s16le`, 44100 Hz, 16-bit. Temporary smoke-test projects and files were removed.

### 2026-11-29 — Step 8: Advanced Production Tools
- Added persisted project master volume and SQLite migration support.
- Added clip fade-in/fade-out, clip volume, and basic volume-envelope data to project persistence.
- Completed mixer master channel and selected-clip mixing controls.
- Applied master volume, track pan/volume/mute/solo, clip volume/fades, and envelope ramps in Tone.js playback.
- Added mixer persistence regression assertions for master volume and clip envelopes.
- Verification: 21 backend tests passed; frontend typecheck passed; frontend production build passed.

### 2026-12-20 — Project Dashboard UX Foundation
- Added project search and sort by modified date or name.
- Added create-project dialog with validated name and BPM, plus project rename through the existing API.
- Added project metadata and actual track-color indicators without presenting fabricated audio waveforms.
- Added clearer empty and API-unavailable states.
- Restored the missing SQLAlchemy project, track, and generation-job models and package exports so API routes, services, workers, and `Base.metadata` can import/register them; added a narrow `.gitignore` exception so these source files are tracked while model caches remain ignored.
- Verification: frontend TypeScript check and Vite production build passed. Browser verified the project dialog and native rejection of BPM above 300. The full backend suite passes 35/35 under Python 3.13 after adding `audioop-lts`. ESLint remains blocked by the repository's missing ESLint 9 flat config. Vite reports the existing large-bundle warning.
- Fixed the Vercel preview host rejection by allowing only `sb-60rlqqf9olmz.vercel.run` in Vite; the exact Host header now returns HTTP 200 and the dashboard renders in browser verification.
