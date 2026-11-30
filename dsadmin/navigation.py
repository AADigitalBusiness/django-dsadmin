"""Sidebar navigation.

Navigation is declared as plain data (dicts) so it can live in settings::

    DSADMIN = {
        "NAVIGATION": [
            {"label": "Overview", "items": [
                {"label": "Dashboard", "view": "index", "icon": "dashboard"},
                {"page": "reports"},                       # registered AdminPage
            ]},
            {"label": "Catalog", "icon": "box", "items": [
                {"model": "catalog.product"},              # label/url/permission from the admin
                {"model": "catalog.category", "icon": "folder"},
            ]},
            {"apps": "*"},                                 # remaining apps, automatic
            {"label": "Help", "items": [
                {"label": "Docs", "url": "https://example.com", "external": True},
            ]},
        ],
    }

Rules:

* ``model`` items appear only if the model is registered on the site *and* the
  user can view/change it (they are resolved from ``AdminSite.get_app_list``,
  so ModelAdmin permission hooks apply).
* ``page`` items appear only if the page's ``permission`` check passes.
* ``module`` items (``{"module": "myapp"}`` or ``{"module": "myapp", "page": "status"}``)
  come from the public module registry (``dsadmin.modules``) and appear only if
  the module's/page's ``permission`` and ``visible`` checks pass.
* ``url``/``view`` items accept ``permission`` (a perm string or
  ``callable(request) -> bool``). A ``view`` without a namespace is resolved
  against the root URLconf first, then against the site namespace.
* ``{"apps": "*"}`` splices one group per app not already referenced;
  ``{"apps": ["auth", "sites"]}`` limits it to those apps.
* ``{"modules": "*"}`` splices one group per registered module;
  ``{"modules": ["myapp"]}`` limits it to those modules.
* Groups with no visible items are dropped.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from django.urls import NoReverseMatch, reverse

from . import modules as module_registry

APP_ICONS = {
    "auth": "shield",
    "sites": "external",
    "admin": "history",
}


@dataclass
class NavItem:
    label: str
    url: str
    icon: str | None = None
    badge: Any = None
    external: bool = False
    active: bool = False
    key: str = ""


@dataclass
class NavGroup:
    label: str
    items: list[NavItem] = field(default_factory=list)
    icon: str | None = None
    key: str = ""
    collapsible: bool = True

    @property
    def active(self):
        return any(i.active for i in self.items)


def _check_permission(request, permission) -> bool:
    if permission is None:
        return True
    if callable(permission):
        return bool(permission(request))
    if isinstance(permission, (list, tuple)):
        return request.user.has_perms(permission)
    return request.user.has_perm(permission)


def _resolve(value, request):
    return value(request) if callable(value) else value


def _visible(request, value) -> bool:
    """A ``visible`` flag: bool or ``callable(request) -> bool``."""
    return bool(_resolve(value, request))


class NavigationBuilder:
    def __init__(self, site, request, app_list, site_name=None):
        self.site = site
        self.site_name = site_name or getattr(site, "name", "admin")
        self.request = request
        self.app_list = app_list or []
        self.models = {}
        for app in self.app_list:
            for model in app["models"]:
                key = f"{app['app_label']}.{model['object_name']}".lower()
                self.models[key] = (app, model)
        self.used_models = set()

    # -- items -------------------------------------------------------------
    def model_item(self, spec):
        key = spec["model"].lower()
        if key not in self.models:
            return None
        app, model = self.models[key]
        url = model.get("admin_url")
        if not url:
            return None
        self.used_models.add(key)
        return NavItem(
            label=str(spec.get("label") or model["name"]),
            url=url,
            icon=spec.get("icon"),
            badge=_resolve(spec.get("badge"), self.request),
            key=key,
        )

    def page_item(self, spec):
        pages = getattr(self.site, "_ds_pages", {})
        page = pages.get(spec["page"])
        if page is None or not page.has_permission(self.request) or not page.is_visible(self.request):
            return None
        return NavItem(
            label=str(spec.get("label") or page.title),
            url=page.url(self.site),
            icon=spec.get("icon") or page.icon,
            badge=_resolve(spec.get("badge"), self.request),
            key=f"page:{page.slug}",
        )

    def module_page(self, module, page):
        if not _check_permission(self.request, page.permission) or not _visible(self.request, page.visible):
            return None
        url = page.resolve_url()
        if url is None:
            return None
        return NavItem(
            label=str(page.title),
            url=url,
            icon=page.icon,
            badge=_resolve(page.badge, self.request),
            external=bool(page.external),
            key=f"module:{module.id}:{page.id}",
        )

    def module_item(self, spec):
        module = module_registry.get_module(spec["module"])
        if module is None:
            return None
        if not _check_permission(self.request, module.permission) or not _visible(self.request, module.visible):
            return None
        page_id = spec.get("page")
        if page_id is not None:
            page = next((p for p in module.pages if p.id == page_id), None)
            if page is None:
                return None
            return self.module_page(module, page)
        url = module.resolve_url()
        if url is None:
            return None
        return NavItem(
            label=str(spec.get("label") or module.title),
            url=url,
            icon=spec.get("icon") or module.icon,
            badge=_resolve(spec.get("badge"), self.request),
            key=f"module:{module.id}",
        )

    def link_item(self, spec):
        if not _check_permission(self.request, spec.get("permission")):
            return None
        url = spec.get("url")
        if url is None and spec.get("view"):
            view = str(spec["view"])
            # Root-namespace names resolve against the project URLconf first;
            # bare names fall back to the admin site namespace.
            candidates = [view] if ":" in view else [view, f"{self.site_name}:{view}"]
            for candidate in candidates:
                try:
                    url = reverse(candidate, kwargs=spec.get("kwargs") or None)
                    break
                except NoReverseMatch:
                    continue
            if url is None:
                return None
        if url is None:
            return None
        return NavItem(
            label=str(spec["label"]),
            url=str(_resolve(url, self.request)),
            icon=spec.get("icon"),
            badge=_resolve(spec.get("badge"), self.request),
            external=bool(spec.get("external")),
            key=spec.get("key") or str(spec["label"]),
        )

    def item(self, spec):
        if isinstance(spec, NavItem):
            return spec
        if "model" in spec:
            return self.model_item(spec)
        if "module" in spec:  # before "page": a module sub-item spec has both keys
            return self.module_item(spec)
        if "page" in spec:
            return self.page_item(spec)
        return self.link_item(spec)

    # -- groups --------------------------------------------------------------
    def app_groups(self, apps="*"):
        groups = []
        for app in self.app_list:
            if apps != "*" and app["app_label"] not in apps:
                continue
            items = []
            for model in app["models"]:
                key = f"{app['app_label']}.{model['object_name']}".lower()
                if key in self.used_models or not model.get("admin_url"):
                    continue
                items.append(NavItem(label=str(model["name"]), url=model["admin_url"], key=key))
            if items:
                groups.append(
                    NavGroup(
                        label=str(app["name"]),
                        items=items,
                        icon=APP_ICONS.get(app["app_label"], "folder"),
                        key=f"app:{app['app_label']}",
                    )
                )
        return groups

    def module_groups(self, modules="*"):
        """Navigation groups built from registered modules, permission-filtered.

        Each module contributes its root item (when it declares a route) plus
        one item per visible, permitted page — its subordinate pages. Modules
        that declare the same ``group`` label merge into a single NavGroup.
        """
        grouped: dict[str, list] = {}
        icons: dict[str, str] = {}
        for module in module_registry.modules().values():
            if modules != "*" and module.id not in modules:
                continue
            if not _check_permission(self.request, module.permission) or not _visible(self.request, module.visible):
                continue
            items = []
            root = self.module_item({"module": module.id})
            if root is not None:
                items.append(root)
            for page in sorted(module.pages, key=lambda p: p.order):  # stable: declaration order breaks ties
                item = self.module_page(module, page)
                if item is not None:
                    items.append(item)
            if not items:
                continue
            label = str(module.group or module.title)
            grouped.setdefault(label, []).extend(items)
            icons.setdefault(label, module.icon)
        return [
            # Module groups are the platform menu: open on every page, so the
            # sidebar does not change shape between them.
            NavGroup(label=label, items=items, icon=icons.get(label, "layers"), key=f"modules:{label}",
                     collapsible=False)
            for label, items in grouped.items()
        ]

    def page_groups(self, exclude=()):
        pages = [
            p
            for p in getattr(self.site, "_ds_pages", {}).values()
            if p.slug not in exclude and p.in_navigation and p.has_permission(self.request) and p.is_visible(self.request)
        ]
        grouped: dict[str, list] = {}
        for page in sorted(pages, key=lambda p: (p.order, str(p.title))):
            grouped.setdefault(str(page.group or "Pages"), []).append(page)
        return [
            NavGroup(
                label=label,
                items=[
                    NavItem(label=str(p.title), url=p.url(self.site), icon=p.icon, key=f"page:{p.slug}")
                    for p in items
                ],
                icon="layers",
                key=f"pages:{label}",
            )
            for label, items in grouped.items()
        ]

    def build(self, spec):
        if spec is None:
            groups = self.page_groups() + self.module_groups() + self.app_groups()
        else:
            groups = []
            deferred = []  # splices resolve after explicit items are claimed
            referenced_pages = set()
            for group_spec in spec:
                splice = None
                if "apps" in group_spec:
                    splice = ("apps", group_spec["apps"])
                elif "modules" in group_spec:
                    splice = ("modules", group_spec["modules"])
                if splice is not None:
                    placeholder = NavGroup(label=f"__{splice[0]}__")
                    groups.append(placeholder)
                    deferred.append((placeholder, splice))
                    continue
                if not _check_permission(self.request, group_spec.get("permission")):
                    continue
                items = []
                for item_spec in group_spec.get("items", []):
                    if isinstance(item_spec, dict) and "page" in item_spec:
                        referenced_pages.add(item_spec["page"])
                    item = self.item(item_spec)
                    if item is not None:
                        items.append(item)
                groups.append(
                    NavGroup(
                        label=str(group_spec.get("label", "")),
                        items=items,
                        icon=group_spec.get("icon"),
                        key=group_spec.get("key") or str(group_spec.get("label", "")),
                        collapsible=group_spec.get("collapsible", True),
                    )
                )
            expanded = []
            for g in groups:
                match = next((d for d in deferred if d[0] is g), None)
                if match:
                    kind, arg = match[1]
                    if kind == "apps":
                        expanded.extend(self.app_groups(arg))
                    else:
                        expanded.extend(self.module_groups(arg))
                else:
                    expanded.append(g)
            groups = expanded
        groups = [g for g in groups if g.items]
        self.mark_active(groups)
        return groups

    def mark_active(self, groups):
        """Highlight the item whose URL is the longest prefix of the current path.

        The site index only matches exactly (every admin URL starts with it).
        """
        path = self.request.path
        index = self._index_url()
        best, best_len = None, -1
        for g in groups:
            for item in g.items:
                if item.external or not item.url:
                    continue
                url = item.url.split("?")[0]
                # The admin index and the project root only match exactly.
                matches = path == url or (url not in (index, "/") and url.endswith("/") and path.startswith(url))
                if matches and len(url) > best_len:
                    best, best_len = item, len(url)
        if best is not None:
            best.active = True

    def _index_url(self):
        try:
            return reverse(f"{self.site_name}:index")
        except NoReverseMatch:
            return "/"


def build_navigation(site, request, app_list, spec=None, site_name=None):
    spec = _resolve(spec, request)
    return NavigationBuilder(site, request, app_list, site_name=site_name).build(spec)
