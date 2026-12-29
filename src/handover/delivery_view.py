"""Localized document review for recipient-specific training sets."""
from html import escape
from hashlib import sha256
from io import BytesIO
from urllib.parse import quote
from zipfile import ZipFile, ZipInfo


def readiness(view, ru):
    """Document decisions in this authorized edition only. No customer comments or action forms."""
    def t(en, russian):
        return russian if ru else en

    release = view["issue"]["release"]
    docs = view["documents"]
    removed = view["removed"]
    states = {"approved": t("Approved", "Согласовано"), "returned": t("Returned for correction", "На доработке"),
              "pending": t("Awaiting review", "Ожидают проверки")}
    counts = {state: sum(row["status"] == state for row in docs) for state in states}
    title = t("Document review", "Ведомость проверки документов")
    heading = t("Approved documents", "Согласовано документов")
    scope = t("Recipient", "Получатель") + " · " + escape(release["recipientId"])
    revision = t("Revision", "Редакция") + " · " + escape(release["releaseRevision"])
    amount = f'{counts["approved"]} / {len(docs)}' if docs else t("No documents to review", "Нет документов для проверки")
    parts = ['<section id="readiness" aria-labelledby="review-title">',
             f'<h2 id="review-title">{title}</h2><p>{scope} · {revision}</p>',
             f'<p><strong>{heading} · {amount}</strong></p>',
             "<p>" + t("Document review is separate from acceptance of the set.",
                       "Проверка документов и приёмка комплекта проводятся отдельно.") + "</p>"]
    revisions = {r["issue"]["release"]["packageSha256"]:r["issue"]["release"]["releaseRevision"]
                 for r in view["history"]}
    groups = []
    source = []
    for status in ("returned", "pending", "approved"):
        if not counts[status]:
            continue
        for number, row in enumerate(docs, 1):
            if row["status"] != status:
                continue
            path = escape(row["path"])
            groups.append(f'<li><a href="#document-{number}">{path}</a> · {states[status]}</li>')
            edition = revisions.get(row["sourcePackageSha256"], release["releaseRevision"])
            assigned = (t("Reviewed by", "Согласовал") if status == "approved" else
                        t("Return recorded by", "Вернул") if status == "returned" else
                        t("Awaiting a reply from", "Ожидается ответ от"))
            due = escape(row["dueAt"]).replace("T", " ").replace("Z", " UTC")
            detail = f'<h3>{path}</h3><p>{escape(row["objectId"])} · {states[status]}</p>'
            detail += f'<p>{escape(row["obligation"])} · {t("Due by", "Срок до")} {due}</p>'
            detail += f'<p>{assigned} · {escape(release["recipientId"])} · {t("Revision", "Редакция")} {escape(edition)}</p>'
            source.append(f'<article tabindex="-1" id="document-{number}">{detail}'
                          + '<a href="#readiness">' + t("Back to summary", "К сводке") + '</a></article>')
    parts.append("<p>" + " · ".join([f"{states[k]} {counts[k]}" for k in ("pending","returned")]
                 + [t("Not determined", "Не определено") + " " + str(len(docs)-sum(counts.values())),
                    t("Removed", "Исключено") + " " + str(len(removed))]) + "</p>")
    if groups:
        parts.append("<ul>" + "".join(groups) + "</ul>")
    if removed:
        parts.append("<p>" + t("Removed from this revision", "Исключены из этой редакции") +
                     " · " + escape(", ".join(removed)) + "</p>")
    summary = "".join(parts) + "</section>"
    lang = t("en","ru")
    page = (f'<!doctype html><html lang="{lang}"><meta charset="utf-8"><title>{title}</title>'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">'
            '<style>body{max-width:49rem;margin:auto;padding:1rem;font:1rem/1.5 system-ui;overflow-wrap:anywhere}'
            'a{color:#005770}article{border-top:1px solid #81929d;break-inside:avoid}h2,h3{break-after:avoid}'
            '@page{size:A4;margin:16mm 14mm 19mm;@bottom-center{content:counter(page) " / " counter(pages)}}'
            '@media print{body{padding:0;font-size:10pt}article a{display:none}}</style><body><main>'
            '<h1>' + t("Training handover", "Учебная выдача") + '</h1>' + summary + "".join(source)
            + '<p>' + t("Set checksum", "Контрольная сумма комплекта") + " · "
            + escape(release["packageSha256"]) + "</p></main></body></html>")
    return summary, page.encode("utf-8")


