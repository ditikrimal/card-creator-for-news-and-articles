"""Layout engine, template and brand invariants.

Every template must survive the same abuse: an empty design, a very long Nepali
headline, no photo, either brand, and an advertisement switched on.
"""

from __future__ import annotations

import pytest

from app.branding import presets as brands
from app.models.design import AdSettings, DesignSpec
from app.models.plan import ImageOp, RectOp, TextOp
from app.rendering.compose import build_plan
from app.rendering.images import contain_size, cover_crop
from app.rendering.presets import PRESETS

from .conftest import ENGLISH_HEADLINE, HUGE_HEADLINE, NEPALI_HEADLINE


def template_ids(templates):
    return [template.id for template in templates.list()]


@pytest.fixture
def make_plan(templates, assets, ads, fonts):
    def _make(**kwargs):
        design = DesignSpec(**kwargs)
        return build_plan(design, templates.get(design.template_id), assets, ads, fonts)

    return _make


class TestCoverCrop:
    @pytest.mark.parametrize(
        "src,dst",
        [((1600, 1067), (984, 600)), ((900, 1350), (984, 600)), ((1000, 1000), (500, 900))],
    )
    def test_crop_stays_inside_the_source(self, src, dst):
        crop = cover_crop(*src, *dst, 0.5, 0.4)
        assert crop.sx >= -1e-9 and crop.sy >= -1e-9
        assert crop.sx + crop.sw <= src[0] + 1e-6
        assert crop.sy + crop.sh <= src[1] + 1e-6

    def test_crop_matches_the_destination_aspect(self):
        crop = cover_crop(1600, 1067, 984, 600, 0.5, 0.4)
        assert crop.sw / crop.sh == pytest.approx(984 / 600, rel=1e-6)

    def test_focal_point_at_the_edge_still_fills_the_frame(self):
        crop = cover_crop(1600, 1067, 984, 600, 0.0, 0.0)
        assert crop.sw > 0 and crop.sh > 0 and crop.sx == pytest.approx(0.0)

    def test_focal_point_moves_the_window(self):
        left = cover_crop(1600, 600, 400, 600, 0.1, 0.5)
        right = cover_crop(1600, 600, 400, 600, 0.9, 0.5)
        assert left.sx < right.sx

    def test_contain_never_exceeds_the_box(self):
        width, height = contain_size(1400, 240, 500, 120)
        assert width <= 500 + 1e-6 and height <= 120 + 1e-6


class TestTemplates:
    def test_there_are_five_templates(self, templates):
        assert len(templates.list()) == 5

    def test_empty_design_renders(self, make_plan, templates):
        for template_id in template_ids(templates):
            assert make_plan(template_id=template_id).ops, f"{template_id} produced nothing"

    @pytest.mark.parametrize("headline", [NEPALI_HEADLINE, ENGLISH_HEADLINE, "बाढी", HUGE_HEADLINE])
    def test_content_stays_on_the_canvas(self, make_plan, templates, photo, headline):
        for template_id in template_ids(templates):
            plan = make_plan(
                template_id=template_id,
                headline=headline,
                category="स्वास्थ्य",
                date_text="२०८३ साउन १६",
                image_asset_id=photo.id,
            )
            for op in plan.ops:
                if isinstance(op, TextOp):
                    assert op.x >= -1, f"{template_id}: text starts off-canvas"
                    assert op.x + op.width <= plan.width + 1, f"{template_id}: text overflows"
                    assert 0 <= op.y <= plan.height + 1, f"{template_id}: baseline off-canvas"
                elif isinstance(op, ImageOp):
                    assert op.x >= -1 and op.y >= -1
                    assert op.x + op.w <= plan.width + 1
                    assert op.y + op.h <= plan.height + 1

    def test_no_overflow_for_realistic_content(self, make_plan, templates, photo):
        for template_id in template_ids(templates):
            plan = make_plan(
                template_id=template_id,
                headline=NEPALI_HEADLINE,
                category="स्वास्थ्य",
                date_text="२०८३ साउन १६",
                image_asset_id=photo.id,
            )
            codes = {warning.code for warning in plan.warnings}
            assert "content-overflow" not in codes, f"{template_id} overflowed"

    def test_missing_photo_still_produces_a_full_design(self, make_plan, templates):
        for template_id in template_ids(templates):
            plan = make_plan(template_id=template_id, headline=NEPALI_HEADLINE)
            assert len(plan.ops) >= 3

    @pytest.mark.parametrize("preset", list(PRESETS))
    def test_every_preset_renders_at_its_declared_size(self, make_plan, photo, preset):
        plan = make_plan(headline=NEPALI_HEADLINE, image_asset_id=photo.id, size_preset=preset)
        assert (plan.width, plan.height) == (PRESETS[preset].width, PRESETS[preset].height)

    def test_default_export_is_facebook_portrait(self, make_plan):
        plan = make_plan(headline=NEPALI_HEADLINE)
        assert (plan.width, plan.height) == (1080, 1350)

    def test_fonts_used_are_reported(self, make_plan, photo):
        plan = make_plan(headline=NEPALI_HEADLINE, image_asset_id=photo.id)
        assert plan.fonts
        assert all(font.css_name and font.file for font in plan.fonts)


