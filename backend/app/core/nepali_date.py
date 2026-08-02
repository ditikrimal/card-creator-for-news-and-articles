"""Bikram Sambat calendar.

The studio pre-fills today's Nepali date so the user never has to type it, but
the field stays editable for back-dated or scheduled stories.

The BS calendar is not arithmetic: month lengths vary year to year and are
published by the Nepali calendar authority, so the only correct approach is a
lookup table. ``MONTH_DAYS`` holds the published days-per-month for BS 1975-2100,
anchored at BS 1975-01-01 = 1918-04-13 AD.  The table is taken from the
nepali-datetime package (MIT) rather than transcribed by hand.

``verify_anchors()`` checks the table against known Nepali New Year dates; it
runs in the test suite so a bad edit to the table cannot ship silently.
"""

from __future__ import annotations

from datetime import date, timedelta

#: BS 1975-01-01 corresponds to this Gregorian date.
EPOCH_BS_YEAR = 1975
EPOCH_AD = date(1918, 4, 13)

MONTHS_NE = [
    "बैशाख",
    "जेठ",
    "असार",
    "साउन",
    "भदौ",
    "असोज",
    "कार्तिक",
    "मंसिर",
    "पुष",
    "माघ",
    "फागुन",
    "चैत",
]

WEEKDAYS_NE = [
    "आइतबार",
    "सोमबार",
    "मंगलबार",
    "बुधबार",
    "बिहिबार",
    "शुक्रबार",
    "शनिबार",
]

_NE_DIGITS = "०१२३४५६७८९"

