from decimal import Decimal
from io import BytesIO
from uuid import uuid4

from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.core.files.base import ContentFile
from PIL import Image, ImageOps

from .models import Category, Condition, Listing

SignupForm = UserCreationForm


def clean_listing_image(upload, *, max_edge=1440):
    if not upload:
        return None
    if upload.size > 5 * 1024 * 1024:
        raise forms.ValidationError("图片请控制在 5 MB 以内。")
    try:
        with Image.open(upload) as image:
            if image.format not in {"JPEG", "PNG", "WEBP"} or image.width * image.height > 20000000:
                raise forms.ValidationError("请选择 2000 万像素以内的 JPG、PNG 或 WebP 图片。")
            image.thumbnail((max_edge, max_edge))
            pixels = ImageOps.exif_transpose(image).convert("RGB")
            data = BytesIO()
            pixels.save(data, "JPEG", quality=87, exif=b"", icc_profile=None)
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise forms.ValidationError("图片无法读取，请更换图片。") from exc
    return ContentFile(data.getvalue(), name=f"{uuid4().hex}.jpg")


class ListingForm(forms.ModelForm):
    price = forms.DecimalField(label="标价（元）", min_value=Decimal("0.01"), max_digits=8, decimal_places=2)

    photo = forms.ImageField(
        label="实物照片", required=False, help_text="选填，支持 JPG、PNG 和 WebP，最大 5 MB。"
    )

    def clean_photo(self):
        return clean_listing_image(self.cleaned_data.get("photo"))

    class Meta:
        model = Listing
        fields = ["title", "category", "condition", "price", "description", "photo"]
        widgets = {
            "title": forms.TextInput(attrs={"placeholder": "例如：正版高等数学教材"}),
            "description": forms.Textarea(
                attrs={
                    "rows": 5,
                    "placeholder": "说明使用情况、配件和适合交接的校园区域。请勿填写联系方式。",
                }
            ),
        }


class PriceForm(forms.Form):
    title = forms.CharField(
        label="商品名称",
        min_length=2,
        max_length=70,
        initial="头戴式蓝牙耳机",
        widget=forms.TextInput(attrs={"placeholder": "填写品名，尽量带上型号"}),
    )
    category = forms.ChoiceField(label="商品分类", choices=Category.choices, initial="electronics")
    condition = forms.ChoiceField(label="商品成色", choices=Condition.choices, initial="good")
    sample = forms.ChoiceField(
        label="样本来源",
        choices=[
            ("real", "普通用户完成的订单"),
            ("demo", "模拟成交数据（演示）"),
        ],
        initial="demo",
    )
