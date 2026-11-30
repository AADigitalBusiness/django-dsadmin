"""Public module registry (dsadmin.modules) and the navigation it generates —
on the admin site and on site pages, filtered by effective permissions."""

import pytest
from django.contrib.auth.models import User
from django.core.exceptions import ImproperlyConfigured

from dsadmin import modules
from dsadmin.modules import Module, ModulePage
from dsadmin.navigation import NavigationBuilder, build_navigation

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _clean_registry():
    yield
    modules.unregister_module("tmp")


def _staff(username="staffy"):
    return User.objects.create_user(username, f"{username}@example.com", "pw", is_staff=True)


class TestRegistry:
    def test_autodiscovery_from_app_config(self):
        registered = modules.modules()
        assert {"demo-site", "administration"} <= set(registered)
        demo = modules.get_module("demo-site")
        assert [p.id for p in demo.pages] == ["home", "about"]
        assert demo.pages[1].permission is not None

    def test_register_from_keywords_dict_and_module(self):
        modules.register_module(id="tmp", title="Tmp", view="home")
        assert modules.get_module("tmp").resolve_url() == "/"
        with pytest.raises(ValueError):
            modules.register_module(id="tmp", title="Dup")
        modules.unregister_module("tmp")
        modules.register_module({"id": "tmp", "title": "Tmp", "pages": [{"id": "p", "title": "P", "view": "home"}]})
        assert modules.get_module("tmp").pages[0].id == "p"
        modules.unregister_module("tmp")
        modules.register_module(Module(id="tmp", title="Tmp"))
        assert "tmp" in modules.modules()
        with pytest.raises(ImproperlyConfigured):
            modules.register_module({"id": "x", "bogus": 1})
        with pytest.raises(ImproperlyConfigured):
            modules.register_module(Module(id="", title="No id"))

    def test_module_page_declarative_fields(self):
        page = ModulePage.from_spec({
            "id": "p", "title": "P", "view": "home", "icon": "chart", "order": 5,
            "permission": "catalog.view_product", "visible": lambda r: True,
            "template": "catalog/p.html", "component": "p-island",
            "children": [{"id": "c", "title": "C", "url": "/x/"}],
        })
        assert page.template == "catalog/p.html" and page.component == "p-island"
        assert page.children[0].resolve_url() == "/x/"
        assert page.resolve_url() == "/"


class TestNavigation:
    def test_default_admin_nav_includes_modules(self, admin_client):
        html = admin_client.get("/admin/").content.decode()
        nav = html[html.index('id="ds-sidebar"'):]
        assert "Modules" in nav
        assert 'href="/"' in nav           # demo-site > Home (root namespace view)
        assert 'href="/about/"' in nav
        assert 'href="/admin/"' in nav     # administration module root

    def test_module_pages_permission_filtered_on_site(self, client):
        html = client.get("/").content.decode()
        nav = html[html.index('id="ds-sidebar"'):]
        assert 'href="/"' in nav
        assert 'href="/about/"' not in nav   # staff-only page hidden from anonymous
        assert 'href="/admin/"' not in nav   # staff-only module hidden

    def test_module_pages_visible_to_staff(self, client):
        client.force_login(_staff())
        html = client.get("/").content.decode()
        nav = html[html.index('id="ds-sidebar"'):]
        assert 'href="/about/"' in nav
        assert 'href="/admin/"' in nav

    def test_modules_splice_in_declared_navigation(self, rf, admin_user):
        request = rf.get("/")
        request.user = admin_user
        groups = build_navigation(None, request, [], spec=[{"modules": ["demo-site"]}])
        assert [g.key for g in groups] == ["modules:Modules"]
        assert [i.url for i in groups[0].items] == ["/", "/about/"]

    def test_modules_sharing_a_group_label_merge_into_one_group(self, rf, admin_user):
        request = rf.get("/")
        request.user = admin_user
        groups = build_navigation(None, request, [], spec=[{"modules": "*"}])
        labels = [g.label for g in groups]
        assert labels.count("Modules") == 1  # demo-site + administration share it
        items = [i.url for g in groups if g.label == "Modules" for i in g.items]
        assert "/" in items and "/about/" in items and "/admin/" in items

    def test_module_item_spec_and_page_subitem(self, rf, admin_user):
        request = rf.get("/")
        request.user = admin_user
        builder = NavigationBuilder(None, request, [])
        root = builder.item({"module": "administration"})
        assert root.url == "/admin/" and root.icon == "shield"
        page = builder.item({"module": "demo-site", "page": "about"})
        assert page.url == "/about/" and page.key == "module:demo-site:about"
        assert builder.item({"module": "missing"}) is None
        assert builder.item({"module": "demo-site", "page": "missing"}) is None

    def test_bare_view_names_resolve_in_root_namespace(self, rf, admin_user):
        request = rf.get("/")
        request.user = admin_user
        builder = NavigationBuilder(None, request, [])
        item = builder.item({"label": "Home", "view": "home"})
        assert item is not None and item.url == "/"          # not admin:home
        item = builder.item({"label": "Dash", "view": "index"})
        assert item is not None and item.url == "/admin/"    # falls back to site namespace
        namespaced = builder.item({"label": "B", "view": "backoffice:index"})
        assert namespaced.url == "/backoffice/"

    def test_non_staff_sees_only_permitted_modules(self, client):
        joe = User.objects.create_user("joe", "joe@example.com", "pw")  # not staff
        client.force_login(joe)
        html = client.get("/").content.decode()
        nav = html[html.index('id="ds-sidebar"'):]
        assert 'href="/"' in nav
        assert 'href="/about/"' not in nav   # staff-only page
        assert 'href="/admin/"' not in nav   # staff-only module

    def test_admin_page_visibility_flag(self, rf, admin_user):
        from dsadmin import DSAdminSite, PageView

        site = DSAdminSite(name="tmpvis")

        @site.register_page(slug="hidden", title="Hidden", visible=lambda r: False)
        class Hidden(PageView):
            pass

        request = rf.get("/")
        request.user = admin_user
        groups = build_navigation(site, request, [])
        assert all("page:hidden" != i.key for g in groups for i in g.items)
        assert site.pages["hidden"].is_visible(request) is False


class TestAutodiscoveryIdempotent:
    def test_ready_rerun_does_not_duplicate_modules(self):
        """Django calls ready() again when INSTALLED_APPS is overridden."""
        from django.apps import apps

        from dsadmin.apps import DSAdminAppConfig

        before = set(modules.modules())
        DSAdminAppConfig._register_declared_modules()  # simulate a second ready()
        assert set(modules.modules()) == before
        assert modules.get_module("demo-site")._declared_by == "catalog"
