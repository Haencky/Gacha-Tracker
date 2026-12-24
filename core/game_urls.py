from core import views
from django.urls import path, URLPattern


def game_urlpatterns(slug: str) -> list[URLPattern]:
    return [
        path("", views.game_index, {"slug": slug}, name="index"),
        path("import/api/", views.api_import_view, {"slug": slug}, name="import-api"),
        path("items/", views.item_overview, {"slug": slug}, name="item-overview"),
        path("items/detail/<str:item_id>/", views.item_detail, {"slug": slug}, name="item-detail"),
        path("items/search/", views.item_search, {"slug": slug}, name="item-search"),
    ]
