"""Project-level dsadmin URLs — mount once at the root so non-admin (site)
pages can use the same interactive machinery as the admin::

    path("dsadmin/", include("dsadmin.urls"))
"""

from django.urls import path

from . import views

app_name = "dsadmin"

urlpatterns = [
    path("theme/", views.set_theme, name="set_theme"),
]
