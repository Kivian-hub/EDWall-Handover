"""Combine accepted tags and assets without extending the passport scope."""
from .epc_export import csv_bytes
from .epc_review import by_key
from .epc_workflow import require_access as check


def register_rows(code, tags, equipment):
    check(code in ("NPS","KOT"))
    index = by_key(tags,"ID")
    by_key(tags,"Тег")
    units = by_key(equipment,"ID")
    by_key(equipment,"Изделие")
    check(bool(index) and bool(units) and units.keys() <= index.keys())
    columns = ["A"+str(i) for i in range(1,9)]
    for group in (tags,equipment):
        for row in group:
            check(row["ID"].startswith(code+"-T") and row["Тег"] and row["Класс"]
                  and row["Модуль"] and all(row[c].strip() for c in columns))
    for key, row in units.items():
        check(row["Изделие"] and all(row[k] == index[key][k] for k in ("Тег","Модуль")))
    extra = [k for k in equipment[0] if k not in ("ID","Тег","Модуль")]
    header = list(tags[0]) + ["Equipment."+k for k in extra]
    result = [list(t.values()) + [units.get(t["ID"],{}).get(k,"") for k in extra] for t in tags]
    return csv_bytes([header,*result])
