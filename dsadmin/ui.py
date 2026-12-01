"""Builds the ``dsadmin`` template context (layout, theme, branding, navigation).

Used by ``DSAdminSite.each_context`` and, as a fallback, by the
``{% dsadmin_ui %}`` tag so that a plain ``AdminSite`` also renders with the
design system (automatic navigation, default theme).
"""

from __future__ import annotations

from django.contrib import admin
from django.templatetags.static import static
from django.urls import NoReverseMatch, reverse

from .conf import BUILTIN_THEMES, get_setting
from .navigation import _check_permission, build_navigation
from .themes import active_theme, available_themes, get_theme, theme_source, validate_theme


def theme_url(theme):
    """Resolve a ``THEME`` value (theme name, URL or static ``.css`` path) to a URL."""
    resolved = get_theme(theme)
    return resolved.url if resolved else None


def asset_url(value):
    if not value:
        return None
    value = str(value)
    if value.startswith(("http://", "https://", "/", "data:")):
        return value
    return static(value)


def _call(value, request):
    return value(request) if callable(value) else value


ENV_TONES = {
    "neutral": "d-badge-ghost",
    "info": "d-badge-info",
    "success": "d-badge-success",
    "warning": "d-badge-warning",
    "error": "d-badge-error",
}


def build_ui(request, site=None, available_apps=None, has_permission=None, site_name=None):
    def s(key):
        return get_setting(key, site)

    if site_name is None:
        site_name = getattr(site, "name", None)
    if site_name is None:
        match = getattr(request, "resolver_match", None)
        site_name = (match.namespace if match and match.namespace else "admin")

    def url(name, **kw):
        try:
            return reverse(f"{site_name}:{name}", kwargs=kw or None)
        except NoReverseMatch:
            return None

    title = s("SITE_TITLE") or getattr(site, "site_title", None) or "Admin"
    header = s("SITE_HEADER") or getattr(site, "site_header", None) or title

    env = _call(s("ENVIRONMENT"), request)
    environment = None
    if env:
        label, tone = (env, "warning") if isinstance(env, str) else (env[0], env[1] if len(env) > 1 else "warning")
        environment = {"label": label, "class": ENV_TONES.get(tone, ENV_TONES["warning"])}

    dark = s("DARK_THEME")
    color_mode = s("COLOR_MODE") if s("COLOR_MODE") in ("auto", "light", "dark") else "auto"
    if not dark:
        color_mode = "light"

    if has_permission is None:
        has_permission = bool(site.has_permission(request)) if site is not None and request is not None else False

    navigation = []
    if has_permission:
        if available_apps is None:
            available_apps = site.get_app_list(request) if site is not None else []
        navigation = build_navigation(site, request, available_apps, s("NAVIGATION"), site_name=site_name)

    user_links = []
    for link in s("USER_LINKS") or []:
        if not _check_permission(request, link.get("permission")):
            continue
        href = link.get("url") or (url(link["view"]) if link.get("view") else None)
        if href:
            user_links.append({"label": link["label"], "url": href, "icon": link.get("icon", "link")})

    search_enabled = bool(s("SEARCH")) and has_permission and getattr(site, "_ds_search_enabled", False)

    active = active_theme(request, site) if request is not None else validate_theme(s("THEME"))
    dark_obj = get_theme(dark) if dark else None
    themes_list = [
        {
            "name": t.name,
            "label": t.name.replace("-", " ").replace("_", " ").capitalize(),
            "version": t.version,
            "url": t.url,
            "dark": t.dark,
            "builtin": t.builtin,
            "active": t.name == active.name,
        }
        for t in available_themes().values()
    ]
    theme_set = None
    candidates = []
    if not has_permission:
        candidates.append("dsadmin:set_theme")  # site pages: root endpoint first (no staff required)
    if site_name:
        candidates.append(f"{site_name}:dsadmin_theme")
    if has_permission:
        candidates.append("dsadmin:set_theme")
    for candidate in candidates:
        try:
            theme_set = reverse(candidate)
            break
        except NoReverseMatch:
            continue

    return {
        "site_name": site_name,
        "title": title,
        "header": header,
        "subheader": s("SITE_SUBHEADER"),
        "logo": asset_url(_call(s("LOGO"), request)),
        "logo_dark": asset_url(_call(s("LOGO_DARK"), request)),
        "favicon": asset_url(s("FAVICON")),
        "environment": environment,
        "theme": active.name,
        "theme_url": active.url,
        "theme_version": active.version,
        "theme_source": theme_source(request, site) if request is not None else "default",
        "themes": themes_list,
        "theme_set_url": theme_set,
        "dark_theme": dark_obj.name if dark_obj else None,
        "dark_theme_url": dark_obj.url if dark_obj else None,
        "color_mode": color_mode,
        "show_theme_toggle": bool(s("SHOW_THEME_TOGGLE")) and bool(dark),
        "font_css": [asset_url(u) for u in s("FONT_CSS") or []],
        "extra_css": [asset_url(u) for u in s("EXTRA_CSS") or []],
        "extra_js": [asset_url(u) for u in s("EXTRA_JS") or []],
        "navigation": navigation,
        "sidebar_collapsible": bool(s("SIDEBAR_COLLAPSIBLE")),
        "search_url": url("dsadmin_search") if search_enabled else None,
        "index_url": url("index") or "/",
        "user_links": user_links,
        "builtin_themes": BUILTIN_THEMES,
        "is_dsadmin_site": bool(getattr(site, "_dsadmin_site", False)),
        "is_site_page": False,
    }


def _site_home_url():
    """Brand/home link for site pages: the ``home`` URL when it exists, else SITE_URL."""
    try:
        return reverse("home")
    except NoReverseMatch:
        pass
    site_url = get_setting("SITE_URL", None)
    return str(site_url) if site_url else "/"


def build_site_ui(request):
    """UI context for non-admin pages: the same visual contract as the admin
    (active theme, branding, layout fragments, components), with navigation
    built from the public module registry (``dsadmin.modules``) instead of the
    admin app list. Used by ``{% dsadmin_site_ui %}`` and the
    ``dsadmin/site/base.html`` layout."""
    # Site pages belong to the host's admin site, not to the URL namespace of
    # the app being viewed: with e.g. an "aad_docs:index" route, taking the
    # request namespace would make that module root the "site index", which only
    # matches exactly, so it would lose its active state on sub-pages.
    ui = build_ui(request, site=None, available_apps=[], has_permission=False, site_name=admin.site.name)
    ui["navigation"] = build_navigation(None, request, [], spec=[{"modules": "*"}], site_name=ui["site_name"])
    ui["is_site_page"] = True
    ui["search_url"] = None
    ui["index_url"] = _site_home_url()
    return ui
