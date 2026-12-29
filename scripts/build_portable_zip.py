"""Build a self-contained Portable ZIP with a fresh synthetic example."""

from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo
import argparse
import hashlib
import os
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
START = """Open Handover.html locally in Edge or Chrome.
Document links lets you check a register from Audit, 3D or Hub without opening a case.
In a passport, an attachment adds a link to that tag. Check the page, revision and source.
Load your Standard workbook or CSV ZIP in PDF tag check. Added PDFs are scanned locally.
Check the proposed tags and classes, then save the draft separately for Audit.
Choose a folder to repeat checks while this tab is open. Pages without text use offline OCR. Check the highlights. Send missed labels to Audit for manual selection and PDF or Excel review reports. Import only the approved Handover register after the reviewer marks the document as checked. Save your draft before changing cases.
Review link history, comments and excerpts before sending the selected links to Hub.

To build passports, select Open Audit review or case and choose the reviewed JSON from Audit.
You can also select Review this snapshot locally to practise on the example. Enter your name.
Check properties and required files, resolve findings and approve the selected passports locally.
Create an edition. Send each recipient their own ZIP. They can open index.html and use review.json
in Handover to prepare a reply. Record dispatch and import the reply under the right recipient.
Download the case before closing. It contains the complete history and files for all recipients.
Keep it private. Names and decisions are local records without authentication or official approval.

For direct transfer, place the verified Handover.html beside the matching Audit Portable HTML
or use the supplied suite layout. In Audit, calculate and select Send to Handover.
Keep both windows open. Select a row, send comments in either direction and check each receipt.
Save history before leaving. Use Add locally and Open history for offline file exchanges.
To return to a matching row, keep the original report open or load its row reference saved in Hub.
For optional ID search choose Send register to Hub in the Suite or place EDWall.html alongside.
To search by equipment, allow source references in Audit before sending the report.
Keep Audit open. Check the site, equipment instance and document revision before following a link.
Source links are temporary. Saved reports and discussions omit these links.
If a report, view or discussion fails to open, review the support details before saving them. Nothing is sent.
In the training example, open Issuance readiness and select a group to inspect a specific object revision.
Download the printable summary for the entire snapshot or print the selected passport on A4.
If pop-ups are blocked, save the packet in Audit and use Open Audit packet here.
Save the packet before closing this window. Reopen it to continue review.
A receipt confirms transport only. Exchange files are unsigned. Use trusted files only.
The example uses separate records. Server lets you practise approval and delivery without sending files to a real customer.

Откройте Handover.html в Edge или Chrome.
В разделе «Связи с документами» можно проверить реестр из Audit, 3D или Hub без открытия дела.
В паспорте вложение связывается с тегом. Проверьте страницу, редакцию и источник.
В разделе «Теги в PDF» загрузите книгу Standard или ZIP с таблицами CSV.
При добавлении PDF программа ищет теги локально. Проверьте предложенные теги и классы.
Для повторных проверок выберите папку и оставьте вкладку открытой.
До смены дела сохраните черновик отдельно для Audit. На страницах без текста работает локальное распознавание. Сверьте подсветку с оригиналом. Пропуски можно обвести в Audit и выгрузить отчёт в PDF или Excel. После проверки импортируйте реестр подтверждённых связей для Handover.
Перед отправкой выбранных связей в Hub проверьте историю, комментарии и фрагменты документов.

Чтобы создать паспорта, нажмите «Открыть заключение Audit или дело» и выберите JSON с результатами проверки.
Для тренировки выберите «Проверить копию среза». Укажите имя, проверьте характеристики и документы.
Закройте замечания и согласуйте паспорта локально. Выберите их и создайте редакцию комплекта.
Передайте каждому получателю его ZIP. Для просмотра откройте index.html, для ответа загрузите
review.json в Handover. Отметьте отправку и загрузите ответ в журнале выдачи у нужного получателя.
Перед выходом скачайте дело. В нём вся история и вложения для всех получателей. Храните его у себя.
Программа не проверяет личности участников. Местные записи не заменяют официальное согласование.

Поместите проверенный Handover.html рядом с HTML Audit Portable либо используйте комплект.
Рассчитайте сверку в Audit и выберите «Передать в Handover».
Оставьте оба окна открытыми. Обменивайтесь замечаниями к любым строкам и проверяйте подтверждения.
Перед выходом сохраните историю. Для обмена файлами выберите «Добавить локально» и «Открыть историю».
Для возврата к строке оставьте исходный отчёт открытым или загрузите ссылку на строку из файла Hub.
Для поиска обозначений выберите «Передать реестр в Hub» в комплекте или поместите EDWall.html рядом.
Для поиска оборудования разрешите ссылки на источники в Audit перед отправкой отчёта.
Оставьте Audit открытым. Перед переходом проверьте площадку, экземпляр и редакцию документа.
Ссылки на источники временные. Они не входят в сохранённый отчёт и историю обсуждения.
Если не открывается отчёт, вид или обсуждение, проверьте сведения для поддержки перед сохранением. Отправки нет.
В учебном примере откройте «Готовность к выдаче» и выберите группу для перехода к нужной ревизии объекта.
Скачайте ведомость для печати по всему срезу или распечатайте выбранный паспорт на листах А4.
Если открытие окна недоступно, сохраните пакет в Audit и нажмите «Открыть пакет Audit».
Перед закрытием сохраните пакет, чтобы продолжить сверку в другой раз.
Квитанция подтверждает получение. Файлы без подписи, открывайте только доверенные пакеты.
У учебного примера свой реестр. В Server можно отработать согласование и выдачу без отправки файлов реальному заказчику.
"""


def build(output):
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        html = Path(temp) / "Handover.html"
        subprocess.run([sys.executable, "-B", "-m", "handover.build_prototype", "--output", html,
                        "--decision-db", Path(temp) / "example.sqlite"], check=True, cwd=ROOT,
                       env=dict(os.environ, PYTHONPATH=str(ROOT / "src")))
        files = {"Handover.html": html.read_bytes(), "START.txt": START.encode("utf-8")}
    for name in ("LICENSE", "NOTICE"):
        files[name] = (ROOT / name).read_bytes().replace(b"\r\n", b"\n")
    with ZipFile(output, "x") as archive:
        for name, body in sorted(files.items()):
            archive.writestr(ZipInfo(name), body, compress_type=ZIP_DEFLATED, compresslevel=9)
    with ZipFile(output) as archive:
        assert not archive.testzip()
        assert {name: archive.read(name) for name in archive.namelist()} == files
    print(hashlib.sha256(output.read_bytes()).hexdigest(), output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Path to a new Portable ZIP")
    build(parser.parse_args().output.resolve())
