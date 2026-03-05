# Indian Language Dubbing System — Voice-Cloned Speech Translation

A production-ready microservice pipeline that converts English speech into Indian language speech while **preserving the original speaker's voice** via zero-shot voice cloning.

```
English Audio → Segmentation → [Whisper → IndicTrans2] → XTTS v2 Voice Clone → Merged Dubbed Audio
```

---

## Architecture

| Service | Port | Role | Key Model |
|---------|------|------|-----------|
| `audio-segmentation-service` | 8001 | Split audio by SRT timestamps | ffmpeg |
| `speech-translation-service` | 8002 | ASR + Translation | Whisper large-v3 + IndicTrans2 |
| `voice-cloning-service` | 8003 | Voice-cloned TTS synthesis | Coqui XTTS v2 |
| `audio-assembly-service` | 8004 | Merge segments into final audio | ffmpeg concat |
| `orchestration-service` | 8000 | Pipeline coordinator | — |

All services share a Docker volume (`/shared/audio`) for audio file exchange.

---

## Supported Target Languages

| Code | Language |
|------|----------|
| `hin` | Hindi |
| `tam` | Tamil |
| `tel` | Telugu |
| `mal` | Malayalam |
| `kan` | Kannada |
| `ben` | Bengali |
| `guj` | Gujarati |
| `mar` | Marathi |
| `pan` | Punjabi |
| `ory` | Odia |
| `asm` | Assamese |
| `urd` | Urdu |

---

## Prerequisites

- Docker 24+ and Docker Compose v2
- 16 GB RAM minimum (32 GB recommended for GPU-less CPU inference)
- (Optional) NVIDIA GPU with CUDA 12.1+ for fast inference

---

## Quickstart

### 1. Build and start all services

```bash
docker compose up --build
```

First run downloads models (~15 GB total):
- Whisper large-v3 (~3 GB)
- IndicTrans2 en-indic 1B (~4 GB)
- XTTS v2 (~2 GB)

Models are cached in Docker volumes and reused on subsequent runs.

### 2. Wait for all services to be healthy

```bash
docker compose ps
# All services should show "healthy"
```

### 3. Submit a dubbing job (async — recommended for long files)

```bash
curl -X POST http://localhost:8000/dub \
  -F "audio_file=@/path/to/english_speech.wav" \
  -F "srt_file=@/path/to/subtitles.srt" \
  -F "target_language=tam"
```

Response:
```json
{
  "job_id": "abc-123",
  "status": "pending",
  "target_language": "tam"
}
```

### 4. Poll for job status

```bash
curl http://localhost:8000/dub/abc-123
```

```json
{
  "job_id": "abc-123",
  "status": "completed",
  "output_audio": "/shared/audio/merged/dubbed_abc-123.wav",
  "total_segments": 42,
  "completed_segments": 42,
  "failed_segments": 0,
  "processing_time": 187.4
}
```

### 5. Download the result

```bash
curl -O http://localhost:8000/dub/abc-123/download
```

### Synchronous mode (for short files)

```bash
curl -X POST http://localhost:8000/dub/sync \
  -F "audio_file=@speech.wav" \
  -F "srt_file=@subtitles.srt" \
  -F "target_language=hin" \
  -o dubbed_output.wav
```

---

## SRT File Format

Standard SRT format is supported:

```
1
00:00:01,200 --> 00:00:03,800
Hello, how are you?

2
00:00:04,100 --> 00:00:06,500
I'm doing great, thank you.
```

---

## GPU Acceleration

To enable GPU inference (strongly recommended for production):

1. Uncomment GPU lines in `docker-compose.yml`:
   ```yaml
   deploy:
     resources:
       reservations:
         devices:
           - driver: nvidia
             count: 1
             capabilities: [gpu]
   ```

2. Change the PyTorch build arg:
   ```yaml
   args:
     TORCH_INDEX_URL: https://download.pytorch.org/whl/cu121
   ```

3. Rebuild:
   ```bash
   docker compose up --build
   ```

---

