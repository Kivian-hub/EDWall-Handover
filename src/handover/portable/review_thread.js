"use strict";

// EDWall Portable discussion v2. This file ships independently in Audit and
// Handover. The private port is negotiated only after the packet receipt.
// A history file is an offline transcript, never proof of delivery or identity.
function reviewThread({prefix, role, select, incoming, save, fresh, change}) {
    const field = name => byId(prefix + "-history" + name);
    const other = role === "Audit" ? "Handover" : "Audit";
    const wire = "edwall.audit.comment.v2", ack = "edwall.audit.comment-receipt.v2";
    const schema = "edwall.audit.comments.v2";
    const labels = {
        saved: ["Local", "Локально"], imported: ["Imported", "Импортировано"],
        sent: ["Waiting for receipt", "Ожидание квитанции"], received: ["Received", "Получено"],
        confirmed: ["Receipt confirmed", "Получение подтверждено"],
        unconfirmed: ["Unconfirmed. Save history for manual delivery.", "Не подтверждено. Сохраните историю для ручной передачи."],
        invalid: ["History rejected. Check the packet, rows and order.", "История отклонена. Проверьте пакет, строки и порядок."],
        hint: ["Keep both windows open. Save history before changing the packet or leaving.",
            "Оставьте оба окна открытыми. Сохраните историю перед сменой пакета или выходом."],
        add: ["Add locally", "Добавить локально"], save: ["Save history", "Сохранить историю"],
        load: ["Open history", "Открыть историю"], title: ["Discussion", "Обсуждение"],
        older: ["Older", "Ранее"], newer: ["Newer", "Позднее"], ready: ["Connected", "Соединение установлено"],
    };
    const label = name => labels[name][document.documentElement.lang === "ru" ? 1 : 0];
    const random = () => Array.from(crypto.getRandomValues(new Uint8Array(16)), b => b.toString(16).padStart(2, "0")).join("");
    const exact = (data, names) => data && Object.keys(data).length === names.length &&
        names.every(k => Object.hasOwn(data, k));
    const fields = ["key", "from", "id", "comment", "clock"];
    const same = (a, b) => fields.every(k => a[k] === b[k]);
    const compare = (a, b) => a.clock - b.clock || (a.key < b.key ? -1 : a.key === b.key ? 0 : 1);
    const entries = new Map(), pending = new Map(), delivered = new Map();
    const pageSize = 20;
    let packet, ids, port, nonce, count = 0, clock = 0, page = 0, sorted = [], state = "";
    function valid(entry, keys = ids) {
        return exact(entry, fields) && typeof entry.key === "string" && /^[0-9a-f]{32}$/.test(entry.key) &&
            [role, other].includes(entry.from) && keys.has(entry.id) &&
            typeof entry.comment === "string" && entry.comment.length > 0 && entry.comment.length <= 1000 &&
            entry.comment === entry.comment.trim() && Number.isSafeInteger(entry.clock) && entry.clock > 0 &&
            entry.clock < Number.MAX_SAFE_INTEGER / 2;
    }
    function paint() {
        field("-panel").hidden = !packet;
        if (!packet) {
            field("").replaceChildren();
            return;
        }
        for (const key of ["hint", "save", "load", "older", "newer", "add"]) {
            field("-" + key + (key === "load" ? "-label" : "")).textContent = label(key);
        }
        field("-title").textContent = label("title") + " · " + entries.size;
        field("-save").disabled = !entries.size;
        field("-older").disabled = (page + 1) * pageSize >= entries.size;
        field("-newer").disabled = !page;
        field("-status").textContent = state ? label(state) : "";
        const end = Math.max(0, sorted.length - page * pageSize);
        field("").replaceChildren(...sorted.slice(Math.max(0, end - pageSize), end).reverse().map(key => {
            const {item, status} = entries.get(key);
            const li = document.createElement("li");
            const button = document.createElement("button");
            button.type = "button";
            button.textContent = item.id;
            button.onclick = () => select(item.id);
            const body = document.createElement("p");
            body.textContent = item.comment;
            li.append(button, " · " + item.from + " · " + label(status), body);
            return li;
        }));
    }
    function announce(value) {
        state = value;
        paint();
        change(value);
    }
    function append(item, status) {
        clock = Math.max(clock, item.clock);
        entries.set(item.key, {item, status});
        let pos = sorted.length;
        while (pos && compare(entries.get(sorted[pos - 1]).item, item) > 0) pos--;
        sorted.splice(pos, 0, item.key);
        page = 0;
    }
    function detach() {
        port?.close();
        port = null;
        for (const [key, entry] of pending) {
            clearTimeout(entry.timer);
            entries.get(key).status = "unconfirmed";
        }
        state = pending.size ? "unconfirmed" : "";
        pending.clear();
        delivered.clear();
        count = 0;
        paint();
    }
    function bind(value) {
        if (packet?.sha256 === value?.sha256) return;
        detach();
        packet = value;
        entries.clear();
        sorted = [];
        page = clock = 0;
        ids = packet && new Set(packet.payload.rows.map(row => row.id));
        paint();
    }
    function connect(channel, token) {
        detach();
        port = channel;
        nonce = token;
        channel.onmessageerror = detach;
        channel.onmessage = ({data}) => {
            if (port !== channel || !packet || !fresh() || data?.nonce !== nonce ||
                data.sha256 !== packet.sha256 || !Number.isSafeInteger(data.seq) || data.seq < 1) return;
            if (data.type === ack) {
                const match = pending.get(data.key);
                if (!match || !exact(data, ["type", "nonce", "sha256", "seq", "key", "id", "status"]) ||
                    data.id !== match.id || data.seq !== match.seq || data.status !== "received") return;
                pending.delete(data.key);
                clearTimeout(match.timer);
                entries.get(data.key).status = "confirmed";
                announce("confirmed");
                return;
            }
            if (data.type !== wire || !exact(data, ["type", "nonce", "sha256", "seq", "item"])) return;
            const {item, seq} = data;
            if (!valid(item) || item.from !== other) return;
            const prior = delivered.get(seq), found = entries.get(item.key);
            if (prior) {
                if (prior !== item.key || !same(found.item, item)) return;
            } else {
                if (seq !== delivered.size + 1 || (found && (found.status !== "imported" || !same(found.item, item)))) return;
                if (seq > 1 && item.clock <= entries.get(delivered.get(seq - 1)).item.clock) return;
                delivered.set(seq, item.key);
                if (!found) append(item, "received");
                else found.status = "received";
                incoming(item);
                announce("received");
            }
            channel.postMessage({type: ack, nonce, sha256: packet.sha256, seq,
                key: item.key, id: item.id, status: "received"});
        };
        announce("ready");
    }
    function add(id, comment, transmit) {
        if (!packet || !fresh() || (transmit && !port)) return false;
        const item = {key: random(), from: role, id, comment: comment.trim(), clock: clock + 1};
        if (!valid(item)) return false;
        append(item, transmit ? "sent" : "saved");
        if (transmit) {
            const seq = ++count;
            const timer = setTimeout(() => {
                entries.get(item.key).status = "unconfirmed";
                announce("unconfirmed");
            }, 8000);
            pending.set(item.key, {id, seq, timer});
            try {
                port.postMessage({type: wire, nonce, sha256: packet.sha256, seq, item});
            } catch {
                detach();
                announce("unconfirmed");
                return true;
            }
        }
        announce(transmit ? "sent" : "saved");
        return true;
    }
    function legacy({id, comment}, imported) {
        // v1 carried no message identifier. A repeated identical file is a replay.
        for (const {item} of entries.values()) {
            if (item.from === other && item.id === id && item.comment === comment) return;
        }
        append({key: random(), from: other, id, comment, clock: clock + 1}, imported ? "imported" : "received");
        announce(imported ? "imported" : "received");
    }
    function merge(data, target = packet, preview = false) {
        const keys = target === packet ? ids : new Set(target.payload.rows.map(row => row.id));
        if (!exact(data, ["schema", "sha256", "comments"]) || data.schema !== schema ||
            data.sha256 !== target.sha256 || !Array.isArray(data.comments) || (!preview && !data.comments.length)) return false;
        const additions = new Map();
        let previous;
        for (const item of data.comments) {
            if (!valid(item, keys) || additions.has(item.key) ||
                (previous && compare(previous, item) >= 0)) return false;
            const known = target.sha256 === packet?.sha256 && entries.get(item.key);
            if (known && !same(known.item, item)) return false;
            additions.set(item.key, item);
            previous = item;
        }
        if (preview) return true;
        for (const [key, item] of additions) {
            if (entries.has(key)) continue;
            clock = Math.max(clock, item.clock);
            entries.set(key, {item, status: "imported"});
        }
        sorted = [...entries.keys()].sort((a, b) => compare(entries.get(a).item, entries.get(b).item));
        page = 0;
        return true;
    }
    field("-older").onclick = () => { page++; paint(); };
    field("-newer").onclick = () => { page--; paint(); };
    field("-save").onclick = () => {
        if (fresh() && packet && sorted.length) save({schema, sha256: packet.sha256,
            comments: sorted.map(key => entries.get(key).item)});
    };
    field("-load").onchange = async event => {
        const file = event.target.files[0], current = packet;
        event.target.value = "";
        if (!file || !current || !fresh()) return;
        try {
            if (file.size > 128 * 1024 * 1024) throw new Error();
            const raw = new TextDecoder("utf-8", {fatal: true}).decode(await file.arrayBuffer());
            if (current !== packet || !fresh()) return;
            const data = JSON.parse(raw);
            if (raw !== JSON.stringify(data) || !merge(data)) throw new Error();
            announce("imported");
        } catch {
            if (current === packet && fresh()) announce("invalid");
        }
    };
    function snapshot() {
        return {schema, sha256: packet.sha256, comments: sorted.map(key => entries.get(key).item)};
    }
    function restore(data) {
        if (data.comments.length && !merge(data)) throw Error("auditInvalid");
        paint();
    }
    return {paint, connect, add, legacy, bind, detach, connected: () => !!port,
        snapshot, restore, count: () => entries.size, accepts: (data, target) => merge(data, target, true)};
}
