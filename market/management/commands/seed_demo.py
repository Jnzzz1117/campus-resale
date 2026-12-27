from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from market.demo import DEMO_USERS
from market.legacy_settlements import backfill_order
from market.models import Listing, Order
from market.payments import signed_success, start_payment
from market.services import change_order, reserve_listing

# The index also identifies the cell in the 3 × 3 demo photo sheet.
ITEMS = [
    (
        "头戴式蓝牙耳机",
        "electronics",
        "good",
        128,
        "银色包耳款，通勤和自习用过一学期。附充电线，图书馆门口可试听。",
        [95, 109, 128, 145, 159],
    ),
    (
        "高等数学与线性代数教材套装",
        "books",
        "good",
        35,
        "三本一起转，少量铅笔笔记。适合大一高数和线代复习。",
        [24, 30, 35, 39, 48],
    ),
    (
        "轻量羽毛球拍",
        "sports",
        "like_new",
        75,
        "4U 轻量拍，选修课只用了两次，送一只练习球。体育馆见。",
        [52, 62, 68, 75, 99],
    ),
    (
        "橘色蘑菇台灯",
        "dorm",
        "good",
        32,
        "暖光，适合床头和宿舍书桌。底座有轻微划痕，开关正常。",
        [19, 25, 30, 32, 42],
    ),
    (
        "奶油绿机械键盘",
        "electronics",
        "like_new",
        149,
        "紧凑布局，手感轻，键帽已清洁。原装数据线和拔键器齐全。",
        [110, 119, 145, 160, 185],
    ),
    (
        "蓝白条纹帆布包",
        "dorm",
        "like_new",
        19,
        "容量可以放下笔记本和水杯，只背过一次。可在北门交接。",
        [12, 16, 19, 22, 25],
    ),
    (
        "室外训练篮球",
        "sports",
        "good",
        45,
        "标准 7 号球，表面有使用痕迹，气密性好。操场面交。",
        [30, 35, 40, 45, 55],
    ),
    (
        "横线笔记本和铅笔套装",
        "books",
        "like_new",
        12,
        "内页未使用，附两支铅笔。适合记课堂笔记或做手账。",
        [6, 8, 10, 12, 15],
    ),
    (
        "银色便携数码相机",
        "electronics",
        "good",
        399,
        "自带闪光灯，附电池和存储卡，机身有轻微掉漆，可试拍。",
        [270, 330, 375, 405, 480],
    ),
]


class Command(BaseCommand):
    help = "添加相互独立的本机演示账号、图片商品和模拟成交。重复运行只补缺失记录。"

    @transaction.atomic
    def handle(self, *args, **options):
        users = {}
        for role, username in DEMO_USERS.items():
            user, created = get_user_model().objects.get_or_create(username=username)
            if created:
                user.set_unusable_password()
                user.save(update_fields=["password"])
            elif user.has_usable_password():
                raise CommandError("演示用户名已被使用，已停止导入。")
            users[role] = user

        now = timezone.now()
        historical, current = 0, 0
        for index in reversed(range(len(ITEMS))):
            title, category, condition, price, description, prices = ITEMS[index]
            defaults = dict(
                seller=users["seller"],
                title=title,
                category=category,
                condition=condition,
                price=price,
                description=description,
                image_slot=index,
                is_demo=True,
            )
            _, created = Listing.objects.get_or_create(demo_key=f"display-{index}", defaults=defaults)
            current += int(created)
            for sample, amount in enumerate(prices):
                prefix = ["自用", "毕业转出", "闲置", "同校转让", "学生自用"][sample]
                data = dict(defaults, title=f"{prefix} · {title}", price=amount)
                listing, created = Listing.objects.get_or_create(
                    demo_key=f"historical-{index}-{sample}",
                    defaults=data,
                )
                if not created:
                    legacy = listing.orders.filter(state=Order.State.COMPLETED, payment__isnull=True).first()
                    if legacy:
                        backfill_order(legacy.pk)
                    continue
                closed = now - timedelta(days=sample * 12 + index + 1)
                reserved = closed - timedelta(hours=4)
                order, _ = reserve_listing(listing_id=listing.pk, buyer=users["buyer"], version=1)
                payment, _ = start_payment(order, users["buyer"])
                signed_success(payment, historical_at=reserved)
                change_order(
                    order_id=order.pk, actor=users["seller"], action="complete", historical_at=closed
                )
                Listing.objects.filter(pk=listing.pk).update(created_at=reserved - timedelta(days=1))
                Order.objects.filter(pk=order.pk).update(created_at=reserved, closed_at=closed)
                order.events.filter(state="reserved").update(created_at=reserved)
                order.events.filter(state="completed").update(created_at=closed)
                historical += 1
        self.stdout.write(self.style.SUCCESS(f"新增 {current} 件演示商品，{historical} 笔模拟成交。"))
