from __future__ import annotations

from pathlib import Path
from typing import Tuple


def classify_quality(width: int, height: int, file_size: int) -> str:
    if width <= 0 or height <= 0 or file_size <= 0:
        return "unverified"
    if width >= 1600 and height >= 1000:
        return "high_resolution"
    if width < 640 or height < 480:
        return "low_resolution"
    return "standard"


def hamming_distance(first: str, second: str) -> int:
    if not first or not second or len(first) != len(second):
        return max(len(first), len(second)) * 4
    return bin(int(first, 16) ^ int(second, 16)).count("1")


def inspect_image(path: Path) -> Tuple[int, int, str]:
    try:
        from PIL import Image, UnidentifiedImageError
    except ImportError:
        return 0, 0, ""
    try:
        with Image.open(path) as image:
            image.verify()
        with Image.open(path) as image:
            width, height = image.size
            gray = image.convert("L").resize((9, 8))
            pixels = list(gray.getdata())
            bits = []
            for row in range(8):
                offset = row * 9
                bits.extend(pixels[offset + column] > pixels[offset + column + 1] for column in range(8))
            value = sum((1 << index) for index, bit in enumerate(bits) if bit)
    except (OSError, SyntaxError, ValueError, UnidentifiedImageError):
        return 0, 0, ""
    return width, height, f"{value:016x}"
