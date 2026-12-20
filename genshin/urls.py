app_name = "genshin"

from django.urls import path

from . import views

urlpatterns = [
    path("", views.index, name="index"),
    path("import/api/", views.import_api_view, name="import-api"),
]
