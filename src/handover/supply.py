"""Pinned corrected Supply membership and a separate accepted Audit register."""
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path
from html import escape

from .addressed import digest, document, is_digest
from .epc_export import archive, csv_bytes, offline, sheet
from .epc_review import by_key, timestamp
from .followup import encode
from .intake import exact_text, require
from .supply_chain import check_chain


IDENTITY = ("rowId", "tagId", "tag", "eq", "serial", "supplier", "order", "contract",
            "globalId", "asset", "classId", "model", "system")
DOCUMENTS = ("passport", "operating", "asBuilt")
COLUMNS = ("rowId", "asset", "tag", "eq", "classId", "system", "model", "serial", "period", "criticality")
HEADING = ["Строка", "Актив", "Тег", "Изделие", "Класс изделия", "Подсистема", "Модель",
           "Заводской номер", "Период ТО", "Критичность"]


def exact_members(code, items, anchors):
    actual = by_key(items, "rowId")
    expected = by_key([a["identity"] for a in anchors], "rowId")
    require(set(actual) == set(expected) == {code + f"-S{i:03}" for i in range(1, 49)},
            "INCOMPLETE_SET", "Supply")
    for field in ("tagId", "tag", "eq", "serial", "globalId", "asset"):
        by_key(items, field)
    require(Counter(x["supplier"] for x in items) == {"V01": 24, "V02": 24},
            "WRONG_TARGET", "suppliers")
    for key, item in actual.items():
        require(all(exact_text(item[k]) and expected[key][k] == item[k] for k in IDENTITY)
                and item["tagId"].startswith(code + "-T") and item["asset"] == code + "-A" + key[-3:],
                "INPUT_MISMATCH", key)
    return [actual[k] for k in sorted(actual)]


def validated(policy):
    result = validate_content(policy)
    check_chain(policy["flow"], policy["project"], policy["sourceSha256"], policy["supplySha256"],
                policy["project"]+"-Supply")
    return result


def presented(code,row):
    """Match the package to a dated customer presentation in the training calendar."""
    try:
        end=date.fromisoformat(row["Срез на"])
        issued=date.fromisoformat(row["Факт выдачи"])
        decided=date.fromisoformat(row["Решение заказчика от"])
        party=row["Подрядчик"]
        return (issued<=decided<=end and row["Состояние"] in ("Принят","Возвращён")
                and party in ("A","B") and end.year==2026 and end.month in (9,10,11)
                and row["Версия DS"]==f"{end.month-9:02}"
                and row["Пакет"]==code+f"-DS-{end:%Y%m}-{end.month-9:02}-"+party)
    except (KeyError,TypeError,ValueError):
        return False


def validate_content(policy):
    code, base = policy["project"], policy["baseline"]
    require(code in ("NPS", "KOT") and policy["schema"] == "handover.supply/1"
            and policy["training"] is True and base["project"] == code and base["training"] is True
            and policy["edition"] == "02" and policy["complete"] is True
            and policy["sourceSha256"] == base["sourceSha256"]
            and all(is_digest(policy[k]) for k in ("sourceSha256", "auditSha256", "supplySha256"))
            and base["accounts"] == {r: code + "-" + r for r in ("R13", "R14", "R15")},
            "SCOPE_MISMATCH", "project")
    require(base["history"]["Calendar"][-1]["Пакет"] == code + "-DS-202611-02-A"
            and all(presented(code,x) for x in base["history"]["Calendar"])
            and len({x["Пакет"] for x in base["history"]["Calendar"]})==len(base["history"]["Calendar"])
            and all(x["Автор"] == "R14" for x in base["history"]["Comments"])
            and all(x["Получатель"] == "R14" for x in base["history"]["Responses"]),
            "WRONG_TARGET", "history")
    resolution = policy["resolution"]
    require(resolution["rowId"] == code + "-S001" and resolution["actor"] == code+"-R15"
            and resolution["old"] == code+"-A001-R" and resolution["asset"] == code+"-A001"
            and resolution["old"] == base["originalEam"][0]["Актив"]
            and exact_text(resolution["basis"]) and is_digest(resolution["sha256"]),
            "MISSING_APPROVAL_EVIDENCE", "S001")
    items = exact_members(code, policy["items"], base["anchors"])
    decisions = by_key([x["audit"] for x in items], "rowId")
    eam = by_key(policy["eam"], "rowId")
    require(set(eam) == set(decisions), "INCOMPLETE_SET", "EAM")
    for item in items:
        key = item["rowId"]
        check = item["audit"]
        require(item["confirmed"] is True and item["projectCode"] == code
                and item["training"] is True and exact_text(item["owner"])
                and type(item["period"]) is int and item["period"] > 0
                and exact_text(item["criticality"]) and item["asset"] != resolution["old"]
                and all(str(item[k]) == str(eam[key][k]) for k in COLUMNS), "INPUT_MISMATCH", key)
        require(check["status"] == "accepted" and check["complete"] is True and not check["open"]
                and check["supplier"] == item["supplier"] and check["rowId"] == key
                and check["tagId"] == item["tagId"] and check["tag"] == item["tag"]
                and check["eq"] == item["eq"] and check["serial"] == item["serial"]
                and exact_text(check["decision"]) and exact_text(check["actor"])
                and check["actor"] not in base["accounts"].values()
                and timestamp(check["at"]) <= datetime.now(timezone.utc)
                and check["supplySha256"] == policy["supplySha256"] and is_digest(check["evidenceSha256"])
                and check["documentSha256"] == item["docs"]["passport"]["sha256"]
                and check["relations"], "MISSING_APPROVAL_EVIDENCE", key)
        require(set(item["docs"]) == set(DOCUMENTS), "INCOMPLETE_SET", key)
        for ref in item["docs"].values():
            require(is_digest(ref["sha256"]) and type(ref["page"]) is int and ref["page"] > 0
                    and ref["rowId"] == key and ref["tagId"] == item["tagId"],
                    "WRONG_TARGET", "document")
    return items


