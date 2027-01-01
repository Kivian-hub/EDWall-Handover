"""Build the public Handover Server ZIP or a pinned private local exercise."""

import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from .server_local import HOST, PERMISSIONS, TRANSFER_PERMISSIONS, TRANSFER_ROUTES, VERSION
from .examples import INPUT_NAMES, TRANSFER_NAME


ROOT = Path(__file__).resolve().parents[2]
CT3_ARCHIVE = (ROOT / ".local/checks/ho1-ct3-stage/pinned/edwall-contracts-ct3-0.1.0.zip")
CT3_SHA256 = "4f6b276b701b814a44e58d1d64f4bd37289d320bed5ce82db949097e37dc0656"
LOCAL_RUNTIME_SHA256 = "3fccc389c7058fe522f336f01cb6b681472025ceb3a23145aadca6102c09de4a"
SOURCES = (
    "server_local.py", "decision_entry.py", "decision_server.py", "decision_store.py",
    "decisions.py", "intake.py", "readiness.py", "register.py", "portable/tokens.css",
    "server_transfer.py", "server_receive.py", "server_delivery.py", "exchange_out.py", "staging.py",
    "activation.py", "collaboration.py", "delivery_checks.py", "delivery_history.py", "delivery_view.py", "examples.py",
    "document_register.py", "document_editions.py", "hub_client.py", "portable/document-register.js", "portable/pdf-reader.js", "portable/offline-ocr.js", "portable/pdf-review.js",
    "portable/server_register.js",
    "supply_access.py", "supply_store.py", "project_local.py", "enrol.py", "audit_receipt.py", "case_receipt.py", "supply_ledger.py", "supply_customer.py",
    "delivery_set.py", "sheet_intake.py",
    "supply_current.py", "supply_monthly.py", "project_import.py", "supply_registry.py", "supply_personal.py", "supply_reports.py", "supply_audited.py", "supply_operating.py", "supply_exchange.py", "supply_original.py", "supply_cases.py", "supply_chain.py", "supply_inputs.py", "supply_intake.py", "supply_ds.py",
    "supply.py", "supply_workflow.py", "portable/supply.js",
    "epc_response.py", "epc_export.py", "epc_assets.py", "epc_review.py", "epc_relations.py", "epc_workflow.py", "epc_http.py", "portable/epc.js",
    "auth.py", "scoped.py", "addressed.py", "intake_preview.py", "bound_audit.py", "bound_model.py", "passport_register.py", "site_register.py", "followup.py", "submissions.py", "e04_draft.py", "intake_http.py", "portable/intake.js", "support_journal.py", "dispatch.py", "build_pair.py", "ui_theme.py",
)
USAGE = """# EDWall Handover · Local review exercise

For a fresh verified training project run
`python -B -m handover.project_local PROJECT --mode fresh --work NEW_FOLDER --enrol-window`.
Open the local setup address and enter the code shown in the console. Keep the code private.
Distribute each password only to its named participant. The audited project includes R17 for
revocation and reinstatement. A restored user must sign in again. Reopen the same local folder
without the fresh and enrolment options. R13 can precheck the original Audit JSON download or
its two separate files against the approved grounds. This check creates no decisions or imports.

To open the procurement findings on a fresh baseline, add `--receive-cases`. Enter the
approved ZIP digest. R15 selects the original Contracts download. R05 and R17 approve
and apply assignments before review. R13 downloads the checked return for procurement.

For a new audited project add `--receive-audit`. At setup enter the SHA-256 from the authorized
handoff. R13 signs in at the second local address and chooses the original combined Audit download.
Only the reviewed matching supply and owner records can be reused. The original file, digest and
receipt stay in the new workspace. Reopening checks that receipt and never replaces the release.

Для нового учебного проекта используйте команду выше. Откройте местный адрес настройки и введите
код из окна запуска. Передайте каждому участнику только его пароль. В проверенной поставке R17
отзывает и восстанавливает доступ. После восстановления нужен новый вход. Для продолжения укажите
ту же рабочую папку без параметров первого запуска. R13 может проверить файл выгрузки Audit или
два отдельных файла по исходной поставке. Проверка ничего не импортирует и не создаёт решений.

Для замечаний закупок добавьте к запуску нового исходного проекта `--receive-cases`
и укажите согласованную сумму архива. R15 выбирает исходный ZIP из Contracts.
R05 согласует права, R17 применяет их. После проверки R13 сохраняет комплект для закупок.

Чтобы принять новую выдачу, добавьте `--receive-audit` и укажите при настройке SHA-256
из согласованной передачи. R13 входит по второму адресу и выбирает исходную выгрузку Audit.
Основания поставки и решения владельца должны совпасть. В новой рабочей папке сохраняются
исходный файл, контрольная сумма и квитанция. При повторном открытии проверяется та же выдача.

Extract this archive into an empty local directory. With Python installed, run this command from that directory.

    python -B -m handover.server_local serve --data-dir ./local-state --principal reviewer

The first output line gives the bound loopback origin and the relative form and
decision paths. Press Ctrl+C to stop. Omit the principal to start anonymously.
The operator pins a synthetic identity for this process. The listener is
restricted to IPv4 loopback. Use only the included synthetic data.

The system chooses an available port by default. For two servers use separate
data directories, account files and ports. If a port is busy, choose another
before starting. Stop both servers before copying their data for backup.

Keep the extracted program and the saved records separate. Other programs on
this computer can reach the local service. To practise with a named reviewer,
create a training account and enter a new password at the prompt.

    python -B -m handover.server_local auth-add --auth-db ./auth.sqlite --username reviewer --role reviewer
    python -B -m handover.server_local serve --data-dir ./local-state --auth-db ./auth.sqlite

Open the sign-in address shown at startup. Recording a review does not mean that
the customer accepted the handover set. This exercise is for sample data only.

In the collaboration area, open Document links to review the tags of this revision.
Import a register from the same project or link a file. Changes are saved on the
local server. If another reviewer saves first, reopen the page and check their work.
Open PDF tag check to load your Standard workbook or CSV ZIP and save a draft for Audit.
PDF text is checked locally. Inspect image-only pages manually.

After an interruption, sign in with the same account and check the attachment
list or import history. Files with the same name under one decision are numbered.
The list shows which files have identical contents. An older program that sends
no request number gets the existing attachment back if the decision, name and
contents match. The same rule applies to a repeated import of the same data.
If several earlier records match, check the saved copies before continuing.
To add a separate copy, send a new request number. Check the progress of a
calculation before restarting it. A calculation without a number runs again.

To keep the last 500 refusal references on this computer, add `--support-journal`
at startup. This optional history contains a number, time, version, step and
reason. Check the preview before saving a text file. Nothing is sent.
To look up an entry after restart, replace NUMBER with the reference in the note.

    python -B -m handover.server_local support --data-dir ./local-state NUMBER

The reference identifies a failed attempt. Check decisions in the delivery log.

## Учебная проверка на этом компьютере

Распакуйте архив в пустую папку. Из этой папки выполните первую команду выше.
Откройте указанный при запуске адрес формы в браузере. Для остановки нажмите Ctrl+C.
Для работы с паролем создайте учебную учётную запись второй командой, введите новый
пароль по запросу и запустите программу третьей командой. Используйте только примеры.
Свободный порт выбирается автоматически. Для двух серверов используйте разные
папки данных, файлы учётных записей и порты. Если порт занят, выберите другой.
Перед резервным копированием данных остановите оба сервера.
Другие программы на компьютере могут обращаться к этому локальному сервису.
Проверка инженером и решение заказчика о приёмке записываются отдельно.

В разделе совместной работы откройте «Связи с документами» для тегов этой редакции.
Загрузите реестр того же проекта или свяжите файл с тегом. Изменения сохраняются на сервере.
Если другой участник внесёт изменения первым, откройте страницу заново и проверьте их.
В разделе «Теги в PDF» загрузите книгу Standard или ZIP с таблицами CSV и сохраните
черновик для Audit. Поиск локальный. Страницы без текста проверьте вручную.

После обрыва войдите под прежней учётной записью и проверьте вложения или
историю импорта. Файлы с одинаковым именем у одного решения пронумерованы.
В списке отмечены точные копии. Если старая программа не передала номер
запроса, сервер вернёт прежнее вложение при совпадении решения, названия и
содержимого. Это правило действует и при повторном импорте тех же данных.
Если найдено несколько прежних записей, сначала проверьте сохранённые копии.
Для добавления отдельной копии передайте новый номер запроса. Перед повторным
запуском расчёта проверьте его состояние. Без номера расчёт запускается заново.

Чтобы хранить на этом компьютере номера последних 500 отказов, добавьте при
запуске `--support-journal`. Журнал содержит номер обращения, время, версию,
действие и причину. Перед сохранением файла проверьте текст. Отправки нет.
После перезапуска вместо НОМЕР укажите номер обращения из файла.

    python -B -m handover.server_local support --lang ru --data-dir ./local-state НОМЕР

Номер относится к неудачной попытке. Решение проверяйте в журнале выдачи.
"""


