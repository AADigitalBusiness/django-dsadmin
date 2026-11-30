"""Public theme registry — enumerate, version, validate, select, default, active.

Themes are the compiled PLT design-system stylesheets shipped in
``dsadmin/static/dsadmin/css/themes/`` plus any theme a project registers with
:func:`register_theme`. A ``THEME`` value may be a registered theme name, a
stylesheet URL, or a static path ending in ``.css`` (see ``dsadmin.ui.theme_url``
for the historical resolution rules).

    from dsadmin import themes

    themes.available_themes()          # {"admin": Theme(...), ...}
    themes.validate_theme("workbench") # Theme; raises ValueError when invalid
    themes.set_default_theme("admin")  # process-wide default (validated)
    themes.active_theme(request)       # session choice > site setting > default

Per-user selection is stored in the session by ``dsadmin.views.set_theme``
(POST, CSRF-protected, mounted at ``dsadmin/`` via ``dsadmin.urls`` and under
every ``DSAdminSite`` as ``theme/``).
"""

from __future__ import annotations

from dataclasses import dataclass

from django.conf import settings
from django.templatetags.static import static

from .conf import BUILTIN_THEMES, DEFAULTS, get_setting

#: Session key holding the user's theme choice.
SESSION_KEY = "dsadmin:theme"

#: Provenance of the compiled stylesheets shipped in
#: ``dsadmin/static/dsadmin/css/themes/``. ``version`` is the dsadmin release
#: that produced the build; ``source`` describes the design-system input.
THEME_MANIFEST = {
    "source": {
        "package": "@playlovetoys/design-system",
        "repository": "https://github.com/PlayLoveToys/PLT-design-system",
        "branch": "main",
        "built_with": "daisyUI 5.7.50, Tailwind CSS 4.3.4",
        "built_at": "2026-11-05",
    },
    "themes": {
        "admin": {"version": "0.1.0", "dark": False},
        "nocturne": {"version": "0.1.0", "dark": True},
        "workbench": {"version": "0.1.0", "dark": False},
        "unconventionals": {"version": "0.1.0", "dark": False},
        "playlovetoys": {"version": "0.1.0", "dark": False},
    },
}


@dataclass(frozen=True)
class Theme:
    """One selectable theme: a name, its stylesheet resource and its version."""

    name: str
    css: str  # static path or absolute URL
    version: str = ""
    dark: bool = False
    builtin: bool = False

    @property
    def url(self) -> str:
        css = str(self.css)
        if css.startswith(("http://", "https://", "/")):
            return css
        return static(css)


_custom_themes: dict[str, Theme] = {}


def _builtin_themes() -> dict[str, Theme]:
    themes = {}
    for name in BUILTIN_THEMES:
        info = THEME_MANIFEST["themes"].get(name, {})
        themes[name] = Theme(
            name=name,
            css=f"dsadmin/css/themes/{name}.css",
            version=str(info.get("version", "")),
            dark=bool(info.get("dark", name == "nocturne")),
            builtin=True,
        )
    return themes


def register_theme(name, css, *, version="", dark=False) -> Theme:
    """Register a project theme so it can be selected by name.

    ``css`` is a static path or an absolute URL. Raises ``ValueError`` when the
    name is empty or collides with a built-in theme.
    """
    name = str(name).strip()
    css = str(css).strip()
    if not name:
        raise ValueError("Theme name must not be empty.")
    if not css:
        raise ValueError(f"Theme {name!r} needs a stylesheet (static path or URL).")
    if name in BUILTIN_THEMES:
        raise ValueError(f"Theme name {name!r} is reserved by a built-in theme.")
    if name in _custom_themes:
        raise ValueError(f"Theme {name!r} is already registered.")
    theme = Theme(name=name, css=css, version=str(version), dark=bool(dark), builtin=False)
    _custom_themes[name] = theme
    return theme


def unregister_theme(name) -> None:
    _custom_themes.pop(str(name), None)


def _ad_hoc_theme(value) -> Theme:
    """A ``THEME`` value that is a URL or a static ``.css`` path, not a name."""
    value = str(value)
    return Theme(name=value, css=value, version="", dark=False, builtin=False)


def get_theme(value) -> Theme | None:
    """Resolve a ``THEME`` value to a :class:`Theme`, or ``None`` when unknown."""
    if value is None:
        return None
    value = str(value)
    if not value:
        return None
    builtin = _builtin_themes()
    if value in builtin or value in _custom_themes:
        return builtin.get(value) or _custom_themes[value]
    if value.startswith(("http://", "https://", "/")) or value.endswith(".css"):
        return _ad_hoc_theme(value)
    return None


def is_valid_theme(value) -> bool:
    return get_theme(value) is not None


def validate_theme(value) -> Theme:
    """Like :func:`get_theme` but raises ``ValueError`` for unknown names."""
    theme = get_theme(value)
    if theme is None:
        known = ", ".join(sorted(available_themes()))
        raise ValueError(f"Unknown theme {value!r}. Available themes: {known}")
    return theme


def available_themes() -> dict[str, Theme]:
    """Every selectable theme: built-in plus registered, sorted by name."""
    themes = _builtin_themes()
    themes.update(_custom_themes)
    return dict(sorted(themes.items()))


def set_default_theme(name) -> Theme:
    """Set the process-wide default theme (validated). Affects new requests
    that have no session choice and no site/``DSADMIN["THEME"]`` override."""
    theme = validate_theme(name)
    DEFAULTS["THEME"] = str(name)
    return theme


def default_theme() -> str:
    """The configured default theme name (``DSADMIN["THEME"]`` / ``DEFAULTS``)."""
    return str(DEFAULTS["THEME"])


def active_theme(request=None, site=None) -> Theme:
    """The theme in effect for ``request``.

    Precedence: the user's session choice (set via ``set_theme``) > the site's
    ``THEME`` option > ``settings.DSADMIN["THEME"]`` > the built-in default.
    An invalid session value is ignored; an invalid configured value falls
    back to the default with a logged warning (the ``dsadmin.W003`` system
    check reports it at startup).
    """
    if request is not None:
        session = getattr(request, "session", None)
        if session is not None:
            chosen = session.get(SESSION_KEY)
            if chosen:
                theme = get_theme(chosen)
                if theme is not None:
                    return theme
    value = get_setting("THEME", site)
    theme = get_theme(value)
    if theme is None:
        import logging

        logging.getLogger("dsadmin").warning("Unknown THEME %r; falling back to %r.", value, DEFAULTS["THEME"])
        theme = validate_theme(DEFAULTS["THEME"])
    return theme


def theme_source(request=None, site=None) -> str:
    """Where :func:`active_theme` got its value: ``"session"``, ``"site"``,
    ``"settings"`` or ``"default"``."""
    if request is not None:
        session = getattr(request, "session", None)
        if session is not None and session.get(SESSION_KEY) and is_valid_theme(session[SESSION_KEY]):
            return "session"
    if site is not None and "theme" in getattr(site, "ds_options", {}):
        return "site"
    user = getattr(settings, "DSADMIN", None) or {}
    if "THEME" in user:
        return "settings"
    return "default"
