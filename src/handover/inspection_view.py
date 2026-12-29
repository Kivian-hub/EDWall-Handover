"""Printable, read-only summary of a recomputed inspection for the authorized reader."""
from html import escape


def render_refusal(status, english, locator=""):
    """Never include a rejected packet, diagnostic locator, or asset name in an error page."""
    if status in (401, 403):
        reason = ("Sign in and check your access to this review.",
                  "Войдите в систему и проверьте права на просмотр ведомости.")
    elif status == 413:
        reason = ("The request is too large. Check the size of the reference and try again.",
                  "Запрос слишком большой. Проверьте размер ссылки на пакет и повторите попытку.")
    elif locator == "inspection.rule.evidence":
        reason = ("The required document type or its importance differs from the published rule. "
                  "Check the requirements revision and the recipient settings.",
                  "Вид документа или его критичность расходятся с опубликованным правилом. "
                  "Сверьте редакцию требований и настройки получателя.")
    elif status in (404, 409):
        reason = ("Check the registered revisions, supporting documents and model before retrying.",
                  "Сверьте зарегистрированные редакции, подтверждающие документы и модель. Повторите проверку.")
    else:
        reason = ("Check the request and reopen the package.", "Проверьте запрос и откройте пакет заново.")
    title = "Review unavailable" if english else "Ведомость недоступна"
    return (f'<!doctype html><html lang="{"en" if english else "ru"}"><meta charset=utf-8>'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<title>{title}</title><style>body{{max-width:38rem;margin:3em auto;padding:0 1rem;'
            'font:16px/1.5 system-ui;color:#182b36;overflow-wrap:anywhere}</style>'
            f'<main><h1>{title}</h1><p>{reason[0 if english else 1]}</p></main></html>').encode("utf-8")


def render_inspection(report, english=False, *, policy=None):
    def t(en, ru):
        return en if english else ru

    def show(value):
        return escape(str(value), quote=True) if value is not None else "—"

    def table(headers, values):
        columns = "".join(f"<th scope=col>{show(cell)}</th>" for cell in headers)
        rows = "".join("<tr>" + "".join(f'<td data-title="{show(label)}">{show(value)}</td>'
                                         for label, value in zip(headers, row, strict=True)) + "</tr>" for row in values)
        return f"<table><thead><tr>{columns}</tr></thead><tbody>{rows}</tbody></table>"

    title = t("Inspection summary", "Ведомость проверки")
    lines = [f'<!doctype html><html lang="{"en" if english else "ru"}"><meta charset=utf-8>',
             '<meta name="viewport" content="width=device-width, initial-scale=1">',
             f'<title>{title}</title>',
             """<style>body{margin:2em auto;max-width:72rem;padding:0 1rem;font:16px/1.5 system-ui;color:#182b36}
             table{border-collapse:collapse;width:100%;margin-bottom:2rem}td,th{vertical-align:top;text-align:left;
             border:1px solid #84949c;padding:.5em;overflow-wrap:anywhere}th{background:#edf3f6}
             a{color:#005770}section{overflow:auto}h2{margin-top:1.6rem}body{overflow-wrap:anywhere}
             @media screen and (max-width:52rem){
             table,tbody,tr,td{display:block}thead{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
             tr{margin-bottom:1rem;border:1px solid #84949c}td{border:none;border-top:1px solid #dee5e8}
             td::before{content:attr(data-title);display:block;color:#375c56;font-size:.9rem;font-weight:bold}}
             @media print{body{margin:0;font-size:10pt}section{overflow:visible}thead{display:table-header-group}
             tr,h2{break-inside:avoid}h2{break-after:avoid}a{color:inherit;text-decoration:none}}</style><main>""",
             f'<h1>{title}</h1>',
             '<p>' + t('Training data. Preview only. The customer has made no decision.',
                       'Учебные данные. Предварительная проверка. Решения заказчика нет.') + '</p>',
             '<p>' + show(report["organization"]) + ' · ' + show(report["scope"]) + '</p>',
             '<nav>']
    labels = {"attributes": t("Properties", "Свойства"), "modelLinks": t("Model links", "Связи с моделью")}
    for group, label in labels.items():
        metric = report["metrics"][group]
        denominator = metric["known_denominator"]
        summary = (t("Unknown", "Не определено") if metric["unknown"] else
                   f'{metric["numerator"]} / {denominator}' if denominator else t("Not applicable", "Не применимо"))
        lines.append(f'<p><a href="#{group}">{label}</a> · {summary} · ' +
                     t('Missing', 'Отсутствуют') + f' {len(metric["missing"])} · ' +
                     t('Unknown', 'Не определено') + f' {len(metric["unknown"])} · ' +
                     t('Outside the required set', 'Вне обязательной проверки') + f' {len(metric["excluded"])}</p>')
    lines.append('</nav><p>' + t('The result covers only the listed properties and model links.',
                                  'Результат относится только к перечисленным свойствам и связям с моделью.') + '</p>')
    assets = {a["objectId"]:a for a in report["assets"]}

    def identity(key):
        asset = assets[key]
        return " · ".join(asset[k] for k in ("site", "position", "instance", "revision"))

    lines.append(f'<section id="attributes"><h2>{labels["attributes"]}</h2>')
    headers = [t("Asset", "Объект"), t("Property", "Свойство"), t("Original", "Исходное значение"),
               t("Checked value", "Проверенное значение"), t("Source", "Источник"), t("Recorded by", "Внёс")]
    values = []
    for row in report["checks"]:
        value = " ".join(filter(None, (row.get("value"), row.get("unit"))))
        if row["outcome"] == "excluded":
            value = t("Excluded", "Исключено") + " · " + row["reason"]
        elif row["outcome"] == "optional-empty":
            value = t("Optional field left blank", "Необязательное поле не заполнено")
        source = " · ".join(filter(None, (row["source"], row.get("documentId"), row.get("documentRevision"))))
        if row.get("locator"):
            source += t(" · Record ", " · Запись ") + str(int(row["locator"].split("/")[-1]) + 1)
        values.append((identity(row["objectId"]), row["propertyName"], row.get("original"), value, source,
                       row.get("author")))
    lines.append(table(headers,values) + '</section>')
    if policy is not None:
        rules = {rule["id"]: rule for rule in policy["rules"]}
        evidence = {"dataSheet": t("Data sheet", "Технический паспорт"),
                    "certificate": t("Certificate", "Сертификат"), "register": t("Register", "Реестр")}
        severity = {"blocking": t("Blocks issue if unmet", "Несоответствие блокирует выдачу"),
                    "advisory": t("Advisory", "Рекомендация")}
        state = {"required": t("Required", "Обязательно"), "optional": t("Optional", "Необязательно"),
                 "notApplicable": t("Not applicable", "Не применимо")}
        lines.extend(["<section><h2>" + t("Evidence and limits", "Подтверждающие документы и ограничения") + "</h2>",
                      "<p>" + t("Requirements revision", "Редакция требований") + " · " + show(policy["revision"]) + "</p>",
                      "<p>" + t("This preview rechecks the registered values, document references and model links. "
                                "It does not verify document authenticity or the completeness of the delivery. "
                                "Recheck changed requirements and source documents before issue.",
                                "При каждом просмотре заново сверяются значения, ссылки на документы и связи с моделью. "
                                "Подлинность документов и комплектность выдачи здесь не проверяются. "
                                "При изменении требований или исходных документов повторите проверку до выдачи.") + "</p>"])
        headers = [t("Asset", "Объект"), t("Property", "Свойство"), t("Evidence", "Вид документа"),
                   t("Applicability and impact", "Применимость и критичность"),
                   t("Allowed values", "Допустимые значения"), t("Basis", "Основание")]
        values = []
        for row in report["checks"]:
            rule = rules[row["ruleId"]]
            limits = []
            if rule["low"] is not None:
                limits.append("≥ " + str(rule["low"]))
            if rule["high"] is not None:
                limits.append("≤ " + str(rule["high"]))
            if rule["unit"]:
                limits.append(rule["unit"])
            if rule["length"] is not None:
                limits.append(t("Exact length", "Точная длина") + " " + str(rule["length"]))
            if rule["codes"]:
                limits.append(", ".join(rule["codes"]))
            if rule["kind"] == "asciiDigits":
                limits.append(t("Digits 0–9", "Цифры 0–9"))
            if not limits:
                limits.append(t("No additional limits", "Дополнительные ограничения не заданы"))
            values.append((identity(row["objectId"]), row["propertyName"], evidence[row["evidence"]],
                           state[row["applicability"]] + " · " + severity[row["criticality"]],
                           " · ".join(limits), row["reason"] or None))
        lines.append(table(headers, values) + "</section>")
    scene = report["model"]
    lines.append(f'<section id="modelLinks"><h2>{labels["modelLinks"]} · {show(scene["revision"])}</h2>')
    bodies = {e["elementId"]:e for e in scene["elements"]}
    headers = [t("Asset", "Объект"), t("Model tag", "Тег модели"), t("Triangles", "Треугольники"),
               t("Saved view", "Сохранённый вид")]
    values = [(identity(r["objectId"]), bodies[r["elementId"]]["sourceCode"],
               bodies[r["elementId"]]["triangles"], r["evidenceId"]) for r in scene["bindings"]]
    lines.append(table(headers,values))
    for excluded in report["metrics"]["modelLinks"]["excluded"]:
        lines.append('<p>' + show(identity(excluded["key"][0])) + ' · ' +
                     t('No model link required for this class', 'Для этого класса связь с моделью не требуется') + '</p>')
    lines.append('</section></main></html>')
    return "\n".join(lines).encode("utf-8")
