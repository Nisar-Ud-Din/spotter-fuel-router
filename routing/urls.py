from django.urls import path
from routing.views import OptimalRouteView, RouteMapView

urlpatterns = [
    path("route/", OptimalRouteView.as_view(), name="optimal-route"),
    path("route/map/", RouteMapView.as_view(), name="route-map"),
]
