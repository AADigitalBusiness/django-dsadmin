"""Public module registry — functional modules declare themselves once and the
presentation engine (admin sidebar *and* site pages) builds navigation from
these declarations, respecting each user's effective permissions.

A module declares an identifier, title, icon, route, navigation group, order,
permissions, visibility, its template/component and subordinate pages::

    # apps/myapp/apps.py
    from dsadmin.modules import Module, ModulePage

    class MyAppConfig(AppConfig):
        name = "apps.myapp"
        dsadmin_modules = (
            Module(
                id="myapp",
                title="My app",
                icon="box",
                group="Modules",
                order=10,
                view="myapp:index",                      # module root route
                permission=lambda request: request.user.is_authenticated,
                pages=(
                    ModulePage(id="status", title="Status", view="myapp:status", icon="chart"),
                    ModulePage(id="settings", title="Settings", view="myapp:settings",
                               permission="myapp.change_settings"),
                ),
            ),
        )

``dsadmin_modules`` on any ``AppConfig`` is discovered automatically when the
``dsadmin`` app loads. Modules can also be registered in code::

    from dsadmin import modules

    modules.register_module(id="reports", title="Reports", view="reports:index")
    modules.modules()          # {"reports": Module(...), ...}

``permission`` accepts a permission string, a list of them, or a
``callable(request) -> bool`` (same rules as navigation items). ``visible``
accepts a bool or a callable. ``view`` may be a root-namespace URL name
(``"home"``) or a namespaced one (``"admin:index"``); ``url`` is used verbatim.
``template``/``component`` are declarative metadata for the module's page
(a Django template or an island component name) so other tooling can render
the module without duplicating its declaration.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from django.core.exceptions import ImproperlyConfigured
from django.urls import NoReverseMatch, reverse


@dataclass
class ModulePage:
    """A page subordinate to a module (or a standalone navigation entry)."""

    id: str
    title: str
    icon: str = "file"
    url: str | None = None
    view: str | None = None
    kwargs: dict | None = None
    external: bool = False
    order: int = 0
    permission: Any = None
    visible: Any = True
    badge: Any = None
    template: str | None = None
    component: str | None = None
    children: list["ModulePage"] = field(default_factory=list)

    def resolve_url(self) -> str | None:
        if self.url:
            return str(self.url)
        if self.view:
            try:
                return reverse(str(self.view), kwargs=self.kwargs or None)
            except NoReverseMatch:
                return None
        return None

    @classmethod
    def from_spec(cls, spec) -> "ModulePage":
        if isinstance(spec, cls):
            return spec
        if not isinstance(spec, dict):
            raise ImproperlyConfigured(f"ModulePage spec must be a ModulePage or dict, got {type(spec).__name__}")
        known = {f for f in cls.__dataclass_fields__}
        unknown = set(spec) - known
        if unknown:
            raise ImproperlyConfigured(f"Unknown ModulePage keys: {', '.join(sorted(unknown))}")
        children = [cls.from_spec(c) for c in spec.get("children", ())]
        kwargs = dict(spec)
        kwargs["children"] = children
        return cls(**kwargs)


@dataclass
class Module:
    """A functional module participating in the platform interface."""

    id: str
    title: str
    icon: str = "layers"
    group: str | None = None  # navigation group label; None -> the module's own title
    url: str | None = None
    view: str | None = None
    kwargs: dict | None = None
    order: int = 0
    permission: Any = None
    visible: Any = True
    template: str | None = None
    component: str | None = None
    pages: list[ModulePage] = field(default_factory=list)

    def resolve_url(self) -> str | None:
        if self.url:
            return str(self.url)
        if self.view:
            try:
                return reverse(str(self.view), kwargs=self.kwargs or None)
            except NoReverseMatch:
                return None
        return None

    @classmethod
    def from_spec(cls, spec) -> "Module":
        if isinstance(spec, cls):
            return spec
        if not isinstance(spec, dict):
            raise ImproperlyConfigured(f"Module spec must be a Module or dict, got {type(spec).__name__}")
        known = {f for f in cls.__dataclass_fields__}
        unknown = set(spec) - known
        if unknown:
            raise ImproperlyConfigured(f"Unknown Module keys: {', '.join(sorted(unknown))}")
        kwargs = dict(spec)
        kwargs["pages"] = [ModulePage.from_spec(p) for p in spec.get("pages", ())]
        return cls(**kwargs)


_REGISTRY: dict[str, Module] = {}


def register_module(module=None, **kwargs) -> Module:
    """Register a module from a :class:`Module`, a spec dict, or keywords::

        modules.register_module(id="reports", title="Reports", view="reports:index")
        modules.register_module({"id": "reports", "title": "Reports", "view": "reports:index"})
    """
    if module is None:
        module = Module(**kwargs)
    elif isinstance(module, dict):
        module = Module.from_spec(module)
    if not isinstance(module, Module):
        raise ImproperlyConfigured(f"register_module expects a Module or dict, got {type(module).__name__}")
    if not module.id:
        raise ImproperlyConfigured("A module needs an id.")
    if module.id in _REGISTRY:
        raise ValueError(f"Module {module.id!r} is already registered.")
    _REGISTRY[module.id] = module
    return module


def unregister_module(module_id) -> None:
    _REGISTRY.pop(str(module_id), None)


def get_module(module_id) -> Module | None:
    return _REGISTRY.get(str(module_id))


def modules() -> dict[str, Module]:
    """All registered modules, sorted by ``order`` (stable: declaration order
    breaks ties)."""
    return dict(sorted(_REGISTRY.items(), key=lambda kv: kv[1].order))


def clear_modules() -> None:
    """Drop every registered module (mainly for tests)."""
    _REGISTRY.clear()