class TestHeadlineFit:
    """The green / amber / red indicator must reflect what actually rendered."""

    def test_empty_headline_reports_empty(self, make_plan):
        assert make_plan(headline="").headline.status == "empty"

    def test_placeholder_is_not_measured_as_a_headline(self, make_plan):
        # Templates show guide text when the headline is blank; measuring that
        # would show the operator a confident "good" for an empty design.
        fit = make_plan(headline="").headline
        assert fit.characters == 0 and fit.lines == 0

    def test_short_headline_is_good_and_full_size(self, make_plan):
        fit = make_plan(headline="बाढी अपडेट").headline
        assert fit.status == "good"
        assert fit.fill == pytest.approx(1.0)
        assert fit.lines == 1

    def test_very_long_headline_is_flagged(self, make_plan):
        fit = make_plan(headline=HUGE_HEADLINE).headline
        assert fit.status == "over"
        assert fit.lines <= 3

    def test_status_degrades_as_the_headline_grows(self, make_plan):
        order = {"good": 0, "tight": 1, "over": 2}
        previous = -1
        for headline in ("बाढी", NEPALI_HEADLINE, HUGE_HEADLINE):
            fit = make_plan(headline=headline).headline
            assert order[fit.status] >= previous
            previous = order[fit.status]

    def test_never_more_than_three_lines(self, make_plan, templates):
        for template_id in template_ids(templates):
            fit = make_plan(template_id=template_id, headline=HUGE_HEADLINE * 2).headline
            assert fit.lines <= 3, f"{template_id} exceeded three lines"


class TestBrands:
    def test_both_brands_exist_with_logos(self):
        assert set(brands.PRESETS) == {"kantipur-health", "news-vitto"}
        assert brands.missing_logos() == []

    def test_brand_logo_reaches_the_canvas(self, make_plan, photo):
        for brand_id in brands.PRESETS:
            plan = make_plan(brand_id=brand_id, headline=NEPALI_HEADLINE, image_asset_id=photo.id)
            logo_ops = [
                op
                for op in plan.ops
                if isinstance(op, ImageOp) and op.asset_id == f"brand-{brand_id}"
            ]
            assert logo_ops, f"{brand_id} logo missing from the plan"

    def test_switching_brand_switches_the_accent(self, make_plan, photo):
        def fills(brand_id):
            plan = make_plan(
                brand_id=brand_id,
                template_id="editorial",
                headline=NEPALI_HEADLINE,
                category="स्वास्थ्य",
                image_asset_id=photo.id,
            )
            return {op.fill.upper() for op in plan.ops if isinstance(op, RectOp)}

        kantipur = brands.PRESETS["kantipur-health"].palette.accent.upper()
        vitto = brands.PRESETS["news-vitto"].palette.accent.upper()
        assert kantipur in fills("kantipur-health")
        assert vitto in fills("news-vitto")
        assert vitto not in fills("kantipur-health")

    def test_brand_website_appears(self, make_plan, photo):
        plan = make_plan(
            brand_id="news-vitto",
            template_id="editorial",
            headline=NEPALI_HEADLINE,
            image_asset_id=photo.id,
        )
        texts = {op.text for op in plan.ops if isinstance(op, TextOp)}
        assert "newsvitto.com" in texts

    def test_unknown_brand_falls_back_to_the_default(self, make_plan):
        assert make_plan(brand_id="does-not-exist").brand_id == brands.DEFAULT_BRAND_ID


