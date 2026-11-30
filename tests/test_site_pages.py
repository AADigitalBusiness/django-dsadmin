"""Site (non-admin) pages share the admin's presentation contract via
``dsadmin/site/base.html``: active theme, PLT stylesheet, responsive drawer,
module-registry navigation, JS islands — while auth, permissions and CSRF stay
Django's."""

import pytest
from django.contrib.auth.models import User
from django.template import RequestContext, Template
from django.test import Client

from dsadmin.themes import SESSION_KEY

pytestmark = pytest.mark.django_db


def _staff(username="siteStaff"):
    return User.objects.create_user(username, f"{username}@example.com", "pw", is_staff=True)


class TestSiteLayout:
    def test_home_anonymous_renders_full_contract(self, client, catalog):
        r = client.get("/")
        assert r.status_code == 200
        html = r.content.decode()
        # theme contract (same attributes as the admin root element)
        assert 'data-theme="admin"' in html
        assert "dsadmin/css/themes/admin.css" in html
        assert "dsadmin/css/themes/nocturne.css" in html
        # shared runtime + responsive drawer
        assert "dsadmin/js/dsadmin.js" in html
        assert 'id="ds-drawer"' in html and "lg:d-drawer-open" in html
        # navigation from the module registry, permission-filtered
        assert 'id="ds-sidebar"' in html
        assert 'href="/"' in html
        assert 'href="/about/"' not in html
        # islands work on site pages (server renders the mount point; JS mounts)
        assert 'data-ds-island="stock-board"' in html
        assert "/static/catalog/islands/stock-board.js" in html
        # anonymous gets a login link, not the admin user menu
        assert "Log in" in html

    def test_home_staff_sees_staff_modules(self, client):
        client.force_login(_staff())
        html = client.get("/").content.decode()
        assert 'href="/about/"' in html
        assert 'href="/admin/"' in html
        assert "Log out" in html

    def test_about_page(self, client):
        r = client.get("/about/")
        assert r.status_code == 200
        assert "About the demo project." in r.content.decode()

    def test_site_page_title_block(self, client):
        html = client.get("/").content.decode()
        assert "<title>Demo site · PLT Admin</title>" in html

    def test_topnav_partial_renders_module_navigation(self, rf, admin_user, catalog):
        request = rf.get("/")
        request.user = admin_user
        html = Template('{% include "dsadmin/site/topnav.html" %}').render(
            RequestContext(request, {})
        )
        assert 'href="/"' in html and 'href="/about/"' in html
        assert "ds-topnav" in html and "data-ds-theme-menu" in html

    def test_theme_switch_from_site_page_applies_everywhere(self, client):
        r = client.post("/dsadmin/theme/", {"theme": "nocturne", "next": "/"})
        assert r.status_code == 302
        assert client.session[SESSION_KEY] == "nocturne"
        html = client.get("/").content.decode()
        assert 'data-theme="nocturne"' in html
        assert "dsadmin/css/themes/nocturne.css" in html
        # the same session choice drives the admin too (one active theme)
        staff = _staff("themeStaff")
        client.force_login(staff)
        admin_html = client.get("/admin/").content.decode()
        assert 'data-theme="nocturne"' in admin_html

    def test_csrf_enforced_on_site_theme_endpoint(self):
        strict = Client(enforce_csrf_checks=True)
        assert strict.post("/dsadmin/theme/", {"theme": "nocturne"}).status_code == 403

    def test_admin_still_redirects_anonymous(self, client):
        r = client.get("/admin/")
        assert r.status_code == 302 and "/login/" in r.url
