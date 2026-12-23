from django.shortcuts import render

from core.context import index_context, item_overview_context
from core.games import get_game
from core.views import api_import_view
from genshin.models import Item


# Create your views here.
def index(request):
    return render(
        request, "core/game_index.html", context={"types": index_context(get_game("genshin"))}
    )


def import_api_view(request):
    return api_import_view(request, get_game("genshin"))


def item_overview(request):
    return render(
        request,
        "core/item_overview.html",
        item_overview_context(
            get_game("genshin"),
            request.GET
        ),
    )
