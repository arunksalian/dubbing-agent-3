# Audio Segmentation Service

Splits an uploaded audio file into individual WAV segments using timestamps from an SRT subtitle file.

## Responsibility

Takes a full audio file and an SRT file, cuts the audio at each subtitle boundary using ffmpeg, and returns paths to the individual segment files on the shared volume.

## Endpoint

### `POST /segment`

**Input:** `multipart/form-data`

| Field | Type | Description |
|-------|------|-------------|
| `audio_file` | file | Input audio (any format ffmpeg supports) |
| `srt_file` | file | SRT subtitle file with timestamps |

**Output:**

```json
{
  "segments": [
    { "id": 1, "start": "00:00:01.200", "end": "00:00:03.800", "file": "/shared/audio/<id>/segments/segment_0001.wav" },
    { "id": 2, "start": "00:00:04.100", "end": "00:00:06.500", "file": "/shared/audio/<id>/segments/segment_0002.wav" }
  ],
  "request_id": "abc-123",
  "processing_time": 4.21,
  "total_segments": 2
}
```

### `GET /health`

Returns `{"status": "healthy"}`.

## Audio Output Format

All segments are output as:
- Format: WAV (PCM 16-bit)
- Sample rate: 16 kHz
- Channels: Mono

This ensures compatibility with the downstream Whisper and XTTS v2 models.

## SRT Format

Standard SRT is supported. Both `,` and `.` as millisecond separators are accepted:

```
1
00:00:01,200 --> 00:00:03,800
Hello, how are you?

2
00:00:04.100 --> 00:00:06.500
I'm doing great.
```

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `SHARED_AUDIO_DIR` | `/shared/audio` | Root directory for all audio I/O |

## Run Locally

```bash
pip install -r requirements.txt
uvicorn app.main:app --port 8001 --reload
```

## Run with Docker

```bash
docker build -t audio-segmentation-service .
docker run -p 8001:8001 -v shared_audio:/shared/audio audio-segmentation-service
```

## Dependencies

- `ffmpeg` — audio cutting and format conversion (system package)
- `fastapi`, `uvicorn` — web framework
- No ML models — pure ffmpeg processing
