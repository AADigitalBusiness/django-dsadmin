"""Active state and open groups of the module menu on site pages."""

from dsadmin.navigation import NavGroup, NavigationBuilder, NavItem


def _mark(path, rf):
    builder = NavigationBuilder(None, rf.get(path), [], site_name="admin")
    items = [NavItem("Home", "/"), NavItem("Docs", "/docs/")]
    builder.mark_active([NavGroup("Modules", items)])
    return [item.label for item in items if item.active]


def test_module_root_stays_active_on_sub_pages(rf):
    assert _mark("/docs/project/architecture/", rf) == ["Docs"]


def test_project_root_only_matches_exactly(rf):
    assert _mark("/", rf) == ["Home"]
    assert _mark("/elsewhere/", rf) == []


def test_site_ui_ignores_the_app_namespace(rf, monkeypatch):
    from django.contrib.auth.models import AnonymousUser

    from dsadmin import ui

    seen = {}
    real = ui.build_navigation

    def spy(*args, **kwargs):
        seen["site_name"] = kwargs["site_name"]
        return real(*args, **kwargs)

    monkeypatch.setattr(ui, "build_navigation", spy)
    request = rf.get("/docs/page/")
    request.user, request.session = AnonymousUser(), {}
    request.resolver_match = type("Match", (), {"namespace": "aad_docs"})()
    ui.build_site_ui(request)
    assert seen["site_name"] == "admin"


def test_module_groups_are_not_collapsible(rf, monkeypatch):
    from django.contrib.auth.models import AnonymousUser

    from dsadmin import modules

    monkeypatch.setattr(modules, "_REGISTRY", {})
    modules.register_module(id="docs", title="Docs", url="/docs/", group="Modules")
    request = rf.get("/")
    request.user = AnonymousUser()
    groups = NavigationBuilder(None, request, [], site_name="admin").module_groups()
    assert [group.collapsible for group in groups] == [False]
