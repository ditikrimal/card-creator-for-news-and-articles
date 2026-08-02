"""Text shaping, measurement and line breaking.

Everything here works in *em units* (font units divided by units-per-em) and is
scaled to pixels by the caller.  Shaping is unhinted, so advances scale exactly
linearly with the font size -- which means a headline can be measured once and
then evaluated at every candidate size during the auto-fit search without
re-shaping.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache

import uharfbuzz as hb

from .fonts import FT_LOCK, LoadedFont, get_registry

#: Characters that must never start a line because they attach to the glyph
#: before them (Devanagari matras, viramas, nuktas, joiners).
_COMBINING = {"Mn", "Mc", "Me"}
_NO_BREAK_BEFORE = {"‍", "‌"}

#: Scripts whose glyphs join or stack.  Letter-spacing pulls conjuncts apart and
#: reads as broken text, so tracking is suppressed for these.
_COMPLEX_SCRIPT = re.compile(
    "["
    "؀-ۿ"  # Arabic
    "܀-ݏ"  # Syriac
    "ऀ-෿"  # Devanagari through Sinhala
    "฀-໿"  # Thai, Lao
    "ༀ-࿿"  # Tibetan
    "က-႟"  # Myanmar
    "ក-៿"  # Khmer
    "]"
)


def has_complex_script(text: str) -> bool:
    """True when ``text`` contains a script that must not be letter-spaced."""
    return bool(_COMPLEX_SCRIPT.search(text))


#: Relative slack on width comparisons.  A caller that sizes a box to the exact
#: measured width of a line must not then have that line fail to fit because of
#: a one-ulp round trip through multiply-then-divide.
_FIT_TOLERANCE = 1e-9

_WS_RUN = re.compile(r"[ \t ]+")


@dataclass(frozen=True)
class TextStyle:
    family: str
    weight: int = 400
    #: Extra tracking as a fraction of the em.
    tracking: float = 0.0
    line_height: float = 1.2


@dataclass(frozen=True)
class ShapedGlyph:
    font_index: int
    gid: int
    #: Pen position in em units, relative to the start of the run.
    x: float
    y: float
    #: Running index of the cluster this glyph belongs to.  The renderer adds
    #: ``tracking * cluster_order`` so tracked text draws exactly as measured.
    cluster_order: int = 0


@dataclass(frozen=True)
class ShapedText:
    glyphs: tuple[ShapedGlyph, ...]
    #: Total advance in em units, before tracking.
    advance: float
    fonts: tuple[LoadedFont, ...]
    cluster_count: int


@dataclass
class FittedLine:
    text: str
    #: Width in pixels at the fitted size, including tracking.
    width: float


@dataclass
class FittedText:
    """Result of the auto-fit search."""

    lines: list[FittedLine]
    size: float
    line_height_px: float
    height: float
    ascent: float
    descent: float
    #: True when the text had to be truncated to respect ``max_lines``.
    truncated: bool = False
    #: True when the search bottomed out at the minimum size.
    at_min_size: bool = False

    @property
    def is_empty(self) -> bool:
        return not self.lines

    def first_baseline_offset(self) -> float:
        """Distance from the top of the text block to the first baseline.

        Uses CSS half-leading so the block is optically centred inside its line
        boxes, which matters for Devanagari where the ascender is unusually
        tall to make room for matras.
        """
        content = (self.ascent + self.descent) * self.size
        return (self.line_height_px - content) / 2 + self.ascent * self.size


# --------------------------------------------------------------------- shaping


def _segment_by_coverage(text: str, chain: tuple[LoadedFont, ...]) -> list[tuple[int, str]]:
    """Split ``text`` into runs, each assigned to the first font covering it."""
    runs: list[tuple[int, str]] = []
    current_index = -1
    start = 0
    for position, char in enumerate(text):
        index = 0
        for candidate, font in enumerate(chain):
            if font.has_char(char):
                index = candidate
                break
        # Combining marks must stay with the base glyph's font or shaping breaks.
        if unicodedata.category(char) in _COMBINING and current_index >= 0:
            index = current_index
        if index != current_index:
            if current_index >= 0:
                runs.append((current_index, text[start:position]))
            current_index = index
            start = position
    if current_index >= 0:
        runs.append((current_index, text[start:]))
    return runs


@lru_cache(maxsize=8192)
def shape(text: str, family: str, weight: int) -> ShapedText:
    """Shape ``text`` in em units.  Cached -- the auto-fit loop calls it a lot."""
    registry = get_registry()
    chain = tuple(registry.fallback_chain(family, weight))
    if not text:
        return ShapedText(glyphs=(), advance=0.0, fonts=chain, cluster_count=0)

    glyphs: list[ShapedGlyph] = []
    pen = 0.0
    cluster_order = -1
    previous_key: tuple[int, int] | None = None

    with FT_LOCK:
        for run_index, (font_index, run) in enumerate(_segment_by_coverage(text, chain)):
            font = chain[font_index]
            upem = font.units_per_em
            buffer = hb.Buffer()
            buffer.add_str(run)
            buffer.guess_segment_properties()
            hb.shape(font.hb_font, buffer, {"kern": True, "liga": True})

            for info, position in zip(buffer.glyph_infos, buffer.glyph_positions, strict=True):
                key = (run_index, info.cluster)
                if key != previous_key:
                    cluster_order += 1
                    previous_key = key
                glyphs.append(
                    ShapedGlyph(
                        font_index=font_index,
                        gid=info.codepoint,
                        x=pen + position.x_offset / upem,
                        y=position.y_offset / upem,
                        cluster_order=cluster_order,
                    )
                )
                pen += position.x_advance / upem

    return ShapedText(
        glyphs=tuple(glyphs),
        advance=pen,
        fonts=chain,
        cluster_count=cluster_order + 1,
    )


def advance_em(text: str, style: TextStyle) -> float:
    """Advance width in em units, including tracking."""
    shaped = shape(text, style.family, style.weight)
    extra = style.tracking * max(shaped.cluster_count - 1, 0)
    return shaped.advance + extra


def measure(text: str, style: TextStyle, size: float) -> float:
    return advance_em(text, style) * size


def font_metrics(style: TextStyle) -> tuple[float, float]:
    font = get_registry().load(style.family, style.weight)
    return font.ascent, font.descent


# ---------------------------------------------------------------- line breaking


def _break_positions(word: str) -> list[int]:
    """Indices inside ``word`` where a hard break is typographically safe."""
    positions = []
    for index in range(1, len(word)):
        char = word[index]
        if unicodedata.category(char) in _COMBINING or char in _NO_BREAK_BEFORE:
            continue
        if word[index - 1] in _NO_BREAK_BEFORE:
            continue
        # Never break immediately after a Devanagari virama: it forms a conjunct
        # with whatever follows.
        if word[index - 1] == "्":
            continue
        positions.append(index)
    return positions


def _split_oversized(word: str, style: TextStyle, max_em: float) -> list[str]:
    """Chop a single unbreakable word into chunks that fit ``max_em``."""
    if advance_em(word, style) <= max_em or len(word) < 2:
        return [word]
    pieces: list[str] = []
    remaining = word
    guard = 0
    while remaining and guard < 64:
        guard += 1
        if advance_em(remaining, style) <= max_em:
            pieces.append(remaining)
            break
        candidates = _break_positions(remaining)
        if not candidates:
            pieces.append(remaining)
            break
        chosen = candidates[0]
        for position in candidates:
            if advance_em(remaining[:position], style) <= max_em:
                chosen = position
            else:
                break
        pieces.append(remaining[:chosen])
        remaining = remaining[chosen:]
    return pieces


def _tokenize(text: str, style: TextStyle, max_em: float) -> list[list[str]]:
    """Split into paragraphs of words, hard-breaking anything too wide."""
    paragraphs: list[list[str]] = []
    for raw_paragraph in text.replace("\r\n", "\n").split("\n"):
        words: list[str] = []
        for word in _WS_RUN.split(raw_paragraph.strip()):
            if word:
                words.extend(_split_oversized(word, style, max_em))
        paragraphs.append(words)
    return [paragraph for paragraph in paragraphs if paragraph] or [[]]


def _balanced_break(
    widths: list[float], space: float, max_em: float, lines: int
) -> list[list[int]] | None:
    """Split words into exactly ``lines`` lines, as evenly as possible.

    Minimises the sum of squared slack against ``max_em``.  Because the total
    ink is fixed, that is equivalent to making the lines equal length -- which
    is what stops a three-line headline ending on a single orphaned word.
    """
    count = len(widths)
    if lines <= 0 or count == 0 or lines > count:
        return None

    # prefix[i] = width of words[0:i] laid end to end with single spaces.
    prefix = [0.0]
    for width in widths:
        prefix.append(prefix[-1] + width)

    def line_width(start: int, end: int) -> float:
        return prefix[end] - prefix[start] + space * (end - start - 1)

    infinity = float("inf")
    # cost[line][end_index]
    cost = [[infinity] * (count + 1) for _ in range(lines + 1)]
    back = [[-1] * (count + 1) for _ in range(lines + 1)]
    cost[0][0] = 0.0

    for line in range(1, lines + 1):
        for end in range(line, count + 1):
            best = infinity
            best_start = -1
            for start in range(line - 1, end):
                if cost[line - 1][start] == infinity:
                    continue
                width = line_width(start, end)
                if width > max_em:
                    continue
                slack = max_em - width
                candidate = cost[line - 1][start] + slack * slack
                if candidate < best:
                    best = candidate
                    best_start = start
            cost[line][end] = best
            back[line][end] = best_start

    if cost[lines][count] == infinity:
        return None

    groups: list[list[int]] = []
    end = count
    for line in range(lines, 0, -1):
        start = back[line][end]
        groups.append(list(range(start, end)))
        end = start
    groups.reverse()
    return groups


def _greedy_line_count(widths: list[float], space: float, max_em: float) -> int | None:
    lines = 1
    current = 0.0
    for width in widths:
        if width > max_em:
            return None
        candidate = width if current == 0 else current + space + width
        if candidate <= max_em:
            current = candidate
        else:
            lines += 1
            current = width
    return lines


def _wrap_at_size(
    paragraphs: list[list[str]],
    style: TextStyle,
    max_em: float,
    max_lines: int,
    balance: bool,
) -> list[str] | None:
    """Wrap every paragraph, returning ``None`` if it needs too many lines."""
    space = advance_em(" ", style)
    result: list[str] = []
    remaining = max_lines

    for words in paragraphs:
        if not words:
            continue
        widths = [advance_em(word, style) for word in words]
        needed = _greedy_line_count(widths, space, max_em)
        if needed is None or needed > remaining:
            return None
        groups = _balanced_break(widths, space, max_em, needed) if balance else None
        if groups is None:
            groups = _greedy_groups(widths, space, max_em)
            if groups is None or len(groups) > remaining:
                return None
        result.extend(" ".join(words[index] for index in group) for group in groups)
        remaining -= len(groups)

    return result


def _greedy_groups(widths: list[float], space: float, max_em: float) -> list[list[int]] | None:
    groups: list[list[int]] = []
    current: list[int] = []
    current_width = 0.0
    for index, width in enumerate(widths):
        if width > max_em:
            return None
        candidate = width if not current else current_width + space + width
        if candidate <= max_em:
            current.append(index)
            current_width = candidate
        else:
            groups.append(current)
            current = [index]
            current_width = width
    if current:
        groups.append(current)
    return groups


def fit_text(
    text: str,
    style: TextStyle,
    max_width: float,
    *,
    max_lines: int = 3,
    min_size: float = 18,
    max_size: float = 96,
    max_height: float | None = None,
    balance: bool = True,
    balance_headroom: float = 0.07,
) -> FittedText:
    """Find the largest size at which ``text`` fits the given box.

    Advances scale linearly with the size, so feasibility is monotonic and a
    binary search over integer sizes is exact.

    At the very largest size that fits, there is often only one legal way to
    break the text, and it tends to be lopsided.  ``balance_headroom`` lets the
    fitter give back a little size (up to that fraction) when doing so buys a
    materially more even block -- the trade a typesetter would make.
    """
    ascent, descent = font_metrics(style)
    text = text.strip()
    if not text or max_width <= 0:
        return FittedText([], 0.0, 0.0, 0.0, ascent, descent)

    min_size = max(1.0, min(min_size, max_size))
    max_size = max(min_size, max_size)

    def evaluate(size: float) -> list[str] | None:
        if size <= 0:
            return None
        max_em = (max_width / size) * (1 + _FIT_TOLERANCE)
        paragraphs = _tokenize(text, style, max_em)
        lines = _wrap_at_size(paragraphs, style, max_em, max_lines, balance)
        if lines is None:
            return None
        if max_height is not None and len(lines) * style.line_height * size > max_height + 0.5:
            return None
        return lines

    low = int(min_size)
    high = int(max_size)
    best_size: int | None = None
    best_lines: list[str] | None = None

    while low <= high:
        mid = (low + high) // 2
        lines = evaluate(mid)
        if lines is not None:
            best_size = mid
            best_lines = lines
            low = mid + 1
        else:
            high = mid - 1

    truncated = False
    at_min_size = False

    if best_lines is not None and balance and balance_headroom > 0 and len(best_lines) > 1:
        best_size, best_lines = _rebalance(
            evaluate, best_size, best_lines, style, min_size, balance_headroom
        )

    if best_lines is None:
        # Nothing fits even at the minimum size: clamp there and truncate.
        at_min_size = True
        best_size = int(min_size)
        best_lines = _force_fit(text, style, max_width, best_size, max_lines, max_height)
        truncated = True

    size = float(best_size)
    line_height_px = style.line_height * size
    lines = [FittedLine(text=line, width=measure(line, style, size)) for line in best_lines]
    return FittedText(
        lines=lines,
        size=size,
        line_height_px=line_height_px,
        height=line_height_px * len(lines),
        ascent=ascent,
        descent=descent,
        truncated=truncated,
        at_min_size=at_min_size,
    )


def _evenness(lines: list[str], style: TextStyle) -> float:
    """0 is a perfectly even block; larger is more ragged."""
    widths = [advance_em(line, style) for line in lines]
    widest = max(widths)
    if widest <= 0:
        return 0.0
    return (widest - sum(widths) / len(widths)) / widest


def _rebalance(evaluate, best_size, best_lines, style, min_size, headroom):
    """Trade a little size for a more even block, if the trade is worth it."""
    floor_size = max(int(min_size), int(round(best_size * (1 - headroom))))
    # A 1% size reduction has to buy at least ~3% better evenness to be taken.
    size_weight = 3.0
    best_score = _evenness(best_lines, style)
    chosen_size, chosen_lines = best_size, best_lines

    for size in range(best_size - 1, floor_size - 1, -1):
        lines = evaluate(size)
        if lines is None or len(lines) != len(best_lines):
            continue
        score = _evenness(lines, style) + size_weight * (best_size - size) / best_size
        if score < best_score - 1e-9:
            best_score = score
            chosen_size, chosen_lines = size, lines

    return chosen_size, chosen_lines


def _force_fit(
    text: str,
    style: TextStyle,
    max_width: float,
    size: float,
    max_lines: int,
    max_height: float | None,
) -> list[str]:
    """Last resort: hard-wrap at the minimum size and ellipsise the overflow."""
    max_em = (max_width / size) * (1 + _FIT_TOLERANCE)
    paragraphs = _tokenize(text, style, max_em)
    words = [word for paragraph in paragraphs for word in paragraph]
    space = advance_em(" ", style)
    groups = _greedy_groups([advance_em(word, style) for word in words], space, max_em) or []
    allowed = max_lines
    if max_height is not None:
        allowed = min(allowed, max(1, int(max_height // (style.line_height * size))))

    lines = [" ".join(words[index] for index in group) for group in groups]
    if len(lines) <= allowed:
        return lines

    kept = lines[:allowed]
    kept[-1] = _ellipsise(kept[-1], style, max_em)
    return kept


def _ellipsise(line: str, style: TextStyle, max_em: float) -> str:
    ellipsis = "…"
    candidate = line.rstrip() + ellipsis
    while advance_em(candidate, style) > max_em and len(candidate) > 2:
        candidate = candidate[:-2].rstrip() + ellipsis
    return candidate
