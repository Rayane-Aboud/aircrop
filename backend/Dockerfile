# Two images from one codebase (build with --target):
#
#   app  ghcr.io/rayane-aboud/aircrop-backend   API, light worker, scheduler.
#        No PyTorch: small and fast to deploy.
#   ml   ghcr.io/rayane-aboud/aircrop-ml        worker-ml (YOLO inference with
#        ONNX Runtime; no PyTorch).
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
COPY requirements-ml.txt .
RUN pip install -r requirements-ml.txt
COPY --chown=aircrop . .
# Only the ONNX weights are needed at run time.
RUN rm -f api/ml_models/crop_health/best.pt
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
