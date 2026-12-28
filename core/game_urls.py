from core.games import get_game
from core import views
from django.urls import path, URLPattern


def game_urlpatterns(slug: str) -> list[URLPattern]:
    kwargs = {"slug": slug}
    patterns = [
        path("", views.game_index, kwargs, name="index"),
        path("import/api/", views.api_import_view, kwargs, name="import-api"),
        path("items/", views.item_overview, kwargs, name="item-overview"),
        path("items/detail/<str:item_id>/", views.item_detail, kwargs, name="item-detail"),
        path("items/search/", views.item_search, kwargs, name="item-search"),
    ]
    if get_game(slug).banner_model_name is not None:
        patterns += [
            path("banner/<str:gacha_type>/", views.banner_overview, kwargs, name="banner-overview"),
            path(
                "banner/detail/<str:banner_id>/", views.banner_detail, kwargs, name="banner-detail"
            ),
            path("banner/edit/<str:pk>/", views.BannerEdit.as_view(), kwargs, name="banner-edit"),
        ]

    return patterns
