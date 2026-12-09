from django.apps import AppConfig


class GenshinConfig(AppConfig):
    name = "genshin"
    game_key = "hk4e"
    verbose_name = "Genshin Impact"
    slug = "genshin"
    url_name = "genshin:index"

    def summary(self):
        from .models import Wish

        return Wish.objects.all().count()
