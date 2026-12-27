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
For direct transfer, place the verified Handover.html beside the matching Audit Portable HTML
or use the supplied suite layout. In Audit, calculate and select Send to Handover.
Keep both windows open. Select a row, send comments in either direction and check each receipt.
Save history before leaving. Use Add locally and Open history for offline file exchanges.
For optional ID search choose Send register to Hub in the Suite or place EDWall.html alongside.
If pop-ups are blocked, save the packet in Audit and use Open Audit packet here.
Save the packet before closing this window. Reopen it to continue review.
A receipt confirms transport only. Exchange files are unsigned. Use trusted files only.
The example uses separate records. Server lets you practise approval and delivery without sending files to a real customer.

Откройте Handover.html в Edge или Chrome.
Поместите проверенный Handover.html рядом с HTML Audit Portable либо используйте комплект.
Рассчитайте сверку в Audit и выберите «Передать в Handover».
Оставьте оба окна открытыми. Обменивайтесь замечаниями к любым строкам и проверяйте подтверждения.
Перед выходом сохраните историю. Для обмена файлами выберите «Добавить локально» и «Открыть историю».
Для поиска кодов выберите «Передать реестр в Hub» в комплекте или поместите EDWall.html рядом.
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
