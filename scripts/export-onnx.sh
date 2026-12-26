#!/usr/bin/env bash
# Re-export the crop-health model to ONNX after retraining.
#   scripts/export-onnx.sh      reads  backend/api/ml_models/crop_health/best.pt
#                               writes backend/api/ml_models/crop_health/best.onnx
# Dynamic input size, so api/onnx_yolo.py can letterbox like Ultralytics does.
set -euo pipefail
DIR="$(cd "$(dirname "$0")/.." && pwd)/backend"
docker run --rm -v "$DIR":/src:ro -v "$DIR/api/ml_models/crop_health":/out python:3.12-slim sh -c '
  apt-get update -qq && apt-get install -y -qq libgl1 libglib2.0-0 >/dev/null
  pip install -q torch --index-url https://download.pytorch.org/whl/cpu
  pip install -q -r /src/requirements-export.txt
  cp /out/best.pt /tmp/best.pt && cd /tmp
  python -c "from ultralytics import YOLO; YOLO(\"best.pt\").export(format=\"onnx\", imgsz=640, opset=17, simplify=False, dynamic=True)"
  cp /tmp/best.onnx /out/best.onnx'
echo "wrote $DIR/api/ml_models/crop_health/best.onnx"