# fmt: off
#: Days in each of the twelve months, one row per BS year from 1975.
MONTH_DAYS: list[list[int]] = [
    [31, 31, 32, 32, 31, 30, 30, 29, 30, 29, 30, 30],  # 1975
    [31, 32, 31, 32, 31, 30, 30, 30, 29, 29, 30, 31],  # 1976
    [30, 32, 31, 32, 31, 30, 30, 30, 29, 30, 29, 31],  # 1977
    [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30],  # 1978
    [31, 31, 32, 32, 31, 30, 30, 29, 30, 29, 30, 30],  # 1979
    [31, 32, 31, 32, 31, 30, 30, 30, 29, 29, 30, 31],  # 1980
    [31, 31, 31, 32, 31, 31, 29, 30, 30, 29, 30, 30],  # 1981
    [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30],  # 1982
    [31, 31, 32, 32, 31, 30, 30, 29, 30, 29, 30, 30],  # 1983
    [31, 32, 31, 32, 31, 30, 30, 30, 29, 29, 30, 31],  # 1984
    [31, 31, 31, 32, 31, 31, 29, 30, 30, 29, 30, 30],  # 1985
    [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30],  # 1986
    [31, 32, 31, 32, 31, 30, 30, 29, 30, 29, 30, 30],  # 1987
    [31, 32, 31, 32, 31, 30, 30, 30, 29, 29, 30, 31],  # 1988
    [31, 31, 31, 32, 31, 31, 29, 30, 30, 29, 30, 30],  # 1989
    [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30],  # 1990
    [31, 32, 31, 32, 31, 30, 30, 30, 29, 29, 30, 30],  # 1991
    [31, 32, 31, 32, 31, 30, 30, 30, 29, 30, 29, 31],  # 1992
    [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30],  # 1993
    [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30],  # 1994
    [31, 32, 31, 32, 31, 30, 30, 30, 29, 29, 30, 30],  # 1995
    [31, 32, 31, 32, 31, 30, 30, 30, 29, 30, 29, 31],  # 1996
    [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30],  # 1997
    [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30],  # 1998
    [31, 32, 31, 32, 31, 30, 30, 30, 29, 29, 30, 31],  # 1999
    [30, 32, 31, 32, 31, 30, 30, 30, 29, 30, 29, 31],  # 2000
    [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30],  # 2001
    [31, 31, 32, 32, 31, 30, 30, 29, 30, 29, 30, 30],  # 2002
    [31, 32, 31, 32, 31, 30, 30, 30, 29, 29, 30, 31],  # 2003
    [30, 32, 31, 32, 31, 30, 30, 30, 29, 30, 29, 31],  # 2004
    [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30],  # 2005
    [31, 31, 32, 32, 31, 30, 30, 29, 30, 29, 30, 30],  # 2006
    [31, 32, 31, 32, 31, 30, 30, 30, 29, 29, 30, 31],  # 2007
    [31, 31, 31, 32, 31, 31, 29, 30, 30, 29, 29, 31],  # 2008
    [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30],  # 2009
    [31, 31, 32, 32, 31, 30, 30, 29, 30, 29, 30, 30],  # 2010
    [31, 32, 31, 32, 31, 30, 30, 30, 29, 29, 30, 31],  # 2011
    [31, 31, 31, 32, 31, 31, 29, 30, 30, 29, 30, 30],  # 2012
    [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30],  # 2013
    [31, 31, 32, 32, 31, 30, 30, 29, 30, 29, 30, 30],  # 2014
    [31, 32, 31, 32, 31, 30, 30, 30, 29, 29, 30, 31],  # 2015
    [31, 31, 31, 32, 31, 31, 29, 30, 30, 29, 30, 30],  # 2016
    [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30],  # 2017
    [31, 32, 31, 32, 31, 30, 30, 29, 30, 29, 30, 30],  # 2018
    [31, 32, 31, 32, 31, 30, 30, 30, 29, 30, 29, 31],  # 2019
    [31, 31, 31, 32, 31, 31, 30, 29, 30, 29, 30, 30],  # 2020
    [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30],  # 2021
    [31, 32, 31, 32, 31, 30, 30, 30, 29, 29, 30, 30],  # 2022
    [31, 32, 31, 32, 31, 30, 30, 30, 29, 30, 29, 31],  # 2023
    [31, 31, 31, 32, 31, 31, 30, 29, 30, 29, 30, 30],  # 2024
    [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30],  # 2025
    [31, 32, 31, 32, 31, 30, 30, 30, 29, 29, 30, 31],  # 2026
    [30, 32, 31, 32, 31, 30, 30, 30, 29, 30, 29, 31],  # 2027
    [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30],  # 2028
    [31, 31, 32, 31, 32, 30, 30, 29, 30, 29, 30, 30],  # 2029
    [31, 32, 31, 32, 31, 30, 30, 30, 29, 29, 30, 31],  # 2030
    [30, 32, 31, 32, 31, 30, 30, 30, 29, 30, 29, 31],  # 2031
    [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30],  # 2032
    [31, 31, 32, 32, 31, 30, 30, 29, 30, 29, 30, 30],  # 2033
    [31, 32, 31, 32, 31, 30, 30, 30, 29, 29, 30, 31],  # 2034
    [30, 32, 31, 32, 31, 31, 29, 30, 30, 29, 29, 31],  # 2035
    [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30],  # 2036
    [31, 31, 32, 32, 31, 30, 30, 29, 30, 29, 30, 30],  # 2037
    [31, 32, 31, 32, 31, 30, 30, 30, 29, 29, 30, 31],  # 2038
    [31, 31, 31, 32, 31, 31, 29, 30, 30, 29, 30, 30],  # 2039
    [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30],  # 2040
    [31, 31, 32, 32, 31, 30, 30, 29, 30, 29, 30, 30],  # 2041
    [31, 32, 31, 32, 31, 30, 30, 30, 29, 29, 30, 31],  # 2042
    [31, 31, 31, 32, 31, 31, 29, 30, 30, 29, 30, 30],  # 2043
    [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30],  # 2044
    [31, 32, 31, 32, 31, 30, 30, 29, 30, 29, 30, 30],  # 2045
    [31, 32, 31, 32, 31, 30, 30, 30, 29, 29, 30, 31],  # 2046
    [31, 31, 31, 32, 31, 31, 30, 29, 30, 29, 30, 30],  # 2047
    [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30],  # 2048
    [31, 32, 31, 32, 31, 30, 30, 30, 29, 29, 30, 30],  # 2049
    [31, 32, 31, 32, 31, 30, 30, 30, 29, 30, 29, 31],  # 2050
    [31, 31, 31, 32, 31, 31, 30, 29, 30, 29, 30, 30],  # 2051
    [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30],  # 2052
    [31, 32, 31, 32, 31, 30, 30, 30, 29, 29, 30, 30],  # 2053
    [31, 32, 31, 32, 31, 30, 30, 30, 29, 30, 29, 31],  # 2054
    [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30],  # 2055
    [31, 31, 32, 31, 32, 30, 30, 29, 30, 29, 30, 30],  # 2056
    [31, 32, 31, 32, 31, 30, 30, 30, 29, 29, 30, 31],  # 2057
    [30, 32, 31, 32, 31, 30, 30, 30, 29, 30, 29, 31],  # 2058
    [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30],  # 2059
    [31, 31, 32, 32, 31, 30, 30, 29, 30, 29, 30, 30],  # 2060
    [31, 32, 31, 32, 31, 30, 30, 30, 29, 29, 30, 31],  # 2061
    [31, 31, 31, 32, 31, 31, 29, 30, 29, 30, 29, 31],  # 2062
    [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30],  # 2063
    [31, 31, 32, 32, 31, 30, 30, 29, 30, 29, 30, 30],  # 2064
    [31, 32, 31, 32, 31, 30, 30, 30, 29, 29, 30, 31],  # 2065
    [31, 31, 31, 32, 31, 31, 29, 30, 30, 29, 29, 31],  # 2066
    [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30],  # 2067
    [31, 31, 32, 32, 31, 30, 30, 29, 30, 29, 30, 30],  # 2068
    [31, 32, 31, 32, 31, 30, 30, 30, 29, 29, 30, 31],  # 2069
    [31, 31, 31, 32, 31, 31, 29, 30, 30, 29, 30, 30],  # 2070
    [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30],  # 2071
    [31, 32, 31, 32, 31, 30, 30, 29, 30, 29, 30, 30],  # 2072
    [31, 32, 31, 32, 31, 30, 30, 30, 29, 29, 30, 31],  # 2073
    [31, 31, 31, 32, 31, 31, 30, 29, 30, 29, 30, 30],  # 2074
    [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30],  # 2075
    [31, 32, 31, 32, 31, 30, 30, 30, 29, 29, 30, 30],  # 2076
    [31, 32, 31, 32, 31, 30, 30, 30, 29, 30, 29, 31],  # 2077
    [31, 31, 31, 32, 31, 31, 30, 29, 30, 29, 30, 30],  # 2078
    [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30],  # 2079
    [31, 32, 31, 32, 31, 30, 30, 30, 29, 29, 30, 30],  # 2080
    [31, 32, 31, 32, 31, 30, 30, 30, 29, 30, 29, 31],  # 2081
    [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30],  # 2082
    [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30],  # 2083
    [31, 31, 32, 31, 31, 30, 30, 30, 29, 30, 30, 30],  # 2084
    [31, 32, 31, 32, 30, 31, 30, 30, 29, 30, 30, 30],  # 2085
    [30, 32, 31, 32, 31, 30, 30, 30, 29, 30, 30, 30],  # 2086
    [31, 31, 32, 31, 31, 31, 30, 29, 30, 30, 30, 30],  # 2087
    [30, 31, 32, 32, 30, 31, 30, 30, 29, 30, 30, 30],  # 2088
    [30, 32, 31, 32, 31, 30, 30, 30, 29, 30, 30, 30],  # 2089
    [30, 32, 31, 32, 31, 30, 30, 30, 29, 30, 30, 30],  # 2090
    [31, 31, 32, 31, 31, 31, 30, 30, 29, 30, 30, 30],  # 2091
    [30, 31, 32, 32, 31, 30, 30, 30, 29, 30, 30, 30],  # 2092
    [30, 32, 31, 32, 31, 30, 30, 30, 29, 30, 30, 30],  # 2093
    [31, 31, 32, 31, 31, 30, 30, 30, 29, 30, 30, 30],  # 2094
    [31, 31, 32, 31, 31, 31, 30, 29, 30, 30, 30, 30],  # 2095
    [30, 31, 32, 32, 31, 30, 30, 29, 30, 29, 30, 30],  # 2096
    [31, 32, 31, 32, 31, 30, 30, 30, 29, 30, 30, 30],  # 2097
    [31, 31, 32, 31, 31, 31, 29, 30, 29, 30, 29, 31],  # 2098
    [31, 31, 32, 31, 31, 31, 30, 29, 29, 30, 30, 30],  # 2099
    [31, 32, 31, 32, 30, 31, 30, 29, 30, 29, 30, 30],  # 2100
]
# fmt: on

