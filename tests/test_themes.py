"""Theme registry: enumerate, version, validate, select, default, active —
plus the CSRF-protected ``set_theme`` view and the shared ``data-theme``
contract on rendered pages."""

import pytest
from django.test import Client
from django.test.utils import override_settings

from dsadmin import themes
from dsadmin.conf import BUILTIN_THEMES, DEFAULTS, get_setting
from dsadmin.themes import SESSION_KEY

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _clean_theme_state():
    old_default = DEFAULTS["THEME"]
    yield
    DEFAULTS["THEME"] = old_default
    themes.unregister_theme("acme")


class TestRegistry:
    def test_available_builtin_themes_have_version_and_resource(self):
        available = themes.available_themes()
        assert set(available) == set(BUILTIN_THEMES)
        for name, theme in available.items():
            assert theme.builtin and theme.name == name
            assert theme.version == "0.1.0"
            assert theme.css == f"dsadmin/css/themes/{name}.css"
            assert f"/static/dsadmin/css/themes/{name}.css" in theme.url
        assert available["nocturne"].dark is True
        assert available["admin"].dark is False

    def test_register_custom_theme(self):
        theme = themes.register_theme("acme", "acme/acme.css", version="1.2.3", dark=True)
        assert themes.validate_theme("acme") is theme
        assert themes.available_themes()["acme"].version == "1.2.3"
        assert "/static/acme/acme.css" in theme.url
        with pytest.raises(ValueError):
            themes.register_theme("acme", "acme/other.css")
        with pytest.raises(ValueError):
            themes.register_theme("admin", "acme/admin.css")  # builtin name reserved
        with pytest.raises(ValueError):
            themes.register_theme("broken", "")
        themes.unregister_theme("acme")
        assert "acme" not in themes.available_themes()

    def test_validate_unknown_lists_available(self):
        with pytest.raises(ValueError) as exc:
            themes.validate_theme("nope")
        assert "admin" in str(exc.value)

    def test_url_and_css_path_values_are_valid(self):
        assert themes.is_valid_theme("https://cdn.example.com/t.css")
        assert themes.is_valid_theme("myapp/themes/brand.css")
        assert themes.get_theme("https://cdn.example.com/t.css").url == "https://cdn.example.com/t.css"
        assert not themes.is_valid_theme("nope")
        assert themes.get_theme(None) is None

    def test_set_default_theme_is_validated(self):
        theme = themes.set_default_theme("workbench")
        assert theme.name == "workbench"
        assert DEFAULTS["THEME"] == "workbench"  # process-wide default
        assert themes.default_theme() == "workbench"
        # the default applies when neither the site nor settings.DSADMIN set THEME
        with override_settings(DSADMIN={}):
            assert get_setting("THEME", None) == "workbench"
        with pytest.raises(ValueError):
            themes.set_default_theme("nope")


class TestActiveTheme:
    def test_default_comes_from_settings(self, rf):
        request = rf.get("/")
        request.session = {}
        assert themes.active_theme(request).name == "admin"  # demo settings DSADMIN["THEME"]
        assert themes.theme_source(request) == "settings"

    def test_session_choice_wins_and_invalid_is_ignored(self, rf):
        request = rf.get("/")
        request.session = {SESSION_KEY: "nocturne"}
        assert themes.active_theme(request).name == "nocturne"
        assert themes.theme_source(request) == "session"
        request.session = {SESSION_KEY: "bogus"}
        assert themes.active_theme(request).name == "admin"

    def test_site_option_overrides_settings(self, rf):
        from dsadmin import DSAdminSite

        site = DSAdminSite(name="tmp", theme="workbench")
        request = rf.get("/")
        request.session = {}
        assert themes.active_theme(request, site).name == "workbench"


