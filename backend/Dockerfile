# Two images from one codebase (build with --target):
#
#   app  ghcr.io/rayane-aboud/aircrop-backend   API, light worker, scheduler.
#        No PyTorch: small and fast to deploy.
#   ml   ghcr.io/rayane-aboud/aircrop-ml        worker-ml (YOLO inference).
#
# The command (API, worker, scheduler) is chosen by the container, see
# docker-compose.yml and k8s/.

FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
RUN useradd --create-home --uid 1000 aircrop \
    && mkdir -p /app/media && chown aircrop /app/media
COPY requirements.txt .
RUN pip install -r requirements.txt

# ---------------------------------------------------------------- ml image
FROM base AS ml
# Ultralytics writes its settings file on first use; keep it out of the read-only home.
ENV YOLO_CONFIG_DIR=/tmp/Ultralytics
# opencv (an ultralytics dependency) needs libGL/libglib on slim images.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*
COPY requirements-ml.txt .
# CPU-only torch wheel first: the default PyPI wheel pulls in CUDA (~10x larger).
RUN pip install torch --index-url https://download.pytorch.org/whl/cpu \
    && pip install -r requirements-ml.txt
COPY --chown=aircrop . .
USER aircrop
CMD ["celery", "-A", "config", "worker", "-Q", "ml", "--concurrency", "1", "-E", "--loglevel", "info"]

# ---------------------------------------------------------------- app image
FROM base AS app
COPY --chown=aircrop . .
# The YOLO weights are only needed in the ml image.
RUN rm -rf api/ml_models
USER aircrop
EXPOSE 8000
# Migrations run separately (k3s init container / compose "migrate" service),
# not on every API start. Workers, threads and metrics: gunicorn.conf.py.
CMD ["gunicorn", "-c", "gunicorn.conf.py", "config.wsgi:application"]
