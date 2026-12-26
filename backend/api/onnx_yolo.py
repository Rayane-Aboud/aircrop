"""
YOLO inference with ONNX Runtime: the same model as best.pt, exported to
best.onnx, run without PyTorch.

Why: PyTorch makes the ML image ~3 GB and the desktop installer impossible
to keep small. ONNX Runtime is ~50 MB and runs on Windows, macOS and Linux
CPUs. Pre- and post-processing reproduce Ultralytics' defaults (rectangular
letterbox to 640, OpenCV-style bilinear resize, confidence 0.25, per-class
NMS at IoU 0.7), so results match. The model is exported with dynamic input
size for that reason (see scripts/export-onnx.sh).
"""

import ast

import numpy as np
from PIL import Image, ImageDraw, ImageFont

IOU_THRESHOLD = 0.7
MAX_DETECTIONS = 300
# Box colours by class name (Okabe-Ito, as in the app's charts).
COLOURS = {'healthy': (0, 158, 115), 'stressed': (230, 159, 0)}
DEFAULT_COLOUR = (86, 180, 233)


class OnnxYolo:
    def __init__(self, path):
        import onnxruntime as ort

        options = ort.SessionOptions()
        options.log_severity_level = 3
        self.session = ort.InferenceSession(str(path), options, providers=['CPUExecutionProvider'])
        inp = self.session.get_inputs()[0]
        self.input_name = inp.name
        self.size = 640   # imgsz the model was trained and exported with
        meta = self.session.get_modelmeta().custom_metadata_map
        # Ultralytics stores names as a Python dict literal: {0: 'healthy', ...}
        try:
            self.names = {int(k): str(v) for k, v in ast.literal_eval(meta.get('names', '{}')).items()}
        except (ValueError, SyntaxError, AttributeError):
            self.names = {}

    # ------------------------------------------------------------ pipeline
    def predict(self, image, conf=0.25):
        """Returns [(class_id, confidence, (x1, y1, x2, y2)), ...] in image pixels."""
        tensor, scale, pad = self._letterbox(image)
        out = self.session.run(None, {self.input_name: tensor})[0][0]   # (4 + classes, anchors)
        out = out.T
        scores = out[:, 4:]
        class_ids = scores.argmax(axis=1)
        confidences = scores[np.arange(len(scores)), class_ids]
        keep = confidences > conf
        boxes, class_ids, confidences = out[keep, :4], class_ids[keep], confidences[keep]
        if not len(boxes):
            return []
        xyxy = np.empty_like(boxes)
        xyxy[:, 0] = boxes[:, 0] - boxes[:, 2] / 2
        xyxy[:, 1] = boxes[:, 1] - boxes[:, 3] / 2
        xyxy[:, 2] = boxes[:, 0] + boxes[:, 2] / 2
        xyxy[:, 3] = boxes[:, 1] + boxes[:, 3] / 2
        picked = _nms_per_class(xyxy, confidences, class_ids, IOU_THRESHOLD)[:MAX_DETECTIONS]
        w, h = image.size
        result = []
        for i in picked:
            x1, y1, x2, y2 = xyxy[i]
            x1 = float(np.clip((x1 - pad[0]) / scale, 0, w))
            x2 = float(np.clip((x2 - pad[0]) / scale, 0, w))
            y1 = float(np.clip((y1 - pad[1]) / scale, 0, h))
            y2 = float(np.clip((y2 - pad[1]) / scale, 0, h))
            result.append((int(class_ids[i]), float(confidences[i]), (x1, y1, x2, y2)))
        return result

    def _letterbox(self, image, stride=32):
        """
        Ultralytics' LetterBox for PyTorch models: scale the long side to 640,
        pad the short side only up to a multiple of 32, grey (114) borders.
        """
        pixels = np.asarray(image.convert('RGB'), dtype=np.float32)
        h, w = pixels.shape[:2]
        scale = min(self.size / h, self.size / w)
        nw, nh = round(w * scale), round(h * scale)
        dw, dh = ((self.size - nw) % stride) / 2, ((self.size - nh) % stride) / 2
        if (nw, nh) != (w, h):
            pixels = _resize_bilinear(pixels, nw, nh)
        top, bottom = round(dh - 0.1), round(dh + 0.1)
        left, right = round(dw - 0.1), round(dw + 0.1)
        canvas = np.full((nh + top + bottom, nw + left + right, 3), 114.0, dtype=np.float32)
        canvas[top:top + nh, left:left + nw] = np.round(pixels)
        tensor = canvas.transpose(2, 0, 1)[None] / 255.0
        pad = (round((canvas.shape[1] - w * scale) / 2 - 0.1), round((canvas.shape[0] - h * scale) / 2 - 0.1))
        return np.ascontiguousarray(tensor, dtype=np.float32), scale, pad

    # ------------------------------------------------------------ drawing
    def annotate(self, image, detections):
        image = image.convert('RGB').copy()
        draw = ImageDraw.Draw(image)
        line = max(2, round(max(image.size) / 400))
        try:
            font = ImageFont.load_default(size=max(12, round(max(image.size) / 60)))
        except TypeError:
            font = ImageFont.load_default()
        for class_id, confidence, (x1, y1, x2, y2) in detections:
            name = self.names.get(class_id, str(class_id))
            colour = COLOURS.get(name, DEFAULT_COLOUR)
            draw.rectangle((x1, y1, x2, y2), outline=colour, width=line)
            label = f'{name} {confidence:.2f}'
            tw, th = draw.textbbox((0, 0), label, font=font)[2:]
            top = max(0, y1 - th - 4)
            draw.rectangle((x1, top, x1 + tw + 6, top + th + 4), fill=colour)
            draw.text((x1 + 3, top + 2), label, fill=(255, 255, 255), font=font)
        return image


def _resize_bilinear(pixels, nw, nh):
    """OpenCV INTER_LINEAR semantics (half-pixel centres, no antialiasing)."""
    h, w = pixels.shape[:2]
    def axis(n_out, n_in):
        src = (np.arange(n_out, dtype=np.float32) + 0.5) * (n_in / n_out) - 0.5
        src = np.clip(src, 0, n_in - 1)
        lo = np.floor(src).astype(np.int64)
        hi = np.minimum(lo + 1, n_in - 1)
        return lo, hi, (src - lo)[:, None]
    y0, y1, fy = axis(nh, h)
    x0, x1, fx = axis(nw, w)
    rows = pixels[y0] * (1 - fy[..., None]) + pixels[y1] * fy[..., None]
    return rows[:, x0] * (1 - fx) + rows[:, x1] * fx


def _nms_per_class(boxes, scores, class_ids, iou):
    # Offset boxes by class so one pass of NMS never suppresses across classes.
    offset = boxes + (class_ids[:, None] * 7680.0)
    order = scores.argsort()[::-1]
    keep = []
    areas = (offset[:, 2] - offset[:, 0]) * (offset[:, 3] - offset[:, 1])
    while order.size:
        i = order[0]
        keep.append(i)
        rest = order[1:]
        xx1 = np.maximum(offset[i, 0], offset[rest, 0])
        yy1 = np.maximum(offset[i, 1], offset[rest, 1])
        xx2 = np.minimum(offset[i, 2], offset[rest, 2])
        yy2 = np.minimum(offset[i, 3], offset[rest, 3])
        inter = np.clip(xx2 - xx1, 0, None) * np.clip(yy2 - yy1, 0, None)
        overlap = inter / (areas[i] + areas[rest] - inter + 1e-9)
        order = rest[overlap <= iou]
    return keep
