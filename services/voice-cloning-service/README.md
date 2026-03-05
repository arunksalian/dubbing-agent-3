# Voice Cloning Service

Synthesizes translated text in the target Indian language while **preserving the original speaker's voice characteristics**, using **Coqui TTS XTTS v2** zero-shot voice cloning.

## How Voice Cloning Works

XTTS v2 is a zero-shot multilingual TTS model. It takes:
1. A short **reference audio clip** (3–30 seconds) of the original speaker
2. The **target text** to synthesize
3. A **target language** code

It encodes the speaker's voice characteristics from the reference clip and synthesizes the new text with the same voice — no fine-tuning required.

```
Reference audio (original speaker) ──┐
                                      ├─→ XTTS v2 ──→ Synthesized WAV
Translated text + target language ───┘
```

## Endpoint

### `POST /synthesize`

**Input:** JSON body

```json
{
  "reference_audio": "/shared/audio/<job_id>/segments/segment_0001.wav",
  "text": "வணக்கம், நீங்கள் எப்படி இருக்கிறீர்கள்?",
  "target_language": "tam",
  "segment_id": "1",
  "output_path": "/shared/audio/tts_output/synth_001.wav"
}
```

| Field | Required | Description |
|-------|----------|-------------|
| `reference_audio` | Yes | Absolute path to the speaker reference WAV on shared storage |
| `text` | Yes | Translated text to synthesize |
| `target_language` | Yes | Short language code (see table below) |
| `segment_id` | No | Tracking identifier |
| `output_path` | No | Explicit output path; auto-generated if omitted |

**Output:**

```json
{
  "output_audio": "/shared/audio/tts_output/synth_abc-123_1.wav",
  "segment_id": "1",
  "request_id": "def-456",
  "processing_time": 8.34,
  "language_used": "ta"
}
```

### `GET /audio/{filename}`

Serve a synthesized audio file by filename.

### `GET /health`

Returns `{"status": "healthy"}`.

## Supported Languages

| Code | Language | XTTS Language ID | Support Level |
|------|----------|-----------------|---------------|
| `hin` | Hindi | `hi` | Full |
| `tam` | Tamil | `ta` | Full |
| `tel` | Telugu | `te` | Full |
| `ben` | Bengali | `bn` | Full |
| `mal` | Malayalam | `ml` | Partial |
| `kan` | Kannada | `kn` | Partial |
| `guj` | Gujarati | `gu` | Partial |
| `mar` | Marathi | `mr` | Partial |

Languages with "Partial" support are included in XTTS v2's training data but with less coverage than the "Full" tier. Audio quality may vary.

## Model

**Coqui TTS XTTS v2** (`tts_models/multilingual/multi-dataset/xtts_v2`)

- Size: ~2 GB
- Auto-downloaded on first run and cached in `TTS_HOME`
- Supports 17 languages including multiple Indian languages

## Audio Preprocessing

Before cloning, the reference audio is:
1. Resampled to 16 kHz mono WAV
2. Normalized using ffmpeg `loudnorm` (EBU R128: I=-16, TP=-1.5)

This ensures consistent voice capture regardless of the original recording quality.

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `TTS_MODEL` | `tts_models/multilingual/multi-dataset/xtts_v2` | Coqui TTS model identifier |
| `TTS_HOME` | `/model_cache/tts` | Coqui TTS model cache directory |
| `SHARED_AUDIO_DIR` | `/shared/audio` | Shared audio volume path |

## Run Locally

```bash
pip install -r requirements.txt
uvicorn app.main:app --port 8003 --reload
```

## Run with Docker

```bash
docker build -t voice-cloning-service .
docker run -p 8003:8003 \
  -v model_cache:/model_cache \
  -v shared_audio:/shared/audio \
  voice-cloning-service
```

## Performance Notes

- XTTS v2 synthesis takes **5–20s per segment on CPU**, ~1–3s on GPU.
- The service runs **1 worker** — XTTS v2 is not thread-safe.
- Reference audio should be **3–30 seconds** of clean speech for best cloning results. Noisy or very short clips reduce voice similarity.
- `espeak-ng` must be installed (included in the Docker image) — it is used by XTTS as a phoneme backend for Indian languages.
