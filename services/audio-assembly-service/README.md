# Audio Assembly Service

Concatenates an ordered list of synthesized audio segment files into a single final dubbed WAV file using **ffmpeg concat demuxer**.

## Responsibility

The last step in the pipeline. Receives paths to all synthesized segment WAVs (already on the shared volume) and joins them in order to produce the final output.

## Endpoint

### `POST /merge`

**Input:** JSON body

```json
{
  "segments": [
    "/shared/audio/tts_output/synth_job1_1.wav",
    "/shared/audio/tts_output/synth_job1_2.wav",
    "/shared/audio/tts_output/synth_job1_3.wav"
  ],
  "job_id": "abc-123",
  "output_filename": "dubbed_abc-123"
}
```

| Field | Required | Description |
|-------|----------|-------------|
| `segments` | Yes | Ordered list of absolute WAV paths on shared storage |
| `job_id` | No | Job identifier for tracking |
| `output_filename` | No | Output filename stem (no extension); auto-generated if omitted |

**Output:**

```json
{
  "output_audio": "/shared/audio/merged/dubbed_abc-123.wav",
  "total_segments": 3,
  "job_id": "abc-123",
  "request_id": "xyz-789",
  "processing_time": 1.12
}
```

### `GET /audio/{filename}`

Serve a merged audio file from the `merged/` output directory.

### `GET /health`

Returns `{"status": "healthy"}`.

## Output Format

All merged audio is produced as:
- Format: WAV (PCM 16-bit)
- Sample rate: 16 kHz
- Channels: Mono

This matches the format of all upstream segment files, so no re-encoding occurs — the concat is lossless.

## File Limits

- Maximum segments per merge: **5000** (covers ~2-hour files at typical subtitle density)
- Timeout: **10 minutes** (for very long concatenations)

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `SHARED_AUDIO_DIR` | `/shared/audio` | Root directory for audio I/O |

Output files are written to `$SHARED_AUDIO_DIR/merged/`.

## Run Locally

```bash
pip install -r requirements.txt
uvicorn app.main:app --port 8004 --reload
```

## Run with Docker

```bash
docker build -t audio-assembly-service .
docker run -p 8004:8004 -v shared_audio:/shared/audio audio-assembly-service
```

## Dependencies

- `ffmpeg` — audio concatenation (system package)
- `fastapi`, `uvicorn` — web framework
- No ML models — pure ffmpeg processing, very lightweight
