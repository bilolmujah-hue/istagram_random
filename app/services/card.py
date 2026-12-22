"""1080x1920 natija kartasi. Matn va emoji server shriftlaridan mustaqil, loyiha ichidagi shriftlar bilan."""

import io
import math
import random
import re
import unicodedata
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, UnidentifiedImageError

from app.models import Draw
from app.services.limits import TASHKENT
from app.services.pool import how, number, numbers, picked_from

FONTS = Path(__file__).resolve().parent.parent / "assets" / "fonts"
W, H = 1080, 1920
NIGHT, LAPIS, PORCELAIN = (10, 18, 64), (28, 52, 158), (240, 244, 255)
SAFFRON, TURQUOISE, MUTED = (255, 183, 38), (38, 208, 206), (168, 182, 230)
Image.MAX_IMAGE_PIXELS = 20_000_000

_EMOJI = re.compile(
    "(?:[\U0001F1E6-\U0001F1FF]{2}"
    "|[0-9#*]\ufe0f?\u20e3"
    "|[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\u2300-\u23FF\u2934\u2935\u3030\u303D\u3297\u3299\u00A9\u00AE]"
    "[\ufe0f\U0001F3FB-\U0001F3FF\U000E0020-\U000E007F]*"
    "(?:\u200d[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF][\ufe0f\U0001F3FB-\U0001F3FF]*)*)"
)
_ARABIC = re.compile("[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")
MONTHS = ["yanvar", "fevral", "mart", "aprel", "may", "iyun", "iyul", "avgust", "sentabr", "oktabr", "noyabr", "dekabr"]


@lru_cache(maxsize=64)
def font(name: str, size: int, weight: int = 400) -> ImageFont.FreeTypeFont:
    result = ImageFont.truetype(str(FONTS / f"{name}.ttf"), size)
    axes = result.get_variation_axes()
    values = [weight if b"eight" in (a["name"] or b"") else a["default"] for a in axes]
    result.set_variation_by_axes(values)
    return result


@lru_cache(maxsize=256)
def emoji_image(char: str, size: int) -> Image.Image | None:
    face = ImageFont.truetype(str(FONTS / "NotoColorEmoji.ttf"), 109)
    canvas = Image.new("RGBA", (480, 160))
    ImageDraw.Draw(canvas).text((4, 10), char, font=face, embedded_color=True)
    box = canvas.getbbox()
    if not box:
        return None
    glyph = canvas.crop(box)
    if glyph.width > glyph.height * 1.6:  # raqm bo'lmasa ZWJ belgi bo'linib ketadi: birinchisini olamiz
        glyph = glyph.crop((0, 0, glyph.height, glyph.height))
    return glyph.resize((max(1, round(size * glyph.width / glyph.height)), size), Image.Resampling.LANCZOS)


@lru_cache(maxsize=4)
def _covered(name: str) -> bytes:
    face = font(name, 40)
    return bytes(face.getmask("\U0010FFFE"))


def _has_glyph(face_name: str, char: str) -> bool:
    return char.isspace() or bytes(font(face_name, 40).getmask(char)) != _covered(face_name)


def clean(value: str) -> str:
    value = unicodedata.normalize("NFKC", value)
    return re.sub(r"\s+", " ", "".join(c for c in value if c.isprintable() or c in "\u200d\n\ufe0f")).strip()


def tokens(value: str) -> list[tuple[bool, str]]:
    result, pos = [], 0
    for match in _EMOJI.finditer(value):
        if match.start() > pos:
            result.append((False, value[pos : match.start()]))
        result.append((True, match.group()))
        pos = match.end()
    if pos < len(value):
        result.append((False, value[pos:]))
    return result


