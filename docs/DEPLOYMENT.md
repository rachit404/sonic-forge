# Self-hosting SonicForge with Docker Compose

## Requirements

- Docker Engine/Desktop with Compose v2
- At least 4 GB available RAM for the app and audio processing
- More RAM and several GB of free disk space when installing local AI models

## Start

From the repository root:

```powershell
docker compose -f infra/docker-compose.yml up --build -d
```

Open the UI at <http://localhost:5173>. The API and interactive docs are at
<http://localhost:8000> and <http://localhost:8000/docs>.

The Compose stack starts the web frontend, API, Celery worker, and Redis. SQLite,
project assets, model cache, and Redis data use named Docker volumes and persist
across container restarts.

## Verify the container deployment

From the repository root, build and start the production images:

```powershell
docker compose -f infra/docker-compose.yml up --build -d
docker compose -f infra/docker-compose.yml ps
Invoke-RestMethod http://localhost:8000/api/health
(Invoke-WebRequest http://localhost:5173/ -UseBasicParsing).StatusCode
```

Confirm Redis and the API report `healthy`, the worker is running, the API
returns `status: ok`, and the web request returns `200`. To inspect startup or
runtime errors, use:

```powershell
docker compose -f infra/docker-compose.yml logs --tail 100 api worker web redis
```

For a manual product smoke test, open the web UI, create a project, import a
local WAV file, put it on a track, and export the composition as WAV. Confirm
that the browser downloads the output and that it plays. Restart only the API
and reopen the project to check persistence:

```powershell
docker compose -f infra/docker-compose.yml restart api
```

Use `docker compose -f infra/docker-compose.yml down` to stop the stack while
keeping named-volume data. Do not add `-v` unless you intend to delete that
data.

## Configuration

Compose accepts these optional variables from the root `.env` file or shell:

| Variable | Default | Purpose |
|---|---|---|
| `WEB_PORT` | `5173` | Host port for the web UI |
| `API_PORT` | `8000` | Host port for the API |
| `VITE_API_BASE_URL` | `http://localhost:8000` | API URL embedded in the browser app |
| `CORS_ORIGINS` | `["http://localhost:5173"]` | JSON array of allowed browser origins |
| `HUGGINGFACE_API_KEY` | empty | Optional key for the explicitly external Hugging Face provider |
| `INSTALL_AI` | `false` | Build the larger image with optional PyTorch/Transformers dependencies |

For local CPU AI generation, set `INSTALL_AI=true` and rebuild:

```powershell
$env:INSTALL_AI = "true"
docker compose -f infra/docker-compose.yml build api worker
docker compose -f infra/docker-compose.yml up -d
```

This installs optional PyTorch and Transformers dependencies and significantly
increases image size and build time. The model weights are downloaded separately
to the persistent model volume. Allow at least 4 GB RAM and several GB of disk
space; CPU generation can take minutes per short clip. Without this option,
project editing, import, playback, export, and the optional external provider
remain available.

Do not put a real API key in a committed file. If using the remote provider,
configure `HUGGINGFACE_API_KEY` in a local root `.env` file. Prompts are sent
externally only when that provider is selected for generation.

## Persistence and backup

Compose owns named volumes `projects_data`, `database_data`, `models_cache`, and
`redis_data`. Back up `projects_data` and `database_data` together. The model
cache can be recreated by downloading models again.

Do not run `docker compose down -v` unless you intend to permanently delete all
named volumes and their stored project/database data.

## Export

The workspace Export action mixes the saved project timeline, including clip
positions/trims/fades/volume, track volume/pan/mute/solo, and master volume.
WAV, MP3, FLAC, and OGG are supported. Sample rate can be selected for all
formats. WAV supports 16/24/32-bit and FLAC supports 16/24-bit; MP3 and OGG use
encoder-defined precision. Export progress is shown in the UI and completed
files are downloaded from the API.

Export job status is held in API process memory. If the API restarts during an
export, the UI can no longer retrieve that job's status; completed files are
stored under the project's persistent assets volume.

## Local development

Docker deployment is separate from the existing `scripts/setup.ps1` and
`scripts/dev.ps1` workflow. Local development continues to use Vite, FastAPI,
SQLite, Redis, and Celery directly.
