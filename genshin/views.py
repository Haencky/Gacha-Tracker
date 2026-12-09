from django.shortcuts import render


# Create your views here.
def index(request):
    return render(request, "genshin/index.html", {})


def import_view(request):
    return render(request, "hsr/import.html", {})
