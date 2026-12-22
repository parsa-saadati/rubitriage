"""Install the pinned multilingual MiniLM encoder and verify both model assets."""

import hashlib
import os
import sys
import tempfile
from pathlib import Path

import httpx

REVISION = "e8f8c211226b894fcb81acc59f3b34ba3efd5f42"
BASE = f"https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2/resolve/{REVISION}"


def install(root, *, ocr=False):
    root.mkdir(parents=True, exist_ok=True)
    assets = [
        ("tokenizer.json", "2c3387be76557bd40970cec13153b3bbf80407865484b209e655e5e4729076b8"),
        (
            "onnx/model_quint8_avx2.onnx",
            "98a01d88b7de996cdea58c32ca71208c09968d143798814b2ea09d3439dc334f",
        ),
    ]
    base = BASE
    if ocr:
        base = "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0"
        assets = [
            ("eng.traineddata", "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2"),
            ("fas.traineddata", "db1c0a91208aff00d3cf1ed2c1d23f76419afd5f024688b4f71adc3f2ce4a505"),
        ]
    for remote, checksum in assets:
        path = root / Path(remote).name
        if path.exists():
            with path.open("rb") as src:
                if hashlib.file_digest(src, "sha256").hexdigest() == checksum:
                    continue
        fd, tmp = tempfile.mkstemp(dir=root)
        try:
            with (
                os.fdopen(fd, "wb") as out,
                httpx.stream(
                    "GET", f"{base}/{remote}?download=true", follow_redirects=True, timeout=120
                ) as response,
            ):
                response.raise_for_status()
                digest = hashlib.sha256()
                for block in response.iter_bytes(1024 * 1024):
                    out.write(block)
                    digest.update(block)
            if digest.hexdigest() != checksum:
                raise ValueError(f"Checksum mismatch for {remote}")
            os.chmod(tmp, 0o644)
            os.replace(tmp, path)
        finally:
            Path(tmp).unlink(missing_ok=True)


if __name__ == "__main__":
    install(Path(sys.argv[1]), ocr="--ocr" in sys.argv[2:])