class Writer:
    def __init__(self, image: Image.Image, family: str, size: int, weight: int, color: tuple[int, ...]) -> None:
        self.image, self.draw = image, ImageDraw.Draw(image)
        self.family, self.size, self.weight, self.color = family, size, weight, color

    def _runs(self, value: str) -> list[tuple[ImageFont.FreeTypeFont, str]]:
        runs: list[tuple[str, str]] = []
        for char in value:
            name = self.family
            if _ARABIC.match(char):
                name = "NotoSansArabic"
            elif not _has_glyph(name, char):
                name = "NotoSans"
                if not _has_glyph(name, char):
                    continue
            if runs and (runs[-1][0] == name or char == " "):
                runs[-1] = (runs[-1][0], runs[-1][1] + char)
            else:
                runs.append((name, char))
        return [(font(n, self.size, self.weight), t) for n, t in runs]

    def width(self, value: str) -> float:
        total = 0.0
        for is_emoji, part in tokens(value):
            if is_emoji:
                glyph = emoji_image(part, round(self.size * 1.08))
                total += glyph.width + self.size * 0.08 if glyph else 0
            else:
                total += sum(f.getlength(t) for f, t in self._runs(part))
        return total

    def line(self, x: float, baseline: float, value: str) -> None:
        for is_emoji, part in tokens(value):
            if is_emoji:
                if glyph := emoji_image(part, round(self.size * 1.08)):
                    self.image.paste(glyph, (round(x), round(baseline - self.size * 0.9)), glyph)
                    x += glyph.width + self.size * 0.08
            else:
                for face, text in self._runs(part):
                    self.draw.text((x, baseline), text, font=face, fill=self.color, anchor="ls")
                    x += face.getlength(text)

    def wrap(self, value: str, width: float, max_lines: int) -> list[str]:
        lines, current = [], ""
        for word in value.split(" "):
            while self.width(word) > width:  # juda uzun so'z
                cut = max(1, int(len(word) * width / self.width(word)) - 1)
                if current:
                    lines.append(current)
                    current = ""
                lines.append(word[:cut])
                word = word[cut:]
            attempt = f"{current} {word}".strip()
            if self.width(attempt) <= width:
                current = attempt
            else:
                lines.append(current)
                current = word
        if current:
            lines.append(current)
        if len(lines) > max_lines:
            last = lines[max_lines - 1]
            while last and self.width(last + "…") > width:
                last = last[:-1]
            lines = [*lines[: max_lines - 1], last.rstrip() + "…"]
        return lines


def _glow(size: int, color: tuple[int, int, int], strength: int) -> Image.Image:
    mask = Image.radial_gradient("L").resize((size, size))
    mask = ImageChops.invert(mask).point(lambda v: int(max(0.0, (v - 76) / 179) ** 1.6 * strength))
    layer = Image.new("RGBA", (size, size), (*color, 0))
    layer.putalpha(mask)
    return layer


def _ball(diameter: int, color: tuple[int, int, int]) -> Image.Image:
    """Yorug'ligi yuqori chapdan tushadigan sayqallangan shar."""
    s = diameter * 2
    base = Image.new("RGB", (s, s), tuple(int(c * 0.32) for c in color))
    light = ImageChops.invert(Image.radial_gradient("L").resize((int(s * 1.7), int(s * 1.7))))
    offset = Image.new("L", (s, s))
    offset.paste(light, (int(-s * 0.55), int(-s * 0.6)))
    base = Image.composite(Image.new("RGB", (s, s), color), base, offset.point(lambda v: min(255, int(v * 1.35))))
    shine = Image.new("L", (s, s))
    ImageDraw.Draw(shine).ellipse((s * 0.2, s * 0.12, s * 0.48, s * 0.32), fill=190)
    base.paste((255, 255, 255), (0, 0), shine.filter(ImageFilter.GaussianBlur(s * 0.045)))
    mask = Image.new("L", (s, s))
    ImageDraw.Draw(mask).ellipse((2, 2, s - 2, s - 2), fill=255)
    base.putalpha(mask)
    return base.resize((diameter, diameter), Image.Resampling.LANCZOS)


@lru_cache(maxsize=2)
def _background(balls: bool) -> Image.Image:
    image = Image.new("RGBA", (W, H), (*NIGHT, 255))
    image.alpha_composite(_glow(1700, LAPIS, 255), (-310, -260))
    image.alpha_composite(_glow(1100, TURQUOISE, 60), (380, 1150))
    if not balls:
        return image
    rng = random.Random(11)
    colors = [SAFFRON, TURQUOISE, PORCELAIN, (58, 92, 220)]
    # G'olib atrofida halqa bo'lib uchgan sharlar
    for i in range(17):
        angle = i / 17 * math.tau + rng.uniform(-0.12, 0.12)
        radius = rng.uniform(385, 520)
        size = rng.choice([44, 58, 74, 96, 124])
        x, y = W / 2 + math.cos(angle) * radius - size / 2, 640 + math.sin(angle) * radius * 0.86 - size / 2
        ball = _ball(size, colors[i % 4])
        if size < 60:
            ball = ball.filter(ImageFilter.GaussianBlur(2.5))
        if y > 290 and y + size < 965:
            image.alpha_composite(ball, (int(x), int(y)))
    return image


def _portrait(data: bytes | None, username: str, diameter: int) -> Image.Image:
    avatar = None
    if data:
        try:
            avatar = Image.open(io.BytesIO(data)).convert("RGB")
        except (UnidentifiedImageError, OSError, Image.DecompressionBombError, ValueError):
            avatar = None
    if avatar is None:
        ball = _ball(diameter, SAFFRON)
        ImageDraw.Draw(ball).text(
            (diameter / 2, diameter / 2), (username.strip("._") or "?")[0].upper(),
            font=font("Unbounded", int(diameter * 0.42), 700), fill=NIGHT, anchor="mm",
        )
        return ball
    side = min(avatar.size)
    left, top = (avatar.width - side) // 2, (avatar.height - side) // 2
    avatar = avatar.crop((left, top, left + side, top + side)).resize((diameter, diameter), Image.Resampling.LANCZOS)
    mask = Image.new("L", (diameter * 2, diameter * 2))
    ImageDraw.Draw(mask).ellipse((0, 0, diameter * 2, diameter * 2), fill=255)
    avatar.putalpha(mask.resize((diameter, diameter), Image.Resampling.LANCZOS))
    return avatar


