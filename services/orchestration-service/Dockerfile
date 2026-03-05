FROM python:3.10-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ ./app/

ENV SHARED_AUDIO_DIR=/shared/audio
ENV MAX_CONCURRENT_SEGMENTS=4

# Service URLs — overridden by docker-compose environment
ENV SEGMENTATION_SERVICE_URL=http://audio-segmentation-service:8001
ENV TRANSLATION_SERVICE_URL=http://speech-translation-service:8002
ENV VOICE_CLONING_SERVICE_URL=http://voice-cloning-service:8003
ENV ASSEMBLY_SERVICE_URL=http://audio-assembly-service:8004

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2"]
