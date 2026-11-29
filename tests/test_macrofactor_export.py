"""Synthetic MacroFactor exports in several plausible layouts. Run: python tests/test_macrofactor_export.py"""
import io
import os
import sys
import zipfile
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from backend.sources.macrofactor_export import classify_header, parse  # noqa: E402


def xlsx_bytes(sheets):
    import openpyxl
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for title, rows in sheets.items():
        ws = wb.create_sheet(title)
        for r in rows:
            ws.append(r)
    buf = io.BytesIO(); wb.save(buf); return buf.getvalue()


QUICK = [["MacroFactor Quick Export"], [],
         ["Date", "Expenditure", "Trend Weight (kg)", "Weight (kg)", "Calories (kcal)", "Protein (g)", "Fat (g)",
          "Carbs (g)", "Target Calories (kcal)", "Target Protein (g)", "Target Fat (g)", "Target Carbs (g)", "Steps"],
         [date(2026, 11, 27), 2650, 76.4, 76.1, 2410, 168, 80, 250, 2350, 165, 70, 260, 10234],
         [date(2026, 11, 28), 2655, 76.35, None, 2295, 159, 75, 240, 2350, 165, 70, 260, 8012]]
FOODLOG = [["Date", "Time", "Food Name", "Calories (kcal)", "Protein (g)", "Fat (g)", "Carbs (g)"],
           ["2026-11-29", "08:00", "Oats", 380, 14, 7, 62], ["2026-11-29", "13:00", "Chicken wrap", 520, 42, 18, 48],
           ["2026-11-28", "09:00", "Eggs", 300, 20, 22, 2]]


def test_headers():
    assert classify_header("Target Calories (kcal)")[0] == "cal_target"
    assert classify_header("Calories (kcal)")[0] == "calories"
    assert classify_header("Fat (g)")[0] == "fat"
    assert classify_header("Target Fat (g)")[0] is None
    assert classify_header("Body Fat %")[0] == "body_fat"
    f, m = classify_header("Weight (lbs)"); assert f == "weight_kg" and abs(m - 0.4536) < 1e-3
    assert classify_header("Trend Weight (kg)")[0] == "trend_weight"


def test_xlsx_quick_plus_foodlog():
    days = parse("MacroFactor-Export.xlsx", xlsx_bytes({"Quick Export": QUICK, "Food Log": FOODLOG}))
    assert days["2026-11-27"]["calories"] == 2410 and days["2026-11-27"]["cal_target"] == 2350
    assert days["2026-11-27"]["expenditure"] == 2650 and days["2026-11-27"]["steps"] == 10234
    assert days["2026-11-28"]["calories"] == 2295          # daily summary wins over the food log
    assert days["2026-11-29"]["calories"] == 900           # food log summed fills a missing day
    assert days["2026-11-29"]["protein"] == 56
    assert "weight_kg" not in days["2026-11-28"]


def test_csv_lbs_us_dates_and_zip():
    csv_text = "Date,Weight (lbs),Calories,Protein\n11/27/2026,170.0,\"2,400\",165\n11/28/2026,169.5,2300,160\n"
    days = parse("export.csv", csv_text.encode())
    assert abs(days["2026-11-27"]["weight_kg"] - 77.11) < 0.01 and days["2026-11-27"]["calories"] == 2400
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("export/nutrition.csv", csv_text)
    assert parse("export.zip", buf.getvalue()) == days
    eu = parse("eu.csv", b"Date,Calories\n13/11/2026,2000\n02/11/2026,2100\n")
    assert set(eu) == {"2026-11-13", "2026-11-02"}  # day-first detected from 13/11


if __name__ == "__main__":
    test_headers(); test_xlsx_quick_plus_foodlog(); test_csv_lbs_us_dates_and_zip(); print("ok")
