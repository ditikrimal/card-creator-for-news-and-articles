"""API surface and export tests."""

from __future__ import annotations

import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.main import app
from app.rendering.colors import ColorResolver, contrast_ratio, mix, readable_ink, with_alpha

from .conftest import NEPALI_HEADLINE


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


class TestColors:
    def test_alpha_round_trip(self):
        assert with_alpha("#FF0000", 0.5).upper().startswith("#FF0000")
        assert len(with_alpha("#FF0000", 0.5)) == 9

    def test_short_hex_expands(self):
        resolver = ColorResolver({"a": "#F00"})
        assert resolver.resolve("@a") == "#F00"

    def test_token_alpha_suffix(self):
        resolver = ColorResolver({"ink": "#FFFFFF"})
        assert resolver.resolve("@ink/40").upper() == "#FFFFFF66"

    def test_token_indirection(self):
        resolver = ColorResolver({"accent": "@brand.accent", "brand.accent": "#123456"})
        assert resolver.resolve("@accent") == "#123456"

    def test_unknown_token_is_transparent(self):
        assert ColorResolver({}).resolve("@nope") == "#00000000"

    def test_cyclic_token_terminates(self):
        resolver = ColorResolver({"a": "@b", "b": "@a"})
        assert resolver.resolve("@a") == "#00000000"

    def test_readable_ink_picks_contrast(self):
        assert readable_ink("#FFFFFF") == "#0B1220"
        assert readable_ink("#000000") == "#FFFFFF"

    def test_contrast_ratio_is_symmetric(self):
        assert contrast_ratio("#000", "#FFF") == pytest.approx(21, rel=0.01)

    def test_mix_midpoint(self):
        assert mix("#000000", "#FFFFFF", 0.5).upper() in {"#7F7F7F", "#808080"}


class TestApi:
    def test_health(self, client):
        body = client.get("/api/health").json()
        assert body["status"] == "ok"
        assert body["templates"] >= 5
        assert body["templateErrors"] == []

    def test_bootstrap_has_everything_the_ui_needs(self, client):
        body = client.get("/api/bootstrap").json()
        for key in ("templates", "brands", "presets", "fonts", "ads", "photos", "defaults"):
            assert key in body
        # The studio needs today's date and the default footer without a
        # second round trip, or the first paint shows an empty date field.
        assert body["defaults"]["nepaliDate"]["formatted"]
        assert body["defaults"]["footerText"] == "विस्तृत कमेन्टमा"
        assert len(body["brands"]) == 2

    def test_brands_endpoint_lists_both_newsrooms(self, client):
        brands = client.get("/api/brands").json()
        assert {b["id"] for b in brands} == {"kantipur-health", "news-vitto"}
        assert all(b["logoUrl"] and b["palette"]["accent"] for b in brands)

    def test_brand_logo_is_served(self, client):
        assert client.get("/api/assets/brand-kantipur-health/file").status_code == 200

    def test_brand_logo_cannot_be_deleted(self, client):
        assert client.delete("/api/assets/brand-kantipur-health").status_code == 403

    def test_nepali_date_endpoint(self, client):
        body = client.get("/api/nepali-date?on=2026-08-01").json()
        assert body["formatted"] == "२०८३ साउन १६"
        assert client.get("/api/nepali-date").json()["formatted"]
        assert client.get("/api/nepali-date?on=nonsense").status_code == 400

    def test_font_css_lists_every_face(self, client):
        css = client.get("/api/fonts/fonts.css").text
        assert css.count("@font-face") >= 15
        assert "NotoSansDevanagari-Bold.ttf" in css

    def test_font_route_serves_only_font_files_in_the_fonts_directory(self, client):
        assert client.get("/api/fonts/file/NotoSansDevanagari-Bold.ttf").status_code == 200
        # Not a font, a subdirectory, or an escape attempt.
        for attempt in ("fonts.json", "_src%2FInter-VF.ttf", "..%2F..%2Fmain.py", "nope.ttf"):
            assert client.get(f"/api/fonts/file/{attempt}").status_code == 404, attempt

    def test_unmatched_api_paths_are_json_404s_not_the_spa_shell(self, client):
        """The SPA catch-all must not swallow API mistakes and return HTML."""
        response = client.get("/api/definitely-not-a-route")
        assert response.status_code == 404
        assert "text/html" not in response.headers.get("content-type", "")

    def test_unknown_template_is_rejected(self, client):
        response = client.post(
            "/api/render/plan", json={"design": {"template_id": "nope", "headline": "x"}}
        )
        assert response.status_code == 404

    def test_plan_round_trip(self, client):
        response = client.post(
            "/api/render/plan",
            json={"design": {"template_id": "editorial", "headline": NEPALI_HEADLINE}},
        )
        assert response.status_code == 200
        plan = response.json()
        assert (plan["width"], plan["height"]) == (1080, 1350)
        assert plan["ops"] and plan["fonts"]

    def test_invalid_design_is_a_422(self, client):
        response = client.post(
            "/api/render/plan",
            json={"design": {"template_id": "editorial", "image": {"brightness": 99}}},
        )
        assert response.status_code == 422

    @pytest.mark.parametrize("scale,expected", [(1, (1080, 1350)), (2, (2160, 2700))])
    def test_export_produces_a_png_at_the_requested_scale(self, client, scale, expected):
        response = client.post(
            "/api/render/export",
            json={
                "design": {"template_id": "editorial", "headline": NEPALI_HEADLINE},
                "scale": scale,
            },
        )
        assert response.status_code == 200
        assert response.headers["content-type"] == "image/png"
        assert "attachment" in response.headers["content-disposition"]

        image = Image.open(io.BytesIO(response.content))
        assert image.size == expected
        assert image.format == "PNG"

    def test_export_filename_is_sanitised(self, client):
        response = client.post(
            "/api/render/export",
            json={
                "design": {"template_id": "editorial", "headline": "x"},
                "filename": "../../etc/pass wd",
            },
        )
        filename = response.headers["content-disposition"].split("filename=")[1].strip('"')
        assert "/" not in filename and "\\" not in filename
        assert ".." not in filename
        assert not filename.startswith(".")
        assert filename.endswith(".png")

    def test_upload_rejects_non_images(self, client):
        response = client.post(
            "/api/assets",
            files={"file": ("notes.txt", b"this is not an image", "text/plain")},
            data={"kind": "upload"},
        )
        assert response.status_code == 400

    def test_upload_rejects_unknown_kind(self, client):
        response = client.post(
            "/api/assets",
            files={"file": ("a.png", b"\x89PNG\r\n\x1a\n", "image/png")},
            data={"kind": "malware"},
        )
        assert response.status_code == 400

    def test_upload_and_delete_round_trip(self, client):
        buffer = io.BytesIO()
        Image.new("RGB", (400, 300), (200, 40, 40)).save(buffer, format="PNG")

        created = client.post(
            "/api/assets",
            files={"file": ("test.png", buffer.getvalue(), "image/png")},
            data={"kind": "upload"},
        )
        assert created.status_code == 201
        record = created.json()
        assert (record["width"], record["height"]) == (400, 300)

        assert client.get(f"/api/assets/{record['id']}/file").status_code == 200
        assert client.delete(f"/api/assets/{record['id']}").status_code == 204
        assert client.get(f"/api/assets/{record['id']}/file").status_code == 404

    def test_missing_asset_is_a_404(self, client):
        assert client.get("/api/assets/nope/file").status_code == 404
        assert client.delete("/api/ads/nope").status_code == 404
