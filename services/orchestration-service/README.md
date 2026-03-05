# Orchestration Service

The single entry point for the dubbing system. Coordinates all four downstream services to execute the complete pipeline from English audio to Indian-language voiced-cloned audio.

## Pipeline Flow

```
POST /dub
    │
    ├─1─ audio-segmentation-service  → splits audio into N segments
    │
    ├─2─ For each segment (up to MAX_CONCURRENT_SEGMENTS in parallel):
    │       ├── speech-translation-service  → transcribe + translate
    │       └── voice-cloning-service       → synthesize with cloned voice
    │
    └─3─ audio-assembly-service  → merge all synthesized segments → final WAV
```

Segments are processed in parallel using `asyncio.gather` bounded by a semaphore, then reassembled in original order.

## Endpoints

### `POST /dub` — Async (recommended)

Submits a job and returns immediately. Poll `/dub/{job_id}` for status.

**Input:** `multipart/form-data`

| Field | Description |
|-------|-------------|
| `audio_file` | English audio file to dub |
| `srt_file` | SRT file with segment timestamps |
| `target_language` | Target Indian language code |

**Response (202 Accepted):**

```json
{
  "job_id": "abc-123",
  "status": "pending",
  "target_language": "tam"
}
```

---

### `POST /dub/sync` — Synchronous

Waits for the full pipeline to complete before responding. Use only for short audio files (<5 min).

Same input as `/dub`. Returns the full result including `output_audio` path.

---

### `GET /dub/{job_id}` — Poll Status

```json
{
  "job_id": "abc-123",
  "status": "completed",
  "output_audio": "/shared/audio/merged/dubbed_abc-123.wav",
  "total_segments": 42,
  "completed_segments": 42,
  "failed_segments": 0,
  "target_language": "tam",
  "processing_time": 187.4
}
```

**Status values:**

| Status | Meaning |
|--------|---------|
| `pending` | Job queued |
| `segmenting` | Splitting audio by SRT |
| `processing` | Running translation + synthesis in parallel |
| `assembling` | Merging final audio |
| `completed` | Done — `output_audio` is available |
| `failed` | Pipeline error — see `error` field |

---

### `GET /dub/{job_id}/download`

Downloads the final dubbed WAV file directly. Only available when status is `completed`.

---

### `GET /health`

```json
{
  "status": "healthy",
  "service": "orchestration-service",
  "active_jobs": 2
}
```

## Supported Languages

`hin` `tam` `tel` `mal` `kan` `ben` `guj` `mar` `pan` `ory` `asm` `urd`

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `MAX_CONCURRENT_SEGMENTS` | `4` | Max segments processed in parallel. Increase for multi-GPU setups. |
| `SEGMENTATION_SERVICE_URL` | `http://audio-segmentation-service:8001` | |
| `TRANSLATION_SERVICE_URL` | `http://speech-translation-service:8002` | |
| `VOICE_CLONING_SERVICE_URL` | `http://voice-cloning-service:8003` | |
| `ASSEMBLY_SERVICE_URL` | `http://audio-assembly-service:8004` | |
| `SEGMENTATION_TIMEOUT` | `120` | HTTP timeout (seconds) for segmentation calls |
| `TRANSLATION_TIMEOUT` | `300` | HTTP timeout (seconds) for translation calls |
| `VOICE_CLONING_TIMEOUT` | `600` | HTTP timeout (seconds) for synthesis calls |
| `ASSEMBLY_TIMEOUT` | `300` | HTTP timeout (seconds) for assembly calls |

## Fault Tolerance

- Individual segment failures are logged and skipped — the pipeline continues with remaining segments.
- If **all** segments fail, the job is marked `failed`.
- Partial results (some failed segments) still produce a dubbed output with the successfully processed segments.

## Job Store

Jobs are currently stored **in-memory**. This means:
- Jobs are lost on service restart
- Not suitable for multi-replica deployments without a shared store

For production, replace `_job_store` in `routes.py` with a Redis-backed store (e.g., using `redis-py` or `aioredis`).

## Run Locally

```bash
pip install -r requirements.txt

# Set service URLs to point to locally running services
export SEGMENTATION_SERVICE_URL=http://localhost:8001
export TRANSLATION_SERVICE_URL=http://localhost:8002
export VOICE_CLONING_SERVICE_URL=http://localhost:8003
export ASSEMBLY_SERVICE_URL=http://localhost:8004

uvicorn app.main:app --port 8000 --reload
```

## Run with Docker

```bash
docker build -t orchestration-service .
docker run -p 8000:8000 \
  -v shared_audio:/shared/audio \
  -e SEGMENTATION_SERVICE_URL=http://host.docker.internal:8001 \
  -e TRANSLATION_SERVICE_URL=http://host.docker.internal:8002 \
  -e VOICE_CLONING_SERVICE_URL=http://host.docker.internal:8003 \
  -e ASSEMBLY_SERVICE_URL=http://host.docker.internal:8004 \
  orchestration-service
```

## Example: Full End-to-End Curl

```bash
# Submit job
JOB_ID=$(curl -s -X POST http://localhost:8000/dub \
  -F "audio_file=@speech.wav" \
  -F "srt_file=@subtitles.srt" \
  -F "target_language=hin" | jq -r '.job_id')

echo "Job submitted: $JOB_ID"

# Poll until done
while true; do
  STATUS=$(curl -s http://localhost:8000/dub/$JOB_ID | jq -r '.status')
  echo "Status: $STATUS"
  [ "$STATUS" = "completed" ] || [ "$STATUS" = "failed" ] && break
  sleep 10
done

# Download result
curl -o dubbed_output.wav http://localhost:8000/dub/$JOB_ID/download
echo "Saved to dubbed_output.wav"
```
