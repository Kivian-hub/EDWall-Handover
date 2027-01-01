# EPC 1.2 · Desktop review / Проверка на ПК

This isolated Server mode is for a single training submission. Use a fresh working folder with its own local authentication database for each project. Verify the approved SHA-256 of review.json independently. Keep its passport, grounds and referenced evidence alongside it. Never include the database, credentials or session cookies in a copy.

Режим Server рассчитан на одно учебное предъявление. Создайте отдельный рабочий каталог и собственную базу пользователей для каждого проекта. Сверьте SHA-256 файла review.json по независимой описи. Сохраните рядом паспорт, основания и файлы доказательств. База пользователей, пароли и файлы сеансов не входят в выдачу.

## Local start / Запуск на ПК

Run from the extracted Server directory. Replace the example paths and pin. Repeat auth-add for each named assignment from accounts using separate private passwords. Open the printed loopback origin and sign in at /intake.

Выполните из распакованной папки Server. Подставьте свои пути и контрольную сумму. Повторите auth-add для каждого имени из accounts с отдельным паролем. Откройте /intake по выведенному локальному адресу.

~~~powershell
python -B -m handover.server_local auth-add --auth-db D:/Trial/NPS/auth.sqlite --username NPS-R14 --role scoped
python -B -m handover.server_local serve --auth-db D:/Trial/NPS/auth.sqlite --data-dir D:/Trial/NPS/state --epc-review D:/Trial/NPS/source/review.json --epc-sha256 $reviewSha256
~~~

Use the same paths after a restart. A repeated request with the same ID and content returns its prior event. A different scope, a changed request or a revoked assignment blocks the action. Changing the source requires another approved review and separate state.

При перезапуске укажите прежние пути. Повтор с тем же ID и содержимым вернёт сохранённое событие. Чужой состав, изменённый запрос и отзыв прав блокируют действие. Для новых исходных данных нужны новая сверка и отдельное хранилище.

## Sequence / Порядок

| Action | Actor | Purpose · Назначение |
|---|---|---|
| reply → repeat → witness | R19 → R22 → R24 | Defect response, retest and witness · Ответ на дефект, повторная проверка и наблюдение |
| assemble → verify → authorize → register | R13 → R03 → R05 → R23 | Prepare, verify, authorize and register the inventory · Подготовка, сверка, разрешение и регистрация описи |
| accept → issue | R14 → R13 | Accept the selection, then issue the local copy · Приёмка состава и отдельная выдача локальной копии |
| receipt → decision | R14 | Record technical receipt, then decide on the information received · Фиксация получения и отдельное решение по сведениям |
| trial → rejectKey → proposeKey → approveKey → retryKey | R13 → R15 → R03 → R05 → R15 | Separate trial reconciliation · Отдельная пробная сверка идентификаторов |

The local E20, E21 and E30 records have no external effect. Only the specified position is covered. No operating authority, full project delivery, prior batch clearance or merge of disputed asset identifiers follows.

Локальные записи E20, E21 и E30 остаются на ПК. Проверена только выбранная позиция. Не предусмотрены допуск к эксплуатации, выдача всего проекта, снятие запретов прежней партии и объединение спорных кодов оборудования.

## Copy verification / Сверка копии

Compare the ZIP with its recorded SHA-256 before opening index.html. Confirm the project and named recipient as well as each member digest. Use the archive digest from the issue record.

До открытия index.html проверьте архив по SHA-256 из записи выдачи, проекту, получателю и суммам всех файлов.

~~~powershell
python -B -m handover.epc_export D:/Trial/NPS/copy.zip $archiveSha256 NPS NPS-R14
~~~
