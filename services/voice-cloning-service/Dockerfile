FROM python:3.10-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    git \
    build-essential \
    libsndfile1 \
    espeak-ng \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

ARG TORCH_INDEX_URL=https://download.pytorch.org/whl/cpu
COPY requirements.txt .
RUN pip install --no-cache-dir torch==2.3.0 torchaudio==2.3.0 --index-url ${TORCH_INDEX_URL} \
    && pip install --no-cache-dir -r requirements.txt

COPY app/ ./app/

# Coqui TTS model cache — mount as volume
ENV TTS_HOME=/model_cache/tts
ENV TTS_MODEL=tts_models/multilingual/multi-dataset/xtts_v2
ENV SHARED_AUDIO_DIR=/shared/audio

EXPOSE 8003

# Single worker: TTS model is not thread-safe — use async + process isolation
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8003", "--workers", "1", "--timeout-keep-alive", "300"]
