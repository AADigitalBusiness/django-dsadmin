"""dsadmin's own views.

``set_theme`` stores the user's theme choice in the session (POST + CSRF via
Django's middleware; no login required — the theme is cosmetic). Mount it at
the project root with ``path("dsadmin/", include("dsadmin.urls"))`` so site
pages can switch themes; every ``DSAdminSite`` also mounts it under its own
root as ``theme/``.
"""

from __future__ import annotations

from django.http import HttpResponseBadRequest, JsonResponse
from django.shortcuts import redirect
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from .themes import SESSION_KEY, is_valid_theme, validate_theme


@never_cache
@require_POST
def set_theme(request):
    value = (request.POST.get("theme") or "").strip()
    if value and not is_valid_theme(value):
        message = f"Unknown theme {value!r}."
        if "application/json" in request.headers.get("Accept", ""):
            return JsonResponse({"error": message}, status=400)
        return HttpResponseBadRequest(message)

    if value:
        validate_theme(value)  # normalise; session stores the raw selectable value
        request.session[SESSION_KEY] = value
    else:
        request.session.pop(SESSION_KEY, None)  # empty value resets to the default

    next_url = request.POST.get("next") or "/"
    if not url_has_allowed_host_and_scheme(
        next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        next_url = "/"
    if "application/json" in request.headers.get("Accept", ""):
        return JsonResponse({"theme": value or None, "next": next_url})
    return redirect(next_url)