PUBLIC_REQUIREMENTS = """
## System requirements

Use Python 3.10 or later. The local form, decision history, attachments and jobs
work with the standard library. The examples folder contains the requirements,
observations, model and transfer data. Keep the folder beside the program.

Registered transfers, inspection and delivery require a separately authorized
installation of edwall-contracts 0.1.4 in the same Python environment. Use only
the package provided by your administrator. No package is downloaded at startup.

## Системные требования

Используйте Python 3.10 или новее. Для формы проверки, истории решений,
вложений и заданий достаточно стандартной библиотеки. В папке examples
находятся требования, наблюдения, модель и данные для передачи. Оставьте
папку рядом с программой.

Для зарегистрированных передач, ведомости проверки и выдачи установите
edwall-contracts 0.1.4 в том же окружении Python. Получите пакет у администратора.
Программа не загружает его при запуске.
"""


def add_private_runtime(files, local_runtime):
    source = CT3_ARCHIVE if local_runtime is None else local_runtime
    pin = CT3_SHA256 if local_runtime is None else LOCAL_RUNTIME_SHA256
    raw = source.read_bytes()
    if sha256(raw).hexdigest() != pin:
        raise ValueError("CT-3 source archive digest mismatch.")
    with ZipFile(BytesIO(raw)) as archive:
        for name in archive.namelist():
            if not name.endswith("/") and name.startswith(("src/edwall_contracts/", "src/tectum/")):
                files[name.removeprefix("src/")] = archive.read(name)
    return {"CT-3": {"version": "0.1.0" if local_runtime is None else "local-inspection",
                     "sourceArchiveSha256": pin}}


