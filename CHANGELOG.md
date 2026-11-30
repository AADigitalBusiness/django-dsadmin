# Changelog

## Unreleased (dev-ai)

- **Fix (site pages):** a module whose route is `<app_namespace>:index` stays
  active on its sub-pages; module navigation groups are always rendered open.
- **Theme registry** (`dsadmin.themes`): `available_themes()` (name, version,
  resource, dark flag), `register_theme()`, `validate_theme()`,
  `set_default_theme()`, `active_theme(request)` (session choice > site >
  settings > default). Per-user theme switch via the CSRF-protected
  `set_theme` view, mounted at `dsadmin/` (`dsadmin.urls`) and under every
  `DSAdminSite` (`theme/`); the navbar shows a picker when more than one theme
  is available. Every page root now carries `data-theme` / `data-theme-source`.
- **Module registry** (`dsadmin.modules`): `Module` / `ModulePage` declarations
  (id, title, icon, route, group, order, permission, visibility, template /
  component, sub-pages), autodiscovered from any AppConfig's
  `dsadmin_modules`. Navigation builds from these declarations on admin and
  site pages (`{"modules": "*"}` splices; `{"module": id, "page": pid}` items),
  permission-filtered per request. Bare `view` names resolve in the root
  URLconf before the site namespace. `AdminPage` gains a `visible` flag.
- **Site (non-admin) layout** (`dsadmin/site/base.html`, `dsadmin/site/topnav.html`,
  `{% dsadmin_site_ui %}`): the same presentation contract as the admin —
  active theme, PLT stylesheet, responsive drawer, module navigation, messages,
  islands — for any project page, without a second presentation engine.
- Islands work on site pages (the site layout loads `dsadmin.js`).
- `dsadmin/static/dsadmin/css/themes/PROVENANCE.txt` records the PLT
  design-system source of the shipped stylesheets; dsadmin's compiled themes
  are the canonical packaged PLT runtime resources.

## 0.1.0 — 2026-11-05

First release.

- `DSAdminSite` (drop-in via `dsadmin.apps.AdminConfig`) with design-system layout,
  declarative navigation, dashboard widgets, custom pages, global search, light/dark modes.
- Design-system templates for every stock admin screen; Django block names and JS hooks preserved.
- `DSModelAdmin` object actions; `dsadmin.display` list helpers; `{% ds_island %}` JavaScript islands.
- Stylesheets for the PLT themes `admin`, `nocturne`, `workbench`, `unconventionals`,
  `playlovetoys` (plt-design-system main, daisyUI 5.7.50, Tailwind 4.3.4).

Verification for this release:

- pytest: 60/60 on Django 5.2.19, 6.0.10, 6.1.3.
- axe-core 4 (WCAG 2.0/2.1/2.2 A+AA): 0 violations, 12 screens × light/dark.
- Wheel installed into a clean virtualenv runs `tests/standalone` (stock `django.contrib.admin`).
- Adoption probe on `shopify-django-md-cms` (settings overlay only): 12 ModelAdmins, 27 URLs, 0 problems.
