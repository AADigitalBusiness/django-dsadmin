# The shared presentation contract (admin + site pages + modules)

dsadmin is the **single presentation engine** of a project: Django Admin pages
and ordinary (non-admin) site pages render through the same contract, and
functional modules declare themselves once (`dsadmin.modules`) so navigation
is generated from those declarations on every surface.

## The contract

| Aspect | Mechanism | Where |
| --- | --- | --- |
| Active theme | `dsadmin.themes.active_theme(request, site)` — session choice > site option > `DSADMIN["THEME"]` > default; rendered as `data-theme` on `<html>` | `admin/base.html`, `dsadmin/site/base.html` |
| Layout | drawer + sticky navbar + collapsible sidebar + breadcrumbs + page header + messages + footer | `dsadmin/layout/*` |
| Typography / colour | the active PLT theme stylesheet (`ds-theme-light` / `ds-theme-dark` links, `media`-switched) + `dsadmin.js` colour mode | every page |
| Navigation | `NavigationBuilder`: admin apps/models, registered pages, **registered modules** — all permission-filtered per request | `dsadmin/navigation.py` |
| Components | `dsadmin/components/*`, `dsadmin/widgets/*`, template tags `{% load dsadmin %}` (`ds_icon`, `ds_badge`, `ds_field`, …) | any template |
| Static resources | theme CSS in `dsadmin/static/dsadmin/css/themes/`, `dsadmin/js/dsadmin.js`, icon sprite | shipped in the wheel |
| Responsive | `d-drawer lg:d-drawer-open` sidebar; mobile drawer/dialogs work without JS | layout |
| Interactive components | `{% ds_island %}` mounts an independent ES module (vanilla/Lit/React/Puck) on any page that loads `dsadmin.js`; the app stays server-rendered (no SPA) | `dsadmin/extensions` |
| Auth / permissions / CSRF | untouched Django: `admin_view`, `staff_member_required`, middleware | — |

## Site (non-admin) pages

Extend the public layout and declare your module on the app config:

```python
# apps/blog/apps.py
from django.apps import AppConfig
from dsadmin.modules import Module, ModulePage

class BlogConfig(AppConfig):
    name = "apps.blog"
    dsadmin_modules = (
        Module(id="blog", title="Blog", icon="file", group="Modules",
               view="blog:index", permission=lambda r: r.user.is_authenticated,
               pages=(ModulePage(id="drafts", title="Drafts", view="blog:drafts",
                                 permission="blog.view_post"),)),
    )
```

```django
{# apps/blog/templates/blog/index.html #}
{% extends "dsadmin/site/base.html" %}
{% load dsadmin %}
{% block content %}
  <h1>…</h1>
  {% ds_island "chart" src="blog/chart.js" props=chart_props %}
{% endblock %}
```

```python
# urls.py
urlpatterns = [path("dsadmin/", include("dsadmin.urls")), …]  # theme switch endpoint
```

`dsadmin/site/base.html` provides the same `<html data-theme>` contract, theme
stylesheets, `dsadmin.js` (colour mode, drawer, islands) and the module-driven
sidebar. Pages that keep their own base template (e.g. a docs app) can include
`dsadmin/site/topnav.html` in a block to share the platform navigation and the
theme picker.

## Themes

```python
from dsadmin import themes
themes.available_themes()      # {name: Theme(name, css, version, dark, builtin)}
themes.validate_theme("…")     # raises ValueError for unknown names
themes.register_theme("acme", "acme/acme.css", version="1.2")
themes.set_default_theme("admin")
themes.active_theme(request)   # Theme in effect (session > site > settings > default)
```

Users switch themes with the navbar picker (POST to `dsadmin:set_theme` or
`<site>/theme/`, CSRF-protected, session-stored, open-redirect-safe). The
choice applies to admin and site pages alike because both read
`active_theme(request)`.

## Navigation spec

`DSADMIN["NAVIGATION"]` (or the `navigation=` site option) accepts, in addition
to model/page/url items and `{"apps": ...}` splices, module splices:

```python
NAVIGATION = [
    {"modules": "*"},                 # one group per registered module
    {"modules": ["blog", "reports"]}, # or a subset
    {"label": "Ops", "items": [{"module": "blog", "page": "drafts"}]},
    {"apps": "*"},
]
```

With `NAVIGATION = None` the default is pages + modules + apps. Bare `view`
names resolve against the root URLconf first (`"home"`), then the site
namespace (`"index"` → `admin:index`).
