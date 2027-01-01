"""Exercise A6 with signed-in training accounts on isolated, disposable copies."""
import base64
import shutil
from handover.auth import AuthStore
from project_service import P, b, call, datetime, json, login, read, save, secrets, serve, sha, sys, timezone


def exercise(code, work):
    source = b/"projects"/code/"supply"
    plan = read(source/"project.json")
    entry = plan["entry"]
    opts = ["--supply-audited","--supply-review",source/entry,"--supply-sha256",plan["files"][entry]]
    work.mkdir(parents=True)
    shutil.copyfile(source/"session.sqlite",work/"session.sqlite")
    store = AuthStore(work/"auth.sqlite")
    roles = ["R13","R14","R15"]
    keys = {r:secrets.token_urlsafe(30) for r in roles+["R17","other"]}
    other = "KOT" if code=="NPS" else "NPS"
    users = {r:code+"-"+r for r in roles+["R17"]}
    users["other"] = other+"-R17"
    for role in roles:
        users["foreign"+role] = other+"-"+role
        keys["foreign"+role] = secrets.token_urlsafe(30)
    for r, name in users.items():
        store.add_user(name, keys[r], role="scoped")
    checks = {}
    previous = {}
    calls = []

    def do(cookie, account, req, expected=200, phase="baseline"):
        st,raw,_ = call(info,"/intake/action",cookie,data=req)
        calls.append(dict(phase=phase, actor=users[account], at=datetime.now(timezone.utc).isoformat(),
                          request=req, expected=expected, http=st, responseSha256=sha(raw.encode())))
        assert st == expected, (code, role, req["action"], phase, st, expected)
        return json.loads(raw)

    def enter(r, phase, expected=303):
        st,_,headers = call(info,"/login",form=dict(username=users[r],password=keys[r]))
        calls.append(dict(phase=phase, actor=users[r], action="login", expected=expected, http=st,
                          at=datetime.now(timezone.utc).isoformat()))
        assert st == expected
        if expected == 303:
            return headers["set-cookie"].split(";")[0]
        assert "set-cookie" not in headers

    view = dict(action="view")
    with serve(".", work, *opts) as info:
        for role in roles:
            calls = []
            account = users[role]
            admin = enter("R17","control")
            wrong = enter("other","control")
            one, two = enter(role,"before-1"), enter(role,"before-2")
            inspect = dict(action="inspectProfile",account=account)
            original = do(admin,"R17",inspect)
            assert original["active"] and original["previous"] is None
            profile = original["profile"]
            assert profile["account"] == account and profile["role"] == role
            assert profile["globalPermissions"] == [] and profile["scopeSha256"] == plan["files"][entry]
            for tok, who in ((one,role),(wrong,"other")):
                do(tok,who,inspect,403)
            do(admin,"R17",dict(inspect,account=other+"-"+role),403)
            do(admin,"R17",view,403)
            state = do(one,role,view)
            listing = dict(action="listViews",subject=state["subject"])
            names = do(one,role,listing)["names"]
            assert len(names) == (12 if role=="R15" else 15)
            link = dict(listing,action="openView",name=names[0])
            export = dict(link,action="exportView")
            lookup = dict(listing,action="lookup",filter=dict(eq="EQ-000001"))
            old = [link,export,listing,lookup]
            values = [do(two,role,req) for req in old]
            assert json.loads(base64.b64decode(values[1]["content"])) == values[0]["content"]
            assert len(values[-1]["items"]) == 1
            revoke = dict(inspect,action="revokeProfile",profile=profile,previous=None,requestId=secrets.token_hex(16))
            do(one,role,revoke,403)
            do(wrong,"other",revoke,403)
            revoked = do(admin,"R17",revoke)["event"]
            assert revoked["invalidatedSessions"] == 2 and not revoked["active"]
            assert do(admin,"R17",revoke)["replayed"]
            for j,token in enumerate((one,two)):
                for req in [view,*old]:
                    do(token,role,req,401,"revoked-"+str(j+1))
            enter(role,"during-revocation",401)
            previous[role] = (one,two,old,values,state,profile,revoked,calls)
    with serve(".", work, *opts) as info:
        for role in roles:
            one,two,old,values,state,profile,revoked,calls = previous[role]
            admin = enter("R17","restart")
            wrong = enter("other","restart")
            inspect = dict(action="inspectProfile",account=users[role])
            assert do(admin,"R17",inspect)["history"] == [revoked]
            enter(role,"still-revoked",401)
            restore = dict(inspect,action="restoreProfile",profile=profile,
                           previous=revoked["id"],requestId=secrets.token_hex(16))
            do(wrong,"other",restore,403,"wrong-admin")
            for bad in (dict(restore,previous=None), dict(restore,role="R17"),
                        dict(restore,profile=dict(profile,role="R17")),
                        dict(restore,profile=dict(profile,globalPermissions=["admin"])),
                        dict(restore,profile=dict(profile,project=other))):
                do(admin,"R17",bad,403,"altered")
            restored = do(admin,"R17",restore,phase="restore")["event"]
            assert restored["profile"] == profile and restored["active"] and restored["newLoginRequired"]
            assert do(admin,"R17",restore)["replayed"]
            do(admin,"R17",dict(restore,requestId=secrets.token_hex(16)),403,"duplicate")
            for j,token in enumerate((one,two)):
                for req in [view,*old]:
                    do(token,role,req,401,"retired-session-"+str(j+1))
            new = enter(role,"fresh")
            assert new not in (one,two)
            do(new,role,restore,403,"self-restore")
            for req in old:
                do(new,role,req,403,"stale-link")
            current = do(new,role,view,phase="fresh")
            assert current["subject"] == dict(state["subject"],accessId=restored["id"])
            assert dict(current,subject=state["subject"]) == state
            for req,expected in zip(old,values):
                request = dict(req,subject=current["subject"])
                assert do(new,role,request,phase="reissued") == expected
                do(new,role,dict(request,reshare=True),403,"no-escalation")
            assert do(admin,"R17",inspect)["history"] == [revoked,restored]
            checks[role] = (current,restored)
    with serve(".", work, *opts) as info:
        for role in roles:
            one,two,old,values,state,profile,revoked,calls = previous[role]
            current,restored = checks[role]
            fresh = enter(role,"restart-again")
            assert do(fresh,role,view,phase="durable") == current
            for req in old:
                do(fresh,role,req,403,"durable-old-link")
            for token in (one,two):
                do(token,role,view,401,"durable-old-cookie")
            assert do(fresh,role,dict(old[1],subject=current["subject"]),phase="durable") == values[1]
            save(work/(role+"-A6.json"),dict(id=role+"-A6",project=code,initial=profile,
                 history=[revoked,restored],calls=calls,restored=restored["profile"],
                 reportSha256=values[1]["sha256"],savedViews=len(values[2]["names"])))
            print(code,role,revoked["id"],restored["id"],len(calls),flush=True)
    assert sha((source/"session.sqlite").read_bytes()) == plan["files"]["session.sqlite"]
    return keys


