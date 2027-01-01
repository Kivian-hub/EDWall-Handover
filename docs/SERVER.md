# Handover Server

[Back to Handover](../README.md) · [Русский](#русский) · [Scoped intake / Именной приём](SCOPED-INTAKE.md)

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

## Русский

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

[Изменения](../CHANGELOG.md) · [Безопасность](../SECURITY.md)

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
