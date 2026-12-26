"""Plan a listing, run read-only marketplace tools, and prepare a reviewable draft."""
import re
import unicodedata
from io import BytesIO
from time import perf_counter

from django.conf import settings
from PIL import Image

from .demo import DEMO_USERS
from .models import Category, Condition, Listing
from .pricing import PRICING_MIN, estimate_price
from .sell_model import ModelUnavailable, analyze_item

ITEM_HINTS = (
    ("羽毛球拍", Category.SPORTS), ("篮球", Category.SPORTS),
    ("耳机", Category.ELECTRONICS), ("键盘", Category.ELECTRONICS),
    ("相机", Category.ELECTRONICS), ("鼠标", Category.ELECTRONICS),
    ("台灯", Category.DORM), ("帆布包", Category.DORM),
    ("教材", Category.BOOKS), ("笔记本", Category.BOOKS),
)
CONDITION_HINTS = (
    (r"有.{0,6}(?:划痕|使用痕迹)|明显磨损|有瑕疵|七成新", Condition.FAIR),
    (r"(?<!不)(?<!非)(?:近全新|九五新|几乎没用|未拆封|只用过.{0,4}次)", Condition.LIKE_NEW),
    (r"(?<!不)(?:成色良好|保存良好|状态良好|九成新|八成新)", Condition.GOOD),
)
RESTRICTED_TERMS = ("代考服务", "代写论文", "出售银行卡", "出售考试答案")
EXAMPLE_TEXT = "打算出一副头戴式蓝牙耳机，成色良好，自习时戴过一学期。想在图书馆门口交接。"


def demo_example():
    with Image.open(settings.BASE_DIR / "static" / "market" / "products.png") as sheet:
        photo = sheet.crop((0, 0, sheet.width // 3, sheet.height // 3)).convert("RGB")
        output = BytesIO()
        photo.save(output, format="JPEG", quality=88)
        return EXAMPLE_TEXT, output.getvalue()


def normal_title(value):
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", value).casefold())


def duplicate_listings(owner, title, category):
    products = owner.listings.filter(
        state__in=[Listing.State.ON_SALE, Listing.State.RESERVED], category=category,
    ).values_list("pk", "title")
    normalized = normal_title(title)
    return [pk for pk, other_title in products[:200] if normal_title(other_title) == normalized]


def contains_restricted_offer(title, description):
    content = normal_title(title + description)
    return any(term in content for term in RESTRICTED_TERMS)


def stated_condition(description):
    for pattern, value in CONDITION_HINTS:
        if re.search(pattern, description):
            return value
    return ""


def offline_fields(description):
    """Keep the original wording and only fill fields with explicit textual clues."""
    title, category = "", ""
    for keyword, possible_category in ITEM_HINTS:
        match = re.search(r"[\u4e00-\u9fff]{0,8}" + keyword, description)
        if match:
            # Common longer names help the existing comparable-sale search.
            known_name = next((name for name in ("头戴式蓝牙耳机", "轻量羽毛球拍", "橘色蘑菇台灯",
                             "机械键盘", "高等数学教材") if name in match[0]), keyword)
            title, category = known_name, possible_category
            break
    condition = stated_condition(description)
    return {"title": title, "category": category, "condition": condition,
            "description": description[:800], "next_step": "compare" if all((title, category, condition)) else "ask"}


def marketplace_checks(owner, fields, demo, plan="compare"):
    title = fields["title"]
    category = fields["category"]
    condition = fields["condition"]
    review_needed = contains_restricted_offer(title, fields["description"])
    allowed = not review_needed
    missing = [label for value, label in ((title, "商品名称"), (category, "分类"), (condition, "成色")) if not value]
    result = {"samples": [], "candidates": 0, "suggestion": "", "duplicates": [],
              "review_needed": review_needed, "missing": missing, "events": []}
    result["events"].append({
        "name": "发布规则检查",
        "detail": "发现需修改或人工复核的描述。" if review_needed else "通过基础关键词检查，请核对描述。",
    })
    if plan == "ask" or missing:
        result["events"].append({"name": "补全资料", "detail": "确认品名、分类和成色后，再检索成交。"})
    elif allowed:
        retrieved = estimate_price(title=title, category=category, condition=condition, demo=demo)
        suggestion = retrieved["suggestion"]
        result.update(
            candidates=retrieved["candidates"],
            suggestion=f"{suggestion:.2f}" if suggestion is not None else "",
            samples=[{**entry, "price": f"{entry['price']:.2f}", "date": entry["date"].date().isoformat()}
                     for entry in retrieved["samples"]],
        )
        count = len(result["samples"])
        detail = f"匹配 {count} 笔成交，计算中位数。" if suggestion is not None else (
            f"找到 {count} 笔，少于 {PRICING_MIN} 笔，等待卖家填写价格。")
        result["events"].append({"name": "检索相似成交", "detail": detail})
    if title and category:
        result["duplicates"] = duplicate_listings(owner, title, category)
        detail = f"本账号有 {len(result['duplicates'])} 件同名在售或预订商品。" if result["duplicates"] else "本账号没有同名在售或预订商品。"
        result["events"].append({"name": "检查重复发布", "detail": detail})
    return result


def start_draft(owner, description, photo, demo, example=False):
    start = perf_counter()
    try:
        fields = analyze_item(description, photo)
        mode = "model"
        detail = "由本地视觉模型整理商品字段，等待卖家核对。"
    except ModelUnavailable:
        fields = offline_fields(description)
        mode = "fallback"
        detail = "本地模型暂未返回结果，使用文字规则，缺失字段可手动编辑。"
    timing = round((perf_counter() - start) * 1000)
    fields["condition"] = stated_condition(description)
    fields["description"] = fields["description"] or description
    result = marketplace_checks(owner, fields, demo, plan=fields.pop("next_step"))
    result["events"].insert(0, {"name": "识别商品", "detail": detail, "ms": timing})
    return owner.selling_drafts.create(
        original=description, image=photo or b"", fields=fields, analysis=result,
        engine=mode, demo_samples=demo, example=example,
    )


def infer_demo(owner, requested=False):
    return bool(settings.DEMO_MODE and (requested or owner.username in DEMO_USERS.values()))
