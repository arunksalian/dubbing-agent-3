# Speech Translation Service

Transcribes an English audio segment using **Whisper large-v3**, then translates the transcript into an Indian language using **IndicTrans2 (en-indic-1B)**.

## Pipeline

```
WAV audio segment
    → Whisper large-v3  (English ASR)
    → IndicTrans2       (English → Indian language)
    → translated text
```

## Endpoint

### `POST /translate`

**Input:** `multipart/form-data`

| Field | Type | Description |
|-------|------|-------------|
| `audio_file` | file | WAV audio segment (16 kHz mono recommended) |
| `target_language` | string | Target language code (see table below) |
| `segment_id` | string (optional) | Identifier for logging/tracking |

**Output:**

```json
{
  "original_text": "Hello, how are you?",
  "translated_text": "வணக்கம், நீங்கள் எப்படி இருக்கிறீர்கள்?",
  "source_language": "eng",
  "target_language": "tam",
  "segment_id": "1",
  "request_id": "xyz-789",
  "processing_time": 3.47
}
```

### `GET /languages`

Lists all supported target language codes and their Flores-200 identifiers.

### `GET /health`

Returns `{"status": "healthy"}`.

## Supported Languages

| Code | Language | Flores-200 Tag |
|------|----------|----------------|
| `hin` | Hindi | `hin_Deva` |
| `tam` | Tamil | `tam_Taml` |
| `tel` | Telugu | `tel_Telu` |
| `mal` | Malayalam | `mal_Mlym` |
| `kan` | Kannada | `kan_Knda` |
| `ben` | Bengali | `ben_Beng` |
| `guj` | Gujarati | `guj_Gujr` |
| `mar` | Marathi | `mar_Deva` |
| `pan` | Punjabi | `pan_Guru` |
| `ory` | Odia | `ory_Orya` |
| `asm` | Assamese | `asm_Beng` |
| `urd` | Urdu | `urd_Arab` |

## Models

| Model | Size | Purpose |
|-------|------|---------|
| `openai/whisper-large-v3` | ~3 GB | English speech recognition |
| `ai4bharat/indictrans2-en-indic-1B` | ~4 GB | English → Indian language translation |

Models are downloaded from HuggingFace Hub on first startup and cached in the `model_cache` Docker volume.

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `WHISPER_MODEL` | `large-v3` | Whisper model variant. Use `medium` for faster CPU inference. |
| `INDICTRANS_MODEL` | `ai4bharat/indictrans2-en-indic-1B` | HuggingFace model ID |
| `HF_HOME` | `/model_cache` | HuggingFace model cache directory |
| `SHARED_AUDIO_DIR` | `/shared/audio` | Shared audio volume path |

## Run Locally

```bash
pip install -r requirements.txt
uvicorn app.main:app --port 8002 --reload
```

Note: First run downloads ~7 GB of models. Set `HF_HOME` to a persistent directory.

## Run with Docker

```bash
docker build -t speech-translation-service .
docker run -p 8002:8002 \
  -v model_cache:/model_cache \
  -v shared_audio:/shared/audio \
  speech-translation-service
```

## Performance Notes

- **CPU inference** is slow (~30–60s per segment for Whisper large-v3). Use `WHISPER_MODEL=medium` for ~3x speedup at slight quality cost.
- **GPU inference** (CUDA) reduces to ~2–5s per segment.
- The service uses **1 worker** — both models are loaded as module-level singletons and are not thread-safe under multi-worker setups.