MIN_BS_YEAR = EPOCH_BS_YEAR
MAX_BS_YEAR = EPOCH_BS_YEAR + len(MONTH_DAYS) - 1


class DateOutOfRange(ValueError):
    """The requested date falls outside the tabulated BS calendar."""


def to_nepali_digits(value: int | str) -> str:
    """123 -> १२३"""
    return "".join(_NE_DIGITS[int(ch)] if ch.isdigit() else ch for ch in str(value))


def from_nepali_digits(text: str) -> str:
    """१२३ -> 123"""
    table = {digit: str(index) for index, digit in enumerate(_NE_DIGITS)}
    return "".join(table.get(ch, ch) for ch in text)


def from_gregorian(value: date) -> tuple[int, int, int]:
    """Convert a Gregorian date to ``(bs_year, bs_month, bs_day)``."""
    remaining = (value - EPOCH_AD).days
    if remaining < 0:
        raise DateOutOfRange(f"{value} is before the tabulated BS calendar")

    year = EPOCH_BS_YEAR
    for months in MONTH_DAYS:
        year_length = sum(months)
        if remaining < year_length:
            for index, length in enumerate(months):
                if remaining < length:
                    return year, index + 1, remaining + 1
                remaining -= length
        remaining -= year_length
        year += 1
    raise DateOutOfRange(f"{value} is past BS {MAX_BS_YEAR}")


