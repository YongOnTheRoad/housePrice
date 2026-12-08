from django.http import Http404, JsonResponse
from django.shortcuts import render

from .data import CITIES, DEFAULT_CITY, DEFAULT_REGION, REGION_DATA, get_city_options


def index(request):
    """房价展示首页（静态数据）。

    ?city=shenzhen&region=南山区
    """
    city_key = request.GET.get("city", DEFAULT_CITY)
    if city_key not in CITIES:
        city_key = DEFAULT_CITY

    city = CITIES[city_key]
    region = request.GET.get("region", city["regions"][0])
    if region not in city["regions"] or region not in REGION_DATA:
        region = city["regions"][0]

    data = REGION_DATA[region]

    # 价格区间分布，用于 CSS 条形图宽度换算
    segments = data["segments"]
    max_segment = max(s["value"] for s in segments)
    for s in segments:
        s["width"] = round(s["value"] / max_segment * 100)

    # 趋势图坐标点（SVG polyline）
    trend = data["trend"]
    t_min, t_max = min(trend), max(trend)
    span = (t_max - t_min) or 1
    step = 100 / max(len(trend) - 1, 1)
    points = []
    for i, v in enumerate(trend):
        x = round(i * step, 2)
        y = round(10 + (1 - (v - t_min) / span) * 80, 2)
        points.append({"x": x, "y": y, "value": v, "label": data["trend_labels"][i]})
    polyline = " ".join(f"{p['x']},{p['y']}" for p in points)

    context = {
        "cities": get_city_options(),
        "city_key": city_key,
        "city_name": city["name"],
        "region": region,
        "regions": city["regions"],
        "data": data,
        "segments": segments,
        "trend_points": points,
        "polyline": polyline,
        "trend_min": t_min,
        "trend_max": t_max,
        "unit_price": f"{data['avg_price']:,}",
        "is_static_demo": True,
    }
    return render(request, "web/index.html", context)


def healthz(request):
    """健康检查端点，供 nginx / 云监控 / 负载均衡探活。

    只做轻量校验，不查数据库，避免探活本身成为压力来源。
    """
    return JsonResponse({"status": "ok", "service": "houseprice"})
