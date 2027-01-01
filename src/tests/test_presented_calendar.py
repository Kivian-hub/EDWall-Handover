from handover.supply import presented


def test_calendar_retains_presented_but_not_drafts_or_wrong_identifiers():
    row={"Пакет":"NPS-DS-202610-01-B","Подрядчик":"B","Состояние":"Принят","Срез на":"2026-10-31",
         "Факт выдачи":"2026-10-24","Решение заказчика от":"2026-10-29","Версия DS":"01"}
    assert presented("NPS",row)
    assert not presented("KOT",row)
    for key,value in [("Состояние","Черновик"),("Подрядчик","A"),("Факт выдачи",""),
                      ("Решение заказчика от","2026-11-01"),("Версия DS","02"),("Пакет","NPS-DS-202611-02-B")]:
        assert not presented("NPS",{**row,key:value})
