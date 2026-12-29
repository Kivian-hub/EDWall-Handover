# EDWall Handover

[Русский](#русский) · [Help](SUPPORT.md) · [Releases](https://github.com/Kivian-hub/EDWall-Handover/releases/latest)

Before handing over a motor, you need to know where its power rating came from and whether any objections are still open. Handover puts the equipment record, supporting documents and model links together in a printable passport.

**[Download Handover Portable (ZIP)](https://github.com/Kivian-hub/EDWall-Handover/releases/latest/download/EDWall-Handover-Portable.zip)**

**This is an early alpha version of the product, tested on synthetic data.** Try the included example offline in Edge or Chrome. No installer, Python or other EDWall application required.

## Quickstart

1. Extract the ZIP and open `Handover.html`. The register opens on a sample project.
2. Select `M-007` in **Revision 03**. Its passport shows a **110 kW** motor and a link to load sheet `L-014`. Choose **Print passport** for this record alone.
3. Change **Snapshot** to **Revision 02**. Open **Issuance readiness** and select **Critical findings**. An exception has expired. The January decision was conditional and the finding still needs review.

![Motor M-007 and its equipment passport in the February register](docs/images/handover-light.png)

[January finding](docs/images/handover-readiness.png) · [Search](docs/images/handover-search.png) · [Dark view](docs/images/handover-dark.png) · [Narrow screen](docs/images/handover-mobile.png)

**Download printable summary** covers all five groups in the selected sample snapshot, even if you filtered the register. Imported Audit rows have their own review register and stay out of this summary.

## Review a packet from Audit

Choose **Open Audit packet** and select the file saved in [Audit](https://github.com/Kivian-hub/EDWall-Audit). To exchange comments directly, use the [complete suite](https://github.com/Kivian-hub/EDWall-Hub/releases/latest/download/EDWall-Portable.zip) and keep both tabs open. Save the packet and discussion before closing them. Reopen the packet first, then its history. [File exchange guide](docs/AUDIT-PORTABLE.md)

The [Server ZIP](https://github.com/Kivian-hub/EDWall-Handover/releases/latest/download/EDWall-Handover-Server.zip) includes a README for running a local review with Python 3.10 or later. Registered transfers, delivery and inspection require separate access to `edwall-contracts==0.1.4`. A receipt confirms arrival. Record the customer’s decision separately. This training server cannot send a real delivery to a customer.

[Server guide](docs/SERVER.md) · [Checksums](https://github.com/Kivian-hub/EDWall-Handover/releases/latest/download/SHA256SUMS.txt) · [Security](SECURITY.md) · [Contributing](CONTRIBUTING.md) · [License](LICENSE)

## Русский

Перед выдачей документации на двигатель нужно сверить мощность с ведомостью нагрузок и проверить открытые замечания. В Handover можно открыть паспорт оборудования, проследить связь с документами и моделью, а затем распечатать результат.

**[Скачать Handover Portable (ZIP)](https://github.com/Kivian-hub/EDWall-Handover/releases/latest/download/EDWall-Handover-Portable.zip)**

**Ранняя альфа-версия продукта, протестированная на синтетических данных.** Встроенный пример работает без интернета в Edge или Chrome. Устанавливать программы не нужно.

### Проверьте паспорт двигателя

1. Распакуйте архив, откройте `Handover.html` и выберите **Русский** в списке **Language**.
2. В ревизии 03 выберите `M-007`. В паспорте указана мощность **110 кВт** и есть ссылка на ведомость нагрузок `L-014`. Для печати одного документа нажмите **Печать паспорта**.
3. В списке **Срез** выберите **Ревизия 02**. Откройте **Готовность к выдаче** → **Критические замечания**. В январе комплект приняли условно. Срок исключения истёк, поэтому замечание нужно рассмотреть ещё раз.

![В январской ревизии осталось открытое замечание с истёкшим сроком исключения](docs/images/handover-readiness-ru.png)

[Реестр и паспорт](docs/images/handover-ru.png) · [Инструкция по обмену файлами](docs/AUDIT-PORTABLE.md)

Команда **Скачать ведомость для печати** охватывает все пять групп учебного среза, включая скрытые фильтром записи. У строк из Audit отдельный реестр сверки. В эту ведомость они не входят.

### Обсудите расчёт из Audit

Нажмите **Открыть пакет Audit** и выберите файл, сохранённый в [Audit](https://github.com/Kivian-hub/EDWall-Audit#русский). Для обмена комментариями между вкладками используйте [комплект приложений](https://github.com/Kivian-hub/EDWall-Hub/releases/latest/download/EDWall-Portable.zip). Перед выходом сохраните пакет и обсуждение. В следующий раз откройте сначала пакет, затем историю.

Для локальной проверки на [сервере](https://github.com/Kivian-hub/EDWall-Handover/releases/latest/download/EDWall-Handover-Server.zip) нужен Python 3.10 или новее. Начните с README в архиве. Для регистрации передач, выдачи и проверки комплекта нужен отдельный доступ к `edwall-contracts==0.1.4`. Квитанция подтверждает получение. Решение заказчика фиксируют отдельно. Отправка реальному заказчику недоступна.

[Работа с сервером](docs/SERVER.md#русский) · [Контрольные суммы](https://github.com/Kivian-hub/EDWall-Handover/releases/latest/download/SHA256SUMS.txt) · [Помощь](SUPPORT.md)

## Verification scope

From a source checkout, run `python -B -m pytest -rs src/tests` for standalone checks. With the matching Audit and Contracts packages installed, add `--with-integration` for [cross-application checks](fixtures/contracts/README.md).
