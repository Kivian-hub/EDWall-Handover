# EDWall Handover

**Alpha build for testing.** This repository contains the source code and development releases. This version is not intended for production use. Use only approved synthetic data.

[Test distributions for workstations](https://github.com/Kivian-hub/EDWall-Handover-Test/releases/latest) · [IT review](SECURITY.md)

[Portable](https://github.com/Kivian-hub/EDWall-Handover/releases/download/v0.6.5/EDWall-Handover-0.6.5-Portable.zip) · [Server](https://github.com/Kivian-hub/EDWall-Handover/releases/download/v0.6.5/EDWall-Handover-0.6.5-Server.zip) · [Русский](#русский)

Open an equipment passport to see which values have supporting documents and which links to the model still need confirmation. Handover keeps the record of what went to the customer alongside the customer's reply.

## Quickstart

1. Extract the [Portable Suite](https://github.com/Kivian-hub/EDWall-Hub/releases/download/v0.3.5/EDWall-Hub-0.3.5-Portable-Suite.zip) and open `EDWall.html` in Chrome or Edge. For a standalone review, open `Handover.html` from the smaller Handover ZIP.
2. Calculate the reconciliation in Audit and choose **Send to Handover**. If the browser blocks the new window, save the packet in Audit and select **Open Audit packet** in Handover.
3. Search for a tag with **Ctrl+K** or **Command+K**. Select the row to read its passport. Keep both tabs open to exchange comments.
4. Save the packet and discussion before closing the tabs. To continue later, open the packet first and then its history.

![Equipment register with the selected passport](docs/images/handover-light.png)

The Portable register shows 100 rows per page. Selecting another row updates the passport without reloading the register. Use **View** to export, import or restore a view.

## Issuing a delivery

A receipt tells you the packet arrived. Review comments stay with that packet. In the Server exercise, compare approved engineering data and verified model links with the delivery requirements. Record the customer’s decision separately. The delivery profile is a draft. The application cannot send a package to a real customer.

[Review by file](docs/AUDIT-PORTABLE.md) · [Readiness report](docs/images/handover-readiness.png)

<details>
<summary>Other views and walkthrough</summary>

![Compact register](docs/images/handover-dark.png)

![Handover on synthetic data, Atlas and EIMS, search and language changes](docs/images/demo-walkthrough.gif)

[Russian interface](docs/images/handover-ru.png) · [Phone layout](docs/images/handover-mobile.png)

</details>

## Русский

**Альфа-версия для тестирования.** Здесь опубликованы исходный код и сборки для разработчиков. Эта версия не предназначена для промышленной эксплуатации. Используйте только согласованные учебные данные.

[Дистрибутивы Test для рабочего места](https://github.com/Kivian-hub/EDWall-Handover-Test/releases/latest) · [Проверка ИТ](SECURITY.md)

[Скачать комплект](https://github.com/Kivian-hub/EDWall-Hub/releases/download/v0.3.5/EDWall-Hub-0.3.5-Portable-Suite.zip) или [открыть страницу версии 0.6.5](https://github.com/Kivian-hub/EDWall-Handover/releases/latest). В распакованном комплекте откройте `EDWall.html`. В Audit выполните сверку и нажмите «Передать в Handover». Найдите тег в реестре и выберите строку, чтобы открыть паспорт.

Оставьте обе вкладки открытыми для обмена замечаниями. Перед выходом сохраните пакет и историю обсуждения. Для продолжения работы откройте их в том же порядке. Квитанция подтверждает получение пакета. В учебном режиме Server решение заказчика регистрируют отдельно. Профиль выдачи пока черновой. Программа не отправляет комплект реальному заказчику.

<a id="verification-scope"></a>

[Changes](CHANGELOG.md) · [Security](SECURITY.md)
