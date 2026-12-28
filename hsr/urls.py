from django.urls import path

from . import views
from core.game_urls import game_urlpatterns

app_name = "hsr"
urlpatterns = game_urlpatterns(app_name) + [
    path("import/file/", views.import_file, name="import-file"),
    #path("items/search/", views.search_item, name="item-search"),
    #path("items/detail/<str:item_id>/", views.detail_item, name="item-detail"),
    #path("banner/overview/<str:gacha_type>/", views.overview_banner, name="banner-overview"),
    #path("banner/detail/<str:banner_id>/", views.detail_banner, name="banner-detail"),
    path("items/add/", views.add_item, name="item-add"),
    path("items/add/search/", views.add_search_item, name="item-add-search"),
   # path("banner/edit/<pk>", views.EditBanner.as_view(), name="banner-edit"),
    path("pets/overview/<str:type_id>/", views.overview_pet, name="pet-overview"),
]
