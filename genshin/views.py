from django.shortcuts import render

from core.context import index_context
from core.games import get_game


# Create your views here.
def index(request):
    return render(
        request, "core/game_index.html", context={"types": index_context(get_game("genshin"))}
    )


def import_view(request):
    return render(request, "hsr/import.html", {})
