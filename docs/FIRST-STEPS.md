# EDWall Handover · Первый запуск / First steps

[Русский](#ru) · [English](#en) · [Все версии / All downloads](DOWNLOADS.md) · [Windows & Portable v2027.01.02.2](https://github.com/Kivian-hub/EDWall-Handover/releases/tag/v2027.01.02.2)

<a id="ru"></a>

## Проверьте паспорт перед выдачей

Откройте принятые данные из Audit и подтверждающие документы. На примере двигателя M-007 выясните, какие сведения мешают передать паспорт заказчику.

### Первая задача в Portable

1. Скачайте [архив Portable](https://github.com/Kivian-hub/EDWall-Handover/releases/download/v2027.01.02.2/EDWall-Handover-Portable.zip).
2. В Проводнике нажмите **Извлечь все**.
3. Выберите новую папку с правом записи.
4. Откройте `Handover.html` в Microsoft Edge.
5. Выберите русский язык.
6. Выберите срез за 1 февраля 2026 года.
7. Нажмите **M-007**.
8. Сверьте идентификатор и мощность в паспорте справа.
9. Нажмите **Экспорт вида**.
10. Выберите январский срез.
11. Снова выберите **M-007**.
12. Сравните идентификатор оборудования и мощность.
13. Нажмите **Импорт вида**.
14. Выберите сохранённый файл `handover-view-state.json`. Проверьте возврат к февралю.

На 1 февраля 2026 года для M-007 указан EQ-031, R01, 110 кВт. Основание — решение D-031 и свидетельство EV-031. В январском срезе на этой позиции был EQ-007, R02, 90 кВт.

![На 1 февраля 2026 года для M-007 указан EQ-031, R01, 110 кВт. Основание — решение D-031 и свидетельство EV-031. В январском срезе на этой позиции был EQ-007, R02, 90 кВт.](images/windows-practice-ru.png)

Для собственного дела нажмите **Открыть заключение Audit или дело**. Выберите согласованный файл. Перед закрытием нажмите **Скачать дело**. Откройте его той же командой и сверьте редакцию. В деле есть история и вложения всех получателей. Передайте только разрешённый комплект. Квитанция подтверждает доставку, решение заказчика оформляется отдельно.

### [Windows x64](https://github.com/Kivian-hub/EDWall-Handover/releases/download/v2027.01.02.2/EDWall-Handover-Server.zip)

1. Распакуйте весь архив сервера в папку с правом записи.
2. Откройте `EDWall-Handover/Start.cmd`.
3. Оставьте окно запуска открытым. Откроется учебный проект для просмотра.
4. После работы нажмите **Ctrl+C** в окне запуска. Сохраните папку `%LOCALAPPDATA%\EDWall\Handover\Training`.

### [Все пять приложений](https://github.com/Kivian-hub/EDWall-Hub/releases/download/v2027.01.02.2/EDWall-Portable.zip)

1. Распакуйте EDWall-Portable.zip в отдельную папку.
2. Откройте EDWall.html рядом с папкой Apps.
3. Нажмите **Подключить папку Apps**.
4. В окне выбора укажите соседнюю папку Apps. Проверьте, что найдены четыре приложения.
5. Откройте нужное приложение из Hub. Если доступна только **Проверить копию папки**, повторите проверку после каждого изменения.

Audit.html и Standard.html в корне открывают примеры. Не переименовывайте папки в Apps. У Audit имя папки rc8 сохранено для переходов из 3D. Само приложение в этом комплекте имеет версию rc10.

### Если что-то пошло не так

Если виден текст страницы, выберите **Открыть с помощью → Microsoft Edge**. Если файл не найден, распакуйте весь архив заново. Проверьте **Загрузки** через **Ctrl+J**. При отказе в доступе сообщите администратору проект и редакцию. Пароль или ключ не пересылайте.

### Совместная проверка и обновление

Portable работает без сети после скачивания. Для именного решения нужен доступ к серверу организации. Передайте разрешённый файл через согласованный канал. Получатель входит под своим именем, сверяет проект и редакцию, возвращает квитанцию и отдельное решение. Сохраните их вместе с исходной редакцией. Отзыв серверных прав не удаляет скачанные копии.

Перед обновлением закройте приложение. Скопируйте рабочие данные отдельно. Распакуйте новую версию в другую папку. Откройте копию и сверьте знакомый тег, редакцию и вложение. Сохраните прежнюю версию для возврата. Чтобы удалить Portable, удалите только папку программы после проверки копии.

[Администратору](SERVER.md) · [Разработчику](../CONTRIBUTING.md)

<a id="en"></a>

## Check an equipment passport

Use accepted Audit records and supporting documents to check whether a passport is ready for the owner. Start with motor M-007.

### First task in Portable

1. Download the [Portable ZIP](https://github.com/Kivian-hub/EDWall-Handover/releases/download/v2027.01.02.2/EDWall-Handover-Portable.zip).
2. In File Explorer, choose **Extract All**.
3. Choose a new writable folder.
4. Open `Handover.html` in Microsoft Edge.
5. Select the snapshot for 1 February 2026.
6. Select **M-007**.
7. Check the equipment ID and power in the passport on the right.
8. Select **Export view**.
9. Choose the January snapshot.
10. Select **M-007** again.
11. Compare the equipment ID and power.
12. Select **Import view**.
13. Choose the saved `handover-view-state.json` file. Check that February is restored.

On 1 February 2026 position M-007 holds EQ-031, R01, 110 kW. Check decision D-031 and evidence EV-031. In the January snapshot the same position held EQ-007, R02, 90 kW.

![On 1 February 2026 position M-007 holds EQ-031, R01, 110 kW. Check decision D-031 and evidence EV-031. In the January snapshot the same position held EQ-007, R02, 90 kW.](images/windows-practice-en.png)

For your own case, open the approved Audit review. Use **Download case** before closing. Reopen the case and verify its revision. The full case includes history and attachments for every recipient. Send only the permitted package. A receipt confirms delivery. The owner records the decision separately.

### [Windows x64](https://github.com/Kivian-hub/EDWall-Handover/releases/download/v2027.01.02.2/EDWall-Handover-Server.zip)

1. Extract the server ZIP to a writable folder.
2. Open `EDWall-Handover/Start.cmd`.
3. Leave the launch window open. A read-only training workspace should open.
4. When finished, press **Ctrl+C** in that window. Keep the `%LOCALAPPDATA%\EDWall\Handover\Training` folder.

### [All five applications](https://github.com/Kivian-hub/EDWall-Hub/releases/download/v2027.01.02.2/EDWall-Portable.zip)

1. Extract EDWall-Portable.zip to a separate folder.
2. Open EDWall.html beside Apps.
3. Select **Connect Apps folder**.
4. Choose the adjacent Apps folder. Check that all four applications appear.
5. Open an application from Hub. If only **Check a folder copy** is available, repeat the check after any changes.

Audit.html and Standard.html at the top level are examples. Keep the Apps folder names intact. The rc8 folder name preserves the link from 3D. The bundled Audit application is rc10.

### Troubleshooting

If the file opens as text, choose **Open with → Microsoft Edge**. For missing files extract the full ZIP again. Check **Downloads** with **Ctrl+J**. If access is denied, tell your administrator the project and revision. Keep passwords and keys private.

### Review and updates

Portable works offline after download. Named decisions require access to your organization’s server. Use the approved channel to send the permitted file. The recipient signs in, checks the project and revision, and returns a receipt and a separate decision. Keep both with the source revision. Revoking server access cannot recall downloaded copies.

Close the app before updating. Back up working data separately. Extract the new version to a different folder. Open a copy and check a known tag, revision and attachment. Keep the original version for recovery. To uninstall Portable, remove only the program folder after checking the backup.

[Administration](SERVER.md) · [Development](../CONTRIBUTING.md)

---

## Linux · v2027.01.02.1

**v2027.01.02.1 · Linux PC · Edge or Chrome · Training data only**

1. In the extracted Server folder run `python -B -m handover.server_local serve --data-dir ./training --principal reader` with Python 3.10+. Append the printed form path to the origin. This sample is read-only. Use a configured project for named assignments.
2. Check the Audit release, revision, decision identifiers, required properties, documents and geometry. Use the original supply ZIP from Hub. Return discrepancies and recheck the new revision.
3. Keep the package and history. Confirm receipt with the recipient and record the customer decision separately. This exercise does not contact a real customer.

Keep original files and work in a new folder. Before installing, compare each download with SHA256SUMS.txt from the same release. If your administrator has already started the server, open the supplied address in your browser. Use your own account. The exchange checks are included.

## Первые шаги

**v2027.01.02.1 · ПК с Linux · Edge или Chrome · Учебные данные**

1. Для локальной тренировки распакуйте серверный архив. В его корне выполните `python -B -m handover.server_local serve --data-dir ./training --principal reader` с Python 3.10 или новее. Откройте адрес из поля `origin` с путём из `form`. Режим reader даёт просмотр учебного примера. Для именных заданий нужен проект с настроенными учётными записями.
2. Откройте принятую выдачу Audit. Сверьте проект, редакцию, идентификаторы решений, обязательные свойства, документы и требуемую геометрию. Для поставок используйте исходный ZIP из Hub.
3. Если чего-то не хватает, верните замечание ответственному. После исправления проверьте новую редакцию. Убедитесь, что выпуск с нерешёнными вопросами заблокирован.
4. Сохраните готовый пакет и историю. Сверьте квитанцию с получателем. Решение заказчика о приёмке фиксируется отдельно. В учебном контуре отправки реальному заказчику нет.

Сохраните оригиналы, работайте в новой папке. Если сервер уже развёрнут, откройте адрес от администратора и используйте свою учётную запись. Проверки обмена встроены. При самостоятельной установке скачайте файлы одного выпуска и проверьте их командой `sha256sum -c SHA256SUMS.txt`. Для полной проверки в каталоге должны быть все файлы из описи.

## Spatial Studio

Check a package before importing it and review any missing or rejected items. Compare the contents and receipt after import. The customer records a separate decision. On the acceptance page, changing the language keeps the draft for the same package without submitting it.

До загрузки проверьте комплект и разберите пропуски и отказы. После загрузки сверьте состав и квитанцию. Заказчик принимает отдельное решение. При смене языка на странице приёмки черновик для того же комплекта остаётся в окне до отправки.

## Releases · Выпуски

[Standard](https://github.com/Kivian-hub/EDWall-Standard/releases/tag/v2027.01.02.1) · [Audit](https://github.com/Kivian-hub/EDWall-Audit/releases/tag/v2027.01.02.1) · [3D](https://github.com/Kivian-hub/EDWall-3D/releases/tag/v2027.01.02.1) · [Handover](https://github.com/Kivian-hub/EDWall-Handover/releases/tag/v2027.01.02.1) · [Hub](https://github.com/Kivian-hub/EDWall-Hub/releases/tag/v2027.01.02.1)
