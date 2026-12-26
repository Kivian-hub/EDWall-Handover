# Audit to Handover offline review

Use a verified pair of EDWall Audit Portable 0.1.0rc5 and Handover Portable 0.6.2 in a current Edge or Chrome browser. Open the HTML files locally. No web server or background connection is required.

1. Use the supplied suite layout or place `Handover.html` beside the Audit HTML file. In Audit calculate the reconciliation. Add a local note only after checking a clean result.
2. Click **Send to Handover**. Allow the new local window to open and keep Audit open. Audit sends the full calculation, including rows outside the current search. The receiving tab returns a receipt for the digest and row count. A receipt confirms transfer only.
3. Check the scope, UTC instant, profile, input file hashes, reported issues and totals in Handover. Search by row ID, assignment, recipient or evidence location. Filter by distribution and move through the pages. Select a row to see exact decimal strings and the full serialized recipient keys.
4. To report a problem, select the relevant source row. Enter one comment of up to 1,000 characters and click **Send comment to Audit**. Check for confirmation in Handover. In Audit find the row from that comment. This leaves the reconciliation and all approvals unchanged.
5. Click **Save packet** before leaving. The data stays in memory in this tab. Opening another packet replaces the current view. Save comments and receipts separately if you need them later.

## File fallback

If opening a new window fails, save the packet in Audit. In Handover use **Open Audit packet** and select the unmodified JSON. **Save receipt** and **Save comment** create separate JSON files to load into Audit for the matching calculation. If a comment remains unconfirmed, check Audit before returning it as a file. Reopening a file disconnects the previous live channel.

The training example has separate views, passports and readiness data. **Import view** restores a training view only. **Show training example** and **Back to Audit** switch between these areas. No imported reconciliation enters the engineering register, a customer delivery, or an E16 approval.

## Data integrity and limits

- The `edwall.audit.review.v1` packet holds 1–100,000 source rows. The compact UTF-8 JSON file has a maximum size of 128 MiB. Select 2–17 input files in Audit. Keep all export files in an authorized location.
- Handover verifies SHA-256 over the original compact payload, input reference shape, UTC time, row identities, recipient counts, decimal totals by unit and distribution. Rounded splits with an explicit rounding issue remain blocked. A local note is accepted only on an unblocked reconciliation.
- Within this tab, an identical payload for the same scope and instant is a duplicate. A different digest at that scope and instant is refused, including equivalent UTC forms with and without zero milliseconds. Start a new calculation with a new instant for a changed source. A fresh tab starts a new review session.
- File origins are opaque. A single-use random challenge and a dedicated browser channel bind a receipt and one comment to the opened window. They do not authenticate people. SHA-256 checks consistency. The receiver cannot verify unavailable input files or certify the Audit calculation. The reviewer and reason are local claims. Use trusted releases and input files.

## Reproduce the offline test

Build with `python -B scripts/build_portable_zip.py .local/review.zip`. Extract into a fresh directory under `.local`. With Node.js, playwright-core and Edge already installed, run `node src/tests/portable_audit.cjs .local/review/Handover.html .local/browser-proof 100000`. This additional test uses a local synthetic sender and a real browser window with networking disabled. The Python suite runs independently. Use the two released applications for the full pair test.

## Русский

Откройте проверенный комплект или положите `Handover.html` рядом с HTML Audit. Рассчитайте сверку в Audit и выберите **Передать в Handover**. Оставьте окно Audit открытым. При запрете всплывающих окон сохраните пакет в Audit и выберите **Открыть пакет Audit** в Handover.

Сверьте область, дату, источники, замечания и итоги. Выберите строку, проверьте ключи получателей и адреса доказательств. Для одной строки можно **Отправить замечание в Audit**. При отсутствии подтверждения сначала проверьте Audit. Для обмена файлами используйте **Сохранить квитанцию** или **Сохранить замечание** и откройте соответствующий JSON в Audit для того же расчёта.

До закрытия окна или смены пакета нажмите **Сохранить пакет**. Комментарий и квитанцию сохраняйте отдельно. Открытие файла разрывает прежний прямой канал. В текущей вкладке повтор того же пакета распознаётся по области, моменту UTC и SHA-256. Конфликт для этого момента отклоняется. Новая вкладка начинает отдельный сеанс.

Локальная отметка проверяющего, контрольная сумма и квитанция не удостоверяют личность и не дают согласования E16. Рабочая сверка отделена от учебного примера и выдачи заказчику.
