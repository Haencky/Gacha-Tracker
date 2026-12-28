# Create your views here.
import logging
import os
from tempfile import NamedTemporaryFile

from django.contrib import messages
from django.core.cache import cache
from django.db.models import Count
from django.shortcuts import redirect, render
from django.utils.translation import gettext as _

from core.exceptions import ItemCatalogItemDoesNotExistError
from core.games import get_game
from core.importer import ImportJob
from core.views import run_imports
from hoyo.forms import ImportUrlForm

from .forms import AddItemForm, ImportFileForm
from .importer import ItemCatalog, LegacyParser, WarpWriter, cached_catalog
from .models import Item, PetType, PetVariant
from core.services.images import ImageDownloader

logger = logging.getLogger(__name__)


def _render_import(request, file_form: ImportFileForm | None = None):
    """
    Renders the import page with the file tab active
    """
    return render(
        request,
        "hsr/import.html",
        {
            "api_form": ImportUrlForm(),
            "file_form": file_form or ImportFileForm(),
            "active_tab": "file",
        },
    )


def import_file(request):
    """
    Takes file (legacy db)
    """
    if request.method != "POST":
        return _render_import(request)

    form = ImportFileForm(request.POST, request.FILES)
    if not form.is_valid():
        return _render_import(request, file_form=form)

    file = form.cleaned_data["file"]
    with NamedTemporaryFile(suffix=".sqlite3", delete=False) as tmp:
        for chunk in file.chunks():
            tmp.write(chunk)
    try:
        job = ImportJob(LegacyParser(tmp.name), WarpWriter(cached_catalog()))
        succeeded = run_imports(request, get_game("hsr"), [job])
    finally:
        os.remove(tmp.name)

    if succeeded:
        return redirect("hsr:index")
    return _render_import(request, file_form=form)


def _add_candidate(catalog: ItemCatalog, q="") -> list:
    items = catalog.all()
    existing = set(Item.objects.values_list("item_id", flat=True))
    items = [i for i in items if i["item_id"] not in existing and not i["unreleased"]]
    if q:
        items = [
            item for item in items if q.lower() in item["name"].lower() and not item["unreleased"]
        ]

    return sorted(items, key=lambda x: x["name"])


def add_item(request):
    """
    Adds item manually
    """
    catalog = cache.get_or_set("hsr_item_catalog", ItemCatalog.load, 3600)
    items = _add_candidate(catalog)  # ty: ignore[invalid-argument-type]
    form = AddItemForm()

    if request.method == "POST":
        form = AddItemForm(request.POST)
        if form.is_valid():
            item_id = form.cleaned_data["item_id"]

            if Item.objects.filter(item_id=item_id).exists():
                messages.warning(request, _("Item already exists"))
            else:
                try:
                    entry = catalog.get(item_id)  # ty: ignore[missing-union-attribute]
                except ItemCatalogItemDoesNotExistError:
                    messages.error(request, _("Item does not exist"))
                    return redirect("hsr:item-add")
                Item.objects.create_from_catalog(entry, entry.eng_name)
                ImageDownloader(get_game("hsr")).download()

                return redirect("hsr:item-detail", item_id=item_id)

    return render(request, "hsr/item_add.html", {"items": items, "form": form})


def add_search_item(request):
    catalog = cache.get_or_set("hsr_item_catalog", ItemCatalog.load, 3600)
    q = request.GET.get("q", "")

    items = _add_candidate(catalog, q)  # ty: ignore[invalid-argument-type]

    return render(request, "hsr/partials/item_add_candidate.html", {"items": items})


def overview_pet(request, type_id: str):
    tabs = PetType.objects.all()

    pets = (
        PetVariant.objects.all()
        .select_related("pet", "pet__pet_type")
        .filter(pet__pet_type=type_id)
        .annotate(count=Count("pulls"))
        .order_by("name", "-count", "chroma_appearance_id")
    )

    return render(
        request, "hsr/pet_overview.html", {"pets": pets, "tabs": tabs, "pet_type": type_id}
    )
