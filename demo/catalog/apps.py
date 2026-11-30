from django.apps import AppConfig

from dsadmin.modules import Module, ModulePage


class CatalogConfig(AppConfig):
    name = "catalog"
    verbose_name = "Catalog"
    default_auto_field = "django.db.models.BigAutoField"

    # Public module declaration: discovered by dsadmin when the app loads and
    # turned into navigation (admin sidebar and site pages), permission-filtered.
    dsadmin_modules = (
        Module(
            id="demo-site",
            title="Demo site",
            icon="home",
            group="Modules",
            order=0,
            pages=(
                ModulePage(id="home", title="Home", view="home", icon="home"),
                ModulePage(
                    id="about",
                    title="About",
                    view="about",
                    icon="info",
                    permission=lambda request: request.user.is_staff,
                ),
            ),
        ),
        Module(
            id="administration",
            title="Administration",
            icon="shield",
            group="Modules",
            order=10,
            view="admin:index",
            permission=lambda request: request.user.is_staff,
        ),
    )
