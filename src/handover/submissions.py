"""Check local comparison files without creating a release or Audit approval."""
import csv
import io
from hashlib import sha256

from .intake import require, exact_text


TABLES = ("Tags", "Equipment", "DocTag", "TagTag", "DocDoc", "TagProps", "EqProps")
KEYS = {"Tags": ("ID",), "Equipment": ("Изделие",),
        "TagProps": ("ID", "Поле"), "EqProps": ("Изделие", "Поле")}


def inspect_submission(files, *, package, contractor, expected):
    """One contractor and revision against an independently selected inventory."""
    require(exact_text(package) and exact_text(contractor), "MISSING_IDENTITY", "DS")
    require(set(files) == set(expected) == set(TABLES), "INCOMPLETE_SET", "DS")
    counts = {}
    for name in TABLES:
        raw = files[name]
        require(type(raw) is bytes and isinstance(expected[name], dict)
                and sha256(raw).hexdigest() == expected[name].get("sha256"), "DIGEST_MISMATCH", name)
        try:
            reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""), delimiter=";", strict=True)
            header = reader.fieldnames
            require(header and len(header) == len(set(header)) and {"Пакет", "Подрядчик"} <= set(header),
                    "INVALID_HEADER", name)
            seen = set()
            for row in reader:
                require(None not in row and None not in row.values() and row["Пакет"] == package
                        and row["Подрядчик"] == contractor, "SCOPE_MISMATCH", (name, reader.line_num))
                key = tuple(row.get(k) for k in KEYS.get(name, ("ID связи",)))
                require(all(map(exact_text, key)) and key not in seen, "INVALID_RECORD_KEY", (name, reader.line_num))
                seen.add(key)
            require(type(expected[name].get("rows")) is int and len(seen) == expected[name]["rows"],
                    "COUNT_MISMATCH", name)
            counts[name] = len(seen)
        except (UnicodeError, csv.Error):
            require(False, "INVALID_CSV", name)
    return counts


def submission_history(calendar, comments, responses, events, *, project):
    """Internal EPC review only. Recipient projections must use their own addressed correspondence."""
    from .passport_register import day
    ledger = {r["Пакет"]: r for r in calendar}
    require(len(ledger) == len(calendar) and all(k.startswith(project + "-") for k in ledger),
            "SCOPE_MISMATCH", "calendar")
    public = set()
    for key, row in ledger.items():
        require(row["Состояние"] in ("Черновик", "Принят", "Возвращён"), "INVALID_STATE", key)
        if row["Состояние"] == "Черновик":
            require(not row["Факт выдачи"] and not row["Решение заказчика от"], "DRAFT", key)
        else:
            require(day(row["Факт выдачи"]) <= day(row["Решение заказчика от"]), "INVALID_DATE", key)
            public.add(key)
    opened, routes, ids = {}, [], set()
    for comment in comments:
        key, package = comment["ID"], comment["Пакет"]
        require(key not in opened and key.startswith(project + "-") and package in ledger
                and comment["Подрядчик"] == ledger[package]["Подрядчик"], "SCOPE_MISMATCH", key)
        opened[key] = comment
    for item in responses:
        key, reply = item["Замечание"], item["Ответ"]
        require(key in opened and reply.startswith(project + "-") and reply not in ids, "INVALID_REPLY", reply)
        ids.add(reply)
        issue = opened[key]
        before, after = issue["Пакет"], item["Повторный пакет"]
        if item["Решение получателя"] == "Ожидается":
            require(after == before and after not in public and item["Получатель"] == "R03"
                    and item["Автор"] == issue["Исполнитель"] and not item["Дата решения"]
                    and day(item["Дата"]) >= day(issue["Открыто"]), "INVALID_REPLY", reply)
            continue
        require(after in ledger and ledger[after]["Подрядчик"] == issue["Подрядчик"]
                and day(ledger[after]["Срез на"]) > day(ledger[before]["Срез на"])
                and item["Автор"] != item["Получатель"]
                and day(issue["Открыто"]) <= day(item["Дата"]) <= day(item["Дата решения"]),
                "INVALID_REPLY", reply)
        if item["Получатель"] == "R14":
            require(before in public and after in public and item["Автор"] == "R03"
                    and item["Дата"] == ledger[after]["Факт выдачи"]
                    and item["Дата решения"] == ledger[after]["Решение заказчика от"], "DRAFT", reply)
    for key, item in opened.items():
        package = item["Пакет"]
        if item["Автор"] != "R14":
            continue
        require(package in public and ledger[package]["Состояние"] == "Возвращён"
                and ledger[package]["Решение заказчика от"] == item["Открыто"], "DRAFT", key)
        replies = [r for r in responses if r["Замечание"] == key]
        records = [r for r in events if r["Замечание"] == key]
        require(len(replies) == 2 and len(records) == 6 and replies[0]["Автор"] == item["Исполнитель"]
                and replies[0]["Получатель"] == "R03" and replies[1]["Получатель"] == "R14"
                and replies[0]["Повторный пакет"] == replies[1]["Повторный пакет"]
                and day(replies[0]["Дата решения"]) <= day(replies[1]["Дата"]), "INCOMPLETE_HISTORY", key)
        expected = [("R14", "Открыто", item["Замечание"], item["Открыто"]),
                    ("R03", "Назначено", item["Исполнитель"], item["Открыто"])]
        for r in replies:
            require(r["Решение получателя"] == "Принят", "NOT_APPROVED", r["Ответ"])
            expected.extend([(r["Автор"], "Направлен ответ", r["Ответ"], r["Дата"]),
                             (r["Получатель"], "Ответ принят", r["Ответ"], r["Дата решения"])])
        require([(r["Роль"], r["Действие"], r["Содержание"], r["Дата"]) for r in records] == expected,
                "HISTORY_MISMATCH", key)
        routes.append(dict(issue=item, events=records, replies=replies))
    require({r["issue"]["Пакет"] for r in routes} ==
            {k for k in public if ledger[k]["Состояние"] == "Возвращён"}, "INCOMPLETE_HISTORY", "DS")
    return routes


