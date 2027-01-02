# EDWall Handover

### Проверьте паспорт перед выдачей

Откройте принятые данные из Audit и подтверждающие документы. На примере двигателя M-007 выясните, какие сведения мешают передать паспорт заказчику.

**[Скачать для Windows](https://github.com/Kivian-hub/EDWall-Handover/releases/download/v2027.01.02.2/EDWall-Handover-Server.zip) · [Запустить без установки](https://github.com/Kivian-hub/EDWall-Handover/releases/download/v2027.01.02.2/EDWall-Handover-Portable.zip) · [Все пять приложений](https://github.com/Kivian-hub/EDWall-Hub/releases/download/v2027.01.02.2/EDWall-Portable.zip) · [Другие версии](docs/DOWNLOADS.md) · [Первый запуск](docs/FIRST-STEPS.md#ru)**

[![На 1 февраля 2026 года для M-007 указан EQ-031, R01, 110 кВт. Основание — решение D-031 и свидетельство EV-031. В январском срезе на этой позиции был EQ-007, R02, 90 кВт.](docs/images/windows-practice-ru.png)](docs/FIRST-STEPS.md#ru)

На 1 февраля 2026 года для M-007 указан EQ-031, R01, 110 кВт. Основание — решение D-031 и свидетельство EV-031. В январском срезе на этой позиции был EQ-007, R02, 90 кВт.

Для знакомства выберите отдельный Portable. Для работы с коллегами получите адрес сервера и личные права. Учебные данные храните отдельно.

### Check an equipment passport

Use accepted Audit records and supporting documents to check whether a passport is ready for the owner. Start with motor M-007.

**[Download for Windows](https://github.com/Kivian-hub/EDWall-Handover/releases/download/v2027.01.02.2/EDWall-Handover-Server.zip) · [Run without installing](https://github.com/Kivian-hub/EDWall-Handover/releases/download/v2027.01.02.2/EDWall-Handover-Portable.zip) · [All five applications](https://github.com/Kivian-hub/EDWall-Hub/releases/download/v2027.01.02.2/EDWall-Portable.zip) · [Other versions](docs/DOWNLOADS.md) · [First steps](docs/FIRST-STEPS.md#en)**

[![On 1 February 2026 position M-007 holds EQ-031, R01, 110 kW. Check decision D-031 and evidence EV-031. In the January snapshot the same position held EQ-007, R02, 90 kW.](docs/images/windows-practice-en.png)](docs/FIRST-STEPS.md#en)

On 1 February 2026 position M-007 holds EQ-031, R01, 110 kW. Check decision D-031 and evidence EV-031. In the January snapshot the same position held EQ-007, R02, 90 kW.

Choose Portable for practice. Ask the administrator for the server address and individual permissions for team work. Keep practice data separate.

**Инженеру** — [пример](docs/FIRST-STEPS.md#ru) и [файлы всех версий](docs/DOWNLOADS.md). **Администратору** — [настройка доступа](docs/SERVER.md). **Разработчику** — [сборка и проверки](CONTRIBUTING.md). Для запуска не нужны исходники, тесты или файлы автоматизации.

**Engineers** can use the [worked example](docs/FIRST-STEPS.md#en). **Administrators** manage [server access](docs/SERVER.md). **Developers** use [build and test instructions](CONTRIBUTING.md). Source files, tests and automation are optional for engineers.

[Linux v2027.01.02.1](https://github.com/Kivian-hub/EDWall-Handover/releases/tag/v2027.01.02.1)

[Русский](#русский) · [Help](SUPPORT.md) · [Releases](https://github.com/Kivian-hub/EDWall-Handover/releases/latest)

EDWall Handover helps engineering teams prepare equipment records and supporting documents for the owner and the people who will operate the plant. It brings the agreed characteristics, source references and links to model objects together in an equipment passport.

A handover is tied to a specific revision. You can check what was ready at the time, which findings were still open and what the recipient decided. This matters when a supplier sends a correction after a package has already gone out.

**[Download Handover Portable (ZIP)](https://github.com/Kivian-hub/EDWall-Handover/releases/latest/download/EDWall-Handover-Portable.zip)**

**This is an early alpha version of the product, tested on synthetic data.** Try the included example offline in Edge or Chrome. No installer, Python or other EDWall application required.

## Preparing a delivery

- **Check a record.** Find an equipment tag, open its passport and follow the references to the documents behind its characteristics. Print one passport or a summary of the selected register.
- **Find gaps before issuing.** Review outstanding findings and exceptions. A temporary exception can expire, so an item accepted earlier may need attention again.
- **Keep revisions separate.** A snapshot fixes the contents of the register at a point in time. Return to the earlier snapshot to see which evidence supported the decision.
- **Track the response.** Record delivery and the recipient’s decision separately. A receipt tells you the files arrived. Acceptance, rejection and requests for corrections need their own record.

[Audit](https://github.com/Kivian-hub/EDWall-Audit) is where engineers resolve conflicting source values. [3D](https://github.com/Kivian-hub/EDWall-3D) links those records to the equipment in the model. Handover is where the team decides which records and documents belong in the delivery.

## Quickstart

Extract the whole ZIP and open `Handover.html` in Edge or Chrome. The included project opens on the register. Choose a snapshot and select a tag to see its passport. **Issuance readiness** groups the findings that affect the delivery.

![February register with motor M-007 selected and its passport open](docs/images/handover-register-en.png)

[Search by tag](docs/images/handover-search-en.png) · [Expired exception in January](docs/images/handover-readiness-en.png) · [Register on a narrow screen](docs/images/handover-mobile-en.png)

**Download printable summary** covers all five groups in the selected sample snapshot, even if you filtered the register. Imported Audit rows have their own review register and stay out of this summary.

## From reviewed data to a handover set

Select **Open Audit review or case** and choose the JSON review exported after checking your data in Audit. Handover groups the values by equipment tag. Each passport keeps the source file, sheet and cell alongside the value. To practise without Audit, choose **Review this snapshot locally**.

1. Enter your name. Open **Check properties and required files** to set the required properties for an equipment class or specify a document for one tag. You can check units, ranges and allowed values, then download the results as a CSV.
2. Attach evidence and record findings in the passport. Open findings and unmet requirements prevent approval. If a source value is wrong, correct it in Audit and start a new case with the revised review.
3. Select the passports you approved. Under **Prepare a set**, list the recipients, explain why you are issuing this edition and select **Create edition**. Send each recipient their own ZIP.
4. The recipient reads `index.html` and opens `review.json` in Handover to prepare a reply. Under **Delivery log**, record dispatch, choose the recipient and import the reply. You can withdraw an edition or replace it and review the changed documents again.

**Download case** saves the complete history and attachments for all recipients. Keep this file private and reopen it to continue. Portable stores work in the current tab until you save it. Names and requirements are entered manually. The local record carries no digital signature and does not confer formal approval.

<details>
<summary>Watch a passport review, delivery and acceptance (19 seconds)</summary>

![Checking the passport from Audit, resolving a finding and recording acceptance of the passport and its attachment](docs/images/handover-review-en.gif)

</details>

[Passport built from an Audit review](docs/images/handover-audit-en.png) · [Delivery log after acceptance](docs/images/handover-delivery-en.png) · [File formats and limits](docs/AUDIT-PORTABLE.md)

## Documents for each tag

Open **Document links** to work without a case, or open the links in a passport to keep them in the case. You can import the same register from Audit or Hub. Check the project and exact tags before merging. Search by file name or tag, then review the page, revision and evidence. An attachment links the file to its tag. A link alone does not include a copy of the file. Changing links requires a fresh passport review.

Open **PDF tag check** and load your Standard workbook or CSV ZIP. Adding a PDF starts a local check for exact and similar tags. Without rules the check waits for a Standard. Review the proposed classes and export the draft for Audit. Pages without text use offline OCR. Check the highlights. Send missed labels to Audit for manual selection and PDF or Excel review reports. Import only the approved Handover register after the reviewer marks the document as checked. Use **Choose folder** to check subfolders and schedule repeat checks while this tab is open. Save drafts separately before changing cases.

Send only the approved passports you selected to Hub. Review the link history, names, comments and source excerpts before sharing. The recipient ZIP stores the selected links as they stood at issue. [Scope and limits](docs/AUDIT-PORTABLE.md)

## Discuss a calculation with Audit

Choose **Open Audit packet** and select the file saved in [Audit](https://github.com/Kivian-hub/EDWall-Audit). To exchange comments directly, use the [complete suite](https://github.com/Kivian-hub/EDWall-Hub/releases/latest/download/EDWall-Portable.zip) and keep both tabs open. Save the packet and discussion before closing them. Reopen the packet first, then its history. [File exchange guide](docs/AUDIT-PORTABLE.md)

The [Server ZIP](https://github.com/Kivian-hub/EDWall-Handover/releases/download/v2027.01.02.1/EDWall-Handover-Server.zip) includes a README for running a local review with Python 3.10 or later. The Server includes transfer, inspection and delivery checks. A receipt confirms arrival. Record the customer’s decision separately. This training server cannot send a real delivery to a customer.

[Server guide](docs/SERVER.md) · [Checksums](https://github.com/Kivian-hub/EDWall-Handover/releases/latest/download/SHA256SUMS.txt) · [Security](SECURITY.md) · [Contributing](CONTRIBUTING.md) · [License](LICENSE)

OCR reads Cyrillic and Latin together. It outputs Latin tag codes, for example Р-101 becomes P-101. Check the source excerpt and the highlighted area, especially when the designation uses other Cyrillic characters. Selectable PDF text and published Standard rules keep their original spelling.

## Русский

EDWall Handover помогает подготовить данные и документы на оборудование для передачи заказчику и службе эксплуатации. В паспорте каждой единицы оборудования собраны согласованные характеристики, ссылки на подтверждающие документы и объекты 3D-модели.

Каждая выдача относится к определённой редакции проекта. Даже если поставщик позже пришлёт исправления, можно установить, какие сведения вошли в прежний комплект, какие замечания оставались открытыми и что решил получатель.

**[Скачать Handover Portable (ZIP)](https://github.com/Kivian-hub/EDWall-Handover/releases/latest/download/EDWall-Handover-Portable.zip)**

**Ранняя альфа-версия продукта, протестированная на синтетических данных.** Встроенный пример работает без интернета в Edge или Chrome. Устанавливать программы не нужно.

### Подготовка к выдаче

- **Проверка паспорта.** Найдите оборудование по обозначению, откройте его характеристики и проследите, какими документами они подтверждены. Для печати можно выбрать один паспорт или ведомость по реестру.
- **Контроль комплектности.** Перед выдачей просмотрите замечания и исключения. Если срок согласованного исключения истёк, позицию нужно рассмотреть повторно.
- **История редакций.** Срез фиксирует состояние реестра на определённый момент. Открыв его, можно восстановить состав данных, по которым принимали решение.
- **Решение получателя.** Квитанция подтверждает доставку файлов. Принятие комплекта, отказ или запрос на исправление фиксируются отдельно.

В [Audit](https://github.com/Kivian-hub/EDWall-Audit#русский) инженеры устраняют противоречия в исходных данных, в [3D](https://github.com/Kivian-hub/EDWall-3D/blob/main/README.ru.md) сверяют их с объектами модели. В Handover команда определяет, какие сведения и документы можно включить в выдачу.

### Первый запуск

Распакуйте архив, откройте `Handover.html` в Edge или Chrome и выберите **Русский** в списке **Language**. В реестре выберите срез и откройте паспорт по обозначению оборудования. В разделе **Готовность к выдаче** собраны замечания, влияющие на состав комплекта.

![Февральский реестр с выбранным электродвигателем M-007 и его паспортом](docs/images/handover-register-ru.png)

[Поиск по тегу](docs/images/handover-search-ru.png) · [Истёкшее исключение в январском срезе](docs/images/handover-readiness-ru.png) · [Реестр на узком экране](docs/images/handover-mobile-ru.png)

Команда **Скачать ведомость для печати** охватывает все пять групп учебного среза, включая скрытые фильтром записи. У строк из Audit отдельный реестр сверки. В эту ведомость они не входят.

### От проверенных данных до комплекта документов

Нажмите **Открыть заключение Audit или дело** и выберите JSON с результатами проверки в Audit. Handover соберёт характеристики по тегам оборудования. Рядом с каждым значением в паспорте сохранятся имя файла, лист и адрес ячейки. Чтобы освоиться без Audit, выберите **Проверить копию среза**.

1. Укажите своё имя. В разделе **Проверить характеристики и наличие документов** задайте обязательные характеристики для класса оборудования или имя документа для конкретного паспорта. Можно проверить единицы измерения, границы и список допустимых значений. Результаты сохраняются в CSV.
2. Приложите документы и запишите замечания в паспорте. Пока есть открытые замечания или невыполненные требования, согласовать паспорт нельзя. Если ошибка в исходном значении, исправьте её в Audit и откройте новое дело по обновлённому заключению.
3. Выберите согласованные паспорта. В разделе **Подготовка комплекта** перечислите получателей, укажите основание для выдачи и нажмите **Создать редакцию**. Передайте каждому получателю его ZIP.
4. Получатель открывает `index.html` для просмотра и загружает `review.json` в Handover для ответа. В разделе **Журнал выдачи** отметьте отправку, выберите получателя и загрузите ответ. Редакцию можно отозвать либо заменить и повторно проверить изменённые документы.

Перед закрытием вкладки нажмите **Скачать дело**. В этом файле вся история и вложения для всех получателей. Храните его у себя и открывайте для продолжения работы. Имена и требования вводятся вручную. В Portable нет электронной подписи, местные записи не заменяют официальное согласование.

<details>
<summary>Посмотреть проверку паспорта, выдачу и приёмку (19 секунд)</summary>

![Проверка паспорта из Audit, закрытие замечания и запись о приёмке паспорта и приложения](docs/images/handover-review-ru.gif)

</details>

[Паспорт по заключению Audit](docs/images/handover-audit-ru.png) · [Журнал выдачи после приёмки](docs/images/handover-delivery-ru.png) · [Файлы и ограничения](docs/AUDIT-PORTABLE.md#русский)

### Документы по тегам

Для работы без дела откройте «Связи с документами». В паспорте связи сохраняются в деле. Можно загрузить тот же реестр из Audit или Hub. Перед объединением сверьте проект и точные обозначения тегов. По имени файла или тегу найдите документ, проверьте страницу, редакцию и основание. Вложение автоматически связывается с тегом. Сама ссылка копии файла не содержит. После изменения связей проверьте паспорт заново.

В разделе «Теги в PDF» загрузите книгу Standard или ZIP с таблицами CSV. При добавлении PDF автоматически начинается локальный поиск точных и похожих тегов. Если правил ещё нет, проверка дождётся загрузки Standard. Проверьте предложенные классы и сохраните черновик для Audit. На страницах без текста работает локальное распознавание. Сверьте подсветку с оригиналом. Пропуски можно обвести в Audit и выгрузить отчёт в PDF или Excel. После проверки импортируйте реестр подтверждённых связей для Handover. Кнопка «Выбрать папку» позволяет проверить вложенные папки и задать повторные проверки, пока открыта вкладка. Перед сменой дела сохраните черновики отдельно.

В Hub можно передать связи выбранных согласованных паспортов. Перед отправкой проверьте историю связей, имена, комментарии и фрагменты источников. В ZIP для получателя сохраняются связи выбранных тегов на момент выдачи. [Состав и ограничения](docs/AUDIT-PORTABLE.md)

### Передача замечаний в Audit

Нажмите **Открыть пакет Audit** и выберите файл, сохранённый в [Audit](https://github.com/Kivian-hub/EDWall-Audit#русский). Для обмена комментариями между вкладками используйте [комплект приложений](https://github.com/Kivian-hub/EDWall-Hub/releases/latest/download/EDWall-Portable.zip). Перед выходом сохраните пакет и обсуждение. В следующий раз откройте сначала пакет, затем историю.

Для локальной проверки на [сервере](https://github.com/Kivian-hub/EDWall-Handover/releases/download/v2027.01.02.1/EDWall-Handover-Server.zip) нужен Python 3.10 или новее. Начните с README в архиве. Проверка передач, комплектов и выдачи входит в серверную сборку. Квитанция подтверждает получение. Решение заказчика фиксируют отдельно. Отправка реальному заказчику недоступна.

[Работа с сервером](docs/SERVER.md#русский) · [Контрольные суммы](https://github.com/Kivian-hub/EDWall-Handover/releases/latest/download/SHA256SUMS.txt) · [Помощь](SUPPORT.md)

## Verification scope

From a source checkout, run `python -B -m pytest -rs src/tests` for standalone checks. With the matching Audit package installed, add `--with-integration` for [cross-application checks](fixtures/contracts/README.md).

OCR читает кириллицу и латиницу вместе и выводит теги латиницей. Например, в обозначении «Р-101» кириллическая «Р» становится латинской «P». Сверяйте результат с исходным фрагментом и подсветкой, особенно если в обозначении есть другие кириллические буквы. Написание в текстовом слое PDF и правила Standard сохраняются.

## Sharing a project

**With Hub.** On the same computer, configure one project per server and set the process variable `EDWALL_HUB_CONFIG` to that module's private connection file. Use the same project name throughout. Restart the server. Restoring the connection retries pending changes. Check the displayed connection status before using cached data.

**Without Hub, including Portable.** In Audit, review the PDF and mark it as checked. Choose **Excel** or **CSV** under **Register format**. Save confirmed links for Handover separately. In the receiving module, open **Document links**, load the register, check the project and confirm. Transfer the original file without editing or resaving it. Use the PDF or Excel review report for comments. Documents and links created in 3D stay there. Export model tags separately for Audit. Keep all files in storage authorized for the project.

## Обмен данными проекта

**С Hub.** На одном компьютере настройте один проект на каждый сервер. Задайте каждому процессу свою переменную `EDWALL_HUB_CONFIG` с путём к закрытому файлу подключения этого модуля. Название проекта должно совпадать. Перезапустите сервер. При восстановлении связи сервер повторит передачу. Перед работой с сохранёнными записями проверьте состояние подключения.

**Без Hub, в том числе в Portable.** В Audit завершите проверку PDF и нажмите «Проверен». В поле «Формат реестра» выберите **Excel** или **CSV**. Отдельно сохраните подтверждённые связи для Handover. В принимающем модуле откройте «Связи с документами», выберите файл, проверьте проект и подтвердите загрузку. Передавайте исходную выгрузку без правок и пересохранения. Для замечаний используйте отчёт в PDF или Excel. Документы и связи из 3D остаются в 3D. Теги модели для Audit можно сохранить отдельно. Храните файлы только в разрешённой папке проекта.

## Project selection and revisions

Choose the project before receiving links. Each checked revision retains its own approved tag references. The current view excludes earlier revisions. Choose a specific revision to inspect the earlier evidence, including revisions with no accepted tags.

## Выбор проекта и ревизии

Выберите проект перед приёмом связей. За каждой проверенной редакцией сохраняются подтверждённые связи. Для просмотра истории выберите нужную ревизию. В списке видны и ревизии без принятых тегов.