def to_gregorian(bs_year: int, bs_month: int, bs_day: int) -> date:
    """Inverse of :func:`from_gregorian`."""
    if not MIN_BS_YEAR <= bs_year <= MAX_BS_YEAR:
        raise DateOutOfRange(f"BS {bs_year} is outside {MIN_BS_YEAR}-{MAX_BS_YEAR}")
    if not 1 <= bs_month <= 12:
        raise DateOutOfRange(f"month {bs_month} is out of range")

    months = MONTH_DAYS[bs_year - EPOCH_BS_YEAR]
    if not 1 <= bs_day <= months[bs_month - 1]:
        raise DateOutOfRange(f"BS {bs_year}-{bs_month} has no day {bs_day}")

    days = sum(sum(row) for row in MONTH_DAYS[: bs_year - EPOCH_BS_YEAR])
    days += sum(months[: bs_month - 1])
    days += bs_day - 1
    return EPOCH_AD + timedelta(days=days)


def format_nepali(value: date | None = None, *, with_weekday: bool = False) -> str:
    """Today's date as a newsroom would set it: ``२०८३ साउन १६``."""
    value = value or date.today()
    year, month, day = from_gregorian(value)
    text = f"{to_nepali_digits(year)} {MONTHS_NE[month - 1]} {to_nepali_digits(day)}"
    if with_weekday:
        # Python's weekday(): Monday is 0. The Nepali week starts on Sunday.
        text = f"{WEEKDAYS_NE[(value.weekday() + 1) % 7]}, {text}"
    return text


def describe(value: date | None = None) -> dict:
    value = value or date.today()
    year, month, day = from_gregorian(value)
    return {
        "gregorian": value.isoformat(),
        "year": year,
        "month": month,
        "day": day,
        "monthName": MONTHS_NE[month - 1],
        "weekday": WEEKDAYS_NE[(value.weekday() + 1) % 7],
        "formatted": format_nepali(value),
        "formattedWithWeekday": format_nepali(value, with_weekday=True),
    }


#: (Gregorian, BS) pairs that must hold. These are published Nepali New Year
#: dates plus a few mid-year checks.
ANCHORS: list[tuple[date, tuple[int, int, int]]] = [
    (date(1918, 4, 13), (1975, 1, 1)),
    (date(2000, 4, 13), (2057, 1, 1)),
    (date(2015, 4, 14), (2072, 1, 1)),
    (date(2020, 4, 13), (2077, 1, 1)),
    (date(2023, 4, 14), (2080, 1, 1)),
    (date(2024, 4, 13), (2081, 1, 1)),
    (date(2025, 4, 14), (2082, 1, 1)),
    (date(2026, 4, 14), (2083, 1, 1)),
]


def verify_anchors() -> list[str]:
    """Return a list of mismatches; empty means the table is consistent."""
    problems = []
    for gregorian, expected in ANCHORS:
        actual = from_gregorian(gregorian)
        if actual != expected:
            problems.append(f"{gregorian}: expected BS {expected}, table gives {actual}")
    return problems