class TestSetThemeView:
    def test_get_not_allowed(self, client):
        assert client.get("/dsadmin/theme/").status_code == 405

    def test_csrf_enforced(self):
        strict = Client(enforce_csrf_checks=True)
        assert strict.post("/dsadmin/theme/", {"theme": "nocturne"}).status_code == 403

    def test_post_selects_theme_in_session(self, client):
        r = client.post("/dsadmin/theme/", {"theme": "nocturne", "next": "/"})
        assert r.status_code == 302 and r.url == "/"
        assert client.session[SESSION_KEY] == "nocturne"

    def test_post_invalid_theme_rejected(self, client):
        assert client.post("/dsadmin/theme/", {"theme": "evil"}).status_code == 400

    def test_empty_value_resets_to_default(self, client):
        client.post("/dsadmin/theme/", {"theme": "nocturne"})
        r = client.post("/dsadmin/theme/", {"theme": "", "next": "/"})
        assert r.status_code == 302
        assert SESSION_KEY not in client.session

    def test_open_redirect_blocked(self, client):
        r = client.post("/dsadmin/theme/", {"theme": "nocturne", "next": "https://evil.example.com/"})
        assert r.status_code == 302 and r.url == "/"

    def test_admin_mounted_requires_staff(self, admin_client):
        anon = Client()  # separate client: admin_client logs the shared one in
        r = anon.post("/admin/theme/", {"theme": "nocturne"})
        assert r.status_code == 302 and "/login/" in r.url  # anonymous -> login
        r = admin_client.post("/admin/theme/", {"theme": "workbench", "next": "/admin/"})
        assert r.status_code == 302 and r.url == "/admin/"
        assert admin_client.session[SESSION_KEY] == "workbench"


class TestRenderedContract:
    def test_admin_page_exposes_theme_attributes_and_picker(self, admin_client):
        html = admin_client.get("/admin/").content.decode()
        assert 'data-theme="admin"' in html
        assert 'data-theme-source="settings"' in html
        assert "dsadmin/css/themes/admin.css" in html
        assert "dsadmin/css/themes/nocturne.css" in html  # dark variant
        assert "data-ds-theme-menu" in html  # picker with the 5 built-in themes
        for name in BUILTIN_THEMES:
            assert f'name="theme" value="{name}"' in html

    def test_theme_switch_reflected_on_next_request(self, admin_client):
        admin_client.post("/admin/theme/", {"theme": "workbench", "next": "/admin/"})
        html = admin_client.get("/admin/").content.decode()
        assert 'data-theme="workbench"' in html
        assert 'data-theme-source="session"' in html
        assert "dsadmin/css/themes/workbench.css" in html

    def test_build_ui_lists_themes_with_active_flag(self, admin_client):
        r = admin_client.get("/admin/")
        listed = r.context["dsadmin"]["themes"]
        assert len(listed) == len(BUILTIN_THEMES)
        active = [t for t in listed if t["active"]]
        assert [t["name"] for t in active] == ["admin"]
        assert all(t["version"] == "0.1.0" and t["url"] for t in listed)
        assert r.context["dsadmin"]["theme_set_url"] == "/admin/theme/"

    def test_override_settings_theme(self, admin_client):
        from django.conf import settings

        with override_settings(DSADMIN={**settings.DSADMIN, "THEME": "unconventionals"}):
            html = admin_client.get("/admin/").content.decode()
            assert 'data-theme="unconventionals"' in html


class TestInvalidConfigFallback:
    def test_unknown_settings_theme_falls_back_with_warning(self, rf):
        from django.conf import settings as dj_settings

        with override_settings(DSADMIN={**dj_settings.DSADMIN, "THEME": "not-a-theme"}):
            request = rf.get("/")
            request.session = {}
            assert themes.active_theme(request).name == "admin"  # default fallback

    def test_check_warns_on_unknown_theme(self):
        from django.conf import settings as dj_settings

        from dsadmin.apps import check_settings

        with override_settings(DSADMIN={**dj_settings.DSADMIN, "THEME": "not-a-theme"}):
            ids = [e.id for e in check_settings()]
            assert "dsadmin.W003" in ids
