// The review packet is independent of the E16 intake and the demonstration register.
const AuditPacket = (() => {
  const limit = 128 * 1024 * 1024;
  const digest = value => typeof value === "string" && /^[a-f0-9]{64}$/.test(value);
  const valid = (ok, reason = "auditInvalid") => { if (!ok) throw new Error(reason); };
  const string = (v, length = 4096) =>
    typeof v === "string" && v.length <= length && v.trim() !== "" && !/[\0\uD800-\uDFFF]/u.test(v);
  function shape(value, names) {
    valid(value !== null && typeof value === "object" && !Array.isArray(value) &&
      Object.keys(value).length === names.length && names.every(name => Object.hasOwn(value, name)));
  }
  const epoch = /^(?!0000)\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{3})?Z$/;
  function utc(value) {
    if (typeof value !== "string" || !epoch.test(value)) return false;
    const date = new Date(value);
    return Number.isFinite(date.getTime()) &&
      date.toISOString() === (value.length === 20 ? value.slice(0, -1) + ".000Z" : value);
  }
  // Align decimal places using integer arithmetic. Keep every original string for display/export.
  function decimal(value) {
    valid(typeof value === "string" && value.length <= 256 && /^-?\d+(?:\.\d+)?$/.test(value));
    const dot = value.indexOf(".");
    return {n: BigInt(value.replace(".", "")), scale: dot < 0 ? 0 : value.length - dot - 1};
  }
  const zero = () => ({n: 0n, scale: 0});
  function scaleTo(x, places) {
    return x.scale === places ? x.n : x.n * 10n ** BigInt(places - x.scale);
  }
  function add(total, x) {
    const places = Math.max(total.scale, x.scale);
    total.n = scaleTo(total, places) + scaleTo(x, places);
    total.scale = places;
  }
  function equal(a, b) {
    const places = Math.max(a.scale, b.scale);
    valid(scaleTo(a, places) === scaleTo(b, places), "auditTotalsError");
  }
  const fields = ["source", "joined", "assigned", "ambiguous", "unassigned"];
  function check(payload) {
    const linked=!!payload && Object.hasOwn(payload,"documentLinks");
    shape(payload, ["scope", "asOf", "profile", "inputs", "blocked", "issues", "review", "rows", "totals",
      ...(linked ? ["documentLinks"] : [])]);
    const {scope, asOf, profile, inputs, blocked, issues, review, rows, totals} = payload;
    valid(string(scope, 512) && utc(asOf) && string(profile, 1024) &&
      profile.lastIndexOf("@") > 0 && !profile.endsWith("@"));
    valid(Array.isArray(inputs) && inputs.length >= 2 && inputs.length <= 17);
    for (const input of inputs) {
      shape(input, ["name", "sha256"]);
      valid(string(input.name, 1024) && digest(input.sha256));
    }
    valid(Array.isArray(issues) && issues.every(s => string(s) && /^[-A-Za-z0-9_.:]+$/.test(s)) &&
      issues.length === new Set(issues).size && blocked === (issues.length > 0));
    if (review !== null) {
      shape(review, ["reviewer", "reason"]);
      valid(!blocked && string(review.reviewer, 512) && string(review.reason, 512));
    }
    valid(Array.isArray(rows) && rows.length > 0 && rows.length <= 100000 && Array.isArray(totals));
    const ids = new Set(), units = new Map();
    let recipientCount = 0;
    const rowShape = ["id", "source", "unit", "matches", "joined", "distribution", "locators", "recipients"];
    const targetShape = ["assignment", "recipient", "amount"];
    for (const row of rows) {
      const explicit=linked && row && Object.hasOwn(row,"tag");
      shape(row, explicit ? [...rowShape,"tag"] : rowShape);
      if (explicit) valid(string(row.tag,512));
      const {id, source, unit, matches, joined, distribution, locators, recipients} = row;
      valid(string(id) && !ids.has(id) && string(unit, 1024));
      ids.add(id);
      valid(Array.isArray(locators) && locators.length >= 2 && locators.every(item => string(item)));
      valid(Array.isArray(recipients) && matches === recipients.length);
      recipientCount += matches;
      const assigned = distribution === "unique" || distribution === "allocated";
      valid(assigned || (blocked && ["ambiguous", "unassigned"].includes(distribution)));
      if (!assigned) valid(issues.includes(distribution.toUpperCase()));
      valid(distribution === "unassigned" || matches > 0);
      valid(distribution !== "unique" || matches === 1);
      const amount = decimal(source), sum = zero();
      for (const target of recipients) {
        shape(target, targetShape);
        valid(string(target.assignment) && typeof target.recipient === "string");
        const parts = JSON.parse(target.recipient);
        valid(Array.isArray(parts) && parts.length > 0 && parts.every(item =>
          (typeof item === "string" && (blocked || item.trim() !== "")) ||
          typeof item === "boolean" || Number.isFinite(item) || (blocked && item === null)));
        const part = decimal(target.amount);
        if (!assigned) equal(part, amount);
        add(sum, part);
      }
      if (assigned) equal({n: amount.n * BigInt(matches), scale: amount.scale}, decimal(joined));
      if (assigned && !(distribution === "allocated" && blocked && issues.includes("ROUNDING_REMAINDER"))) {
        equal(amount, sum);
      }
      if (!units.has(unit)) units.set(unit, Object.fromEntries(fields.map(k => [k, zero()])));
      const group = units.get(unit);
      add(group.source, amount);
      add(group.joined, decimal(joined));
      add(group[assigned ? "assigned" : distribution], amount);
    }
    valid(totals.length === units.size, "auditTotalsError");
    valid(units.size <= 1 || issues.includes("MULTIPLE_UNITS"));
    for (const total of totals) {
      shape(total, ["id", ...fields]);
      valid(units.has(total.id), "auditTotalsError");
      for (const field of fields) equal(units.get(total.id)[field], decimal(total[field]));
      units.delete(total.id);
    }
    return recipientCount;
  }
  async function inspect(packet) {
    shape(packet, ["schema", "sha256", "payload"]);
    valid(packet.schema === "edwall.audit.review.v1" && digest(packet.sha256));
    const bytes = new TextEncoder().encode(JSON.stringify(packet.payload));
    const overhead = JSON.stringify({...packet, payload: null}).length - 4;
    valid(bytes.length + overhead <= limit, "auditSize");
    const hash = await crypto.subtle.digest("SHA-256", bytes);
    const sha256 = Array.from(new Uint8Array(hash), b => b.toString(16).padStart(2, "0")).join("");
    valid(sha256 === packet.sha256, "auditDigest");
    const total=check(packet.payload);
    if (Object.hasOwn(packet.payload,"documentLinks")) {
      const tags=new Set(packet.payload.rows.map(row=>row.tag ?? row.id));
      await RegisterBridge.open(packet.payload.documentLinks,tags);
    }
    return total;
  }
  async function read(file) {
    valid(file.size <= limit, "auditSize");
    const data = new TextDecoder("utf-8", {fatal: true}).decode(await file.arrayBuffer()).trim();
    const packet = JSON.parse(data);
    // The wire format is compact JSON. Reject duplicate fields and lossy numeric parses.
    valid(data === JSON.stringify(packet));
    return packet;
  }
  function receipt(nonce, sha256, count, status) {
    return {type: "edwall.audit.receipt.v1", nonce, sha256: digest(sha256) ? sha256 : "", count, status};
  }
  function inbox() {
    // Retain only content identities. The UI keeps one current packet in memory.
    const accepted = new Map();
    return async (packet, nonce = "", allowReplace = () => true) => {
      const recipients = await inspect(packet);
      const {sha256, payload} = packet;
      const key = JSON.stringify([payload.scope, new Date(payload.asOf).toISOString()]);
      const prior = accepted.get(key);
      valid(!prior || prior === sha256, "auditConflict");
      if (!allowReplace()) return null;
      accepted.set(key, sha256);
      return {packet, recipients, receipt: receipt(nonce, sha256, payload.rows.length, prior ? "duplicate" : "received")};
    };
  }
  return {inbox, read, receipt, inspect};
})();
