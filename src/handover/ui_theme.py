"""Shared HTML preferences/theme helpers for the Handover Server pages."""

import base64
import hashlib
import re
from urllib.parse import parse_qs


def case_label(case, language):
    """Keep original identities in the records and translate the built-in training case only."""
    scope = case.scope
    if (scope.case_id, scope.revision, scope.rule_version) == ("SERVER-HO3", "AU-02", "STD-01"):
        # The exercise can be bound to a registered Standard publication. Keep its
        # generated storage key in the record, and retain user-assigned project names.
        training = case.project == "HO-SYN-01" or re.fullmatch(r"[0-9a-f]{32}", case.project)
        if language == "ru":
            project = "Учебный проект" if training else f"Проект {case.project}"
            return project + " · Данные проверки, редакция 2 · Требования, редакция 1"
        project = "Sample project" if training else f"Project {case.project}"
        return project + " · Review revision 2 · Requirements revision 1"
    if scope.case_id == "SERVER-HO3":
        return (f"Проект {case.project} · Редакция {scope.revision} · Требования {scope.rule_version}"
                if language == "ru" else f"Project {case.project} · Revision {scope.revision} · Requirements {scope.rule_version}")
    return " · ".join((case.project, scope.case_id, scope.revision, scope.rule_version))

THEMES = ("auto", "light", "dark")
_LANGS = ("en", "ru")

# Same dark palette as portable/tokens.css.  The Server uses data-theme=light
# when no explicit preference was requested; auto asks the device setting.
DARK_VARIABLES = (
    "color-scheme:dark;--focus:#86d1f7;--bluebg:#183d53;--select3d:#ff8a4e;"
    "--paper:#101f20;--surface:#162829;--ink:#e1eee5;--muted:#abc1b8;"
    "--line:#394f4e;--wash:#1a3131;--accent:#a7ddc4;--on:#102b25;"
    "--active:#ffb685;--link:#a6dfcb;--tint:#22433f;--sheet:#14292b;"
    "--tone:#244443;--dim:#ffab75;--rule:#7a9a92;--grid:#8edec514;"
    "--good:#94dfbd;--goodbg:#204139;--warn:#ffcf87;--warnbg:#49371e;"
    "--bad:#ffb19b;--badbg:#512f2a;"
)
AUTO_DARK_CSS = (
    '@media screen and (prefers-color-scheme: dark){:root[data-theme="auto"]{' + DARK_VARIABLES + "}}"
)
THEME_LABELS = {
    "en": {"label": "Theme", "auto": "Auto", "light": "Light", "dark": "Dark"},
    "ru": {"label": "Тема", "auto": "Авто", "light": "Светлая", "dark": "Тёмная"},
}


def parse_preferences(environ):
    """Return safe (lang, theme) from the query; defaults to Atlas Light."""
    qs = parse_qs(environ.get("QUERY_STRING", ""), keep_blank_values=True)
    lang = qs.get("lang", ["en"])[0]
    if lang not in _LANGS:
        lang = "en"
    theme = qs.get("theme", ["light"])[0]
    if theme not in THEMES:
        theme = "light"
    return lang, theme


def theme_suffix(theme):
    return "" if theme == "light" else "&theme=" + theme


def display_query(environ):
    """Forward only validated display choices after a POST, including explicit Light."""
    language, theme = parse_preferences(environ)
    fields = parse_qs(environ.get("QUERY_STRING", ""), keep_blank_values=True)
    ui = fields.get("ui", [""])[0]
    query = "?lang=" + language
    if "theme" in fields:
        query += "&theme=" + theme
    if ui in ("atlas", "eims", "studio"):
        query += "&ui=" + ui
    return query


def theme_links(path, language, theme, *, suffix=""):
    """Query-based theme selector links (no script required)."""
    labels = THEME_LABELS[language]
    out = []
    for option in ("light", "dark", "auto"):
        href = path + "?lang=" + language + "&theme=" + option + suffix
        out.append('<a href="' + href + '"' + (' aria-current="true"' if option == theme else "")
                   + ">" + labels[option] + "</a>")
    title = "Интерфейс" if language == "ru" else "Interface"
    compact = "Компактно" if language == "ru" else "Compact"
    return ('<label>' + title + ' <select id="interface"><option value="atlas">Atlas</option>'
            '<option value="eims">EIMS</option><option value="studio">Spatial Studio</option></select></label> '
            '<label class="studio-tools"><input id="studio-density" type="checkbox"> ' + compact + '</label> '
            '<span id="theme-options">' + labels["label"] + ": " + " · ".join(out)
            + "</span><script>" + _PREFERENCES + "</script>")


