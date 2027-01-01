"""Offline training copy of exactly one approved information selection."""
from base64 import b64encode
from csv import writer
from html import escape
from io import BytesIO, StringIO
import re
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from .addressed import digest, document
from .followup import encode
from .intake import require
from .scoped import fingerprint


def match_selection(policy, query):
    scope = policy["anchor"]
    allowed = dict(unit=policy["unit"], discipline=policy["discipline"], tag=scope["tag"],
                   objectId=scope["objectId"], system=policy["commissioning"][0]["system"])
    require(isinstance(query, dict) and bool(query) and all(
        k in allowed and v == allowed[k] for k, v in query.items()), "SCOPE_MISMATCH", "selection")
    return allowed


def archive(files):
    stream = BytesIO()
    with ZipFile(stream, "w") as package:
        for name, raw in sorted(files.items()):
            info = ZipInfo(name)
            info.compress_type = ZIP_DEFLATED
            package.writestr(info, raw)
    return stream.getvalue()


def sheet(rows):
    root = "http://schemas.openxmlformats.org/"
    office = root + "officeDocument/2006/"
    ns = root + "spreadsheetml/2006/main"
    types = ('<Types xmlns="' + root + 'package/2006/content-types">'
             '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
             '<Default Extension="xml" ContentType="application/xml"/>'
             '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
             '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>')

    def relationship(kind, path):
        return (f'<Relationships xmlns="{root}package/2006/relationships">'
                f'<Relationship Id="rId1" Type="{office}relationships/{kind}" Target="{path}"/></Relationships>').encode()
    book = (f'<workbook xmlns="{ns}" xmlns:r="{office}relationships"><sheets>'
            '<sheet name="Register" sheetId="1" r:id="rId1"/></sheets></workbook>')
    cells = "".join('<row>' + "".join('<c t="inlineStr"><is><t xml:space="preserve">' +
                                       escape(str(v)) + '</t></is></c>' for v in row) + '</row>' for row in rows)
    return archive({"[Content_Types].xml": types.encode(), "_rels/.rels": relationship("officeDocument", "xl/workbook.xml"),
                    "xl/workbook.xml": book.encode(), "xl/_rels/workbook.xml.rels": relationship("worksheet", "worksheets/sheet1.xml"),
                    "xl/worksheets/sheet1.xml": f'<worksheet xmlns="{ns}"><sheetData>{cells}</sheetData></worksheet>'.encode()})


_CSV_PREFIX = re.compile(r"^(?:[\s\ufeff]*[=+@-]|[ \ufeff]*[\t\r\n])")


def csv_bytes(rows):
    out = StringIO(newline="")
    csv = writer(out, delimiter=";")
    for row in rows:
        csv.writerow([("'" if _CSV_PREFIX.match(str(v)) else "") + str(v) for v in row])
    return out.getvalue().encode("utf-8-sig")


