"""HTTP layer: one GET endpoint, JSON in and JSON out."""
from __future__ import annotations

import json

from django.http import HttpRequest, JsonResponse
from django.views.decorators.http import require_GET

from .services.optimizer import InfeasibleRoute
from .services.pipeline import build_route_plan
from .services.routing import RoutingError


@require_GET
def route_plan(request: HttpRequest) -> JsonResponse:
    start = (request.GET.get("start") or "").strip()
    finish = (request.GET.get("finish") or "").strip()
    if not start or not finish:
        return JsonResponse(
            {"error": "Pass both ?start=City, ST and ?finish=City, ST"}, status=400
        )

    try:
        capacity = float(request.GET.get("range_miles", 500))
        mpg = float(request.GET.get("mpg", 10))
    except ValueError:
        return JsonResponse({"error": "range_miles and mpg must be numbers"}, status=400)

    include_geometry = request.GET.get("geometry", "1") not in {"0", "false", "no"}

    try:
        payload = build_route_plan(
            start,
            finish,
            capacity_miles=capacity,
            mpg=mpg,
            include_geometry=include_geometry,
        )
    except ValueError as exc:
        return JsonResponse({"error": str(exc)}, status=400)
    except InfeasibleRoute as exc:
        return JsonResponse({"error": str(exc)}, status=422)
    except RoutingError as exc:
        return JsonResponse({"error": str(exc)}, status=502)

    return JsonResponse(payload, json_dumps_params={"indent": 2})


@require_GET
def health(request: HttpRequest) -> JsonResponse:
    return JsonResponse({"status": "ok"})
