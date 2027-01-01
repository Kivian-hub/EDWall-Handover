# Scoped intake / Именной приём

## English

Use a separate local database for each project. The classic training workspace includes a project-wide reader. Use scoped accounts for limited recipients. From an extracted Server directory, create an account per person and function, entering each password at the prompt. Repeat the first command for each account in the local catalogue.

```powershell
python -B -m handover.server_local auth-add --auth-db .\work\users.sqlite --username officer --role scoped
python -B -m handover.server_local serve --data-dir .\work\state --auth-db .\work\users.sqlite --access-catalog .\work\access.json
```

Use the printed loopback origin and open `/login`. The role is assigned by the local administrator. A browser, a shared file or a Hub request cannot grant it. The server checks each requested action again. Use separate people to approve access (R05), apply it (R17), verify a submission (R03) and authorize intake (R05). Revoking an assignment ends existing sessions for that account. A reviewed selection needs a new revision after a reviewer's assignment is withdrawn. Never reuse a grant ID with changed content.

The local UTF-8 JSON catalogue has format `handover.intake/1`. Store it outside shared downloads. The fields are as follows.

| Field | Meaning |
| --- | --- |
| project | Exact local project code |
| accounts | Login to role map, R01 through R17 |
| people | Login to stable person ID map covering all accounts. Supply it when a person has multiple roles. If omitted, each login represents one person. |
| records | Object keyed by local record ID. Each entry has scope, fields and author. A customer submission also needs recipient, presented and a non-empty issued field. |
| grants | Assignment ID to account, role, record, scope, fields and actions. Scope must equal the selected record. |

The scope has ten exact strings named `project`, `organization`, `contract`, `discipline`, `module`, `package`, `revision`, `status`, `object_type` and `object_id`. Use addressed excerpts only for attachments. Limit history to the named recipient, with linked record IDs in `historyRecords`. Pending grants start at generation 0. Approval keeps the generation, application and revocation each increment it. Only the permitted fields of the current selection are exported. Empty selections have no rate. A saved copy cannot be recalled by the server.

Run registered CT-3 receipt in a separate instance with its own database and exact project policy. This requires the matching local Contracts runtime. The default clock in both named modes is current UTC. Use `--at` only for an explicit rehearsal. Preserve the original manifest and member bytes. Register E04, E16 with E11 and E17 with the original parents. The result of `/receive` records technical staging only. The receiver checks original evidence, IFC and PDF hashes, the complete external binding and local approval separately. Use `bound_model.selection_for` to derive the local selection, pin its `scoped.fingerprint` in the reviewed record's `attachmentSha256` and call `reviewed_passport` with trusted receipts and a current timestamp. Keep the approved local binding independent of sender IDs. The single-position review does not authorize full delivery. Missing applicable relations or unreviewed critical issues keep full export blocked.

In Portable use **Open passport, Audit review or case** with an unmodified compact UTF-8 preview. The application displays the evidence and decision history without importing an approval into a different case. A file checksum detects changes only when compared to an independently trusted digest. Portable cannot enforce identity, grant access or withdraw local files.

## Русский

Для ограниченной выдачи создайте отдельную базу на каждый проект. В старом учебном режиме читателю доступен весь проект. Приведённые выше команды выполняются из распакованного Server. Создайте именные учётные записи с ролью `scoped`. Пароль вводите по запросу. В каталоге `access.json` закрепите проект, получателей, записи и назначения. Если один сотрудник работает под разными именами, укажите для всех его учётных записей одинаковый ключ в `people`. Для переписки укажите получателя и все связанные записи в `historyRecords`. Используйте только разрешённые фрагменты вложений.

Откройте выведенный локальный адрес и страницу `/login`. Руководитель R05 согласует назначение с номером поколения 0, администратор R17 применяет его. Применение и отзыв повышают номер поколения на единицу. Отзыв закрывает сеансы получателя. Проверку редакции выполняет R03, разрешение на приём даёт другой сотрудник R05. После отзыва прав проверяющего нужна новая редакция решения. Не меняйте состав записи под старым идентификатором назначения.

Для приёма CT-3 используйте отдельный экземпляр с исходными байтами E04, E11, E16 и E17. Храните привязку проекта и квитанции отдельно. Время для именного приёма по умолчанию берётся из текущих часов UTC. Получение квитанции не означает разрешения выдачи. Геометрическое совпадение само по себе не подтверждает техническую приёмку. Не передавайте полную выборку при неизвестном объёме обязательных связей и критических замечаний.

В Portable нажмите **Открыть паспорт, заключение Audit или дело**. Выберите исходный файл паспорта без переформатирования JSON. Разверните строку свойства для сверки страницы и редакции, затем историю для проверки решений. Для повторного просмотра откройте тот же файл. Проверьте контрольную сумму по доверенной описи. Локальный просмотр не удостоверяет личность. Отозвать уже сохранённый файл через Server невозможно.

## Rechecking a release / Повторная проверка

For a reissue based on an unchanged submission, call `handover.bound_audit.source_history_pin(calendar, tags, previous_evidence, calendar_sha256=..., tags_sha256=..., previous_sha256=..., position=position)` with original bytes and independently approved hashes. Use the accepted calendar row, its Tags.csv and the previously reviewed Audit attachment. Store the result in the local `position["sourceHistory"]` before approving the selection. Pass the same three byte strings and three independently approved hashes in `audit["source_proof"]` using the six named helper arguments except `position`. `receive_position(**x)` rebuilds and compares the pin at each call. Never populate the proof from the inbound package. Keep E11 and E16 on the new revision. The six original events stay on the DS revision. The selection is specific to one project, submission, prior issue and set of events. For changed source data, require a fresh review. This operation grants no delivery rights.

При повторной проверке неизменного дела возьмите строку принятой поставки в календаре, соответствующий Tags.csv и ранее проверенное приложение Audit. Сверьте все три файла по независимой описи. Сохраните результат `source_history_pin` в локальной записи позиции до согласования. Передайте три исходных файла в байтах и три независимо сверенные суммы в `audit["source_proof"]` с именами аргументов функции без `position`. Получатель повторяет проверку при каждом вызове. Не переносите привязку из входящего пакета. Номер выпуска E11 и E16 меняется отдельно от номера дела. У шести исходных событий сохраняется редакция дела. При изменении источника потребуется новая проверка. Разрешение на выдачу оформляется отдельно.
