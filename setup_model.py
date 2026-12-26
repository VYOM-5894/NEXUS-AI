from pathlib import Path
from urllib.request import urlopen
from urllib.error import HTTPError, URLError
from http.client import IncompleteRead
from time import sleep
from hashlib import sha256
import sys


def download(url, timeout):
    for attempt in range(5):
        try:
            with urlopen(url, timeout=timeout) as response:
                return response.read()
        except (URLError, TimeoutError, ConnectionError, IncompleteRead) as error:
            if attempt == 4 or (
                isinstance(error, HTTPError)
                and error.code not in (408, 429, 500, 502, 503, 504)
            ):
                raise
            delay = 2 ** (attempt + 1)
            print(f"Download failed ({error}). Retrying in {delay}s.", flush=True)
            sleep(delay)


model = Path("yolox_nano.onnx")
url = "https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_nano.onnx"
data = model.read_bytes() if model.exists() else download(url, timeout=90)
if (
    sha256(data).hexdigest()
    != "c789161ed43c8269fcd4e67c67eeeb4e80c622da2eb296a20bc6007bd18a0b7d"
):
    raise RuntimeError(
        "Unexpected YOLOX file. Inspect yolox_nano.onnx before retrying."
    )
if not model.exists():
    model.write_bytes(data)
if "--test" in sys.argv and not Path("test-bus.jpg").exists():
    Path("test-bus.jpg").write_bytes(
        download(
            "https://raw.githubusercontent.com/ultralytics/ultralytics/main/ultralytics/assets/bus.jpg",
            timeout=30,
        )
    )

heads = Path("head5.onnx")
if not heads.exists():
    weights = download(
        "https://huggingface.co/jk24122003/Head_Detection/resolve/main/yolov5n.onnx",
        timeout=120,
    )
    if (
        sha256(weights).hexdigest()
        != "12f1dd4cf583adfded2b2bc600d0b177bdab641165dee873373283d744f6f1e1"
    ):
        raise RuntimeError("Unexpected head detector checksum")
    heads.write_bytes(weights)

palm = Path("palm.onnx")
if not palm.exists():
    weights = download(
        "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/palm_detection_mediapipe/palm_detection_mediapipe_2023feb.onnx",
        timeout=120,
    )
    if (
        sha256(weights).hexdigest()
        != "78ff51c38496b7fc8b8ebdb6cc8c1abb02fa6c38427c6848254cdaba57fcce7c"
    ):
        raise RuntimeError("Unexpected palm detector checksum")
    palm.write_bytes(weights)

density = Path("density.onnx")
if not density.exists():
    weights = download(
        "https://huggingface.co/muasifk/CSRNet_lite/resolve/58be59cbf614a58bc83b4e06eb65dcfc99719cbb/CSRNet_lite.onnx",
        timeout=180,
    )
    if (
        sha256(weights).hexdigest()
        != "accca83ce1d9e669af2f0ece57b4c934caf6b650452e252adf7db270990f9be8"
    ):
        raise RuntimeError("Unexpected density model checksum")
    density.write_bytes(weights)
