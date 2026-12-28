from django.urls import path

from . import views
from core.game_urls import game_urlpatterns

app_name = "hsr"
urlpatterns = game_urlpatterns(app_name) + [
    path("import/file/", views.import_file, name="import-file"),
    path("items/add/", views.add_item, name="item-add"),
    path("items/add/search/", views.add_search_item, name="item-add-search"),
    path("pets/overview/<str:type_id>/", views.overview_pet, name="pet-overview"),
]
