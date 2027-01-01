"""Role-specific, local reports and charts derived from the current verified records."""
from collections import Counter
from datetime import date
from .epc_workflow import require_access
from .scoped import fingerprint
from .supply import COLUMNS, HEADING, portal_row


def chart(rows):
    return [dict(label=str(key),value=n,total=max(1,total)) for key,n,total in rows]


def report(store, role, events, data, filters=None):
    require_access(data == dict(action="analytics",subject=store.subject) and "trial" in events)
    filters = filters or {}
    items = [v for v in store.items if all(
        k == "asOf" or v[{"subsystem":"system","system":"systemCode"}.get(k,k)] == val for k,val in filters.items())]
    require_access(items)
    selected = {i["rowId"] for i in items}
    source = store.base
    views = []
    section = {"R13":"18","R14":"19","R15":"20"}[role]

    def add(code, en, ru, records, points=()):
        key = role+"-"+code[0]+section+"-"+code[1:]
        unit = "days" if role=="R14" and code=="D2" else (
            "documents" if role=="R13" and code=="D3" else
            "comments" if role=="R14" and code in ("D3","G1","G3") else
            "packages" if role=="R14" else "assets" if role=="R15" else "sets")
        views.append(dict(id=key, title=dict(en=en,ru=ru), rows=records, chart=chart(points),unit=unit))

    total = len(items)
    periods = []
    for snapshot in source["periods"]:
        misses = [m for m in snapshot["missing"] if m["rowId"] in selected]
        periods.append(dict(date=snapshot["date"],missing=misses,ready=total-sum(bool(m["reasons"]) for m in misses),
                            eligible=total-len(misses)))
    cards = [portal_row(item,role) for item in items]
    old = periods[-1]["missing"]
    current = events["decision"]["evidence"]["E21"]
    remarks = [events[k] for k in ("remark","respond","accept")]
    if store.project+"-S001" not in selected:
        remarks = []
    if role == "R13":
        systems = []
        missing = {x["rowId"]:x for x in old}
        for key in sorted({r["system"] for r in items}):
            members = [r["rowId"] for r in items if r["system"]==key]
            systems.append(dict(system=next(r["systemCode"] for r in items if r["system"]==key),subsystem=key,rows=members,ready=len(members),
                                open=[],previous=[missing[k] for k in members if k in missing]))
        planned = []
        for p in periods:
            day = p["date"]
            due = [r for r in items if r["due"] <= day]
            planned.append(dict(date=day,plan=len(due),received=sum(r["received"]<=day for r in items),
                                accepted=sum(r["accepted"]<=day for r in items),
                                late=[r["rowId"] for r in due if r["received"]>r["due"]]))
        progress = [dict(date=p["date"],ready=p["ready"],eam=p["eligible"],
                         absent=sum(len(set(m["reasons"]) & {"PS","OP","EX"}) for m in p["missing"]))
                    for p in periods] + [dict(date="02 / Supply",ready=total,eam=total,absent=0)]
        add("B1","Missing documents and attributes","Пробелы документов и атрибутов",
            [dict(date=p["date"],missing=p["missing"]) for p in periods]+[dict(edition="02",missing=[])])
        add("B2","Delivery by subsystem","Комплект по подсистемам",systems)
        add("B3","Commissioning information only","Данные для ПНР",
            [dict(rowId=x["rowId"],confirmed=x["confirmed"],critical=x["audit"]["verifiedIssues"],
                  informationReady=True,commissioningAuthorized=False) for x in items])
        add("C1","Systems and blocking issues","Системы и блокирующие замечания",systems)
        add("D1","Information readiness","Готовность комплектов",progress,[(p["date"],p["ready"],total) for p in progress])
        add("D2","Scheduled and received","План и факт поступления",planned,
            [(p["date"]+" "+k,p[k],total) for p in planned for k in ("plan","received")])
        add("D3","Missing documents","Динамика недостающих документов",progress,
            [(p["date"],p["absent"],3*total) for p in progress])
        add("E1","Checked registers, model and as-built","Сверенные сведения, модель и исполнительные листы",cards)
        add("E2","Delivery requirements","Требования к передаче",
            [dict(requiredDocuments=["PS","OP","EX"],assetFields=HEADING,scope=store.subject,
                  audit=store.policy["auditSha256"],acceptedBy=current["actorId"],technicalApproval=False)])
        add("E3","Customer comments","Замечания заказчика",[c for c in source["history"]["Comments"] if not filters or any(c["Объект"]==v["tag"] for v in items)]+remarks)
        add("F1","System cards","Карточки систем",systems)
        add("F2","Tag, equipment and document chain","Связи тегов, изделий и документов",cards)
        add("G1","Readiness by subsystem","Комплектность по подсистемам",systems,
            [(r["subsystem"],r["ready"],len(r["rows"])) for r in systems])
        add("G2","Acceptance by date","Приёмка по срезам",planned,[(p["date"],p["accepted"],total) for p in planned])
        add("G3","Late deliveries","Просроченные поставки",planned,[(p["date"],len(p["late"]),p["plan"]) for p in planned])
    elif role == "R14":
        history = source["history"]
        calendar = history["Calendar"]
        comments = history["Comments"]
        answers = history["Responses"]
        if "asOf" in filters:
            limit = filters["asOf"]
            require_access(limit in {r["Срез на"] for r in calendar})
            calendar = [r for r in calendar if r["Срез на"] <= limit]
            comments = [c for c in comments if c["Открыто"] <= limit]
            answers = [r for r in answers if r["Дата решения"] <= limit]
            remarks = []
        registry = []
        for c in comments:
            answer = next((v for v in answers if v["Замечание"] == c["ID"]),None)
            day = answer["Дата решения"] if answer else calendar[-1]["Срез на"]
            age = (date.fromisoformat(day)-date.fromisoformat(c["Открыто"])).days
            registry.append(dict(comment=c,response=answer,age=age,late=day>c["Срок"]))
        counts = Counter(p["Состояние"] for p in calendar)
        info = [dict(period=p["Пакет"],status=p["Состояние"],date=p["Срез на"],
                     comments=[r for r in registry if r["comment"]["Пакет"] == p["Пакет"]]) for p in calendar]
        trace = [events[k] for k in ("present","remark","respond","accept","issue","receipt","decision")]
        if filters:
            trace, cards = [], info
        add("B1","Presented DS review","Проверка предъявленных DS",info)
        add("B2","Customer comments","Реестр замечаний",registry+remarks)
        add("B3","Returns and acceptance","Возвраты и приёмка",calendar+trace)
        add("C1","Presented sets and decisions","Предъявления и решения",info+trace)
        add("D1","DS decisions","Решения по DS",calendar,[(k,v,len(calendar)) for k,v in counts.items()])
        add("D2","Comment age in days","Возраст замечаний в днях",registry,
            [(r["comment"]["ID"],r["age"],max(v["age"] for v in registry)) for r in registry])
        add("D3","Repeated comments","Повторные замечания",registry,
            [(r["comment"]["ID"],int(bool(r["comment"]["Повторяет"])),1) for r in registry])
        add("E1","Presented evidence","Предъявленные доказательства",cards)
        add("E2","Source requirements","Требования к источникам",comments+remarks[:1])
        add("E3","EPC responses","Ответы EPC",answers+remarks[1:2])
        add("F1","Presented periods","Срезы предъявления",info)
        add("F2","Comment cards","Карточки замечаний",registry+remarks)
        add("G1","Comments per DS","Число замечаний по срезам",info,
            [(r["period"],len(r["comments"]),len(comments)) for r in info])
        add("G2","DS acceptance progress","Ход приёмки DS",info,
            [(p["Пакет"],sum(x["Состояние"]=="Принят" for x in calendar[:j+1]),j+1) for j,p in enumerate(calendar)])
        reasons = Counter(c["Требование"] for c in comments)
        add("G3","Return reasons","Причины возврата",comments,[(k,v,len(comments)) for k,v in reasons.items()])
    else:
        prior = {v["Строка"]:v for v in source["originalEam"]}
        diff = []
        for r in items:
            key = r["rowId"]
            changes = {k:dict(before=prior.get(key,{}).get(f),after=r[k]) for k,f in zip(COLUMNS,HEADING)
                       if prior.get(key,{}).get(f)!=str(r[k])}
            diff.append(dict(rowId=key,asset=r["asset"],classId=r["classId"],model=r["model"],
                             system=r["system"],corrected=changes,unresolved=[]))
        progress = [dict(date=p["date"],eligible=p["eligible"]) for p in periods]+[dict(date="02 / Supply",eligible=total)]
        missing = Counter(k for v in diff for k in v["corrected"])
        add("B1","Maintenance field gaps","Пробелы полей ТОиР",[v for v in diff if v["corrected"]])
        add("B2","Asset keys and classes","Сверка ключей и классов",diff)
        add("B3","Maintenance readiness","Готовность к ТОиР",progress+([] if filters else [events["reconcile"],events["trial"]]))
        add("C1","Assets and linked documents","Активы и эксплуатационные документы",cards)
        add("D1","Required fields","Обязательные поля",diff,[(k,sum(bool(i[k]) for i in items),total) for k in COLUMNS])
        add("D2","Document coverage","Наличие документов",cards,
            [(k,sum(k in i["docs"] for i in items),total) for k in ("passport","operating","asBuilt")])
        add("D3","Original discrepancies","Исходные расхождения",diff,[(k,v,total) for k,v in missing.items()])
        add("E1","Accepted handover","Принятая передача",[current])
        add("E2","Equipment, documents and model","Изделия, документы и модель",cards)
        add("F1","Asset hierarchy and trial status","Карточки активов и пробная выгрузка",cards+([] if filters else [events["trial"]]))
        classes = Counter(x["classId"] for x in items)
        add("G1","Eligible assets by class","Пригодные активы по классам",diff,
            [(k,sum(x["classId"]==k and not x["unresolved"] for x in diff),v) for k,v in classes.items()])
        add("G2","Remaining gaps by period","Остаток пробелов по периодам",progress,
            [(p["date"],total-p["eligible"],total) for p in progress])
    return dict(actor=store.accounts[role],subject=store.subject,views=views,scope="Supply",
                evidence=fingerprint(views),productionApproval=False,imported=0,redistribution=False)
