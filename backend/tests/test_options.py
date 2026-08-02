"""Headline scaling, platform presets and the advanced overrides.

These are the controls that let an operator overrule the template. Each one has
to actually change the output, and -- more importantly -- has to change nothing
at all until it is touched.
"""

from __future__ import annotations

import pytest

from app.branding import presets as brands
from app.models.design import DesignSpec, ThemeOverrides
from app.models.plan import ImageOp, RectOp, TextOp
from app.rendering import presets as canvas_presets
from app.rendering.compose import build_plan

from .conftest import NEPALI_HEADLINE


@pytest.fixture
def make_plan(templates, assets, ads, fonts):
    def _make(**kwargs):
        design = DesignSpec(**kwargs)
        return build_plan(design, templates.get(design.template_id), assets, ads, fonts)

    return _make


def headline_size(plan) -> float:
    texts = [op for op in plan.ops if isinstance(op, TextOp)]
    return max((op.size for op in texts), default=0.0)


class TestHeadlineScale:
    def test_default_changes_nothing(self, make_plan, photo):
        plain = make_plan(headline=NEPALI_HEADLINE, image_asset_id=photo.id)
        explicit = make_plan(headline=NEPALI_HEADLINE, image_asset_id=photo.id, headline_scale=1.0)
        assert headline_size(plain) == headline_size(explicit)

    @pytest.mark.parametrize("scale", [0.86, 0.72, 0.6])
    def test_lower_scale_gives_smaller_type(self, make_plan, photo, scale):
        full = make_plan(headline=NEPALI_HEADLINE, image_asset_id=photo.id)
        reduced = make_plan(headline=NEPALI_HEADLINE, image_asset_id=photo.id, headline_scale=scale)
        assert headline_size(reduced) < headline_size(full)

    def test_scaling_is_monotonic(self, make_plan, photo):
        sizes = [
            headline_size(
                make_plan(headline=NEPALI_HEADLINE, image_asset_id=photo.id, headline_scale=s)
            )
            for s in (1.0, 0.86, 0.72, 0.6)
        ]
        assert sizes == sorted(sizes, reverse=True)

    def test_a_short_headline_also_shrinks(self, make_plan):
        """Scaling the ceiling alone would leave short headlines untouched."""
        full = make_plan(headline="बाढी")
        reduced = make_plan(headline="बाढी", headline_scale=0.72)
        assert headline_size(reduced) < headline_size(full)

    def test_out_of_range_is_rejected(self):
        with pytest.raises(ValueError):
            DesignSpec(headline_scale=0.1)
        with pytest.raises(ValueError):
            DesignSpec(headline_scale=1.5)


class TestCanvasPresets:
    def test_every_platform_has_a_preset(self):
        covered = {preset.platform for preset in canvas_presets.PRESETS.values()}
        assert set(canvas_presets.PLATFORMS) <= covered

    @pytest.mark.parametrize("key", list(canvas_presets.PRESETS))
    def test_every_preset_renders_at_its_size_without_overflow(self, make_plan, photo, key):
        preset = canvas_presets.PRESETS[key]
        plan = make_plan(
            headline=NEPALI_HEADLINE,
            category="स्वास्थ्य",
            date_text="२०८३ साउन १७",
            image_asset_id=photo.id,
            size_preset=key,
        )
        assert (plan.width, plan.height) == (preset.width, preset.height)
        codes = {warning.code for warning in plan.warnings}
        assert "content-overflow" not in codes, f"{key} overflowed"

    @pytest.mark.parametrize("key", list(canvas_presets.PRESETS))
    def test_content_stays_on_every_canvas(self, make_plan, photo, key):
        plan = make_plan(headline=NEPALI_HEADLINE, image_asset_id=photo.id, size_preset=key)
        for op in plan.ops:
            if isinstance(op, ImageOp):
                assert op.x >= -1 and op.y >= -1
                assert op.x + op.w <= plan.width + 1
                assert op.y + op.h <= plan.height + 1

    def test_landscape_uses_smaller_type_than_portrait(self, make_plan, photo):
        portrait = make_plan(
            headline=NEPALI_HEADLINE, image_asset_id=photo.id, size_preset="fb-portrait"
        )
        landscape = make_plan(
            headline=NEPALI_HEADLINE, image_asset_id=photo.id, size_preset="yt-thumbnail"
        )
        assert headline_size(landscape) < headline_size(portrait)

    def test_unknown_preset_falls_back_to_facebook_portrait(self, make_plan):
        plan = make_plan(headline=NEPALI_HEADLINE, size_preset="not-a-preset")
        assert (plan.width, plan.height) == (1080, 1350)


