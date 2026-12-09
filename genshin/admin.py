from django.contrib import admin

from .models import Element, Item, WeaponType, Wish

# Register your models here.
admin.site.register(Element)
admin.site.register(WeaponType)
admin.site.register(Item)
admin.site.register(Wish)