# This is a constant, never interpolated with server or user input.
_PREFERENCES = '''(function preferences() {
  const root = document.documentElement;
  const control = document.getElementById("interface");
  const params = new URLSearchParams(location.search);
  const saved = k => { try { return localStorage.getItem(k); } catch { return null; } };
  const save = (k,v) => { try { localStorage.setItem(k,v); } catch {} };
  const ui = params.get("ui");
  const supported = ["atlas","eims","studio"];
  const choice = supported.includes(ui) ? ui : saved("edwall.interface.v1");
  control.value = supported.includes(choice) ? choice : "atlas";
  const compact = document.getElementById("studio-density");
  const density = "edwall.studio.density.v1";
  compact.checked = saved(density) === "compact";
  function setDensity() {
    if (control.value === "studio") root.dataset.density = compact.checked ? "compact" : "normal";
    else delete root.dataset.density;
  }
  setDensity();
  compact.addEventListener("change", () => {
    setDensity();
    save(density, root.dataset.density);
  });
  root.dataset.interface = control.value;
  const themes = [...document.querySelectorAll("#theme-options a")];
  const mode = link => new URL(link.href).searchParams.get("theme") || "light";
  function sync() {
    setDensity();
    compact.parentElement.hidden = control.value !== "studio";
    for (const link of themes) {
      if (mode(link) === root.dataset.theme) link.setAttribute("aria-current","true");
      else link.removeAttribute("aria-current");
    }
    for (const field of document.querySelectorAll('input[type=hidden][name=theme]')) field.value = root.dataset.theme;
    for (const field of document.querySelectorAll('form[method=get] input[type=hidden][name=ui]')) field.value = control.value;
    // The POST body is a strict business contract. Update only the local URL.
    for (const form of document.querySelectorAll("form[method=post][action]")) {
      // The decision form has a control named "action" that shadows form.action.
      const url = new URL(form.getAttribute("action"), location.href);
      if (url.origin !== location.origin || (!url.searchParams.has("lang") && url.pathname !== "/logout")) continue;
      url.searchParams.set("lang",root.lang);
      url.searchParams.set("theme",root.dataset.theme);
      url.searchParams.set("ui",control.value);
      form.setAttribute("action", url.pathname + url.search);
    }
    for (const link of document.querySelectorAll("a[href]")) {
      if (link.getAttribute("href").startsWith("#")) continue;
      const url = new URL(link.href);
      if (url.origin !== location.origin || !url.searchParams.has("lang")) continue;
      if (!themes.includes(link)) url.searchParams.set("theme",root.dataset.theme);
      url.searchParams.set("ui",control.value);
      link.href = url;
    }
  }
  function apply() {
    const url = new URL(location.href);
    url.searchParams.set("theme",root.dataset.theme);
    url.searchParams.set("ui",control.value);
    history.replaceState(history.state,"",url);
    sync();
  }
  control.addEventListener("change", () => {
    root.dataset.interface = control.value;
    save("edwall.interface.v1",control.value);
    apply();
  });
  const preferred = saved("edwall.handover.scheme.v1");
  if (!params.has("theme")) root.dataset.theme = ["light","dark"].includes(preferred) ? preferred : "auto";
  for (const link of themes) link.addEventListener("click", e => {
    if (e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    root.dataset.theme = mode(link);
    save("edwall.handover.scheme.v1", root.dataset.theme);
    apply();
  });
  function ready() {
    sync();
    const link = document.querySelector("a[data-language]");
    const form = document.querySelector("textarea[name=notes]")?.form;
    if (!link || !form?.elements.outcome || !form.elements.packageSha256) return;
    let busy = false;
    link.addEventListener("click", async event => {
      if (event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) return;
      event.preventDefault();
      if (busy) return;
      busy = true;
      const target = new URL(link.href);
      try {
        // Read the other language with current permissions. The draft stays in this tab.
        const reply = await fetch(target, {mode:"same-origin", redirect:"error", cache:"no-store"});
        if (!reply.ok) return location.replace(target);
        const page = new DOMParser().parseFromString(await reply.text(), "text/html");
        if (!form.isConnected) return;
        const next = page.querySelector("textarea[name=notes]")?.form;
        if (next?.elements.packageSha256?.value !== form.elements.packageSha256.value ||
            !next?.elements.outcome || page.documentElement.lang !== target.searchParams.get("lang")) {
          return location.replace(target);
        }
        next.elements.outcome.value = form.elements.outcome.value;
        next.elements.notes.value = form.elements.notes.value;
        const positions = [...document.querySelectorAll("main details")].map(item => item.open);
        page.querySelectorAll("main details").forEach((item,i) => {item.open = !!positions[i];});
        page.querySelectorAll("script").forEach(item => item.remove());
        root.lang = page.documentElement.lang;
        target.searchParams.set("theme",root.dataset.theme);
        target.searchParams.set("ui",control.value);
        history.replaceState(history.state,"",target);
        document.title = page.title;
        document.body.replaceWith(page.body);
        preferences();
        document.querySelector("a[data-language]").focus({preventScroll:true});
      } catch {
        busy = false;
        link.parentElement.querySelector("[role=status]")?.remove();
        const message = document.createElement("span");
        message.setAttribute("role","status");
        message.textContent = root.lang === "ru" ? "Не удалось сменить язык. Повторите попытку." :
          "Could not change language. Please try again.";
        link.after(message);
      }
    });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded",ready,{once:true});
  else ready();
})();'''
_DIGEST = base64.b64encode(hashlib.sha256(_PREFERENCES.encode()).digest()).decode("ascii")
PAGE_CSP = ("default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; "
            "script-src 'sha256-" + _DIGEST + "'")
AUTO_DARK_CSS += (
    " #interface,#theme-options a {box-sizing:border-box;min-height:44px;padding:.45rem;"
    "font:inherit;color:var(--link);background:var(--surface);display:inline-flex;align-items:center}"
    " #theme-options a[aria-current]{font-weight:bold;background:var(--tint)}"
    " @media(pointer:coarse){#interface,#theme-options a{min-height:48px}}"
)