def filing_events(calendar, routes, events):
    """Correlate the exact signed version and both responses with the separate dispatch log."""
    from .passport_register import day
    receipts = []
    for item in calendar:
        package = item["Пакет"]
        related = [e for e in events if e["Срез DS"] == item["Срез DS"]
                   and e["Подрядчик"] == item["Подрядчик"]]
        gate = [e for e in related if e["Действие"] in
                {"Разрешён выпуск", "Предъявлен заказчику", "Возвращён", "Принят"}]
        if item["Состояние"] == "Черновик":
            require(not gate, "DRAFT", package)
            continue
        require(len(gate) == 3 and [(e["Роль"], e["Действие"]) for e in gate] == [
            ("R05", "Разрешён выпуск"), ("R03", "Предъявлен заказчику"), ("R14", item["Состояние"])]
            and gate[0]["Основание"] == "Подписана версия " + package
            and day(gate[0]["Дата"]) <= day(gate[1]["Дата"])
            and gate[1]["Основание"] == package and gate[1]["Дата"] == item["Факт выдачи"]
            and gate[2]["Дата"] == item["Решение заказчика от"], "HISTORY_MISMATCH", package)
        receipts.append(dict(package=package, events=gate))
    for route in routes:
        issue = route["issue"]
        sequence = [(e["Дата"], e["Роль"], e["Действие"]) for e in events
                    if e["Основание"] == issue["ID"] and e["Подрядчик"] == issue["Подрядчик"]]
        actions = ["Зарегистрировано замечание", "Назначено " + issue["Исполнитель"],
                   "Ответ на замечание", "Ответ принят", "Ответ на замечание", "Ответ принят"]
        require(sequence == [(e["Дата"], e["Роль"], action) for e, action in zip(route["events"], actions)],
                "HISTORY_MISMATCH", issue["ID"])
    return receipts


def relation_checks(tables, pages):
    """Compare the submitted relations, keeping missing obligations out of the existing-link ratio."""
    from collections import defaultdict
    import re

    tags = {t["ID"]: t["Тег"] for t in tables["Tags"]}
    known = set(tags.values())
    require(len(tags) == len(known) == len(tables["Tags"]), "DUPLICATE_POSITION", "Tags")
    revisions = defaultdict(set)
    superseded = set()
    bad = []
    total = 0

    def valid(key, page):
        return page.isascii() and page.isdigit() and len(page) <= 9 and 0 < int(page) <= pages.get(key, 0)

    for name in ("DocTag", "TagTag", "DocDoc"):
        for row in tables[name]:
            total += 1
            if name == "DocDoc":
                a = row["Документ 1"], row["Редакция 1"]
                b = row["Документ 2"], row["Редакция 2"]
                numbers = re.fullmatch(r"Листы ([0-9]+) и ([0-9]+)", row["Основание"])
                ok = (tags.get(row["ID"]) == row["Общий объект"] and numbers
                      and valid(a, numbers[1]) and valid(b, numbers[2]))
                if row["Вид связи"] == "Заменяет":
                    ok = ok and a[0] == b[0] and a[1] > b[1]
                    if ok:
                        superseded.add((row["ID"], a[0], a[1], b[1]))
            else:
                key = row["Номер"], row["Редакция"]
                ok = valid(key, row["Лист"])
                if name == "TagTag":
                    ok = ok and tags.get(row["ID отправителя"]) == row["Откуда"] and row["Куда"] in known
                else:
                    ok = ok and tags.get(row["ID"]) == row["Тег"]
                    revisions[row["ID"], key[0]].add(key[1])
            if not ok:
                bad.append((name, row["ID связи"]))
    required = set()
    for (obj, number), editions in revisions.items():
        ordered = sorted(editions)
        required.update((obj, number, new, old) for old, new in zip(ordered, ordered[1:]))
    return dict(existing=total, unsupported=bad, unsupportedShare=len(bad) / total if total else None,
                missingReplacements=sorted(required - superseded))


def submission_counts(calendar, as_of):
    """Cumulative counts use only dispatches visible by the requested date."""
    from .passport_register import day
    cutoff = day(as_of)
    issued = [r for r in calendar if r["Факт выдачи"] and day(r["Факт выдачи"]) <= cutoff]
    results = [r["Состояние"] for r in issued
               if r["Решение заказчика от"] and day(r["Решение заказчика от"]) <= cutoff]
    count = len(issued)
    accepted, returned = results.count("Принят"), results.count("Возвращён")
    return dict(issued=count, accepted=accepted, returned=returned, pending=count-accepted-returned,
                acceptedShare=accepted / count if count else None, returnedShare=returned / count if count else None)



