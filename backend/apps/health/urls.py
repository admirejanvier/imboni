from django.urls import path

from . import views

urlpatterns = [
    path("mutuelle/verify/", views.verify, name="mutuelle-verify"),
    path("mutuelle/citizens/<uuid:public_id>/", views.citizen_history, name="mutuelle-citizen"),
    path("mutuelle/households/<uuid:public_id>/", views.household_coverage, name="mutuelle-household"),
]
