"""Validate the local R13 to R15 comparison without creating an import or resolving a conflict."""
import csv
import io

from .addressed import digest
from .intake import require
from .scoped import fingerprint


def trial_bytes(records):
    data = io.StringIO(newline="")
    writer = csv.writer(data, delimiter=";")
    writer.writerow(("Строка", "Актив", "Тег", "Изделие", "Класс изделия", "Подсистема", "Модель",
                     "Заводской номер", "Период ТО", "Критичность"))
    writer.writerows(records)
    return data.getvalue().encode("utf-8-sig")


def review_trial(project, assets, trial):
    records, request, reply = trial["records"], trial["request"], trial["response"]
    held = project + "-S001"
    lines = [r["row"] for r in assets["eligible"]]
    require(lines and held not in lines and [r[0] for r in records] == lines and all(
        len(rec) == 10 and rec[1] == row["source"] == row["target"] for rec, row in zip(records, assets["eligible"])),
        "SCOPE_MISMATCH", "trial")
    payload = trial_bytes(records)
    require(request == dict(project=project, origin="R13", receiver="R15", scope="profile-match",
                            trial=True, asOf="2026-11-30", count=len(lines), digest=digest(payload),
                            source=trial["sources"]) and request["trial"] is True,
            "INVALID_REQUEST", "trial")
    expected = dict(mode="offline_fixture_comparison", project=project, requestSha256=fingerprint(request),
                    payloadSha256=digest(payload), checked=len(lines), lines=lines,
                    status="checked_not_imported", imported=0, externalConnection=False,
                    excludedKey=held, ownerDecision=None)
    require(fingerprint(reply) == fingerprint(expected), "INPUT_MISMATCH", "trial")
    return dict(request=request, response=reply, csvSha256=digest(payload), excludedKey=held)

