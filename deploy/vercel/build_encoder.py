"""Download the same pinned encoder used for indexing without uploading local data."""

import hashlib
import shutil
import urllib.request
from pathlib import Path

revision = "e8f8c211226b894fcb81acc59f3b34ba3efd5f42"
base = f"https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2/resolve/{revision}"
Path("encoder").mkdir(exist_ok=True)
for name, checksum in (
    ("tokenizer.json", "2c3387be76557bd40970cec13153b3bbf80407865484b209e655e5e4729076b8"),
    (
        "onnx/model_quint8_avx2.onnx",
        "98a01d88b7de996cdea58c32ca71208c09968d143798814b2ea09d3439dc334f",
    ),
):
    dest = Path("encoder") / Path(name).name
    with (
        urllib.request.urlopen(f"{base}/{name}?download=true", timeout=90) as src,
        dest.open("wb") as out,
    ):
        shutil.copyfileobj(src, out)
    if hashlib.sha256(dest.read_bytes()).hexdigest() != checksum:
        raise ValueError(f"Encoder checksum mismatch: {name}")
