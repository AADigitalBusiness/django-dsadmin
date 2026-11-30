from django.apps import AppConfig
from django.contrib.admin import apps as django_admin_apps
from django.core import checks


class DSAdminAppConfig(AppConfig):
    """The dsadmin app: templates, static files, template tags and checks.

    Must be listed *before* ``django.contrib.admin`` (or
    ``dsadmin.apps.AdminConfig``) so its ``admin/*`` templates take precedence.
    """

    name = "dsadmin"
    label = "dsadmin"
    verbose_name = "DS Admin"
    default = True

    def ready(self):
        checks.register(check_installed_apps_order, checks.Tags.admin)
        checks.register(check_settings, checks.Tags.admin)
        self._register_declared_modules()

    @staticmethod
    def _register_declared_modules():
        """Collect ``dsadmin_modules`` declared on any AppConfig.

        Modules are plain data (``dsadmin.modules.Module`` instances or spec
        dicts); they feed the navigation of every DSAdminSite and of the site
        layout, filtered by each user's effective permissions.

        Idempotent: Django may call ``ready()`` again when INSTALLED_APPS is
        overridden (tests do this); a module already registered from the same
        app is skipped instead of raising.
        """
        from django.apps import apps
        from django.core.exceptions import ImproperlyConfigured

        from . import modules as module_registry

        for app_config in apps.get_app_configs():
            declared = getattr(app_config, "dsadmin_modules", None)
            if not declared:
                continue
            for spec in declared:
                module = spec if isinstance(spec, module_registry.Module) else module_registry.Module.from_spec(spec)
                existing = module_registry.get_module(module.id)
                if existing is not None:
                    if getattr(existing, "_declared_by", None) == app_config.name:
                        continue  # ready() ran again: same declaration, skip
                    raise ImproperlyConfigured(
                        f"{app_config.name}: module {module.id!r} is already registered by "
                        f"{getattr(existing, '_declared_by', 'another module')!r}."
                    )
                module._declared_by = app_config.name
                module_registry.register_module(module)


class AdminConfig(django_admin_apps.AdminConfig):
    """Drop-in replacement for ``django.contrib.admin`` whose default site is a
    :class:`dsadmin.sites.DSAdminSite`.

    Every existing ``admin.site.register(...)`` / ``@admin.register(...)`` keeps
    working unchanged. Use it in ``INSTALLED_APPS`` instead of
    ``"django.contrib.admin"``.
    """

    default = False  # "dsadmin" itself resolves to DSAdminAppConfig
    default_site = "dsadmin.sites.DSAdminSite"


def check_installed_apps_order(app_configs=None, **kwargs):
    from django.conf import settings

    apps = list(settings.INSTALLED_APPS)
    ds_index = next((i for i, a in enumerate(apps) if a in ("dsadmin", "dsadmin.apps.DSAdminAppConfig")), None)
    admin_index = next(
        (i for i, a in enumerate(apps) if a in ("django.contrib.admin", "dsadmin.apps.AdminConfig")
         or a.endswith(".AdminConfig") and "admin" in a),
        None,
    )
    errors = []
    if ds_index is None and admin_index is not None and "dsadmin.apps.AdminConfig" in apps:
        errors.append(
            checks.Error(
                "'dsadmin' must be in INSTALLED_APPS when using dsadmin.apps.AdminConfig.",
                hint="Add 'dsadmin' before 'dsadmin.apps.AdminConfig'.",
                id="dsadmin.E001",
            )
        )
    if ds_index is not None and admin_index is not None and ds_index > admin_index:
        errors.append(
            checks.Warning(
                "'dsadmin' is listed after the admin app; its templates will not override admin templates.",
                hint="Move 'dsadmin' above 'django.contrib.admin' / 'dsadmin.apps.AdminConfig'.",
                id="dsadmin.W001",
            )
        )
    return errors


def check_settings(app_configs=None, **kwargs):
    from django.conf import settings

    from .conf import DEFAULTS
    from .themes import is_valid_theme

    errors = []
    user = getattr(settings, "DSADMIN", {}) or {}
    if not isinstance(user, dict):
        return [checks.Error("settings.DSADMIN must be a dict.", id="dsadmin.E002")]
    unknown = sorted(set(user) - set(DEFAULTS))
    if unknown:
        errors.append(
            checks.Warning(
                f"Unknown DSADMIN keys: {', '.join(unknown)}",
                hint=f"Valid keys: {', '.join(sorted(DEFAULTS))}",
                id="dsadmin.W002",
            )
        )
    for key in ("THEME", "DARK_THEME"):
        value = user.get(key)
        if value and not is_valid_theme(value):
            errors.append(
                checks.Warning(
                    f"DSADMIN[{key!r}] = {value!r} is not a known theme (see dsadmin.themes.available_themes()).",
                    hint="Use a built-in theme name, a registered theme, a static path ending in .css, or a URL.",
                    id="dsadmin.W003",
                )
            )
    return errors
