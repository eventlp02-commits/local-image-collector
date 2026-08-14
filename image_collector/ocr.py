from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path
from typing import List


def detect_languages(text: str) -> List[str]:
    languages = []
    if re.search(r"[\u3400-\u9fff]", text):
        languages.append("zh")
    if re.search(r"[A-Za-z]", text):
        languages.append("en")
    return languages


def classify_text_density(text: str, width: int, height: int) -> str:
    visible = len(re.sub(r"\s+", "", text))
    megapixels = max(0.01, width * height / 1_000_000)
    characters_per_megapixel = visible / megapixels
    if characters_per_megapixel >= 300:
        return "high_density"
    if characters_per_megapixel >= 60:
        return "medium_density"
    return "low_density"


class OcrEngine:
    def __init__(self, executable: str = "tesseract"):
        self.executable = shutil.which(executable) or ""

    @property
    def available(self) -> bool:
        return bool(self.executable)

    def extract(self, path: Path, languages: str = "chi_sim+eng") -> str:
        if not self.available:
            return ""
        result = subprocess.run(
            [self.executable, str(path), "stdout", "-l", languages],
            capture_output=True,
            text=True,
            timeout=120,
        )
        return result.stdout.strip() if result.returncode == 0 else ""
