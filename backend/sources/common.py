import os
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

TZ = ZoneInfo(os.getenv("TZ_NAME", "Europe/London"))


def local_date(iso_or_epoch) -> str:
    """UTC ISO string or epoch seconds -> local YYYY-MM-DD."""
    if isinstance(iso_or_epoch, (int, float)):
        dt = datetime.fromtimestamp(iso_or_epoch, tz=timezone.utc)
    else:
        dt = datetime.fromisoformat(str(iso_or_epoch).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(TZ).date().isoformat()


def to_iso(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, tz=timezone.utc).isoformat().replace("+00:00", "Z")


def sport_from_name(name: str) -> str:
    n = (name or "").lower()
    if "run" in n:
        return "run"
    if "ride" in n or "cycl" in n or "bike" in n:
        return "ride"
    if "swim" in n:
        return "swim"
    if "walk" in n or "hike" in n:
        return "walk"
    if "weight" in n or "strength" in n or "workout" in n or "crossfit" in n:
        return "strength"
    return "other"
