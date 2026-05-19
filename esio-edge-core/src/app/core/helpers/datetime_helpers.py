"""
Datetime helper functions for timezone-aware datetime handling.

RULES for the entire codebase:
  - All datetimes are stored in the database as UTC.
  - Datetimes arriving from a client carry the client's local timezone.
  - Transformers convert UTC→client-TZ on read (to_model) and
    client-TZ→UTC on write (to_entity) using the functions below.
  - Never call datetime.utcnow() — it returns a naive UTC datetime that
    loses its timezone information on conversion. Use utcnow() from here.

LIBRARY CHOICE:
  ZoneInfo (stdlib, Python 3.9+) is used for all timezone objects.
  pytz is NOT used — ZoneInfo handles DST correctly with replace() and
  astimezone(), whereas pytz requires the error-prone localize()/normalize()
  pattern. The project requires Python ≥ 3.11 so ZoneInfo is always available.

  dateutil.parser.parse is used for flexible string→datetime parsing because
  it handles a wide range of formats (ISO 8601, RFC 2822, natural language)
  without requiring a format string.
"""
from typing import Optional
from datetime import datetime, date, timezone, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dateutil.parser import parse as date_parser

from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)


# ---------------------------------------------------------------------------
# Timezone resolution
# ---------------------------------------------------------------------------

def get_timezone(tzname: Optional[str] = None) -> ZoneInfo:
    """Return a ZoneInfo object for the given IANA timezone name.

    Args:
        tzname: IANA timezone name (e.g. 'America/New_York', 'UTC').
                None or empty string defaults to UTC.

    Returns:
        ZoneInfo for tzname, or ZoneInfo('UTC') if tzname is invalid.
    """
    if not tzname:
        return ZoneInfo('UTC')
    try:
        return ZoneInfo(tzname)
    except (ZoneInfoNotFoundError, KeyError) as exc:
        log.warning(f"Unknown timezone '{tzname}': {exc}. Falling back to UTC.")
        return ZoneInfo('UTC')


# ---------------------------------------------------------------------------
# Current-time constructors
# ---------------------------------------------------------------------------

def now(tzname: Optional[str] = None) -> datetime:
    """Return the current datetime in the given timezone.

    Args:
        tzname: IANA timezone name. Defaults to UTC.

    Returns:
        Timezone-aware datetime representing the current instant in tzname.
    """
    return datetime.now(get_timezone(tzname))


def utcnow() -> datetime:
    """Return the current UTC datetime (timezone-aware).

    Always use this instead of datetime.utcnow(), which returns a naive
    datetime that silently loses its UTC context on arithmetic or conversion.
    """
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# Localization and conversion
# ---------------------------------------------------------------------------

def get_tz_datetime(dt: Optional[datetime], tzname: Optional[str] = None) -> Optional[datetime]:
    """Attach a timezone to a naive datetime, or convert an aware datetime.

    Behaviour differs by input type:
      NAIVE   → Localize: attaches tzname as the timezone WITHOUT shifting
                the time values. Asserts "these H:M:S digits are already in
                tzname". Use when you know the naive datetime is in tzname.
      AWARE   → Convert: shifts the time to represent the same instant in
                tzname. Use to view an existing aware datetime in a different
                timezone.

    For UTC→tzname conversion of a naive UTC datetime, use
    convert_utc_datetime_to_tz() instead (it explicitly marks the input UTC
    before converting).

    Args:
        dt:     Input datetime (naive or aware). None returns None.
        tzname: Target IANA timezone. Defaults to UTC.

    Returns:
        Timezone-aware datetime, or None if dt is None.
    """
    if dt is None:
        return None
    tz = get_timezone(tzname)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=tz)   # localize — attach without shifting
    return dt.astimezone(tz)           # convert  — shift to equivalent instant


def translate_datetime(
    from_dt: Optional[datetime],
    from_tz: Optional[str] = None,
    to_tz: Optional[str] = None,
) -> Optional[datetime]:
    """Convert a datetime from one timezone to another.

    Args:
        from_dt: Source datetime (naive or aware). None returns None.
        from_tz: Source timezone used ONLY when from_dt is naive. If from_dt
                 is already aware, its existing tzinfo is used and from_tz is
                 ignored. Defaults to UTC.
        to_tz:   Target timezone. Defaults to UTC.

    Returns:
        Timezone-aware datetime in to_tz representing the same instant.
    """
    if from_dt is None:
        return None
    if from_dt.tzinfo is None:
        from_dt = from_dt.replace(tzinfo=get_timezone(from_tz or 'UTC'))
    return from_dt.astimezone(get_timezone(to_tz or 'UTC'))


def convert_utc_datetime_to_tz(dt: Optional[datetime], tzname: str) -> Optional[datetime]:
    """Convert a UTC datetime to the given timezone.

    Accepts both naive datetimes (assumed to be UTC) and UTC-aware datetimes.

    Args:
        dt:     UTC datetime, naive or aware. None returns None.
        tzname: Target IANA timezone name.

    Returns:
        Timezone-aware datetime in tzname, or None if dt is None.
    """
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(get_timezone(tzname))


