# Create your views here.
import logging
import os
from tempfile import NamedTemporaryFile

from django.contrib import messages
from django.core.cache import cache
from django.db.models import Avg, Count, F, Max, Min, Q, Sum
from django.db.models.functions import Least
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views import generic

from core.choices import FiftyFifty
from core.context import index_context, item_overview_context
from core.exceptions import ItemCatalogItemDoesNotExistError
from core.games import get_game
from core.importer import ImportJob
from core.services.pity import recalculate_pity
from core.views import api_import_view, run_imports
from hoyo.forms import ImportUrlForm

from .choices import GachaTypes, ItemTypes
from .constants import CELESTIAL_INVITES
from .forms import AddItemForm, BannerEditForm, ImportFileForm
from .importer import ItemCatalog, LegacyParser, WarpWriter, cached_catalog
from .models import Banner, Item, Path, PetType, PetVariant, Warp
from .services import download_missing_images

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


def index(request):
    return render(request, "core/game_index.html", {"types": index_context(get_game("hsr"))})


def import_api_view(request):
    return api_import_view(
        request,
        get_game("hsr"),
        template_name="hsr/import.html",
        extra_context={"file_form": ImportFileForm()},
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


def search_item(request):
    """
    Searches for items
    """
    query = request.GET.get("q", "")
    items = Item.objects.filter(Q(name__icontains=query) | Q(eng_name__icontains=query))
    items = items.order_by("-rarity", "name")
    if not query:
        items = None

    return render(request, "hsr/partials/item_menu.html", {"items": items})


def detail_item(request, item_id: str):
    """
    Returns detailed information about given item

    Args:
        item_id(str): unique item identifier
    """

    item = get_object_or_404(
        Item.objects.annotate(pull_count=Count("pulls"))
        .annotate(featured_pulls_total=Sum("pulls__featured_pity"))
        .annotate(featured_pull_avg=Avg("pulls__featured_pity"))
        .select_related("damage_type", "path"),
        item_id=item_id,
    )
    warps = item.pulls.order_by("-id")
    count = len(warps)
    eidolon = min(count - 1, 6)
    lvl = min(count, 5)

    return render(
        request,
        "hsr/item_detail.html",
        {"item": item, "pulls": warps, "count": count, "eidolon": eidolon, "lvl": lvl},
    )


def overview_item(request):
    """
    Overview of all obtained items
    """
    rar = request.GET.getlist("rarity")
    path = request.GET.getlist("path")
    types = request.GET.getlist("type")
    items = (
        Item.objects.select_related("path", "damage_type")
        .all()
        .annotate(pull_count=Count("pulls"))
        .annotate(eidolon=Least(F("pull_count") - 1, 6), lvl=Least(F("pull_count"), 5))
        .order_by("-rarity", "-pull_count", "item_type", "name")
    )

    if rar:
        items = items.filter(rarity__in=rar)
    if path:
        items = items.filter(path__in=path)
    if types:
        items = items.filter(item_type__in=types)
    paths = Path.objects.order_by("name")
    rarities = [
        {"value": r, "icon_url": Item.rarity_icon_url_for(r)}
        for r in Item.objects.values_list("rarity", flat=True).distinct().order_by("-rarity")
    ]

    return render(
        request, "core/item_overview.html", item_overview_context(get_game("hsr"), request.GET)
    )

    return render(
        request,
        "hsr/item_overview.html",
        {
            "items": items,
            "paths": paths,
            "rarities": rarities,
            "item_types": ItemTypes.choices,
            "selected_rarities": [int(r) if r.isdigit() else r for r in rar],
            "selected_paths": [int(p) for p in path],
            "selected_types": types,
        },
    )


def overview_banner(request, gacha_type: str):
    """
    Overview about all pulled banner
    """
    game = get_game("hsr")
    available = set(Warp.objects.order_by().values_list("gacha_type", flat=True).distinct())
    tabs = [t for t in GachaTypes if t in available and t in game.featured_types]
    if gacha_type not in GachaTypes.values:
        raise Http404
    item_type = game.gacha_types_info[gacha_type].item_type
    banner = (
        Banner.objects.select_related("featured_item")
        .filter(gacha_type=gacha_type)
        .annotate(
            pull_count=Count("pulls"),
            first_pull=Min("pulls__id"),
            featured_pulls=Count("pulls", filter=Q(pulls__item=F("featured_item"))),
            lost=Count("pulls", filter=Q(pulls__fifty_fifty=FiftyFifty.LOST)),
        )
        .order_by("-first_pull")
    )
    return render(
        request,
        "hsr/banner_overview.html",
        {
            "banner": banner,
            "tabs": tabs,
            "item_type": item_type,
            "placeholder_url": Item.placeholder_url_for(item_type),
            "gacha_type": gacha_type,
        },
    )


def _distribution(counts: list[tuple[int, int]], total: int) -> list[dict]:
    """
    Builds the segments of the stacked rarity bar

    Args:
        counts(list[tuple[int, int]]): rarity and count pairs
        total(int): total pulls

    Returns:
        segments(list[dict]): rarity, count, x offset and width in percent
    """
    segments = []
    offset = 0
    for rarity, count in counts:
        width = count / total * 100
        segments.append({"rarity": rarity, "count": count, "x": offset, "width": width})
        offset += width
    return segments


def detail_banner(request, banner_id):
    """
    Detailed information about a banner, its warps and obtained items

    Args:
        banner_id(str): gacha id of the banner
    """
    four = Q(pulls__item__rarity=4)
    banner = get_object_or_404(
        Banner.objects.select_related("featured_item").annotate(
            pull_count=Count("pulls"),
            five=Count("pulls", filter=Q(pulls__item__rarity=5)),
            four=Count("pulls", filter=four),
            four_characters=Count(
                "pulls", filter=four & Q(pulls__item__item_type=ItemTypes.CHARACTER)
            ),
            four_light_cones=Count(
                "pulls", filter=four & Q(pulls__item__item_type=ItemTypes.LIGHT_CONE)
            ),
            featured_pulls=Count("pulls", filter=Q(pulls__item=F("featured_item"))),
            lost=Count("pulls", filter=Q(pulls__fifty_fifty=FiftyFifty.LOST)),
            first_time=Min("pulls__time"),
            last_time=Max("pulls__time"),
        ),
        gacha_id=banner_id,
    )
    warps = list(banner.pulls.select_related("item").order_by("-id"))
    items = (
        Item.objects.filter(pulls__banner=banner, rarity__gte=4)
        .annotate(obtained=Count("pulls"))
        .order_by("-rarity", "-obtained", "name")
    )
    info = get_game("hsr").gacha_types_info[banner.gacha_type]
    three = banner.pull_count - banner.five - banner.four  # ty: ignore[missing-attribute]
    total = banner.pull_count or 1  # ty: ignore[missing-attribute]

    return render(
        request,
        "hsr/banner_detail.html",
        {
            "banner": banner,
            "item_type": info.item_type,
            "placeholder_url": Item.placeholder_url_for(info.item_type),
            "has_50_50": info.featured,
            "pulls": warps,
            "items": items,
            "five_pities": [w.pity for w in reversed(warps) if w.item.rarity == 5],
            "distribution": _distribution([(5, banner.five), (4, banner.four), (3, three)], total),  # ty: ignore[missing-attribute]
        },
    )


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
                download_missing_images(catalog)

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


class EditBanner(generic.edit.UpdateView):
    model = Banner
    form_class = BannerEditForm
    template_name = "hsr/partials/banner_edit_view.html"

    def form_valid(self, form):
        self.object = form.save()
        recalculate_pity(get_game("hsr"))
        response = HttpResponse()
        response["HX-Refresh"] = "true"
        return response

    def get_form(self, form_class=None):
        form = super().get_form(form_class=form_class)
        form.fields["featured_item"].queryset = (  # ty: ignore[missing-attribute]
            Item.objects.filter(
                rarity=5, item_type=get_game("hsr").item_types[self.object.gacha_type]
            )
            .exclude(item_id__in=CELESTIAL_INVITES)
            .order_by("name")
        )
        return form
