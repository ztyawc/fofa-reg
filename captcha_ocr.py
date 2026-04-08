from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageFilter, ImageOps


@dataclass(frozen=True)
class RecognitionAttempt:
    engine: str
    variant: str
    raw_text: str
    text: str
    weight: float


@dataclass(frozen=True)
class RankedCandidate:
    text: str
    score: float
    hits: int


@dataclass(frozen=True)
class RecognitionResult:
    text: str
    candidates: list[RankedCandidate]
    attempts: list[RecognitionAttempt]


def _load_ddddocr():
    try:
        import ddddocr
    except ImportError as exc:
        raise SystemExit(
            'ddddocr is not installed. Run: python -m pip install ddddocr pillow'
        ) from exc
    return ddddocr


@lru_cache(maxsize=1)
def build_ocr_engines():
    ddddocr = _load_ddddocr()
    return {
        'standard': ddddocr.DdddOcr(show_ad=False),
        'beta': ddddocr.DdddOcr(beta=True, show_ad=False),
        'old': ddddocr.DdddOcr(old=True, show_ad=False),
    }


def normalize_text(value: str) -> str:
    return re.sub(r'[^0-9A-Za-z]', '', value).lower()


def _image_to_bytes(image: Image.Image) -> bytes:
    buffer = BytesIO()
    image.save(buffer, format='PNG')
    return buffer.getvalue()


def _build_variants(image_bytes: bytes) -> list[tuple[str, bytes]]:
    with Image.open(BytesIO(image_bytes)) as source:
        base = source.convert('RGB')

    gray = ImageOps.autocontrast(base.convert('L'))
    up2 = gray.resize((gray.width * 2, gray.height * 2), Image.Resampling.LANCZOS)
    up3 = gray.resize((gray.width * 3, gray.height * 3), Image.Resampling.LANCZOS)
    sharpen = up2.filter(ImageFilter.SHARPEN)
    median = up2.filter(ImageFilter.MedianFilter(size=3))
    binary_150 = up3.point(lambda x: 255 if x > 150 else 0, mode='1').convert('L')
    binary_175 = up3.point(lambda x: 255 if x > 175 else 0, mode='1').convert('L')

    return [
        ('raw', image_bytes),
        ('rgb_png', _image_to_bytes(base)),
        ('gray_x2', _image_to_bytes(up2)),
        ('sharpen_x2', _image_to_bytes(sharpen)),
        ('median_x2', _image_to_bytes(median)),
        ('binary_150_x3', _image_to_bytes(binary_150)),
        ('binary_175_x3', _image_to_bytes(binary_175)),
    ]


def _attempt_weight(engine: str, variant: str, text: str) -> float:
    engine_weights = {
        'standard': 2.8,
        'beta': 2.2,
        'old': 1.4,
    }
    variant_weights = {
        'raw': 2.8,
        'rgb_png': 2.3,
        'gray_x2': 1.9,
        'sharpen_x2': 1.7,
        'median_x2': 1.5,
        'binary_150_x3': 1.2,
        'binary_175_x3': 1.0,
    }

    score = engine_weights.get(engine, 1.0) + variant_weights.get(variant, 1.0)
    if 4 <= len(text) <= 6:
        score += 1.4
    if text.isalpha():
        score += 0.4
    return score


def recognize_bytes(image_bytes: bytes) -> RecognitionResult:
    engines = build_ocr_engines()
    attempts: list[RecognitionAttempt] = []
    scores: dict[str, float] = defaultdict(float)
    hits: dict[str, int] = defaultdict(int)

    for variant_name, variant_bytes in _build_variants(image_bytes):
        for engine_name, engine in engines.items():
            raw_text = engine.classification(variant_bytes)
            text = normalize_text(raw_text)
            if not text:
                continue

            weight = _attempt_weight(engine_name, variant_name, text)
            attempts.append(
                RecognitionAttempt(
                    engine=engine_name,
                    variant=variant_name,
                    raw_text=raw_text,
                    text=text,
                    weight=weight,
                )
            )
            scores[text] += weight
            hits[text] += 1

    if not scores:
        return RecognitionResult(text='', candidates=[], attempts=attempts)

    ranked = sorted(
        (
            RankedCandidate(text=text, score=score, hits=hits[text])
            for text, score in scores.items()
        ),
        key=lambda item: (item.score, item.hits, len(item.text)),
        reverse=True,
    )
    return RecognitionResult(
        text=ranked[0].text,
        candidates=ranked,
        attempts=attempts,
    )


def recognize_captcha(image_path: Path) -> RecognitionResult:
    return recognize_bytes(image_path.read_bytes())