def offline(title, intro, heading, rows, links=""):
    def cells(items, name):
        return "".join(f"<{name}>{escape(str(v))}</{name}>" for v in items)
    body = "".join("<tr>" + cells(row, "td") + "</tr>" for row in rows)
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>{escape(title)}</title><style>
:root{{color-scheme:light dark;--line:#879a96;--accent:#176756}}@media(prefers-color-scheme:dark){{:root{{--accent:#88dfce}}}}
body{{max-width:80rem;margin:3rem auto;padding:0 4vw;font:1rem/1.6 system-ui}}
h1{{font:2rem Georgia,serif;color:var(--accent)}}a{{color:var(--accent)}}nav{{display:flex;flex-wrap:wrap;gap:1rem}}
th,td{{padding:.6em;text-align:left;border-bottom:1px solid var(--line);overflow-wrap:anywhere}}
table{{border-collapse:collapse;width:100%}}div{{overflow:auto}}input{{font:inherit;padding:.5em;max-width:75%}}
:focus-visible{{outline:3px solid var(--accent)}}@media print{{nav,label{{display:none}}}}
</style><header>EDWall Handover · EPC 1.2 · Training / Учебная копия</header>
<h1>{escape(title)}</h1><p>{escape(intro)}</p>
<p>Complete for the selected position only. No operating authority.<br>
Полный состав выбранной позиции. Состав проекта неполный. Пуск и эксплуатация не разрешены.</p>
<nav>{links}</nav><p><label>Search / Поиск <input type="search" id="filter"></label></p>
<div tabindex="0"><table><thead><tr>{cells(heading,"th")}</tr></thead><tbody>{body}</tbody></table></div>
<script>const q=document.getElementById('filter');q.oninput=()=>{{
 const term=q.value.trim().toLowerCase();
 for(const r of document.querySelectorAll('tbody tr'))r.hidden=/^a[1-8]$/.test(term)
   ? r.cells[0].textContent.toLowerCase()!==term : !Array.from(r.cells).some(c=>c.textContent.toLowerCase().includes(term))
}}</script></html>""".encode()


def contents(review, events, selection):
    allowed = match_selection(review.policy, selection)
    facts = review.passport
    inventory = review.inventory()
    require("accept" in events and events["accept"]["actor"] == inventory["recipient"]
            and events["accept"]["evidence"]["inventorySha256"] == fingerprint(inventory),
            "NOT_APPROVED", "recipient")
    tag = inventory["tag"]
    docs = {}
    rows = [["Field", "Property", "Value", "Unit", "Document", "Revision", "Page", "Decision"]]
    for v in facts["values"]:
        row = [v[k] if v[k] is not None else "" for k in
               ("slot", "propertyId", "value", "unit", "document", "edition", "page", "decisionId")]
        rows.append(row)
        docs.setdefault(v["sha256"], []).append(row)
    model = facts["origin"]["snapshot"]
    files = {"register.csv": csv_bytes(rows), "register.xlsx": sheet(rows), "model.json": encode(model),
             "passport.json": review.checked(review.path.with_name("passport.json"), review.anchor["passportSha256"]),
             "relations.json": encode(review.policy["relations"]), "inventory.json": encode(inventory)}
    links = ['<a href="register.xlsx">Excel</a>', '<a href="register.csv">CSV</a>',
             '<a href="model.json">V1 · GlobalId</a>', '<a href="relations.json">Relations / Связи</a>',
             '<a href="passport.json">Passport / Паспорт</a>']
    for i, (checksum, values) in enumerate(sorted(docs.items()), 1):
        review.checked(review.path.with_name(checksum + ".pdf"), checksum)
        name = f"source-{i}.html"
        number = values[0][4]
        files[name] = offline(number, "Extract / Выписка · SHA-256 " + checksum, rows[0], values,
                              '<a href="index.html">Register / Реестр</a>')
        links.append(f'<a href="{name}">{escape(number)}</a>')
    description = (f'{review.project} · {inventory["ds"]} · {review.anchor["edition"]} · {inventory["recipient"]} · '
                   f'{inventory["system"]} · V1 · {model["elementId"]} · XYZ {model["position"]}')
    files["index.html"] = offline(tag, description, rows[0], rows[1:], "".join(links))
    manifest = dict(schema="handover.selection/1", training=True, project=review.project,
                    scope=review.subject, selection=selection, position=allowed, recipient=inventory["recipient"],
                    fullProject=False, completeForSelection=True, operationalTransfer=False,
                    acceptanceSha256=fingerprint(events["accept"]), presentationSha256=fingerprint(inventory),
                    files={k: dict(sha256=digest(v), size=len(v)) for k, v in files.items()})
    files["manifest.json"] = encode(manifest)
    return archive(files)


def verify_copy(raw, approved, project, recipient):
    """Check against the independently recorded archive digest before reading any members."""
    require(digest(raw) == approved, "DIGEST_MISMATCH", "copy")
    with ZipFile(BytesIO(raw)) as z:
        names = z.namelist()
        manifest = document(z.read("manifest.json"), "manifest")
        require(manifest["schema"] == "handover.selection/1" and manifest["project"] == project
                and manifest["recipient"] == recipient and manifest["training"] is True
                and manifest["fullProject"] is False and manifest["operationalTransfer"] is False
                and len(names) == len(set(names)) and set(names) == set(manifest["files"]) | {"manifest.json"},
                "SCOPE_MISMATCH", "copy")
        for name, pin in manifest["files"].items():
            raw_file = z.read(name)
            require(name.isascii() and name.replace("-", "").replace(".", "").isalnum() and ".." not in name
                    and pin == dict(sha256=digest(raw_file), size=len(raw_file)), "DIGEST_MISMATCH", name)
        return manifest


if __name__ == "__main__":
    from pathlib import Path
    import sys
    path, pin, project, recipient = sys.argv[1:]
    result = verify_copy(Path(path).read_bytes(), pin, project, recipient)
    print(project, recipient, result["position"]["objectId"], len(result["files"]), "verified")