## Kubernetes Deployment

```bash
kubectl apply -f k8s/namespace.yaml
kubectl apply -f k8s/pvc.yaml
kubectl apply -f k8s/deployments.yaml
```

**Note:** Update the `storageClassName` in `k8s/pvc.yaml` to a `ReadWriteMany`-capable class (e.g., `efs-sc` on AWS, `nfs-client`, `azurefile` on Azure).

Scale GPU services:
```bash
kubectl scale deployment speech-translation-service -n dubbing --replicas=2
kubectl scale deployment voice-cloning-service -n dubbing --replicas=2
```

---

## Individual Service APIs

### Audio Segmentation — `POST /segment`

```bash
curl -X POST http://localhost:8001/segment \
  -F "audio_file=@speech.wav" \
  -F "srt_file=@subtitles.srt"
```

### Speech Translation — `POST /translate`

```bash
curl -X POST http://localhost:8002/translate \
  -F "audio_file=@segment_0001.wav" \
  -F "target_language=tam"
```

### Voice Cloning — `POST /synthesize`

```bash
curl -X POST http://localhost:8003/synthesize \
  -H "Content-Type: application/json" \
  -d '{
    "reference_audio": "/shared/audio/<job_id>/segments/segment_0001.wav",
    "text": "வணக்கம் எப்படி இருக்கிறீர்கள்",
    "target_language": "tam"
  }'
```

### Audio Assembly — `POST /merge`

```bash
curl -X POST http://localhost:8004/merge \
  -H "Content-Type: application/json" \
  -d '{
    "segments": [
      "/shared/audio/tts_output/synth_001.wav",
      "/shared/audio/tts_output/synth_002.wav"
    ],
    "job_id": "my-job"
  }'
```

---

## Performance Tuning

| Parameter | Location | Default | Notes |
|-----------|----------|---------|-------|
| `MAX_CONCURRENT_SEGMENTS` | orchestration env | 4 | Reduce on CPU, increase on multi-GPU |
| `--workers` | service Dockerfile CMD | varies | Translation/cloning: 1 (model not thread-safe) |
| `WHISPER_MODEL` | translation env | `large-v3` | Use `medium` for faster CPU inference |

For 2-hour audio files:
- Expect ~20-40 segments/hour on GPU
- Use the async `/dub` endpoint, not `/dub/sync`
- Ensure sufficient shared storage (>10 GB free)

---

## Project Structure

```
services/
├── audio-segmentation-service/
│   ├── app/
│   │   ├── main.py          # FastAPI app, logging setup
│   │   ├── routes.py        # POST /segment, GET /health
│   │   └── models.py        # Pydantic schemas
│   ├── Dockerfile
│   └── requirements.txt
├── speech-translation-service/
│   ├── app/
│   │   ├── main.py
│   │   ├── routes.py        # POST /translate
│   │   ├── models.py
│   │   └── model_loader.py  # Whisper + IndicTrans2 singletons
│   ├── Dockerfile
│   └── requirements.txt
├── voice-cloning-service/
│   ├── app/
│   │   ├── main.py
│   │   ├── routes.py        # POST /synthesize
│   │   ├── models.py
│   │   ├── model_loader.py  # XTTS v2 singleton
│   │   └── audio_utils.py   # Normalization, validation
│   ├── Dockerfile
│   └── requirements.txt
├── audio-assembly-service/
│   ├── app/
│   │   ├── main.py
│   │   ├── routes.py        # POST /merge
│   │   └── models.py
│   ├── Dockerfile
│   └── requirements.txt
└── orchestration-service/
    ├── app/
    │   ├── main.py
    │   ├── routes.py         # POST /dub, POST /dub/sync, GET /dub/{id}
    │   ├── models.py
    │   ├── pipeline.py       # Async pipeline coordinator
    │   └── service_clients.py # Typed HTTP clients
    ├── Dockerfile
    └── requirements.txt
docker-compose.yml
k8s/
├── namespace.yaml
├── pvc.yaml
└── deployments.yaml
```
