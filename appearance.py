"""Validated launcher preferences and local cover import."""
from hashlib import sha256
import io
import re

from PIL import Image, ImageOps, UnidentifiedImageError

CHOICES = {
    "theme": ("dark", "light", "system"),
    "layout": ("cover", "compact"),
    "library": ("cards", "list"),
    "density": ("compact", "normal", "comfortable"),
    "cover": ("taiga", "solid", "custom"),
    "position": ("left", "center", "right"),
    "font": ("system", "sans", "mono"),
    "corners": ("subtle", "square", "round"),
}
DEFAULTS = dict(
    theme="dark", layout="cover", library="cards", density="normal", cover="taiga",
    position="center", accent="", background="", scale=100, dim=55, hints=True,
    art=True, motion=True, font="system", corners="subtle",
)


def normalize(values, defaults=DEFAULTS):
    """Keep unknown or invalid fields from entering the saved preferences."""
    if not isinstance(values, dict):
        return defaults.copy()
    result = defaults.copy()
    for key, choices in CHOICES.items():
        if values.get(key) in choices:
            result[key] = values[key]
    for key, pattern in (("accent", r"#[0-9a-fA-F]{6}"), ("background", r"[0-9a-f]{64}")):
        value = values.get(key)
        if isinstance(value, str) and (not value or re.fullmatch(pattern, value)):
            result[key] = value.lower()
    for key, low, high in (("scale", 90, 125), ("dim", 20, 85)):
        value = values.get(key)
        if type(value) is int and low <= value <= high:
            result[key] = value
    for key in ("hints", "art", "motion"):
        if isinstance(values.get(key), bool):
            result[key] = values[key]
    return result


def import_cover(path):
    try:
        if path.stat().st_size > 20 * 1024 * 1024:
            raise ValueError("Размер файла фона должен быть не больше 20 МБ")
        with Image.open(path, formats=("JPEG", "PNG", "WEBP")) as image:
            if image.width * image.height > 32_000_000:
                raise ValueError("Изображение фона должно содержать не больше 32 мегапикселей")
            image = ImageOps.exif_transpose(image)
            image.thumbnail((1600, 1000), Image.Resampling.LANCZOS)
            output = io.BytesIO()
            image.convert("RGB").save(output, "JPEG", quality=82)
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError):
        raise ValueError("Откройте исправный файл JPEG, PNG или WebP") from None
    content = output.getvalue()
    return sha256(content).hexdigest(), content
