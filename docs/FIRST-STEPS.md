# EDWall Handover · First steps

**v2027.01.01.2 · Linux PC · Edge or Chrome · Training data only**

1. In the extracted Server folder run `python -B -m handover.server_local serve --data-dir ./training --principal reader` with Python 3.10+. Append the printed form path to the origin. This sample is read-only. Use a configured project for named assignments.
2. Check the Audit release, revision, decision identifiers, required properties, documents and geometry. Use the original supply ZIP from Hub. Return discrepancies and recheck the new revision.
3. Keep the package and history. Confirm receipt with the recipient and record the customer decision separately. This exercise does not contact a real customer.

Keep original files and work in a new folder. Before installing, compare each download with SHA256SUMS.txt from the same release. If your administrator has already started the server, open the supplied address in your browser. Use your own account. The exchange checks are included.

## Первые шаги

**v2027.01.01.2 · ПК с Linux · Edge или Chrome · Учебные данные**

1. Для локальной тренировки распакуйте серверный архив. В его корне выполните `python -B -m handover.server_local serve --data-dir ./training --principal reader` с Python 3.10 или новее. Откройте адрес из поля `origin` с путём из `form`. Режим reader даёт просмотр учебного примера. Для именных заданий нужен проект с настроенными учётными записями.
2. Откройте принятую выдачу Audit. Сверьте проект, редакцию, идентификаторы решений, обязательные свойства, документы и требуемую геометрию. Для поставок используйте исходный ZIP из Hub.
3. Если чего-то не хватает, верните замечание ответственному. После исправления проверьте новую редакцию. Убедитесь, что выпуск с нерешёнными вопросами заблокирован.
4. Сохраните готовый пакет и историю. Сверьте квитанцию с получателем. Решение заказчика о приёмке фиксируется отдельно. В учебном контуре отправки реальному заказчику нет.

Сохраните оригиналы, работайте в новой папке. Если сервер уже развёрнут, откройте адрес от администратора и используйте свою учётную запись. Проверки обмена встроены. При самостоятельной установке скачайте файлы одного выпуска и проверьте их командой `sha256sum -c SHA256SUMS.txt`. Для полной проверки в каталоге должны быть все файлы из описи.

## Spatial Studio

Choose **Spatial Studio**. Check a package before importing it and review any missing or rejected items. Compare the contents and receipt after import. The customer records a separate decision. On the acceptance page, changing the language keeps the draft for the same package without submitting it.

Выберите **Spatial Studio**. До загрузки проверьте комплект и разберите пропуски и отказы. После загрузки сверьте состав и квитанцию. Заказчик принимает отдельное решение. При смене языка на странице приёмки черновик для того же комплекта остаётся в окне до отправки.

## Releases · Выпуски

[Standard](https://github.com/Kivian-hub/EDWall-Standard/releases/tag/v2027.01.01.2) · [Audit](https://github.com/Kivian-hub/EDWall-Audit/releases/tag/v2027.01.01.2) · [3D](https://github.com/Kivian-hub/EDWall-3D/releases/tag/v2027.01.01.2) · [Handover](https://github.com/Kivian-hub/EDWall-Handover/releases/tag/v2027.01.01.2) · [Hub](https://github.com/Kivian-hub/EDWall-Hub/releases/tag/v2027.01.01.2)
