"""MacroFactor, from the app's own data export (More → Data Management → Data Export → Quick Export).

MacroFactor blocks sign-ins from outside its own app, so instead you upload the export about once a
week. Every uploaded file is kept and merged, oldest first, so a short export adds to your history
rather than replacing it.

Accepts .xlsx, .csv, or a .zip of those. Columns are recognised by meaning, not exact name
("Calories (kcal)", "Target Protein (g)", "Expenditure", "Weight (lbs)", ...), because MacroFactor
doesn't document its layout. Unknown columns are ignored.

Uploads live in data/imports/ when running locally, or in Cloudflare KV for the hosted site
(backend/cloud.py downloads them into a temp folder and points IMPORT_DIR at it)."""
import csv
import io
import os
import re
import sys
import zipfile
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

from .. import db

IMPORT_DIR = Path(os.getenv("MF_IMPORT_DIR", Path(__file__).resolve().parents[2] / "data" / "imports"))
LB = 0.45359237
NUTRITION = ("calories", "protein", "carbs", "fat", "fiber", "sugar", "cal_target", "protein_target", "expenditure")
SUMMABLE = {"calories", "protein", "carbs", "fat", "fiber", "sugar"}


def classify_header(h) -> tuple[str | None, float]:
    """Header text -> (field, multiplier to metric). field None = ignore."""
    h = str(h or "").strip().lower()
    if not h:
        return None, 1
    target = "target" in h or "goal" in h or "budget" in h
    if h in ("date", "day") or h.startswith("date"):
        return "date", 1
    if h in ("time", "hour", "logged at", "time logged", "meal time") or h.startswith("time"):
        return "time", 1
    if h in ("food", "food name", "name", "item", "description") or "food name" in h:
        return "food_name", 1
    if "expenditure" in h or "tdee" in h:
        return ("expenditure" if not target else None), 1
    if "weight" in h:
        mult = LB if re.search(r"\blbs?\b|pound", h) else 1
        if "trend" in h:
            return "trend_weight", mult
        return ("weight_kg" if not target else None), mult
    if "body fat" in h or re.search(r"fat\s*%|fat percent", h):
        return "body_fat", 1
    if "step" in h:
        return "steps", 1
    if "calor" in h or "kcal" in h or "energy" in h:
        return ("cal_target" if target else "calories"), 1
    if "protein" in h:
        return ("protein_target" if target else "protein"), 1
    if target:
        return None, 1  # carb/fat targets: not used by the dashboard
    if "carb" in h:
        return "carbs", 1
    if "fib" in h:
        return "fiber", 1
    if "sugar" in h:
        return "sugar", 1
    if re.search(r"\bfat\b", h):
        return "fat", 1
    return None, 1


def _num(v):
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(str(v).replace(",", "").strip())
    except ValueError:
        return None


def _dates(values) -> list:
    """Parse a column of dates; works out day-first vs month-first from the whole column."""
    strs = [v for v in values if isinstance(v, str)]
    day_first = any(int(m.group(1)) > 12 for s in strs if (m := re.match(r"\s*(\d{1,2})/(\d{1,2})/\d{2,4}", s)))
    fmts = ["%Y-%m-%d", "%d/%m/%Y" if day_first else "%m/%d/%Y", "%d/%m/%y" if day_first else "%m/%d/%y",
            "%b %d, %Y", "%d %b %Y", "%B %d, %Y", "%Y/%m/%d"]
    out = []
    for v in values:
        if isinstance(v, datetime):
            out.append(v.date())
        elif isinstance(v, date):
            out.append(v)
        elif isinstance(v, str) and v.strip():
            s = re.split(r"[T ]", v.strip()[:25])[0] if re.match(r"\d{4}-", v.strip()) else v.strip()[:20]
            d = None
            for f in fmts:
                try:
                    d = datetime.strptime(s, f).date()
                    break
                except ValueError:
                    continue
            out.append(d)
        else:
            out.append(None)
    return out


def _minute(v) -> int | None:
    """Time of day from a cell: datetime/time objects, '08:15', '8:15 PM', '2026-11-29 08:15'."""
    from datetime import time as _time
    if isinstance(v, datetime):
        return v.hour * 60 + v.minute if (v.hour or v.minute) else None
    if isinstance(v, _time):
        return v.hour * 60 + v.minute
    if isinstance(v, float) and 0 <= v < 1:  # Excel fraction of a day
        return round(v * 1440)
    if isinstance(v, str):
        m = re.search(r"(\d{1,2}):(\d{2})(?::\d{2})?\s*([ap]\.?m\.?)?", v, re.I)
        if m:
            h, mi = int(m.group(1)), int(m.group(2))
            ap = (m.group(3) or "").lower().replace(".", "")
            h = h % 12 + (12 if ap == "pm" else 0) if ap else h
            return h * 60 + mi if h < 24 and mi < 60 else None
    return None


def _tables(name: str, data: bytes):
    """Yield lists of rows from one uploaded file."""
    n = name.lower()
    if n.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for member in z.namelist():
                if not member.startswith("__MACOSX") and member.lower().endswith((".csv", ".xlsx")):
                    yield from _tables(member, z.read(member))
    elif n.endswith(".xlsx"):
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        for ws in wb.worksheets:
            yield [list(r) for r in ws.iter_rows(values_only=True)]
    elif n.endswith(".csv"):
        yield list(csv.reader(io.StringIO(data.decode("utf-8-sig", errors="replace"))))


def parse(name: str, data: bytes) -> dict[str, dict]:
    """-> {"YYYY-MM-DD": {field: value}} merged across all sheets in the file."""
    return parse_full(name, data)[0]


