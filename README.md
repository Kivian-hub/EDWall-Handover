# EDWall Handover

**This is an early alpha version of the product, tested on synthetic data.**

[Portable](https://github.com/Kivian-hub/EDWall-Handover/releases/latest/download/EDWall-Handover-Portable.zip) · [Server](https://github.com/Kivian-hub/EDWall-Handover/releases/latest/download/EDWall-Handover-Server.zip) · [IT review](SECURITY.md) · [Русский](#русский)

Open an equipment passport to see which values have supporting documents and which links to the model still need confirmation. Handover keeps the record of what went to the customer alongside the customer's reply.

## Quickstart

1. Extract the [Portable Suite](https://github.com/Kivian-hub/EDWall-Hub/releases/latest/download/EDWall-Portable.zip) and open `EDWall.html` in Chrome or Edge. For a standalone review, open `Handover.html` from the smaller Handover ZIP.
2. Calculate the reconciliation in Audit and choose **Send to Handover**. If the browser blocks the new window, save the packet in Audit and select **Open Audit packet** in Handover.
3. Search for a tag with **Ctrl+K** or **Command+K**. Select the row to read its passport. Keep both tabs open to exchange comments.
4. Save the packet and discussion before closing the tabs. To continue later, open the packet first and then its history.

![Equipment register with the selected passport](docs/images/handover-light.png)

The Portable register shows 100 rows per page. Selecting another row updates the passport without reloading the register. Use **View** to export, import or restore a view.

In **Issuance readiness**, select a group and follow a tag to its exact object revision. The January training snapshot has an open finding with an expired exception. A conditional decision does not resolve it. **Download printable summary** includes all five groups for the training snapshot, even when a search hides a row. Imported Audit data stays separate. To print only one equipment record, use **Print passport**. For page numbers and revision headings, use A4 in a current Edge or Chrome and turn off the browser’s own headers and footers.

If a report, view or discussion fails to open, choose **Review details for support**. Check the text before saving it. The file contains an operation number, time, version, step and reason. Nothing is sent automatically.

## Issuing a delivery

Extract the Server ZIP and follow the enclosed README. The local review form, decisions, attachments and job history use Python 3.10 or later with its standard library. Registered transfers, deliveries and inspection require a separately authorized installation of edwall-contracts 0.1.4. Portable works without Python.

A receipt tells you the packet arrived. Review comments stay with that packet. In the Server exercise, compare approved engineering data and verified model links with the delivery requirements. Record the customer’s decision separately. The delivery profile is a draft. The application cannot send a package to a real customer.

When the training server has registered the requirements and model for your project, the **Inspection summary** shows the required document type, permitted values and whether a discrepancy blocks issue. Match the tag, revision and source record to the original document. Check its authenticity separately. Reopen the summary after any change to the requirements, documents or model. If the document type or its importance differs, check the requirements revision with the recipient before proceeding.

In the local Server exercise, open **Delivery log** to record dispatch or withdraw an issue.
Each named recipient can mark the set as viewed, confirm receipt, review individual documents
and record a separate decision. A replacement edition keeps eligible document approvals.
Review changed documents again. Use **Issue history** to download an available earlier edition.
Each download includes a printable list of objects, the revision, the recipient and checksums for the original set and its attachments. The original exchange archive is preserved separately.

To keep the last 500 refusal references on this computer, add `--support-journal`
at startup. This optional history contains a number, time, version, step and
reason. Check the preview before saving a text file. Nothing is sent.
To look up an entry after restart, replace NUMBER with the reference in the note.

    python -B -m handover.server_local support --data-dir ./local-state NUMBER

The reference identifies a failed attempt. Check decisions in the delivery log.

[Review by file](docs/AUDIT-PORTABLE.md) · [Readiness report](docs/images/handover-readiness.png)

<details>
<summary>More views</summary>

![Compact register](docs/images/handover-dark.png)

![Search for equipment by tag](docs/images/handover-search.png)

[Server decision form](docs/images/handover-decision.png) · [Collaboration workspace](docs/images/handover-workspace.png)

[Russian interface](docs/images/handover-ru.png) · [Phone layout](docs/images/handover-mobile.png)

</details>

## Русский

**Ранняя альфа-версия продукта, протестированная на синтетических данных.**

[Portable](https://github.com/Kivian-hub/EDWall-Handover/releases/latest/download/EDWall-Handover-Portable.zip) · [Server](https://github.com/Kivian-hub/EDWall-Handover/releases/latest/download/EDWall-Handover-Server.zip) · [Проверка ИТ](SECURITY.md)

[Скачать комплект](https://github.com/Kivian-hub/EDWall-Hub/releases/latest/download/EDWall-Portable.zip) или [открыть страницу выпуска](https://github.com/Kivian-hub/EDWall-Handover/releases/latest). В распакованном комплекте откройте `EDWall.html`. В Audit выполните сверку и нажмите «Передать в Handover». Найдите тег в реестре и выберите строку, чтобы открыть паспорт.

Оставьте обе вкладки открытыми для обмена замечаниями. Перед выходом сохраните пакет и историю обсуждения. Для продолжения работы откройте их в том же порядке. Квитанция подтверждает получение пакета. В учебном режиме Server решение заказчика регистрируют отдельно. Профиль выдачи пока черновой. Программа не отправляет комплект реальному заказчику.

Распакуйте архив Server и следуйте инструкции README из архива. Для локальной формы проверки, решений, вложений и истории заданий достаточно Python 3.10 или новее со стандартной библиотекой. Для зарегистрированных передач, выдачи комплектов и ведомости проверки установите отдельно полученный пакет edwall-contracts 0.1.4 из разрешённого источника. Для Portable Python не нужен.

Когда на учебном сервере зарегистрированы требования и модель проекта, в «Ведомости проверки» видны требуемый вид документа, допустимые значения и последствия несоответствия для выдачи. Сверьте тег, редакцию и запись с оригиналом документа. Подлинность проверьте отдельно. При изменении требований, документов или модели откройте ведомость заново. Если расходится вид документа или его критичность, перед выдачей сверьте редакцию требований с получателем.

В разделе «Готовность к выдаче» выберите группу и перейдите по тегу к нужной ревизии объекта. В январском срезе есть открытое замечание. Срок исключения истёк, условная приёмка не закрывает замечание. Команда «Скачать ведомость для печати» сохраняет все пять групп учебного среза, включая скрытые поиском записи. Данные из Audit в ведомость не попадают. Для одного объекта выберите «Печать паспорта». Чтобы увидеть номера страниц и ревизию, выберите А4 в актуальном Edge или Chrome и отключите собственные колонтитулы браузера.

Если отчёт, вид или обсуждение не открылись, выберите «Проверить сведения для поддержки». Перед сохранением прочитайте текст. В нём указаны номер операции, время, версия, действие и причина. Автоматической отправки нет.

В учебной версии Server откройте «Журнал выдачи», чтобы отметить отправку или отозвать комплект.
Каждый получатель отдельно отмечает просмотр, подтверждает получение, проверяет документы и
принимает решение по комплекту. При перевыдаче проверьте изменённые документы заново.
В разделе «История выдачи» можно скачать доступную прежнюю редакцию.
В описи для печати указаны объекты, редакция, адресат и контрольные суммы исходного комплекта и приложений. Исходный архив для обмена хранится отдельно.

<a id="verification-scope"></a>

[Changes](CHANGELOG.md) · [Security](SECURITY.md)

Чтобы хранить на этом компьютере номера последних 500 отказов, добавьте при
запуске `--support-journal`. Журнал содержит номер обращения, время, версию,
действие и причину. Перед сохранением файла проверьте текст. Отправки нет.
После перезапуска вместо НОМЕР укажите номер обращения из файла.

    python -B -m handover.server_local support --lang ru --data-dir ./local-state НОМЕР

Номер относится к неудачной попытке. Решение проверяйте в журнале выдачи.

## Retrying an interrupted request

For the local collaboration API, send a distinct `Idempotency-Key` header with
each new attachment, import or calculation. Keep the same account, key and
values when retrying. The server returns the original record on retry and
rejects reuse with changed values.
Use 1 to 128 letters or digits from the English alphabet, dots, colons,
underscores or hyphens. Attachment names can contain up to 120 characters.

After an interruption, sign in with the same account and check the attachment
list or import history. Files with the same name under one decision are numbered.
The list shows which files have identical contents. An older program that sends
no request number gets the existing attachment back if the decision, name and
contents match. The same rule applies to a repeated import of the same data.
If several earlier records match, check the saved copies before continuing.
To add a separate copy, send a new request number. Check the progress of a
calculation before restarting it. A calculation without a number runs again.

Request an HTML response with `Accept: text/html` for a readable confirmation
or refusal. The default program response remains JSON.

## Повтор после обрыва связи

В локальном интерфейсе обмена программ передавайте уникальный номер запроса в
заголовке `Idempotency-Key` при добавлении вложения, импорте или расчёте.
При повторе используйте ту же учётную запись, номер и данные. Сервер вернёт
исходную запись. При изменении данных повтор отклоняется. Допустимы от 1 до 128 латинских букв, цифр,
точек, двоеточий, подчёркиваний и дефисов.
Длина названия вложения ограничена 120 символами.

После обрыва войдите под прежней учётной записью и проверьте вложения или
историю импорта. Файлы с одинаковым именем у одного решения пронумерованы.
В списке отмечены точные копии. Если старая программа не передала номер
запроса, сервер вернёт прежнее вложение при совпадении решения, названия и
содержимого. Это правило действует и при повторном импорте тех же данных.
Если найдено несколько прежних записей, сначала проверьте сохранённые копии.
Для добавления отдельной копии передайте новый номер запроса. Перед повторным
запуском расчёта проверьте его состояние. Без номера расчёт запускается заново.

Чтобы показать пользователю подтверждение или причину отказа, передайте
`Accept: text/html`. По умолчанию ответ программа получает в формате JSON.
