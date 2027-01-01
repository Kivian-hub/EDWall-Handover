"""Rebuild the permitted delivery baseline from primary workbook and IFC bytes."""
from .addressed import digest
from .epc_review import by_key
from .epc_workflow import require_access
from .site_register import site_register
from .supply import Dossier, HEADING, presented
from .supply_cases import sheet
from .supply_ds import read_table


def primary(path, pin):
    code = path.parent.parent.name
    require_access(code in ("NPS", "KOT"))
    manifest = Dossier.read(path, pin)
    pins = {k: v for v, k in (s.split("  ", 1) for s in manifest.decode("utf-8-sig").splitlines())}

    def load(name):
        return Dossier.read(path.parent/name, pins[name])
    book = load("11_Roles/Supply/Supply.xlsx")
    model = load(f"07_3D/{code}.ifc")
    original = read_table(load("11_Roles/Supply/EAM.csv"))
    previous = by_key(original, "Строка")
    deliveries = by_key(sheet(book, "Поставки"), "Строка")
    hand = by_key(sheet(book, "Передача"), "Строка")
    assets = by_key(sheet(book, "Активы"), "Строка")
    site = by_key(sheet(book, "Площадка"), "Строка")
    sources = sheet(book, "Источники")
    tasks = {(x["Строка"], x["Код"]): x["Исполнено"] or None for x in sheet(book, "Обязательства")}
    require_access(len(deliveries) == len(hand) == len(assets) == len(site) == 48 and len(sources) == 144)
    ifc = {}
    for line in model.decode("utf8").splitlines():
        fields = line.split("'")
        if len(fields) > 4 and len(fields[1]) == 22:
            require_access(fields[1] not in ifc)
            ifc[fields[1]] = dict(id=fields[0].split("=")[0], tag=fields[3], type=fields[0].split("=")[1][:-1])
    anchors, records = [], []
    for key, d in deliveries.items():
        a, h, s = assets[key], hand[key], site[key]
        documents = [x for x in sources if x["Строка"] == key]
        require_access({x["Папка"] for x in documents} == {"04", "05", "06"})
        guid = documents[0]["GlobalId"]
        require_access(ifc[guid]["tag"] == d["Тег"] == s["Тег проекта"] == h["Тег"] == a["Тег"]
                       and d["Изделие"] == a["Изделие"] == h["Изделие"]
                       and all(x["GlobalId"] == guid and all(x[k] == d[k] for k in ("ID", "Тег", "Изделие"))
                               for x in documents) and h["Факт подтвержден"] == s["Подтверждено"])
        ident = dict(rowId=key, tagId=d["ID"], tag=d["Тег"], eq=d["Изделие"], supplier=d["Поставщик"],
                     order=d["Заказ"], contract=d["Договор"], globalId=guid, serial=a["Заводской номер"],
                     model=a["Модель"], asset=a["Актив"], classId=a["Класс изделия"], system=a["Подсистема"])
        anchors.append(dict(identity=ident, ifc=ifc[guid], sources=documents, oldAsset=a, oldDelivery=h))
        records.append(dict(project=code, id=key, objectId=d["ID"], tag=d["Тег"], equipment=d["Изделие"],
                            scope=h["Подсистема"], design=[s[k] for k in ("Тег проекта","X, м","Y, м","Z, м")],
                            actual=[s[k] for k in ("Тег на месте","X факт, м","Y факт, м","Z факт, м")],
                            inspected=s["Осмотр"] or None, resolved=s["Устранено"] or None,
                            confirmed=s["Подтверждено"] or None, asset=dict(zip(HEADING, a.values())),
                            eam=previous.get(key), obligations={k: tasks[key, k] for k in ("PS", "OP", "EX")}))
    periods = []
    for day in ("2026-09-30", "2026-10-31", "2026-11-30"):
        result = site_register(records, list(deliveries), project=code, as_of=day)
        periods.append(dict(date=day, ready=result["counts"][0], eligible=result["counts"][1],
                            deviations=result["deviations"], uninspected=result["uninspected"],
                            missing=[dict(rowId=x["id"], reasons=x["missing"], eam=x["eamDifferences"])
                                     for x in result["rows"] if not x["eligible"]]))
    history = {k: read_table(load("11_Roles/DS/R14/"+k+".csv")) for k in ("Calendar","Comments","Responses")}
    require_access(all(presented(code,x) for x in history["Calendar"]))
    by_key(history["Calendar"],"Пакет")
    return dict(project=code, training=True, accounts={r: code+"-"+r for r in ("R13","R14","R15")},
                sourceSha256=digest(book), modelSha256=digest(model), history=history, originalEam=original,
                periods=periods, anchors=anchors, queries=sheet(book,"Запросы"), defects=sheet(book,"Подрядчик"))
