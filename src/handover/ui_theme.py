"""Shared HTML preferences/theme helpers for the Handover Server pages."""

from urllib.parse import parse_qs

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
    '@media (prefers-color-scheme: dark){:root[data-theme="auto"]{' + DARK_VARIABLES + "}}"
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


def theme_links(path, language, theme):
    """Query-based theme selector links (no script required)."""
    labels = THEME_LABELS[language]
    out = []
    for option in ("light", "dark", "auto"):
        href = path + "?lang=" + language + ("&theme=" + option if option != "light" else "")
        out.append('<a href="' + href + '"' + (' aria-current="true"' if option == theme else "")
                   + ">" + labels[option] + "</a>")
    return labels["label"] + ": " + " · ".join(out)
