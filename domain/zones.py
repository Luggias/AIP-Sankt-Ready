"""The time zone of St. Gallen, for the few places that need local time.

Everything else stays in UTC (see domain/types.py). Used by the e-mails (times as the students
read them), the CV upload ("today" for the current semester) and domain.testing.
"""

from zoneinfo import ZoneInfo

ZURICH = ZoneInfo("Europe/Zurich")
