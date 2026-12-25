from pathlib import Path
from urllib.request import urlopen
from hashlib import sha256
import sys

model = Path("yolox_nano.onnx")
url = "https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_nano.onnx"
data = model.read_bytes() if model.exists() else urlopen(url, timeout=90).read()
if sha256(data).hexdigest() != "c789161ed43c8269fcd4e67c67eeeb4e80c622da2eb296a20bc6007bd18a0b7d":
    raise RuntimeError("Unexpected YOLOX file. Inspect yolox_nano.onnx before retrying.")
if not model.exists():
    model.write_bytes(data)
if "--test" in sys.argv and not Path("test-bus.jpg").exists():
    Path("test-bus.jpg").write_bytes(urlopen("https://raw.githubusercontent.com/ultralytics/ultralytics/main/ultralytics/assets/bus.jpg", timeout=30).read())
