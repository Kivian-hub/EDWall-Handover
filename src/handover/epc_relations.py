"""Project-scoped evidence selected before validation. No other contractor rows enter the selection."""
import csv
import io
import re
from .addressed import digest, is_digest
from .intake import require, exact_text
from .epc_review import by_key


def table(raw):
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""), delimiter=";", strict=True)
    require(reader.fieldnames and len(reader.fieldnames) == len(set(reader.fieldnames)), "INVALID_HEADER", "DS")
    rows = list(reader)
    require(rows and all(None not in r and None not in r.values() for r in rows), "INVALID_RECORD", "DS")
    return rows


def applicable(files, approved, documents, anchor):
    """Include incoming and outgoing edges. Verify both endpoints and the exact source edition."""
    tables = {}
    for name in ("Tags", "DocTag", "DocDoc", "TagTag"):
        require(digest(files[name]) == approved[name], "DIGEST_MISMATCH", name)
        tables[name] = table(files[name])
        require(all(x["Пакет"] == anchor["ds"] and x["Подрядчик"] == "A" for x in tables[name]),
                "SCOPE_MISMATCH", name)
    tags = by_key(tables["Tags"], "Тег")
    subject = anchor["tag"]
    require(by_key(tables["Tags"], "ID")[anchor["objectId"]] == tags[subject] and
            approved["Tags"] == anchor["tagsSha256"], "POSITION_MISMATCH", "subject")
    edges = []

    def node(key):
        obj = tags[key]
        require(exact_text(obj["Класс"]), "MISSING_IDENTITY", key)
        return dict(tag=key, objectId=obj["ID"], classId=obj["Класс"])

    def source(number, edition, page):
        doc = documents[number, edition]
        require(0 < page <= doc["pages"] and is_digest(doc["sha256"]), "SOURCE_MISMATCH", number)
        return dict(number=number, revision=edition, page=page, sha256=doc["sha256"])

    for kind in ("DocTag", "DocDoc", "TagTag"):
        for r in tables[kind]:
            if kind == "TagTag":
                if subject not in (r["Откуда"], r["Куда"]):
                    continue
                start, end = node(r["Откуда"]), node(r["Куда"])
                require(start["objectId"] == r["ID отправителя"], "POSITION_MISMATCH", kind)
                proof = [source(r["Номер"], r["Редакция"], int(r["Лист"]))]
            elif r["ID"] != anchor["objectId"]:
                continue
            elif kind == "DocTag":
                require(r["Тег"] == subject, "POSITION_MISMATCH", kind)
                start, end = source(r["Номер"], r["Редакция"], int(r["Лист"])), node(subject)
                proof = [start]
            else:
                require(r["Общий объект"] == subject, "POSITION_MISMATCH", kind)
                pages = re.findall(r"[0-9]+", r["Основание"])
                require(len(pages) == 2, "SOURCE_MISMATCH", kind)
                start, end = [source(r[f"Документ {i}"], r[f"Редакция {i}"], int(pages[i-1])) for i in (1, 2)]
                if r["Вид связи"] == "Заменяет":
                    require(start["number"] == end["number"] and int(start["revision"]) > int(end["revision"]),
                            "WRONG_DIRECTION", kind)
                proof = [start, end]
            require(start != end and exact_text(r["Вид связи"]), "WRONG_DIRECTION", kind)
            edges.append(dict(id=r["ID связи"], table=kind, kind=r["Вид связи"], subject=node(subject),
                              start=start, end=end, sources=proof, tableSha256=approved[kind]))
    require(set(by_key(edges, "id")) == set(anchor["relations"]), "INCOMPLETE_SET", "relations")
    return edges

