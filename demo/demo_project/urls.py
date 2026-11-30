from django.contrib import admin
from django.urls import include, path

from catalog.backoffice import backoffice
from demo_project import views

urlpatterns = [
    path("", views.site_home, name="home"),
    path("about/", views.site_about, name="about"),
    path("dsadmin/", include("dsadmin.urls")),
    path("admin/", admin.site.urls),          # configuration #1 (settings.DSADMIN)
    path("backoffice/", backoffice.urls),     # configuration #2 (DSAdminSite options)
]