def convert_tz_datetime_to_utc(dt: Optional[datetime], tzname: str) -> Optional[datetime]:
    """Convert a datetime in tzname to UTC.

    Args:
        dt:     Datetime in tzname. If naive, tzname is used to localize it
                first before converting. None returns None.
        tzname: Source IANA timezone name (used for naive datetimes).

    Returns:
        UTC-aware datetime, or None if dt is None.
    """
    if dt is None:
        return None
    return translate_datetime(from_dt=dt, from_tz=tzname, to_tz='UTC')


# ---------------------------------------------------------------------------
# String parsing
# ---------------------------------------------------------------------------

def parse_tz_datetime(datestr: str, tzname: Optional[str] = None) -> datetime:
    """Parse a datetime string and ensure the result is timezone-aware.

    If the string already contains timezone information (e.g. 'Z', '+05:00'),
    that timezone is preserved and tzname is ignored.
    If the string is timezone-naive, tzname is attached as the local timezone
    (localize, not conversion). Defaults to UTC when tzname is not given.

    Args:
        datestr: Date/time string in any format dateutil recognises.
        tzname:  Timezone to attach if the parsed result is naive.

    Returns:
        Timezone-aware datetime.
    """
    dt = date_parser(datestr)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=get_timezone(tzname or 'UTC'))
    return dt


def parse_tz_datetime_to_utc(datestr: str, tzname: str) -> datetime:
    """Parse a datetime string that represents a time in tzname and return UTC.

    When the string contains no timezone information, tzname is used to
    localize it before converting to UTC. If the string already carries
    timezone info, tzname is ignored and the embedded timezone is used.

    Args:
        datestr: Date/time string representing a time in tzname.
        tzname:  Source IANA timezone name for naive strings.

    Returns:
        UTC-aware datetime.
    """
    dt = parse_tz_datetime(datestr, tzname=tzname)
    return convert_tz_datetime_to_utc(dt=dt, tzname=tzname)


def parse_utc_datetime_to_tz(datestr: str, tzname: str) -> datetime:
    """Parse a UTC datetime string and convert to tzname.

    Args:
        datestr: UTC date/time string.
        tzname:  Target IANA timezone name.

    Returns:
        Timezone-aware datetime in tzname.
    """
    dt = parse_tz_datetime(datestr, tzname='UTC')
    return convert_utc_datetime_to_tz(dt=dt, tzname=tzname)


# ---------------------------------------------------------------------------
# Formatting
# ---------------------------------------------------------------------------

def to_format(
    dt: Optional[datetime] = None,
    dt_format: Optional[str] = None,
    tzname: Optional[str] = 'UTC',
) -> str:
    """Format a datetime to a string after converting to tzname.

    Args:
        dt:        Datetime to format. None returns "".
        dt_format: strftime format string. Defaults to '%Y-%m-%d %H:%M:%S'.
        tzname:    Display timezone. Defaults to UTC.

    Returns:
        Formatted datetime string, or "" if dt is None.
    """
    if dt is None:
        return ""
    dt_tz = get_tz_datetime(dt=dt, tzname=tzname)
    return dt_tz.strftime(dt_format or '%Y-%m-%d %H:%M:%S')


def to_isoformat(dt: Optional[datetime] = None, tzname: Optional[str] = 'UTC') -> str:
    """Format a datetime to ISO 8601 string after converting to tzname.

    Unlike to_format(), this uses datetime.isoformat() which includes the
    UTC offset (e.g. '2024-03-15T12:00:00+00:00') and microseconds when
    present. to_format() uses strftime which gives more control over the
    output but omits the offset by default.

    Args:
        dt:     Datetime to format. None returns "".
        tzname: Display timezone. Defaults to UTC.

    Returns:
        ISO 8601 string with timezone offset, or "" if dt is None.
    """
    if dt is None:
        return ""
    dt_tz = get_tz_datetime(dt=dt, tzname=tzname)
    return dt_tz.isoformat()


# ---------------------------------------------------------------------------
# Predicates
# ---------------------------------------------------------------------------

def is_aware(dt: datetime) -> bool:
    """Return True if dt carries timezone information.

    Use as a guard before calling conversion functions that require an
    aware datetime, or to validate input at service boundaries.
    """
    return dt.tzinfo is not None and dt.tzinfo.utcoffset(dt) is not None


def is_naive(dt: datetime) -> bool:
    """Return True if dt has no timezone information.

    Inverse of is_aware(). Naive datetimes are ambiguous — the caller must
    know what timezone they represent before performing any conversion.
    """
    return not is_aware(dt)


# ---------------------------------------------------------------------------
# Normalization
# ---------------------------------------------------------------------------

def ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    """Normalize any datetime to a UTC-aware datetime.

    Naive datetimes are assumed to be UTC and have tzinfo attached without
    shifting the time values. Aware datetimes are converted to UTC. This is
    the canonical function to call at service/transformer write boundaries
    when you need to guarantee that a value is UTC before storing to the DB.

    Args:
        dt: Any datetime, naive or aware. None returns None.

    Returns:
        UTC-aware datetime, or None if dt is None.
    """
    if dt is None:
        return None
    if is_naive(dt):
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


