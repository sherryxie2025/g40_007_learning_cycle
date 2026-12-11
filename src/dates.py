"""Date parsing with explicit precision.

Every date the pipeline reads becomes a DateObs carrying the earliest and
latest calendar day the record allows, so month- or year-precision dates
carry their own uncertainty into the intervals.
"""
import calendar
import datetime as dt
import re
from typing import NamedTuple, Optional

MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_name) if m}
MONTHS.update({m.lower(): i for i, m in enumerate(calendar.month_abbr) if m})


class DateObs(NamedTuple):
    lo: dt.date
    hi: dt.date
    precision: str  # day | month | year

    @property
    def point(self) -> dt.date:
        return self.lo + (self.hi - self.lo) // 2


def _month(y: int, m: int) -> DateObs:
    last = calendar.monthrange(y, m)[1]
    return DateObs(dt.date(y, m, 1), dt.date(y, m, last), "month")


def parse_date(text: str) -> Optional[DateObs]:
    """Parse ISO (YYYY, YYYY-MM, YYYY-MM-DD) or 'Dec 13, 2016' / 'July 8, 2016'."""
    s = text.strip()
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", s)
    if m:
        d = dt.date(*map(int, m.groups()))
        return DateObs(d, d, "day")
    m = re.fullmatch(r"(\d{4})-(\d{1,2})", s)
    if m:
        return _month(int(m.group(1)), int(m.group(2)))
    m = re.fullmatch(r"(\d{4})", s)
    if m:
        y = int(s)
        return DateObs(dt.date(y, 1, 1), dt.date(y, 12, 31), "year")
    m = re.fullmatch(r"([A-Za-z]+)\.? (\d{1,2}),? (\d{4})", s)
    if m and m.group(1).lower() in MONTHS:
        d = dt.date(int(m.group(3)), MONTHS[m.group(1).lower()], int(m.group(2)))
        return DateObs(d, d, "day")
    return None


def from_parts(parts) -> Optional[DateObs]:
    """Crossref-style date-parts: [y], [y, m] or [y, m, d]."""
    if not parts:
        return None
    return parse_date("-".join(f"{p:02d}" if i else str(p) for i, p in enumerate(parts)))
