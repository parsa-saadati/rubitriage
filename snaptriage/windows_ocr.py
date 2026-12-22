"""Run the Windows Tesseract wheel in a timeout-isolated OCR subprocess."""

import os
import sys
from io import BytesIO

from PIL import Image
from tesserocr import PyTessBaseAPI

if __name__ == "__main__":
    with (
        Image.open(BytesIO(sys.stdin.buffer.read())) as image,
        PyTessBaseAPI(
            path=os.environ["RUBI_TESSDATA"], lang="fas+eng", psm=int(sys.argv[1])
        ) as engine,
    ):
        engine.SetImage(image)
        header = "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
        sys.stdout.buffer.write((header + engine.GetTSVText(0)).encode("utf-8"))
