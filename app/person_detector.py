from pathlib import Path
import threading
import cv2
import numpy as np
import onnxruntime as ort

PROJECT_DIR = Path(__file__).resolve().parent.parent
MODEL_PATH = PROJECT_DIR / "models" / "ssd_mobilenet_v1_10.onnx"
CONFIDENCE_THRESHOLD = 0.40

class PersonDetector:
    """Local SSD MobileNet person detector. Frames are processed in memory only."""
    def __init__(self):
        self.session = None
        self.input_name = None
        self.output_names = None
        self.lock = threading.Lock()
        self.error = None

    def load(self):
        with self.lock:
            if self.session is not None:
                return True
            if not MODEL_PATH.is_file():
                self.error = f"Model file not found: {MODEL_PATH.name}"
                return False
            try:
                session = ort.InferenceSession(
                    str(MODEL_PATH),
                    providers=["CPUExecutionProvider"]
                )
                inputs = session.get_inputs()
                if len(inputs) != 1:
                    raise RuntimeError("Unexpected model input count")
                self.input_name = inputs[0].name
                self.output_names = [item.name for item in session.get_outputs()]
                required = {
                    "detection_boxes:0", "detection_classes:0",
                    "detection_scores:0", "num_detections:0"
                }
                if not required.issubset(set(self.output_names)):
                    raise RuntimeError("Model output names do not match the expected SSD format")
                self.session = session
                self.error = None
                return True
            except Exception as exc:
                self.error = f"{type(exc).__name__}: {exc}"
                self.session = None
                return False

    def detect(self, frame, threshold=CONFIDENCE_THRESHOLD):
        if self.session is None and not self.load():
            return [], self.error
        try:
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            tensor = np.expand_dims(np.ascontiguousarray(rgb, dtype=np.uint8), axis=0)
            with self.lock:
                raw = self.session.run(self.output_names, {self.input_name: tensor})
            outputs = dict(zip(self.output_names, raw))
            boxes = np.asarray(outputs["detection_boxes:0"])[0]
            classes = np.asarray(outputs["detection_classes:0"])[0]
            scores = np.asarray(outputs["detection_scores:0"])[0]
            count = int(np.asarray(outputs["num_detections:0"]).reshape(-1)[0])
            height, width = frame.shape[:2]
            detections = []
            for index in range(min(count, len(scores), len(boxes), len(classes))):
                score = float(scores[index])
                class_id = int(classes[index])
                if class_id != 1 or score < threshold:
                    continue
                ymin, xmin, ymax, xmax = [float(v) for v in boxes[index]]
                x1 = max(0, min(width - 1, int(xmin * width)))
                y1 = max(0, min(height - 1, int(ymin * height)))
                x2 = max(0, min(width - 1, int(xmax * width)))
                y2 = max(0, min(height - 1, int(ymax * height)))
                if x2 > x1 and y2 > y1:
                    detections.append({
                        "box": [x1, y1, x2, y2],
                        "score": round(score, 4)
                    })
            return detections, None
        except Exception as exc:
            self.error = f"{type(exc).__name__}: {exc}"
            return [], self.error