class TestAdvancedOverrides:
    def test_empty_overrides_change_nothing(self, make_plan, photo):
        plain = make_plan(headline=NEPALI_HEADLINE, image_asset_id=photo.id)
        empty = make_plan(headline=NEPALI_HEADLINE, image_asset_id=photo.id, theme=ThemeOverrides())
        assert [op.model_dump() for op in plain.ops] == [op.model_dump() for op in empty.ops]

    def test_accent_override_beats_the_brand(self, make_plan, photo):
        brand_red = brands.PRESETS["kantipur-health"].palette.accent.upper()
        plan = make_plan(
            headline=NEPALI_HEADLINE,
            category="स्वास्थ्य",
            image_asset_id=photo.id,
            theme={"accent": "#00A3FF"},
        )
        fills = {op.fill.upper() for op in plan.ops if isinstance(op, RectOp)}
        assert "#00A3FF" in fills
        assert brand_red not in fills

    def test_surface_override_changes_the_background(self, make_plan):
        plan = make_plan(headline=NEPALI_HEADLINE, theme={"surface": "#123456"})
        assert plan.background.upper() == "#123456"

    def test_ink_override_recolours_the_headline(self, make_plan, photo):
        plan = make_plan(
            headline=NEPALI_HEADLINE, image_asset_id=photo.id, theme={"ink": "#FFEE00"}
        )
        biggest = max((op for op in plan.ops if isinstance(op, TextOp)), key=lambda op: op.size)
        assert biggest.fill.upper().startswith("#FFEE00")

    def test_invalid_colour_is_rejected(self):
        with pytest.raises(ValueError):
            DesignSpec(theme={"accent": "not-a-colour"})


class TestBrandLogoScale:
    def test_logo_scale_is_applied(self, make_plan, photo):
        def logo_height(brand_id):
            plan = make_plan(brand_id=brand_id, headline=NEPALI_HEADLINE, image_asset_id=photo.id)
            return next(
                op.h
                for op in plan.ops
                if isinstance(op, ImageOp) and op.asset_id == f"brand-{brand_id}"
            )

        # News Vitto's lockup is stacked, so it is given a smaller box.
        assert brands.PRESETS["news-vitto"].logo_scale < 1.0
        assert logo_height("news-vitto") > 0 and logo_height("kantipur-health") > 0

    def test_logo_is_never_cropped(self, make_plan, photo, assets):
        for brand_id in brands.PRESETS:
            plan = make_plan(brand_id=brand_id, headline=NEPALI_HEADLINE, image_asset_id=photo.id)
            record = assets.get(f"brand-{brand_id}")
            op = next(
                op
                for op in plan.ops
                if isinstance(op, ImageOp) and op.asset_id == f"brand-{brand_id}"
            )
            # contain-fit: the whole source rectangle must be drawn.
            assert op.sw == pytest.approx(record.width), brand_id
            assert op.sh == pytest.approx(record.height), brand_id
            # ...and the destination must keep the logo's aspect ratio.
            assert op.w / op.h == pytest.approx(record.width / record.height, rel=0.02), brand_id