class TestFooterAndDate:
    def test_footer_text_is_rendered(self, make_plan, photo):
        plan = make_plan(
            headline=NEPALI_HEADLINE, footer_text="विस्तृत कमेन्टमा", image_asset_id=photo.id
        )
        texts = {op.text for op in plan.ops if isinstance(op, TextOp)}
        assert "विस्तृत कमेन्टमा" in texts

    def test_date_text_is_rendered_verbatim(self, make_plan, photo):
        plan = make_plan(
            headline=NEPALI_HEADLINE, date_text="२०८३ साउन १६", image_asset_id=photo.id
        )
        texts = {op.text for op in plan.ops if isinstance(op, TextOp)}
        assert "२०८३ साउन १६" in texts

    def test_no_subheadline_field_exists(self):
        assert "subheadline" not in DesignSpec.model_fields


class TestAdvertisement:
    def test_disabled_ad_changes_nothing(self, make_plan, photo, banner):
        without = make_plan(headline=NEPALI_HEADLINE, image_asset_id=photo.id)
        disabled = make_plan(
            headline=NEPALI_HEADLINE,
            image_asset_id=photo.id,
            ad=AdSettings(enabled=False, banner_id=banner.id),
        )
        assert len(without.ops) == len(disabled.ops)

    @pytest.mark.parametrize("position", ["bottom_strip", "top_strip", "right_sidebar"])
    def test_enabled_ad_appears_and_shrinks_the_hero(self, make_plan, photo, banner, position):
        def hero_of(plan):
            return next(
                op for op in plan.ops if isinstance(op, ImageOp) and op.asset_id == photo.id
            )

        without = make_plan(headline=NEPALI_HEADLINE, image_asset_id=photo.id)
        with_ad = make_plan(
            headline=NEPALI_HEADLINE,
            image_asset_id=photo.id,
            ad=AdSettings(enabled=True, banner_id=banner.id, position=position),
        )

        assert [
            op for op in with_ad.ops if isinstance(op, ImageOp) and op.asset_id == banner.asset_id
        ], f"banner missing for {position}"

        # The advertisement must take real space, not sit on top of the design.
        before, after = hero_of(without), hero_of(with_ad)
        assert after.h < before.h - 1 or after.w < before.w - 1, (
            f"hero did not yield space for the {position} banner"
        )

    @pytest.mark.parametrize("template_id", ["editorial", "split", "breaking", "sponsored"])
    def test_banner_is_never_cropped(self, make_plan, photo, banner, assets, template_id):
        record = assets.get(banner.asset_id)
        plan = make_plan(
            template_id=template_id,
            headline=NEPALI_HEADLINE,
            image_asset_id=photo.id,
            ad=AdSettings(enabled=True, banner_id=banner.id, position="bottom_strip"),
        )
        op = next(
            op for op in plan.ops if isinstance(op, ImageOp) and op.asset_id == banner.asset_id
        )
        # contain-fit means the whole source rectangle is used.
        assert op.sw == pytest.approx(record.width)
        assert op.sh == pytest.approx(record.height)

    def test_sponsored_gives_the_banner_more_room(self, make_plan, photo, banner):
        def banner_height(template_id):
            plan = make_plan(
                template_id=template_id,
                headline=NEPALI_HEADLINE,
                image_asset_id=photo.id,
                ad=AdSettings(enabled=True, banner_id=banner.id, position="bottom_strip"),
            )
            return next(
                op.h
                for op in plan.ops
                if isinstance(op, ImageOp) and op.asset_id == banner.asset_id
            )

        assert banner_height("sponsored") >= banner_height("editorial")

    def test_unknown_banner_is_ignored_rather_than_failing(self, make_plan, photo):
        plan = make_plan(
            headline=NEPALI_HEADLINE,
            image_asset_id=photo.id,
            ad=AdSettings(enabled=True, banner_id="does-not-exist"),
        )
        assert plan.ops
