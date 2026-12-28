from django import forms
from django.core.files.uploadedfile import UploadedFile
from django.utils.translation import gettext_lazy as _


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
