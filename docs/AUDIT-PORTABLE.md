# Audit to Handover offline review

Use a verified pair of EDWall Audit Portable 0.1.0rc7 and Handover Portable 0.6.4 in a current Edge or Chrome browser. Open the HTML files locally. No web server or background connection is required.

1. Use the supplied suite layout or place `Handover.html` beside the Audit HTML file. In Audit calculate the reconciliation. Add a local note only after checking a clean result.
2. Click **Send to Handover**. Allow the new local window to open and keep Audit open. Audit sends the full calculation, including rows outside the current search. The receiving tab returns a receipt for the digest and row count. A receipt confirms transfer only.
3. Check the scope, UTC instant, profile, input file hashes, reported issues and totals in Handover. Search by row ID, assignment, recipient or evidence location. Filter by distribution and move through the pages. Select a row to see exact decimal strings and the full serialized recipient keys.
4. To report a problem, select the relevant source row. Enter a comment of up to 1,000 characters and click **Send comment to Audit**. Check its receipt in Handover. In Audit use **Send comment** to respond. Repeat on any row, even with identical text. Click a row ID in the discussion to return to its evidence. This leaves the reconciliation and all approvals unchanged.
5. Click **Save packet** before leaving. The data stays in memory in this tab. Opening another packet replaces the current view. Save comments and receipts separately if you need them later.

## Discussion history

Both applications show 20 comments per page, newest first. There is no fixed message-count limit. Each message has its own ID and confirmation. Logical clocks and message IDs determine a consistent order even when both sides send at once. Stale messages, broken sequences and inconsistent IDs are rejected. An identical replay receives another acknowledgment without another entry. A missing confirmation leaves the message available for manual recovery.

Use **Add locally** to record comments without a connected peer. Use **Save history** before closing, changing inputs or switching packets. **Open history** merges compact JSON for this exact packet only. The entire file must be valid and ordered. Existing message IDs are retained once. File imports carry no identity or delivery guarantees. Keep files within 128 MiB. An older peer can still use the one-comment protocol.

For registers originating in 3D, check the Standard project and revision in the scope, Model.xlsx hash, summary units and GlobalId recipients. A count represents one tag. Actual costs require a separate works CSV in Audit. Missing or multiple GlobalIds require review.

## Search the register in Hub

Choose **Send register to Hub** for a verified local Suite or a trusted EDWall.html beside Handover.html. This optional action opens a new file tab and sends every source row ID in order, including filtered rows, with the scope, UTC instant and original packet hash. It sends no costs, recipients, discussions or approvals. The identifiers can themselves be sensitive. Only use a trusted recipient. Check the receipt before retrying.

The catalog contains up to 100,000 unique IDs of up to 240 characters each and is limited to 32 MiB. The scope is preserved as provided. An arbitrary scope is never interpreted as an authenticated project. Hub provides a search index. Continue the actual review and discussion in the original windows.

## File fallback

If opening a new window fails, save the packet in Audit. In Handover use **Open Audit packet** and select the unmodified JSON. **Save receipt** and **Save comment** create separate JSON files to load into Audit for the matching calculation. If a comment remains unconfirmed, check Audit before returning it as a file. Reopening a file disconnects the previous live channel.

The training example has separate views, passports and readiness data. **Import view** restores a training view only. **Show training example** and **Back to Audit** switch between these areas. No imported reconciliation enters the engineering register, a customer delivery, or a formal approval.

## Data integrity and limits

- The `edwall.audit.review.v1` packet holds 1–100,000 source rows. The compact UTF-8 JSON file has a maximum size of 128 MiB. Select 2–17 input files in Audit. Keep all export files in an authorized location.
- Handover verifies SHA-256 over the original compact payload, input reference shape, UTC time, row identities, recipient counts, decimal totals by unit and distribution. Rounded splits with an explicit rounding issue remain blocked. A local note is accepted only on an unblocked reconciliation.
- Within this tab, an identical payload for the same scope and instant is a duplicate. A different digest at that scope and instant is refused, including equivalent UTC forms with and without zero milliseconds. Start a new calculation with a new instant for a changed source. A fresh tab starts a new review session.
- File origins are opaque. A single-use random challenge and a dedicated browser channel bind a receipt and the live discussion to the opened window. They do not authenticate people. SHA-256 checks consistency. The receiver cannot verify unavailable input files or certify the Audit calculation. The reviewer and reason are local claims. Use trusted releases and input files.

## Reproduce the offline test

Build with `python -B scripts/build_portable_zip.py .local/review.zip`. Extract into a fresh directory under `.local`. With Node.js, playwright-core and Edge already installed, run `node src/tests/portable_audit.cjs .local/review/Handover.html .local/browser-proof 100000`. This additional test uses a local synthetic sender and a real browser window with networking disabled. The Python suite runs independently. Use the two released applications for the full pair test.

## Русский

Откройте проверенный комплект или положите `Handover.html` рядом с HTML Audit. Рассчитайте сверку в Audit и выберите **Передать в Handover**. Оставьте окно Audit открытым. При запрете всплывающих окон сохраните пакет в Audit и выберите **Открыть пакет Audit** в Handover.

Сверьте область, дату, источники, замечания и итоги. Выберите строку, проверьте ключи получателей и адреса доказательств. Выберите **Отправить замечание в Audit**. Повторяйте для любых строк. Из Audit можно ответить. Каждое сообщение получает отдельное подтверждение. При отсутствии подтверждения сначала проверьте Audit. Для обмена файлами используйте **Сохранить квитанцию** или **Сохранить замечание** и откройте соответствующий JSON в Audit для того же расчёта.

До закрытия окна или смены пакета нажмите **Сохранить пакет**. Сохраните историю и квитанцию отдельно. Команда **Добавить локально** позволяет вести обсуждение без связи с другим окном. Для слияния JSON выберите **Открыть историю** в том же пакете. Повторный импорт не добавляет дубли. Открытие файла разрывает прежний прямой канал. В текущей вкладке повтор того же пакета распознаётся по области, моменту UTC и SHA-256. Конфликт для этого момента отклоняется. Новая вкладка начинает отдельный сеанс.

Кнопка **Передать реестр в Hub** открывает поиск в проверенном комплекте либо в соседнем EDWall.html. Передаются все коды строк, область, дата и хеш исходного пакета. Стоимости, получатели и комментарии остаются в Handover. До повтора проверьте подтверждение.

Локальная отметка проверяющего, контрольная сумма и квитанция не удостоверяют личность и не дают официального согласования. Рабочая сверка отделена от учебного примера и выдачи заказчику.