def _date(value: datetime) -> str:
    local = value.astimezone(TASHKENT)
    return f"{local.day}-{MONTHS[local.month - 1]} {local.year}, {local:%H:%M}"


def _centered(writer: Writer, baseline: float, text: str) -> None:
    writer.line((W - writer.width(text)) / 2, baseline, text)


def _fit(image: Image.Image, text: str, size: int, minimum: int, width: int, color: tuple[int, ...]) -> Writer:
    while size > minimum and Writer(image, "Unbounded", size, 700, color).width(text) > width:
        size -= 3
    return Writer(image, "Unbounded", size, 700, color)


def render_card(draw: Draw, public_url: str, avatar: bytes | None = None) -> bytes:
    winners = draw.winners
    many = len(winners) > 1
    image = _background(balls=not many).copy()
    title = "Eng ko‘p layk" if draw.mode == "top_likes" else "G‘oliblar" if many else "G‘olib"
    _centered(Writer(image, "Unbounded", 84, 700, PORCELAIN), 250, title)

    if many:
        shown = winners[:10]
        step = min(150, 1130 // len(shown))
        y = 400 + (1130 - step * len(shown)) // 2
        for i, person in enumerate(shown, 1):
            dot = int(step * 0.66)
            image.alpha_composite(_ball(dot, SAFFRON if i % 2 else TURQUOISE), (110, y))
            ImageDraw.Draw(image).text((110 + dot / 2, y + dot / 2), str(i), anchor="mm", fill=NIGHT,
                                       font=font("Unbounded", int(dot * 0.38), 700))
            name = "@" + person["username"]
            writer = _fit(image, name, 48, 26, W - 110 - dot - 40 - 90, PORCELAIN)
            writer.line(110 + dot + 40, y + dot / 2 + writer.size * 0.35, name)
            y += step
    else:
        person = winners[0]
        d, cy = 500, 640
        image.alpha_composite(_glow(980, SAFFRON, 120), (W // 2 - 490, cy - 490))
        ImageDraw.Draw(image).ellipse(
            (W / 2 - d / 2 - 18, cy - d / 2 - 18, W / 2 + d / 2 + 18, cy + d / 2 + 18), fill=(*SAFFRON, 255)
        )
        ImageDraw.Draw(image).ellipse(
            (W / 2 - d / 2 - 6, cy - d / 2 - 6, W / 2 + d / 2 + 6, cy + d / 2 + 6), fill=(*NIGHT, 255)
        )
        image.alpha_composite(_portrait(avatar, person["username"], d), (W // 2 - d // 2, cy - d // 2))
        name = "@" + person["username"]
        _centered(_fit(image, name, 76, 34, W - 140, SAFFRON), 1050, name)
        comment = clean(person.get("text", ""))
        if comment:
            writer = Writer(image, "Onest", 46, 500, PORCELAIN)
            lines = writer.wrap(comment, W - 220, 5)
            for i, line in enumerate(lines):
                _centered(writer, 1160 + i * 64, line)
        likes = f"❤️ {number(person['likes'])} ta layk"
        _centered(Writer(image, "Onest", 42, 600, MUTED), 1500, likes)
        if draw.is_tie:
            _centered(Writer(image, "Onest", 34, 500, MUTED), 1555, "Durang: oldinroq yozgani birinchi")

    ImageDraw.Draw(image).line((110, 1620, W - 110, 1620), fill=(70, 92, 190), width=2)
    info = Writer(image, "Onest", 36, 500, PORCELAIN)
    info.line(110, 1690, picked_from(draw.mode, draw.participants))
    if draw.mode != "top_likes":
        attempt = f"{draw.attempt}-urinish"
        info.line(W - 110 - info.width(attempt), 1690, attempt)
    small = Writer(image, "Onest", 30, 400, MUTED)
    source = how(draw.method, draw.days)
    small.line(110, 1735, numbers(draw.comments_count, draw.people or draw.participants, draw.participants))
    small.line(110, 1776, source[0].upper() + source[1:])
    date = _date(draw.created_at)
    small.line(W - 110 - small.width(date), 1776, date)
    link = public_url.split("://")[-1]
    size = 30
    while size > 20 and Writer(image, "Onest", size, 600, TURQUOISE).width(link) > W - 220:
        size -= 1
    Writer(image, "Onest", size, 600, TURQUOISE).line(110, 1832, link)

    out = io.BytesIO()
    image.convert("RGB").save(out, "PNG", optimize=False, compress_level=6)
    return out.getvalue()
