from django import forms
from django.core.files.uploadedfile import UploadedFile
from django.utils.translation import gettext_lazy as _

from .models import Banner


class ImportFileForm(forms.Form):
    file = forms.FileField()

    def clean_file(self) -> UploadedFile:
        f = self.cleaned_data["file"]
        begin = f.read(16)
        f.seek(0)

        if begin != b"SQLite format 3\x00":
            raise forms.ValidationError(_("Invalid db file"))
        return f


class AddItemForm(forms.Form):
    item_id = forms.CharField()


class BannerEditForm(forms.ModelForm):
    class Meta:
        model = Banner
        fields = ["name", "featured_item"]
        labels = {"featured_item": _("Featured item")}
        widgets = {
            "name": forms.TextInput(attrs={"class": "input w-full"}),
            "featured_item": forms.Select(attrs={"class": "select w-full appearance-none"}),
        }