def cross_project(root, passwords):
    """Use the actual saved filter and current subject issued on each side."""
    source_data = {}
    for code in ("NPS","KOT"):
        work = root/code
        source = b/"projects"/code/"supply"
        plan = read(source/"project.json")
        entry = plan["entry"]
        opts = ["--supply-audited","--supply-review",source/entry,"--supply-sha256",plan["files"][entry]]
        source_data[code] = (work,opts)
    import contextlib
    with contextlib.ExitStack() as servers:
        sites = {c:servers.enter_context(serve(".",work,*opts)) for c,(work,opts) in source_data.items()}
        for role in ("R13","R14","R15"):
            valid, saved, logs = {}, {}, {"NPS":[], "KOT":[]}
            def test(code,user,token,request,expected):
                st,raw,_ = call(sites[code],"/intake/action",token,data=request)
                body = json.loads(raw)
                assert st == expected and (st == 200 or body == {"error":"UNAVAILABLE"})
                logs[code].append(dict(actor=user,request=request,http=st,expected=expected,
                                       responseSha256=sha(raw.encode()),at=datetime.now(timezone.utc).isoformat()))
                return body
            for code in sites:
                user = code+"-"+role
                token = login(sites[code],user,passwords[code][role])
                valid[code] = user,token
                subject = test(code,user,token,dict(action="view"),200)["subject"]
                listing = dict(action="listViews",subject=subject)
                name = test(code,user,token,listing,200)["names"][0]
                opening = dict(listing,action="openView",name=name)
                obj = test(code,user,token,opening,200)
                query = obj["content"]["query"]
                assert query["filter"] and obj["event"]["actor"] == user
                export = dict(opening,action="exportView")
                assert test(code,user,token,export,200)["sha256"] == obj["event"]["result"]
                lookup = dict(listing,action="lookup",filter={"eq":"EQ-000001"})
                hit = test(code,user,token,lookup,200)["items"]
                assert len(hit)==1 and hit[0]["rowId"].startswith(code+"-")
                saved[code] = [opening,export,listing,lookup,dict(listing,action="buildView",query=query)]
            for code in sites:
                user,token = valid[code]
                other = "NPS" if code=="KOT" else "KOT"
                outsider = other+"-"+role
                wrong = login(sites[code],outsider,passwords[code]["foreign"+role])
                for item in saved[other]:
                    test(code,user,token,item,403)
                for item in saved[code]:
                    test(code,outsider,wrong,item,403)
                for item in saved[other][:2]:
                    test(code,user,token,dict(item,subject=saved[code][0]["subject"]),403)
                own = test(code,user,token,saved[code][0],200)
                save(root/code/(role+"-A4.json"),dict(id=role+"-A4",project=code,other=other,actor=user,
                     savedFilter=own["content"]["query"],event=own["event"],calls=logs[code]))
                print(code,role,"A4",len(logs[code]),flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O")
    root = P(sys.argv[1])
    passwords = {code:exercise(code,root/code) for code in ("NPS","KOT")}
    cross_project(root,passwords)

