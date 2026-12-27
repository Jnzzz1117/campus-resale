from django import forms

from .forms import ListingForm, clean_listing_image


class SellInputForm(forms.Form):
    description = forms.CharField(
        label="商品描述",
        max_length=650,
        required=False,
        widget=forms.Textarea(
            attrs={
                "rows": 5,
                "placeholder": "例如：想出一副头戴式蓝牙耳机，成色良好，用过一学期，图书馆门口交接。",
            }
        ),
    )
    photo = forms.ImageField(
        label="添加一张商品照片",
        required=False,
        widget=forms.FileInput(attrs={"accept": "image/jpeg,image/png,image/webp"}),
    )
    demo = forms.BooleanField(label="用模拟成交演示定价", required=False)

    def clean_photo(self):
        return clean_listing_image(self.cleaned_data.get("photo"), max_edge=768)

    def clean(self):
        values = super().clean()
        if not self.errors and not (values.get("description") or values.get("photo")):
            raise forms.ValidationError("请填一段描述，或选择一张商品照片。")
        return values


class SellReviewForm(ListingForm):
    allow_duplicate = forms.BooleanField(label="确定要再发布一件同名商品", required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields.pop("photo")
        self.fields["price"].required = False
        self.fields["description"].widget.attrs["rows"] = 4
        self.fields["description"].required = False