def summary(items):
    return [dict(system=s, ready=sum(x["system"] == s for x in items),
                 rows=[x["rowId"] for x in items if x["system"] == s])
            for s in sorted({x["system"] for x in items})]


def portal_row(item, role):
    fields = list(IDENTITY) + ["period", "owner", "criticality", "confirmed", "docs", "revision"]
    row = {k: item[k] for k in fields}
    check = item["audit"]
    row["audit"] = {k: check[k] for k in ("status", "decision", "actor", "at", "evidenceSha256")}
    if "verifiedIssues" in check:
        row["audit"].update(verifiedIssues=check["verifiedIssues"], relations=check["relations"])
    if role == "R13":
        row["corrections"] = item["corrections"]
    if "inspection" in item:
        row["inspection"] = item["inspection"]
    return row


class Dossier:
    def __init__(self, path, pin):
        self.path, self.pin = Path(path), pin
        self.load_dossier()
        self.project = self.policy["project"]
        self.base = self.policy["baseline"]
        self.accounts = self.base["accounts"]
        self.systems = summary(self.items)
        self.subject = dict(project=self.project, edition=self.policy["edition"], scopeSha256=pin,
                            training=True, count=len(self.items))
        self.docs = {r["sha256"] for v in self.items for r in v["docs"].values()}
        self.verify()
        self.eam = csv_bytes([HEADING] + [[i[k] for k in COLUMNS] for i in self.items])
        self.copy = self.make_copy()

    def load_dossier(self):
        self.policy = document(self.read(self.path, self.pin), "Supply")
        self.items = validated(self.policy)
        self.registry = self.policy["registry"]
        require(self.registry["project"] == self.policy["project"] and self.registry["complete"] is True
                and all(is_digest(self.registry[k]) for k in ("sha256", "csvSha256", "manifestSha256"))
                and self.registry["tags"] >= 48 and self.registry["equipment"] >= 48,
                "INCOMPLETE_SET", "registry")

    @staticmethod
    def read(file, pin):
        data = file.read_bytes()
        require(digest(data) == pin, "DIGEST_MISMATCH", file.name)
        return data

    def pdf(self, pin):
        require(pin in self.docs, "WRONG_TARGET", "document")
        return self.read(self.path.parent / "docs" / (pin + ".pdf"), pin)

    def verify(self):
        self.read(self.path, self.pin)
        for pin in self.docs:
            require(self.pdf(pin).startswith(b"%PDF-"), "INVALID_RECORD", "PDF")
        self.read(self.path.with_name("register.csv"), self.registry["csvSha256"])
        self.read(self.path.with_name("registry.zip"), self.registry["sha256"])

    def make_copy(self):
        rows = [portal_row(v, "R14") for v in self.items]
        keys = list(IDENTITY) + ["owner", "period", "criticality", "revision"]
        values = [[i[k] for k in keys] + [i["audit"]["decision"]] for i in rows]
        keys.append("Audit")
        files = {"supply.json": encode(rows), "supply.csv": csv_bytes([keys, *values]),
                 "supply.xlsx": sheet([keys, *values])}
        links = []
        for i in rows:
            refs = []
            for k, ref in i["docs"].items():
                name = ref["sha256"] + ".pdf"
                if name not in files:
                    files[name] = self.pdf(ref["sha256"])
                refs.append(f'<a href="{name}#page={ref["page"]}">{k} · {ref["page"]}</a>')
            links.append("<p>" + escape(i["rowId"] + " · " + i["tag"]) + " " + " ".join(refs) + "</p>")
        title = self.project + " · Supply 02 · 48"
        intro = "Training data only / Учебные данные. Выдан состав Supply, без допуска к эксплуатации."
        files["index.html"] = offline(title, intro, keys, values,
                                     '<a href="supply.xlsx">Excel</a> <a href="supply.csv">CSV</a>'
                                     '<details><summary>Documents / Документы</summary>' + "".join(links) + "</details>")
        files["index.html"] = files["index.html"].replace(
            b"Complete for the selected position only.", b"Complete for the 48 selected items only.").replace(
            "Полный состав выбранной позиции.".encode(), "Полный состав 48 выбранных изделий.".encode())
        files["manifest.json"] = encode(dict(scope=self.subject, recipient=self.accounts["R14"],
                                             operationalTransfer=False, fullProject=False,
                                             files={k: digest(v) for k, v in files.items()}))
        return archive(files)