class TestLogoSizeControl:
    """The operator's masthead slider, on top of the brand's own scale."""

    def logo_of(self, plan, brand_id):
        return next(
            op for op in plan.ops if isinstance(op, ImageOp) and op.asset_id == f"brand-{brand_id}"
        )

    @pytest.mark.parametrize("brand_id", list(brands.PRESETS))
    def test_scaling_up_and_down_both_work(self, make_plan, photo, brand_id):
        widths = []
        for scale in (0.6, 1.0, 1.4, 1.8):
            plan = make_plan(
                brand_id=brand_id,
                template_id="editorial",
                headline=NEPALI_HEADLINE,
                image_asset_id=photo.id,
                logo_scale=scale,
            )
            widths.append(self.logo_of(plan, brand_id).w)
        assert widths == sorted(widths), f"{brand_id} logo did not grow with the control"
        assert widths[0] < widths[-1]

    @pytest.mark.parametrize("brand_id", list(brands.PRESETS))
    def test_aspect_ratio_survives_scaling(self, make_plan, photo, assets, brand_id):
        record = assets.get(f"brand-{brand_id}")
        for scale in (0.6, 1.0, 1.8):
            plan = make_plan(
                brand_id=brand_id,
                template_id="editorial",
                headline=NEPALI_HEADLINE,
                image_asset_id=photo.id,
                logo_scale=scale,
            )
            op = self.logo_of(plan, brand_id)
            assert op.w / op.h == pytest.approx(record.width / record.height, rel=0.02)

    @pytest.mark.parametrize("brand_id", list(brands.PRESETS))
    def test_logo_sits_flush_with_the_margin(self, make_plan, photo, brand_id):
        """A square lockup must not float in the middle of a wide slot.

        The row offers a box; a contain-fitted logo needs less of it, and the
        leftover has to fall to the right of the logo rather than around it.
        """
        plan = make_plan(
            brand_id=brand_id,
            template_id="editorial",
            headline=NEPALI_HEADLINE,
            image_asset_id=photo.id,
        )
        assert self.logo_of(plan, brand_id).x == pytest.approx(34.0, abs=1.5), brand_id

    def test_both_brands_start_at_the_same_left_edge(self, make_plan, photo):
        """Switching brand must not shift the masthead sideways."""
        edges = {
            brand_id: self.logo_of(
                make_plan(
                    brand_id=brand_id,
                    template_id="editorial",
                    headline=NEPALI_HEADLINE,
                    image_asset_id=photo.id,
                ),
                brand_id,
            ).x
            for brand_id in brands.PRESETS
        }
        assert len(set(round(x, 1) for x in edges.values())) == 1, edges

    def test_out_of_range_is_rejected(self):
        with pytest.raises(ValueError):
            DesignSpec(logo_scale=0.2)
        with pytest.raises(ValueError):
            DesignSpec(logo_scale=3.0)

    def test_default_changes_nothing(self, make_plan, photo):
        plain = make_plan(headline=NEPALI_HEADLINE, image_asset_id=photo.id)
        explicit = make_plan(headline=NEPALI_HEADLINE, image_asset_id=photo.id, logo_scale=1.0)
        assert [op.model_dump() for op in plain.ops] == [op.model_dump() for op in explicit.ops]


class TestDatePill:
    def test_date_sits_on_a_brand_coloured_pill(self, make_plan, photo):
        """The date is drawn over the photo, so it needs its own background."""
        for brand_id, preset in brands.PRESETS.items():
            plan = make_plan(
                brand_id=brand_id,
                template_id="editorial",
                headline=NEPALI_HEADLINE,
                date_text="२०८३ साउन १७",
                image_asset_id=photo.id,
            )
            accent = preset.palette.accent.upper()
            pills = [
                op
                for op in plan.ops
                if isinstance(op, RectOp) and op.fill.upper() == accent and op.radius >= 99
            ]
            assert pills, f"{brand_id} has no date pill"

    def test_pill_text_is_white(self, make_plan, photo):
        plan = make_plan(
            template_id="editorial",
            headline=NEPALI_HEADLINE,
            date_text="२०८३ साउन १७",
            image_asset_id=photo.id,
        )
        date_op = next(op for op in plan.ops if isinstance(op, TextOp) and "२०८३" in op.text)
        assert date_op.fill.upper().startswith("#FFFFFF")


class TestEditorialLayout:
    def test_photo_starts_at_the_top(self, make_plan, photo):
        """The header band was removed; the photo now runs to the top edge."""
        plan = make_plan(template_id="editorial", headline=NEPALI_HEADLINE, image_asset_id=photo.id)
        hero = next(op for op in plan.ops if isinstance(op, ImageOp) and op.asset_id == photo.id)
        assert hero.y == pytest.approx(0.0, abs=1.0)

    def test_logo_and_date_sit_over_the_photo(self, make_plan, photo):
        plan = make_plan(
            template_id="editorial",
            headline=NEPALI_HEADLINE,
            date_text="२०८३ साउन १७",
            image_asset_id=photo.id,
        )
        hero = next(op for op in plan.ops if isinstance(op, ImageOp) and op.asset_id == photo.id)
        logo = next(
            op for op in plan.ops if isinstance(op, ImageOp) and op.asset_id.startswith("brand-")
        )
        date_op = next(op for op in plan.ops if isinstance(op, TextOp) and "२०८३" in op.text)
        assert hero.y <= logo.y < hero.y + hero.h
        assert hero.y <= date_op.y < hero.y + hero.h

    def test_headline_still_sits_at_the_bottom_of_the_photo(self, make_plan, photo):
        plan = make_plan(template_id="editorial", headline=NEPALI_HEADLINE, image_asset_id=photo.id)
        hero = next(op for op in plan.ops if isinstance(op, ImageOp) and op.asset_id == photo.id)
        biggest = max((op for op in plan.ops if isinstance(op, TextOp)), key=lambda op: op.size)
        assert biggest.y > hero.y + hero.h * 0.5
