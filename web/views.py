import json
import queue

from django.http import Http404, JsonResponse, StreamingHttpResponse
from django.shortcuts import render
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from . import refresh_hub
from .data import CITIES, DEFAULT_CITY, DEFAULT_REGION, REGION_DATA, get_city_options
from .req001 import build_dashboard_context, get_data_version_info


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


def req001_dashboard(request):
    """REQ-001 南京网上房地产月度数据统计结果页（数据来自 SQLite 业务表）。"""
    context = build_dashboard_context()
    info = get_data_version_info()
    context["data_version"] = info["version"]
    context["data_updated_at"] = info["updated_at"]
    return render(request, "web/req001.html", context)


def req001_version(request):
    """轻量数据版本接口：供页面在 SSE 连接建立/重连时核对一次是否有遗漏更新。"""
    return JsonResponse(get_data_version_info())


@require_GET
def req001_events(request):
    """SSE 长连接：页面只保持连接，不轮询；爬虫任务完成通知后立即收到刷新事件。"""
    def event_stream():
        q = refresh_hub.subscribe()
        try:
            yield ": connected\n\n"
            while True:
                try:
                    payload = q.get(timeout=20)
                except queue.Empty:
                    yield ": keep-alive\n\n"
                    continue
                yield f"event: refresh\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
        finally:
            refresh_hub.unsubscribe(q)

    resp = StreamingHttpResponse(event_stream(), content_type="text/event-stream")
    resp["Cache-Control"] = "no-cache, no-transform"
    resp["X-Accel-Buffering"] = "no"
    return resp


@csrf_exempt
@require_POST
def req001_notify(request):
    """爬虫任务完成后调用：广播一次刷新事件给当前打开着的统计页面。"""
    info = get_data_version_info()
    sent = refresh_hub.publish(info)
    return JsonResponse({"ok": True, "notified": sent, **info})