# ---------------------------------------------------------------------------
# Day boundaries
# ---------------------------------------------------------------------------

def today(tzname: Optional[str] = None) -> date:
    """Return the current calendar date in the given timezone.

    Different from now() which returns a full datetime. Use this when only
    the date portion matters (e.g. checking if a record was created today).

    Args:
        tzname: IANA timezone name. Defaults to UTC.

    Returns:
        Current date in tzname.
    """
    return now(tzname).date()


def start_of_day(dt: datetime, tzname: str = 'UTC') -> datetime:
    """Return midnight (00:00:00.000000) at the start of dt's calendar day in tzname.

    Essential for building inclusive date-range queries:
        WHERE created_at >= start_of_day(ref, tzname)

    The result is timezone-aware in tzname. If dt is aware, it is first
    converted to tzname so the calendar day reflects the user's timezone.

    Args:
        dt:     Reference datetime (naive or aware).
        tzname: IANA timezone for day boundary calculation. Defaults to UTC.

    Returns:
        Timezone-aware datetime at 00:00:00.000000 on dt's calendar day in tzname.
    """
    tz_dt = get_tz_datetime(dt, tzname)
    return tz_dt.replace(hour=0, minute=0, second=0, microsecond=0)


def end_of_day(dt: datetime, tzname: str = 'UTC') -> datetime:
    """Return 23:59:59.999999 at the end of dt's calendar day in tzname.

    Complement to start_of_day(). Use together for inclusive date ranges:
        WHERE created_at BETWEEN start_of_day(ref, tz) AND end_of_day(ref, tz)

    Args:
        dt:     Reference datetime (naive or aware).
        tzname: IANA timezone for day boundary calculation. Defaults to UTC.

    Returns:
        Timezone-aware datetime at 23:59:59.999999 on dt's calendar day in tzname.
    """
    tz_dt = get_tz_datetime(dt, tzname)
    return tz_dt.replace(hour=23, minute=59, second=59, microsecond=999999)


# ---------------------------------------------------------------------------
# Comparison and arithmetic
# ---------------------------------------------------------------------------

def is_same_day(dt1: datetime, dt2: datetime, tzname: str = 'UTC') -> bool:
    """Return True if dt1 and dt2 fall on the same calendar day in tzname.

    Two datetimes can represent instants less than 24 hours apart yet fall
    on different calendar days in the user's timezone. Always pass the user's
    timezone when the distinction matters (e.g. grouping activity by day).

    Args:
        dt1, dt2: Datetimes to compare (naive or aware).
        tzname:   IANA timezone for the calendar-day comparison.

    Returns:
        True if both datetimes are on the same date in tzname.
    """
    d1 = get_tz_datetime(dt1, tzname)
    d2 = get_tz_datetime(dt2, tzname)
    return d1.date() == d2.date()


def days_between(dt1: datetime, dt2: datetime) -> int:
    """Return the number of whole days from dt1 to dt2 (dt2 − dt1).

    Positive when dt2 is after dt1, negative when dt2 is before dt1. Only
    whole elapsed days are counted: 23 hours → 0 days, 25 hours → 1 day.
    Both inputs are normalized to UTC before comparison so mixed-timezone
    inputs produce correct results.

    For calendar-day difference (e.g. "are these on the same day?"),
    use is_same_day() instead.

    Args:
        dt1: Start datetime (naive treated as UTC).
        dt2: End datetime (naive treated as UTC).

    Returns:
        Whole days elapsed from dt1 to dt2.
    """
    utc1 = ensure_utc(dt1)
    utc2 = ensure_utc(dt2)
    return (utc2 - utc1).days


# ---------------------------------------------------------------------------
# Timezone metadata
# ---------------------------------------------------------------------------

def get_utc_offset_hours(tzname: str, at: Optional[datetime] = None) -> float:
    """Return the UTC offset in decimal hours for tzname at a given instant.

    DST-aware: the result reflects whether DST is in effect at the reference
    time. For example, America/New_York returns -5.0 in winter (EST) and
    -4.0 in summer (EDT).

    Args:
        tzname: IANA timezone name.
        at:     Reference instant. Defaults to now (UTC) when not provided.
                Pass a specific datetime to get the offset that was in effect
                at that point in time.

    Returns:
        UTC offset as a decimal number of hours (e.g. -5.0, 5.5, 9.0).
    """
    ref = at if at is not None else utcnow()
    tz_dt = get_tz_datetime(ref, tzname)
    return tz_dt.utcoffset().total_seconds() / 3600


# ---------------------------------------------------------------------------
# Deprecated aliases
# ---------------------------------------------------------------------------

def get_datetime_as_tz(dt: Optional[datetime], tzname: Optional[str] = None) -> Optional[datetime]:
    """Deprecated. Use get_tz_datetime() instead."""
    return get_tz_datetime(dt=dt, tzname=tzname)
