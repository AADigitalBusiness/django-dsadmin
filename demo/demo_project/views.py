"""Demo site pages (non-admin) rendered with the shared dsadmin site layout."""

from django.shortcuts import render

from catalog.models import Product


def site_home(request):
    products = list(
        Product.objects.exclude(status=Product.Status.ARCHIVED)
        .order_by("stock")
        .values("id", "name", "sku", "stock", "status")[:12]
    )
    return render(request, "catalog/site_home.html", {
        "title": "Demo site",
        "island_props": {"products": products, "threshold": 10},
    })


def site_about(request):
    return render(request, "catalog/site_about.html", {"title": "About"})