def edition_panel(view, action, ru, *, sender=False):
    def t(en, russian):
        return russian if ru else en

    def form(kind, label, document=None):
        extra = f'<input type="hidden" name="document" value="{escape(document)}">' if document else ""
        return (f'<form method="post" action="{escape(action)}">'
                f'<input type="hidden" name="packageSha256" value="{pin}">{extra}'
                f'<button name="event" value="{kind}">{label}</button></form>')

    labels = {
        "approved": t("Approved", "Согласовано"), "pending": t("Awaiting review", "Ожидает проверки"),
        "returned": t("Returned", "Возвращено"), "new": t("New", "Новый"),
        "changed": t("Changed", "Изменён"), "unchanged": t("Unchanged", "Без изменений"),
        "accepted": t("Accepted", "Принято"), "rejected": t("Rejected", "Отклонено"),
        "accepted_with_comments": t("Accepted with comments", "Принято с замечаниями"),
        "withdrawn": t("Withdrawn", "Отозвано"), "dispatched": t("Sent", "Отправлено"),
        "received": t("Receipt confirmed", "Получение подтверждено"),
        "viewed": t("Viewed", "Просмотрено"),
    }
    release = view["issue"]["release"]
    pin = release["packageSha256"]
    live = not view["withdrawn"]
    parts = ["<h2>" + t("Delivery", "Доставка") + "</h2>",
             "<p>" + t("Recipient", "Получатель") + " · " + escape(release["recipientId"]) + "</p>"]
    steps = [t("Issued", "Выдано")] + [labels[k] for k in ("dispatched", "viewed", "received", "withdrawn")
                                        if view[k]]
    parts.append("<p>" + " · ".join(steps) + "</p>")
    if live:
        if sender:
            if not view["dispatched"]:
                parts.append(form("dispatched", t("Record dispatch", "Отметить отправку")))
            parts.append("<details><summary>" + t("Withdraw this issue", "Отозвать выдачу") + "</summary>"
                         + form("withdrawn", t("Confirm withdrawal", "Подтвердить отзыв")) + "</details>")
        else:
            if not view["viewed"]:
                parts.append(form("viewed", t("Mark as viewed", "Отметить просмотр")))
            if not view["received"]:
                parts.append(form("received", t("Confirm receipt", "Подтвердить получение")))
            parts.append("<p>" + t("Confirming receipt does not accept the set.",
                                   "Подтверждение получения не означает приёмку комплекта.") + "</p>")
    if live:
        summary, content = readiness(view, ru)
        target = action + "&readiness=" + sha256(content).hexdigest()
        parts.append(summary + '<p><a class="review-download" href="' + escape(target) + '">'
                     + t("Download document review", "Скачать ведомость проверки") + '</a></p>')
    parts.append("<h2>" + t("Documents", "Документы") + "</h2>")
    revisions = {r["issue"]["release"]["packageSha256"]: r["issue"]["release"]["releaseRevision"]
                 for r in view["history"]}
    for number, row in enumerate(view["documents"], 1):
        name = row["path"]
        parts.append(f'<article tabindex="-1" id="document-{number}"><h3>{escape(name)}</h3><p>{escape(row["objectId"])} · '
                     f'{labels[row["change"]]} · {labels[row["status"]]}</p>')
        parts.append("<p>" + escape(row["obligation"]) + " · " + t("Due by", "Срок до")
                     + " " + row["dueAt"].replace("T", " ").replace("Z", " UTC") + "</p>")
        if row["sourcePackageSha256"] and row["sourcePackageSha256"] != pin:
            parts.append("<p>" + t("Approved in revision ", "Согласовано в редакции ")
                         + escape(revisions[row["sourcePackageSha256"]]) + "</p>")
        if live and not sender and not view["decision"] and row["status"] == "pending":
            parts.append('<div class="controls">' + form("approved", t("Approve document", "Согласовать документ"), name)
                         + form("returned", t("Return for correction", "Вернуть на доработку"), name) + "</div>")
        if live:
            parts.append('<a href="#readiness">' + t("Back to summary", "К сводке") + '</a>')
        parts.append("</article>")
    if view["removed"]:
        parts.append("<p>" + t("Removed", "Исключены") + " · " + escape(", ".join(view["removed"])) + "</p>")
    parts.append("<h2>" + t("Issue history", "История выдачи") + "</h2><ol>")
    for row in view["history"]:
        item = row["issue"]["release"]
        decision = row["decision"]
        state = labels[decision["response"]["outcome"]] if decision else t("No decision", "Нет решения")
        if row["withdrawn"]:
            state += " · " + labels["withdrawn"]
        parts.append(f'<li>{escape(item["releaseRevision"])} · {state}')
        if live and not row["withdrawn"] and not sender and item["packageSha256"] != pin:
            token = item["packageSha256"]
            lang = t("en", "ru")
            parts.append(f' · <a href="/delivery/original?package={token}&amp;documents={token}&amp;lang={lang}">'
                         + t("Download documents and contents", "Скачать документы с описью") + "</a>")
        parts.append("</li>")
    parts.append("</ol>")
    return "".join(parts)


