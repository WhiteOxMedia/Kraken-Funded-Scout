"""Compute and patch AIXBTUSD chosen version positive_months list."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import new_coins_gate_fix_2026_12_21 as gf
import new_coins_relatives_2026_12_21 as nc


def main():
    bars5 = nc.load_bars_db("AIXBTUSD", "5m")
    params = {"trend": "4h up", "dip": 0.02, "trigger": "hl", "bar": "1h"}
    r = gf.evaluate_custom(bars5, 2, "1h", params, 0.03, 0.03, None, 48)
    f = r["funded"]
    pos = list(f.get("positive_months") or [])
    print("AIXBT positive_months", pos, "count", f.get("positive_months_count"),
          "tune", f.get("tune"), "test", f.get("test"))
    mp = HERE / "coin_prediction_models.json"
    doc = json.loads(mp.read_text(encoding="utf-8"))
    for m in doc["models"]["AIXBTUSD"]:
        if m.get("model_id") == "family_rel2_aixbtusd_funded":
            m["positive_months"] = pos
    doc["updated_at"] = f.get("recorded_at") or doc.get("updated_at")
    mp.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    rp = HERE / "aixbt_paper_book_2026_12_21.json"
    if rp.exists():
        rep = json.loads(rp.read_text(encoding="utf-8"))
        rep["positive_months"] = pos
        rp.write_text(json.dumps(rep, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print("patched model and report")


if __name__ == "__main__":
    main()
