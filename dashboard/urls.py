from django.urls import include, path

from . import views
from . import views_gsg
from . import views_dashboard

urlpatterns = [
    path("gsg/", views_dashboard.index, {"group": "gsg"}, name="gsg_index"),
    path("gsg/reports/", views_gsg.reports, name="gsg_reports"),
    path("gsg/billing/", views_gsg.billing, name="gsg_billing"),
    path("ph/", views_dashboard.index, {"group": "ph"}, name="ph_index"),
    path("belmont/", views_dashboard.index, {"group": "belmont"}, name="belmont_index"),
    path("olmsted/", views_dashboard.index, {"group": "olmsted"}, name="olmsted_index"),
    path('oidc/', include('mozilla_django_oidc.urls')),
    #path("install/<uuid:pk>/", views.install, name="install")
    path('', views.index, name='index'),
]