def sender_query(recipient):
    return "&recipient=" + quote(recipient, safe="")


def document_copy(archive, release, ru):
    """Create a repeatable, readable copy of a verified edition. Keep the interchange ZIP intact."""
    def t(english, russian):
        return russian if ru else english

    title = t("Handover contents", "Опись комплекта")
    rev = escape(release["releaseRevision"])
    documents = [row for row in release["files"] if row["path"] not in {"e04.json", "e16.json", "e17.json"}]
    rows = [(item["tag"], item["objectRevision"]) for item in release["items"]]
    lang = t("en", "ru")
    revision = t("Revision", "Редакция")
    html = [f'<!doctype html><html lang="{lang}"><meta charset="utf-8">',
            """<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<style>
body{max-width:55rem;padding:1rem;margin:auto;font:1rem/1.5 system-ui,sans-serif;color:#142331;overflow-wrap:anywhere}
h1{font-size:1.55rem}h2{font-size:1.15rem;break-after:avoid}p{margin:.5rem 0}
table{width:100%;border-collapse:collapse;table-layout:fixed}th,td{padding:.45rem;vertical-align:top;text-align:left;border:1px solid #8798a5}
th{background:#eff4f7}thead{display:table-header-group}tr{break-inside:avoid}code{font-size:.9em}
@page{size:A4;margin:16mm 14mm 19mm;@bottom-center{content:counter(page) " / " counter(pages)}}
@media print{body{padding:0;font-size:10pt}code{font-size:8pt}}
</style>""", f"<title>{title} · {rev}</title><body><h1>{title}</h1>",
            "<p>" + t("Training copy. Confirm acceptance separately.", "Учебная копия. Приёмку подтвердите отдельно.") + "</p>",
            "<p>" + t("Recipient", "Получатель") + " · " + escape(release["recipientId"]) + "</p>",
            f"<p>{revision} · {rev}</p><p>" + t("Original set checksum", "Контрольная сумма исходного комплекта")
            + f' · <code>{release["packageSha256"]}</code></p>']

    def table(caption, left, right, pairs):
        html.append(f"<h2>{caption} · {len(pairs)}</h2>")
        if not pairs:
            return
        html.append(f'<table><thead><tr><th colspan="2">{caption} · {revision} {rev}</th></tr>'
                    f'<tr><th>{left}</th><th>{right}</th></tr></thead><tbody>')
        for key, value in pairs:
            html.append(f"<tr><td>{escape(key)}</td><td>{escape(value)}</td></tr>")
        html.append("</tbody></table>")

    table(t("Objects", "Объекты"), t("Tag", "Обозначение"), revision, rows)
    table(t("Attachments", "Приложения"), t("File", "Файл"), t("File checksum", "Контрольная сумма файла") + " (SHA-256)",
          [(doc["path"], doc["sha256"]) for doc in documents])
    html.append("</body></html>")
    # A supplier may already have provided a file or directory named Contents.html.
    roots = {doc["path"].split("/", 1)[0].casefold() for doc in documents}
    stem = t("Contents", "Опись")
    name = stem + ".html"
    number = 1
    while name.casefold() in roots:
        number += 1
        name = f"{stem} ({number}).html"
    output = BytesIO()
    with ZipFile(BytesIO(archive)) as original, ZipFile(output, "w") as copy:
        copy.writestr(ZipInfo(name), "".join(html).encode())
        for doc in documents:
            path = doc["path"]
            copy.writestr(ZipInfo(path), original.read(path))
    return output.getvalue()
