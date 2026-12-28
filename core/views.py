from core.services.pity import recalculate_pity
from django import forms
from django.db.models import QuerySet

from core.context import (
    item_overview_context,
    index_context,
    item_detail_context,
    search_item,
    banner_overview_context,
    banner_detail_context,
)
import logging
from collections.abc import Iterable
from typing import Any

from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_not_required  # ty: ignore[missing-module-member]
from django.views.generic import UpdateView
from django.contrib.auth.forms import UserCreationForm
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.utils.translation import gettext_lazy as _

from .exceptions import PullImportError, NoSuchGameError
from .forms import SettingForm
from .games import GameConfig, all_games, hidden_game_keys, get_game
from .importer import ImportJob, ImportMessage
from .models import GameSettings, AbstractBanner, AbstractPityPull

logger = logging.getLogger(__name__)


# Create your views here.
def index(request):
    """
    Index page displaying all games
    """
    return render(request, "core/index.html")


def _has_users() -> bool:
    return get_user_model().objects.exists()


class LoginView(auth_views.LoginView):
    """
    Login page, sends the visitor to the setup page as long as no account exists
    """

    # get() instead of dispatch(): the parent decorates dispatch with login_not_required,
    # overriding it would drop that marker and LoginRequiredMiddleware would loop on /login
    def get(self, request, *args, **kwargs):
        if not _has_users():
            return redirect("setup")
        return super().get(request, *args, **kwargs)


@login_not_required
def setup(request):
    """
    First run setup, creates the admin account. Only reachable while no user exists
    """
    if _has_users():
        return redirect("login")

    if request.method == "POST":
        form = UserCreationForm(request.POST)
        # check again, another request could have created the account in the meantime
        if form.is_valid() and not _has_users():
            user = form.save(commit=False)
            user.is_staff = True
            user.is_superuser = True
            user.save()
            login(request, user)
            return redirect("/")
    else:
        form = UserCreationForm()

    return render(request, "registration/setup.html", {"form": form})


def settings_view(request):
    if request.method == "POST":
        form = SettingForm(request.POST)
        if form.is_valid():
            visible = set(form.cleaned_data["visible_games"])
            for game in all_games():
                GameSettings.objects.update_or_create(
                    game_key=game.game_key, defaults={"visible": game.game_key in visible}
                )
            messages.success(request, _("Settings saved"))
            return redirect("core:settings")
    else:
        hidden = hidden_game_keys()
        form = SettingForm(
            initial={"visible_games": [g.game_key for g in all_games() if g.game_key not in hidden]}
        )

    return render(request, "core/settings.html", {"form": form})


def _add_messages(request, import_messages: Iterable[ImportMessage]) -> None:
    for m in import_messages:
        messages.add_message(request, m.level, m.text)


def run_imports(request, game: GameConfig, jobs: Iterable[ImportJob]) -> bool:
    """
    Runs every job on its own, a failing job does not stop the others.
    Runs the post processing of the game if at least one job succeeded

    Args:
        game(GameConfig): game the jobs belong to
        jobs(Iterable[ImportJob]): jobs to be run

    Returns:
        success(bool): True if at least one job succeeded
    """
    succeeded = False
    for job in jobs:
        try:
            result = job.run()
        except PullImportError as e:
            logger.warning("%s import failed: %r", game.slug, e)
            messages.error(request, e.user_message)
            continue
        succeeded = True
        _add_messages(request, job.writer.result_messages(result))

    if succeeded:
        _add_messages(request, game.after_import())
    return succeeded


def api_import_view(
    request,
    slug: str,
):
    """
    Api import for any game providing api_form_class and api_imports

    Args:
        request: http request
        slug: game slug, used to find the game
        extra_context(dict): additional context, e.g. forms for further tabs
    """
    game = get_game(slug)
    if game.api_form_class is None:
        raise Http404

    if request.method == "POST":
        form = game.api_form_class(request.POST)
        if form.is_valid() and run_imports(request, game, game.api_imports(form.cleaned_data)):
            return redirect(game.url_name)
    else:
        form = game.api_form_class()

    context = {"api_form": form, "active_tab": "api", **game.import_context()}
    return render(request, game.import_template, context)


def item_overview(request, slug: str):
    """
    Generic item overview
    Args:
        request: http request
        slug: game slug, used to find the game

    Returns:
         rendered overview
    """
    game = get_game(slug)
    context = item_overview_context(game, request.GET)
    return render(request, "core/item_overview.html", context)


def item_detail(request, item_id: str, slug: str):
    game = get_game(slug)
    context = item_detail_context(game, item_id)

    return render(request, "core/item_detail.html", context)


def item_search(request, slug: str):
    game = get_game(slug)
    items = search_item(game, request.GET)
    return render(request, "core/partials/item.html#item_menu", {"items": items})


def game_index(request, slug: str):
    """
    Generic game index
    Args:
        request: http request
        slug: game slug, used to find the game

    Returns:
        rendered overview
    """
    game = get_game(slug)
    context = index_context(game)
    return render(request, "core/game_index.html", {"types": context})


def banner_overview(request, gacha_type: str, slug: str):
    """
    Generic banner overview
    Args:
        request: http request
        gacha_type: gacha type banner is connected with
        slug: game slug, used to find the game

    Returns:
    rendered overview
    """
    game = get_game(slug)
    context = banner_overview_context(game, gacha_type)
    return render(request, "core/banner_overview.html", context)


def banner_detail(request, banner_id: str, slug: str):
    """
    Banner detail page
    Args:
        request: http request
        banner_id: banner identifier
        slug: game slug, used to find the game

    Returns:
        rendered detail page
    """
    game = get_game(slug)
    context = banner_detail_context(game, banner_id)

    return render(request, "core/banner_detail.html", context)


class BannerEdit(UpdateView):
    object: AbstractBanner
    template_name = "core/partials/banner_edit.html"
    context_object_name = "banner"

    @property
    def game(self) -> GameConfig:
        return get_game(self.kwargs["slug"])

    def get_queryset(self) -> QuerySet:
        banner_model = self.game.banner_model
        if banner_model is None:
            raise Http404
        return banner_model.objects.all()

    def get_form_class(self):
        return forms.modelform_factory(
            type(self.object),
            fields=["name", "featured_item"],
            labels={"featured_item": _("Featured item")},
            widgets={
                "name": forms.TextInput(attrs={"class": "input w-full"}),
                "featured_item": forms.Select(attrs={"class": "select w-full appearance-none"}),
            },
        )
    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        form.fields["featured_item"].queryset = (self.game.featured_candidates(self.object.gacha_type))  # ty: ignore[missing-attribute]
        return form

    def form_valid(self, form):
        form.save()
        if issubclass(self.game.pull_model, AbstractPityPull):
            recalculate_pity(self.game)
        return HttpResponse(headers={"HX-Refresh": "true"})