def parse_full(name: str, data: bytes) -> tuple[dict[str, dict], list[dict]]:
    """-> (daily values, timed food entries). Entries only come from food-log style sheets with a time."""
    daily: dict[str, dict] = {}
    entries: list[dict] = []
    secondary: dict[str, dict] = {}  # sheets with repeated dates (food logs): summed, used only to fill gaps
    for rows in _tables(name, data):
        header_i = next((i for i, r in enumerate(rows[:15]) if any(classify_header(c)[0] == "date" for c in r)), None)
        if header_i is None:
            continue
        cols = [classify_header(c) for c in rows[header_i]]
        if not any(f and f != "date" for f, _ in cols):
            continue
        date_col = next(i for i, (f, _) in enumerate(cols) if f == "date")
        body = [r for r in rows[header_i + 1:] if r and len(r) > date_col]
        dates = _dates([r[date_col] for r in body])
        repeated = len([d for d in dates if d]) != len({d for d in dates if d})
        time_col = next((i for i, (f, _) in enumerate(cols) if f == "time"), None)
        name_col = next((i for i, (f, _) in enumerate(cols) if f == "food_name"), None)
        if repeated:
            for r, d in zip(body, dates):
                minute = _minute(r[time_col]) if time_col is not None and time_col < len(r) else _minute(r[date_col])
                if not d or minute is None:
                    continue
                vals = {f: _num(r[i]) for i, (f, _) in enumerate(cols) if f in ("calories", "protein", "carbs", "fat") and i < len(r)}
                entries.append({"date": d.isoformat(), "minute": minute,
                                "name": str(r[name_col])[:80] if name_col is not None and name_col < len(r) and r[name_col] else None, **vals})
        sheet = defaultdict(dict)
        for r, d in zip(body, dates):
            if not d:
                continue
            k = d.isoformat()
            for i, (field, mult) in enumerate(cols):
                if not field or field in ("date", "time", "food_name") or i >= len(r):
                    continue
                v = _num(r[i])
                if v is None:
                    continue
                v *= mult
                if repeated and field in SUMMABLE:
                    sheet[k][field] = sheet[k].get(field, 0) + v
                elif not repeated or field not in sheet[k]:
                    sheet[k][field] = v
        target = secondary if repeated else daily
        for k, vals in sheet.items():
            target.setdefault(k, {}).update(vals)
    for k, vals in secondary.items():
        for f, v in vals.items():
            daily.setdefault(k, {}).setdefault(f, v)
    return daily, entries


def import_days(c, days: dict[str, dict]) -> None:
    for k, v in days.items():
        db.upsert_daily(c, "nutrition", k, {f: v.get(f) for f in NUTRITION})
        db.upsert_daily(c, "weight", k, {"weight_kg": v.get("weight_kg"), "body_fat": v.get("body_fat"),
                                         "trend_kg": v.get("trend_weight")})
        if v.get("steps") is not None:
            db.upsert_daily(c, "steps", k, {"steps": int(v["steps"])})


def sync() -> dict:
    """Re-import every stored upload, oldest first (file names start with a sortable timestamp)."""
    files = sorted(p for p in IMPORT_DIR.glob("*") if p.suffix.lower() in (".xlsx", ".csv", ".zip")) if IMPORT_DIR.exists() else []
    all_days, all_entries, latest = {}, {}, None
    for p in files:
        days, entries = parse_full(p.name, p.read_bytes())
        for k, v in days.items():
            all_days.setdefault(k, {}).update(v)
        by_date = defaultdict(list)
        for e in entries:
            by_date[e["date"]].append(e)
        all_entries.update(by_date)  # newer file replaces a day's entries
        latest = p
    with db.session() as c:
        import_days(c, all_days)
        for k, es in all_entries.items():
            c.execute("DELETE FROM food_entries WHERE date = ?", (k,))
            c.executemany("INSERT INTO food_entries(date, minute, name, calories, protein, carbs, fat) VALUES (?,?,?,?,?,?,?)",
                          [(e["date"], e["minute"], e.get("name"), e.get("calories"), e.get("protein"), e.get("carbs"), e.get("fat")) for e in es])
        if latest:
            stamp = re.match(r"(\d{13})", latest.name)
            at = datetime.fromtimestamp(int(stamp.group(1)) / 1000).isoformat(timespec="minutes") if stamp \
                else datetime.fromtimestamp(latest.stat().st_mtime).isoformat(timespec="minutes")
            db.kv_set(c, "macrofactor.last_import", {
                "at": at, "file": re.sub(r"^\d{13}_", "", latest.name), "files": len(files),
                "first_day": min(all_days) if all_days else None, "last_day": max(all_days) if all_days else None})
    if files and not all_days:
        raise RuntimeError("Uploaded MacroFactor file(s) had no recognisable date column. Use Data Export → Quick Export.")
    return {"files": len(files), "days": len(all_days), "timed_food_days": len(all_entries)}


def save_upload(filename: str, data: bytes) -> Path:
    """Local mode: keep an uploaded file in data/imports/."""
    IMPORT_DIR.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(filename).name)[-80:]
    p = IMPORT_DIR / f"{int(datetime.now().timestamp() * 1000)}_{safe}"
    p.write_bytes(data)
    return p


if __name__ == "__main__":  # python -m backend.sources.macrofactor_export path/to/export.xlsx : preview parsing
    for arg in sys.argv[1:]:
        days = parse(arg, Path(arg).read_bytes())
        print(f"{arg}: {len(days)} days" + (f", {min(days)} → {max(days)}" if days else ""))
        for k in sorted(days)[-3:]:
            print(" ", k, days[k])
