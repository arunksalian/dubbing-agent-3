FROM python:3.10-slim

# System deps: ffmpeg for audio processing, git for IndicTransTokenizer install
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    git \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install PyTorch CPU first (override with GPU build in production via build args)
ARG TORCH_INDEX_URL=https://download.pytorch.org/whl/cpu
COPY requirements.txt .
RUN pip install --no-cache-dir torch==2.3.0 torchaudio==2.3.0 --index-url ${TORCH_INDEX_URL} \
    && pip install --no-cache-dir -r requirements.txt

COPY app/ ./app/

# Model cache directory — mount as volume for persistence across restarts
ENV HF_HOME=/model_cache
ENV WHISPER_MODEL=large-v3
ENV INDICTRANS_MODEL=ai4bharat/indictrans2-en-indic-1B
ENV SHARED_AUDIO_DIR=/shared/audio

EXPOSE 8002

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8002", "--workers", "1", "--timeout-keep-alive", "120"]
