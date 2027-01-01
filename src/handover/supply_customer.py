"""R14 review of archived, presented packages. Source decisions are never modified."""
from base64 import b64encode
from collections import Counter
from .addressed import digest
from .epc_export import archive
from .epc_workflow import require_access
from .supply import Dossier, presented
from .supply_ds import TABLES, read_table
from .supply_ledger import NamedActions


class CustomerHistory(NamedActions):
    profile = "customer"
    steps = dict.fromkeys(("inspect00", "comment00", "return00", "receive01", "inspect01", "comment01",
                           "return01", "receive02", "inspect02", "review02"), "R14")

    def load(self):
        raw = Dossier.read(self.path, self.pin)
        pins = {k: v for v, k in (s.split("  ", 1) for s in raw.decode("utf-8-sig").splitlines())}

        def source(rel):
            name = "11_Roles/DS/R14/"+rel
            return Dossier.read(self.path.parent/name, pins[name])
        self.all_periods=read_table(source("Calendar.csv"))
        require_access(all(presented(self.project,row) for row in self.all_periods) and
                       len({x["Пакет"] for x in self.all_periods})==len(self.all_periods))
        self.calendar=[x for x in self.all_periods if x["Подрядчик"]=="A"]
        self.comments = read_table(source("Comments.csv"))
        self.answers = read_table(source("Responses.csv"))
        self.tables, self.files = [], []
        for n, x in enumerate(self.calendar):
            pkg = x["Пакет"]
            require_access(pkg == self.project+f"-DS-2026{9+n:02}-0{n}-A"
                           and x["Состояние"] == ("Принят" if n == 2 else "Возвращён"))
            files = {k: source(x["Срез на"]+"/A/"+k+".csv") for k in TABLES}
            tables = {k: read_table(f) for k,f in files.items()}
            require_access(all(r["Пакет"] == pkg and r["Подрядчик"] == "A" for t in tables.values() for r in t))
            self.files.append(files)
            self.tables.append(tables)
        require_access(len(self.calendar) == 3 and len(self.comments) == len(self.answers) == 2)
        for n, (comment, answer) in enumerate(zip(self.comments, self.answers)):
            require_access(comment["Автор"] == answer["Получатель"] == "R14"
                           and comment["Кому"] == answer["Автор"] == "R03"
                           and comment["Пакет"] == self.calendar[n]["Пакет"]
                           and comment["ID"] == answer["Замечание"]
                           and answer["Повторный пакет"] == self.calendar[n+1]["Пакет"]
                           and comment["Открыто"] <= answer["Дата"] <= answer["Дата решения"])
        self.number = self.comments[1]["Объект"].split("@")[0]
        self.field = self.comments[0]["Поле"]
        self.archives={x["Пакет"]:files for x,files in zip(self.calendar,self.files)}
        for row in self.all_periods:
            if row["Подрядчик"]=="B":
                prefix=row["Срез на"]+"/B/"
                if not any(name.startswith("11_Roles/DS/R14/"+prefix) for name in pins):
                    continue
                files={k:source(prefix+k+".csv") for k in TABLES}
                tables={k:read_table(f) for k,f in files.items()}
                require_access(all(r["Пакет"]==row["Пакет"] and r["Подрядчик"]=="B"
                                   for table in tables.values() for r in table))
                self.check_links(tables)
                self.archives[row["Пакет"]]=files

    @staticmethod
    def check_links(data):
        tags = {x["ID"]: x["Тег"] for x in data["Tags"]}
        eq = {x["ID"]: x["Изделие"] for x in data["Equipment"]}
        require_access(len(tags) == len(eq) == 20 and tags.keys() == eq.keys())
        for kind, mapping, column in (("TagProps", tags, "Тег"), ("EqProps", eq, "Изделие")):
            require_access(Counter((x["ID"], x["Поле"]) for x in data[kind]) == Counter(
                (k, f"A{i}") for k in tags for i in range(1,9)))
            require_access(all(mapping[r["ID"]] == r[column] for r in data[kind]))
        require_access(all(x["Откуда"] in tags.values() and x["Куда"] in tags.values() for x in data["TagTag"]))
        require_access(all(tags[r["ID"]] == r["Тег"] for r in data["DocTag"]))
        require_access(all(tags[r["ID"]] == r["Общий объект"] for r in data["DocDoc"]))

    def check(self, n):
        data = self.tables[n]
        self.check_links(data)
        row, = [r for r in data["TagProps"] if r["Тег"] == self.comments[0]["Объект"] and r["Поле"] == self.field]
        transition = [x for x in data["DocDoc"] if x["Документ 1"] == x["Документ 2"] == self.number
                      and x["Вид связи"] == "Заменяет" and x["Редакция 1"] == "01" and x["Редакция 2"] == "00"]
        if n:
            require_access(row["Решение"] == self.project+"-TD01" and row["Значение"] ==
                           ("320" if self.project == "NPS" else "23"))
        require_access(bool(transition) == (n == 2))
        return dict(package=self.calendar[n]["Пакет"], files={k:digest(v) for k,v in self.files[n].items()},
                    counts={k:len(v) for k,v in data.items()}, field=row, replaces=transition,
                    disposition="return" if n < 2 else "verified")

    def result(self, action, log, at):
        n = int(action[-1])
        proof = self.check(n)
        if action.startswith("comment"):
            proof.update(comment=self.comments[n], status="open", to="R03")
        elif action.startswith("return"):
            proof.update(request=log[-1]["id"], status="returned", to="R03", cause=self.comments[n]["Замечание"])
        elif action.startswith("receive"):
            proof.update(response=self.answers[n-1], request=log[-1]["id"], previousFiles=self.check(n-1)["files"])
            require_access(proof["files"] != proof["previousFiles"])
        elif action == "review02":
            proof.update(verifiedOriginalDecision=self.calendar[2], status="reviewed", fullRecheck=True,
                         issued=False, prior=list(x["id"] for x in log))
        return proof

    def view(self, role, log):
        n = 2 if len(log) >= 8 else 1 if len(log) >= 4 else 0
        return dict(events=log, gaps=[dict(rowId=r["Пакет"], objectId=r["Состояние"],
                    criteria=[r["Срез на"]],available=r["Пакет"] in self.archives) for r in self.all_periods
                    if r["Срез на"]<=self.calendar[n]["Срез на"]], current=self.check(n))

    def read(self, role, data, log):
        if data == {"action":"report", "subject":self.subject}:
            require_access(len(log) == len(self.steps))
            return dict(events=log, training=True, decisionsChanged=False, history=self.all_periods,
                        scope=self.subject, result=log[-1]["proof"], actor=self.project+"-R14")
        require_access(set(data) == {"subject","action","package"} and data["action"] in ("period", "download"))
        allowed = self.view(role, log)["gaps"]
        allowed = [x["rowId"] for x in allowed]
        require_access(data["package"] in allowed)
        key=data["package"]
        require_access(key in self.archives)
        if data["action"] == "period":
            if key in [v["Пакет"] for v in self.calendar]:
                return self.check([v["Пакет"] for v in self.calendar].index(key))
            return dict(package=key,counts={k:len(read_table(v)) for k,v in self.archives[key].items()})
        blob = archive({k+".csv":v for k,v in self.archives[key].items()})
        return dict(name=data["package"]+".zip", sha256=digest(blob), content=b64encode(blob).decode())
