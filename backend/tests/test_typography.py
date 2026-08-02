"""Typography invariants.

Nepali is the reason this project shapes text itself instead of using
``ImageDraw.text``, so the shaping tests are the ones that matter most.
"""

from __future__ import annotations

import pytest

from app.rendering.text import (
    TextStyle,
    advance_em,
    fit_text,
    has_complex_script,
    measure,
    shape,
)

from .conftest import ENGLISH_HEADLINE, NEPALI_HEADLINE

SANS = "noto-sans-devanagari"


def style(weight: int = 800, tracking: float = 0.0) -> TextStyle:
    return TextStyle(family=SANS, weight=weight, tracking=tracking, line_height=1.16)


class TestShaping:
    def test_nepali_has_no_missing_glyphs(self):
        shaped = shape(NEPALI_HEADLINE, SANS, 800)
        assert shaped.glyphs, "shaping produced nothing"
        # Glyph id 0 is .notdef -- a tofu box in the output.
        assert all(glyph.gid != 0 for glyph in shaped.glyphs)

    def test_conjuncts_are_formed(self):
        """उद्ध is three code points that shape into fewer, combined glyphs."""
        conjunct = "उद्धार"
        shaped = shape(conjunct, SANS, 700)
        assert len(shaped.glyphs) < len(conjunct)

    def test_reordering_happens(self):
        """A short-i matra is typed after its consonant but drawn before it."""
        shaped = shape("कि", SANS, 400)
        assert len(shaped.glyphs) == 2
        # The matra ends up to the left of the consonant it belongs to.
        assert shaped.glyphs[0].x < shaped.glyphs[1].x

    def test_advance_scales_linearly_with_size(self):
        """The auto-fit search depends on this being exactly true."""
        at_50 = measure(NEPALI_HEADLINE, style(), 50)
        at_100 = measure(NEPALI_HEADLINE, style(), 100)
        assert at_100 == pytest.approx(at_50 * 2, rel=1e-9)

    def test_latin_falls_back_when_family_lacks_coverage(self):
        shaped = shape("Hello", "noto-serif-devanagari", 400)
        assert all(glyph.gid != 0 for glyph in shaped.glyphs)

    def test_tracking_widens_latin_only(self):
        plain = advance_em("BREAKING", style(700))
        tracked = advance_em("BREAKING", style(700, tracking=0.1))
        assert tracked > plain

    def test_complex_script_detection(self):
        assert has_complex_script(NEPALI_HEADLINE)
        assert not has_complex_script(ENGLISH_HEADLINE)


class TestAutoFit:
    @pytest.mark.parametrize("text", [NEPALI_HEADLINE, ENGLISH_HEADLINE, "बाढी", "A"])
    @pytest.mark.parametrize("width", [520, 760, 984])
    def test_never_exceeds_the_box(self, text, width):
        fitted = fit_text(text, style(), width, max_lines=3, min_size=24, max_size=96)
        assert len(fitted.lines) <= 3
        for line in fitted.lines:
            assert line.width <= width + 0.5, f"{line.text!r} overflows"

    def test_respects_the_size_range(self):
        fitted = fit_text("बाढी", style(), 984, max_lines=3, min_size=30, max_size=64)
        assert 30 <= fitted.size <= 64

    def test_short_text_gets_the_maximum_size(self):
        fitted = fit_text("बाढी", style(), 984, max_lines=3, min_size=30, max_size=72)
        assert fitted.size == 72

    def test_longer_text_gets_a_smaller_size(self):
        short = fit_text("बाढी अपडेट", style(), 984, max_lines=3, min_size=24, max_size=92)
        long = fit_text(NEPALI_HEADLINE * 2, style(), 984, max_lines=3, min_size=24, max_size=92)
        assert long.size < short.size

    def test_impossible_text_is_truncated_not_overflowed(self):
        fitted = fit_text(NEPALI_HEADLINE * 6, style(), 400, max_lines=2, min_size=40, max_size=60)
        assert fitted.truncated
        assert len(fitted.lines) <= 2
        for line in fitted.lines:
            assert line.width <= 400 + 0.5

    def test_empty_text_produces_no_lines(self):
        fitted = fit_text("   ", style(), 984)
        assert fitted.is_empty
        assert fitted.height == 0

    def test_balancing_beats_greedy_raggedness(self):
        """Balanced wrapping should not leave one line far shorter than the rest."""
        balanced = fit_text(
            ENGLISH_HEADLINE, style(), 900, max_lines=3, min_size=30, max_size=70, balance=True
        )
        greedy = fit_text(
            ENGLISH_HEADLINE, style(), 900, max_lines=3, min_size=30, max_size=70, balance=False
        )

        def spread(fitted):
            widths = [line.width for line in fitted.lines]
            return max(widths) - min(widths)

        assert spread(balanced) <= spread(greedy) + 1e-6

    def test_explicit_newlines_are_honoured(self):
        fitted = fit_text("पहिलो\nदोस्रो", style(), 984, max_lines=3, min_size=20, max_size=60)
        assert len(fitted.lines) == 2

    def test_max_height_forces_a_smaller_size(self):
        loose = fit_text(NEPALI_HEADLINE, style(), 984, max_lines=3, min_size=20, max_size=90)
        tight = fit_text(
            NEPALI_HEADLINE, style(), 984, max_lines=3, min_size=20, max_size=90, max_height=120
        )
        assert tight.height <= 120.5
        assert tight.size < loose.size

    def test_first_baseline_sits_inside_the_block(self):
        fitted = fit_text(NEPALI_HEADLINE, style(), 984, max_lines=3, min_size=24, max_size=80)
        offset = fitted.first_baseline_offset()
        assert 0 < offset < fitted.line_height_px
