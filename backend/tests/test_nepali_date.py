"""Bikram Sambat conversion.

The date is pre-filled for the operator, so a wrong table would silently put
the wrong date on every thumbnail a newsroom publishes. These tests exist to
make that impossible to ship.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.core import nepali_date as nd


class TestAnchors:
    def test_published_new_year_dates_all_match(self):
        assert nd.verify_anchors() == []

    def test_epoch(self):
        assert nd.from_gregorian(nd.EPOCH_AD) == (nd.EPOCH_BS_YEAR, 1, 1)

    def test_covers_the_present_era(self):
        assert nd.MIN_BS_YEAR <= 2083 <= nd.MAX_BS_YEAR


class TestConversion:
    @pytest.mark.parametrize(
        "gregorian,expected",
        [
            (date(2026, 8, 1), (2083, 4, 16)),
            (date(2026, 4, 14), (2083, 1, 1)),
            # BS 2082 Chaitra has 30 days, so this is the last day of the year.
            (date(2026, 4, 13), (2082, 12, 30)),
            (date(2025, 1, 1), (2081, 9, 17)),
        ],
    )
    def test_known_dates(self, gregorian, expected):
        assert nd.from_gregorian(gregorian) == expected

    def test_round_trip_over_a_decade(self):
        """Every day for ten years must survive AD -> BS -> AD unchanged."""
        day = date(2020, 1, 1)
        end = date(2030, 1, 1)
        while day < end:
            assert nd.to_gregorian(*nd.from_gregorian(day)) == day
            day += timedelta(days=1)

    def test_consecutive_days_advance_by_one(self):
        day = date(2026, 4, 10)
        previous = nd.from_gregorian(day)
        for _ in range(400):
            day += timedelta(days=1)
            current = nd.from_gregorian(day)
            same_month = current[:2] == previous[:2]
            assert (current[2] == previous[2] + 1) if same_month else current[2] == 1
            previous = current

    def test_month_lengths_are_plausible(self):
        for months in nd.MONTH_DAYS:
            assert len(months) == 12
            assert all(28 <= length <= 32 for length in months)
            assert 353 <= sum(months) <= 380

    def test_out_of_range_is_rejected(self):
        with pytest.raises(nd.DateOutOfRange):
            nd.from_gregorian(date(1900, 1, 1))
        with pytest.raises(nd.DateOutOfRange):
            nd.to_gregorian(1900, 1, 1)
        with pytest.raises(nd.DateOutOfRange):
            nd.to_gregorian(2083, 13, 1)
        with pytest.raises(nd.DateOutOfRange):
            nd.to_gregorian(2083, 1, 40)


class TestFormatting:
    def test_nepali_digits(self):
        assert nd.to_nepali_digits(2083) == "२०८३"
        assert nd.from_nepali_digits("२०८३") == "2083"

    def test_formatted_date_reads_naturally(self):
        assert nd.format_nepali(date(2026, 8, 1)) == "२०८३ साउन १६"

    def test_weekday_prefix(self):
        # 2026-08-01 is a Saturday.
        assert nd.format_nepali(date(2026, 8, 1), with_weekday=True).startswith("शनिबार")

    def test_describe_has_everything_the_ui_needs(self):
        described = nd.describe(date(2026, 8, 1))
        for key in ("gregorian", "year", "month", "day", "monthName", "weekday", "formatted"):
            assert key in described
        assert described["monthName"] == "साउन"

    def test_todays_date_does_not_raise(self):
        assert nd.format_nepali()