def build(output, *, local_runtime=None, external_contracts=False):
    if external_contracts and local_runtime is not None:
        raise ValueError("The public ZIP cannot include a private runtime.")
    files = {"handover/" + name: (ROOT / "src/handover" / name).read_bytes() for name in SOURCES}
    for flow, label in INPUT_NAMES.items():
        original = "fixtures/ho-1-pre/" + flow.lower() + ".json"
        files["examples/" + label if external_contracts else original] = (ROOT / original).read_bytes()
    packets = "fixtures/ct3-server/packets.json"
    scenario = "examples/" + TRANSFER_NAME if external_contracts else packets
    files[scenario] = (ROOT / packets).read_bytes()
    bundled = {} if external_contracts else add_private_runtime(files, local_runtime)
    if external_contracts or local_runtime is not None:
        for name in ("inspection.py", "inspection_view.py"):
            files["handover/" + name] = (ROOT / "src/handover" / name).read_bytes()
    if external_contracts:
        for name in ("LICENSE", "NOTICE"):
            files[name] = (ROOT / name).read_bytes().replace(b"\r\n", b"\n")
    intake_guide = (ROOT / "docs/SCOPED-INTAKE.md").read_text(encoding="utf-8")
    files["README.md"] = (USAGE + (PUBLIC_REQUIREMENTS if external_contracts else "")
                          + "\n" + intake_guide).encode("utf-8")
    manifest = {
        "moduleId": "handover", "edition": "Server", "version": VERSION,
        "status": "synthetic-local-rehearsal", "registeredReceiver": False,
        "dependencies": {"python": ">=3.10", "testedPython": "3.14.7", "externalPackages": [],
                         "bundled": bundled,
                         "storage": "SQLite via Python standard library"},
        "launch": ["python", "-B", "-m", "handover.server_local", "serve",
                   "--data-dir", "./local-state"], "bind": HOST,
        "permissions": {"identitySource": "pinned training principal; training-only identities-file (X-EW05-Principal); or --auth-db PBKDF2 users with HttpOnly session cookies and capability ACL re-read per request",
                        "authModes": ["pinned-training", "identities-file-training", "auth-db-session"],
                        "default": "anonymous", "roles": {
                            role: sorted(permissions) for role, permissions in PERMISSIONS.items()
                        }},
        "operations": [
            {"name": "history", "method": "GET", "path": "startup.decisions"},
            {"name": "decision", "method": "POST", "path": "startup.decisions"},
            {"name": "decision-form", "method": "GET/POST", "path": "startup.form"},
            {"name": "validate-rehearsal-inputs", "command": "validate-inputs",
             "path": "CLI", "inputFormat": "handover-rehearsal/1"},
            {"name": "collaboration-workspace", "method": "GET", "path": "/collab"},
            {"name": "documents", "method": "GET", "path": "/collab/documents"},
            {"name": "document-links", "method": "GET/POST", "path": "/collab/documents/state"},
            {"name": "attachments", "method": "GET/POST", "path": "/collab/attachments"},
            {"name": "background-jobs", "method": "GET/POST", "path": "/collab/jobs"},
            {"name": "withdraw", "method": "POST", "path": "/collab/withdraw", "capability": "withdraw"},
            {"name": "login", "method": "GET/POST", "path": "/login"},
            {"name": "logout", "method": "POST", "path": "/logout"},
            {"name": "auth-add", "command": "auth-add", "path": "CLI"},
        ],
        "receive": {"available": False, "productionFormats": [], "reason":
                    "Production publications and an approved receive profile are pending."},
        "registeredSyntheticReceive": {
            "enabledByDefault": False, "flag": "--receive-policy", "requires": "--auth-db",
            "policySchema": "handover-local-receive/1", "descriptor": "startup.registeredReceive",
            "paths": ["/receive", "/receive/status", "/receive/preview", "/receive/activate"],
        },
        "registeredSyntheticDelivery": {
            "enabledByDefault": False, "flag": "--delivery-plan",
            "requires": ["--receive-policy", "--auth-db"], "planSchema": "handover-local-delivery/1",
            "revisionPlanSchema": "handover-local-delivery/2",
            "paths": ["/delivery", "/delivery/customer", "/delivery/issue", "/delivery/package", "/delivery/response",
                      "/delivery/event", "/delivery/original", "/delivery/dispatch"],
        },
        "ct3Rehearsal": {
            "mode": "bundled-synthetic-only", "enabledByDefault": False, "flag": "--ct3-rehearsal",
            "identitySource": "operator-pinned synthetic principal at process startup",
            "roles": {role: sorted(permissions) for role, permissions in TRANSFER_PERMISSIONS.items()},
            "accountCapabilities": {action: "rehearsal-" + action for action in TRANSFER_ROUTES.values()},
            "storage": "ct3-rehearsal.sqlite", "fixture": scenario, "candidateRevisions": ["R1", "R2"],
            "operations": {
                action: {"method": "POST", "path": path, "fields": ["revision", "transferId", *{
                    "stage": ["requestId"],
                    "activate": ["expectedGeneration", "requestId", "idempotencyKey"],
                }.get(action, [])]}
                for path, action in TRANSFER_ROUTES.items()
            },
        },
        "files": {name: {"bytes": len(data), "sha256": sha256(data).hexdigest()}
                  for name, data in sorted(files.items())},
    }
    if external_contracts or local_runtime is not None:
        manifest["registeredSyntheticReceive"]["inspectionPolicy"] = "handover-local-receive/2"
    if external_contracts:
        manifest["dependencies"]["optionalPackages"] = ["edwall-contracts==0.1.4"]
    else:
        manifest["distribution"] = "private-local-only"
    files["MODULE.json"] = (json.dumps(manifest, indent=2) + "\n").encode("utf-8")
    output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
        for name, data in sorted(files.items()):
            archive.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        default=ROOT / ".local/server-bundle" / VERSION / "Handover-Server.zip")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--external-contracts", action="store_true",
                      help="Build the public archive without private dependencies (default)")
    mode.add_argument("--local-runtime", type=Path, help="Pinned private runtime for local inspection exercises")
    mode.add_argument("--private-rehearsal", action="store_true", help="Use the original pinned local exercise")
    args = parser.parse_args()
    output = args.output
    public = args.local_runtime is None and not args.private_rehearsal
    build(output, local_runtime=args.local_runtime, external_contracts=public)
    print(output.resolve())


if __name__ == "__main__":
    main()
