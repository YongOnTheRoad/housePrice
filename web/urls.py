from django.urls import path

from . import views

app_name = "web"

urlpatterns = [
    path("", views.index, name="index"),
    path("healthz", views.healthz, name="healthz"),
    path("req001/", views.req001_dashboard, name="req001"),
    path("req001/version/", views.req001_version, name="req001_version"),
    path("req001/events/", views.req001_events, name="req001_events"),
    path("req001/notify/", views.req001_notify, name="req001_notify"),
]
