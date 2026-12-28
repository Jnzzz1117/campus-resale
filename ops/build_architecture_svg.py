"""Render the offline portfolio architecture diagram from fixed layout data."""

import argparse
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "docs/portfolio/architecture.svg"
PALETTES = {
    "edge": ("#f6f8fc", "#d7dfeb", "#284361"),
    "app": ("#eef5ff", "#c5d9ef", "#214b75"),
    "ai": ("#f3f0fc", "#d9cdef", "#584283"),
    "data": ("#ecf6f1", "#c5dfd1", "#215d50"),
    "observability": ("#fff6e8", "#efd7aa", "#6f4c23"),
}


def node(parent, element, **attrs):
    return ET.SubElement(parent, element, {key.replace("_", "-"): str(value) for key, value in attrs.items()})


def rect(parent, x, y, width, height, fill, stroke="none", *, radius=12):
    return node(parent, "rect", x=x, y=y, width=width, height=height, rx=radius, fill=fill, stroke=stroke)


def text(parent, x, y, value, *, size=19, color="#26374b", weight=400, anchor="start"):
    node(
        parent, "text", x=x, y=y, font_size=size, fill=color, font_weight=weight, text_anchor=anchor
    ).text = value


def area(parent, x, y, width, height, label, kind):
    fill, stroke, ink = PALETTES[kind]
    rect(parent, x, y, width, height, fill, stroke)
    text(parent, x + 22, y + 37, label, size=20, color=ink, weight=700)


def card(parent, x, y, width, height, title, lines, kind):
    _, stroke, ink = PALETTES[kind]
    group = node(parent, "g")
    node(group, "title").text = title
    node(group, "desc").text = "。".join(lines)
    rect(group, x, y, width, height, "#ffffff", stroke)
    rect(group, x + 14, y + 16, 4, 16, ink, radius=2)
    text(group, x + 28, y + 31, title, size=20, color=ink, weight=700)
    for index, line in enumerate(lines):
        text(group, x + 19, y + 58 + 23 * index, line, size=17)


def arrow(parent, route, *, dash=False):
    options = {
        "stroke": "#63758c",
        "stroke_width": "2",
        "fill": "none",
        "marker_end": "url(#arrow)",
    }
    if dash:
        options["stroke_dasharray"] = "5 5"
    node(parent, "path", d=route, **options)


def draw_arrows(parent):
    arrow(parent, "M 203 308 V 382")
    arrow(parent, "M 343 452 H 400 V 374 H 455")
    arrow(parent, "M 343 246 H 389 V 322 H 455", dash=True)
    arrow(parent, "M 203 595 V 533", dash=True)

    arrow(parent, "M 842 325 H 908 V 230 H 1004")
    arrow(parent, "M 842 347 H 925 V 196 H 1401 V 213")
    arrow(parent, "M 842 379 H 943 V 456 H 1004")
    arrow(parent, "M 842 401 H 972 V 414 H 1411 V 425")
    arrow(parent, "M 635 579 H 650 V 646 H 1430 V 598")
    arrow(parent, "M 1320 598 V 617 H 955 V 551 H 854")
    arrow(parent, "M 854 589 H 980 V 555 H 1004")

    arrow(parent, "M 563 852 H 401")
    arrow(parent, "M 1120 852 H 915")
    arrow(parent, "M 510 431 V 460 H 438 V 717 H 244 V 804", dash=True)
    arrow(parent, "M 712 635 V 708 H 345 V 804", dash=True)


def draw():
    svg = ET.Element(
        "svg",
        {
            "xmlns": "http://www.w3.org/2000/svg",
            "viewBox": "0 0 1600 1000",
            "width": "1600",
            "height": "1000",
            "role": "img",
            "aria-labelledby": "title description",
            "font-family": "'Microsoft YaHei','PingFang SC','Noto Sans CJK SC',sans-serif",
        },
    )
    node(svg, "title", id="title").text = "拾集系统总览"
    node(svg, "desc", id="description").text = "从浏览器到 Django、交易数据、本地 AI 和可观测性。"
    defs = node(svg, "defs")
    marker = node(
        defs,
        "marker",
        id="arrow",
        viewBox="0 0 10 10",
        refX=9,
        refY=5,
        markerWidth=6,
        markerHeight=6,
        orient="auto-start-reverse",
    )
    node(marker, "path", d="M 0 0 L 10 5 L 0 10 Z", fill="#63758c")

    rect(svg, 0, 0, 1600, 1000, "#ffffff", radius=0)
    text(svg, 53, 66, "拾集 · 系统总览", size=40, color="#142b45", weight=700)
    text(svg, 54, 102, "校园二手交易与智能帮卖平台", size=21, color="#40526a")
    text(svg, 1546, 67, "单机 Docker Compose · 单库", size=19, anchor="end", weight=700)
    text(svg, 1546, 100, "演示 9 服务 · 生产长驻 10 容器，另有证书初始化", size=16, anchor="end")
    node(svg, "line", x1=53, y1=125, x2=1547, y2=125, stroke="#dde5ee")

    area(svg, 53, 147, 310, 555, "客户端与入口", "edge")
    area(svg, 427, 147, 464, 555, "应用与后台任务", "app")
    area(svg, 991, 147, 555, 210, "本地 AI", "ai")
    area(svg, 991, 367, 555, 335, "交易与缓存数据", "data")
    area(svg, 53, 741, 1493, 180, "可观测性", "observability")

    draw_arrows(svg)

    card(svg, 74, 206, 269, 102, "浏览器", ("Vue 3 SPA · /app/", "草稿审核、订单与钱包"), "edge")
    card(
        svg,
        74,
        382,
        269,
        151,
        "Nginx · 生产入口",
        ("8088 跳转 HTTPS 8443", "代理 HTTPS / WSS", "SSE 路由关闭缓冲", "外部 /metrics/ 返回 404"),
        "edge",
    )
    card(
        svg,
        74,
        595,
        269,
        86,
        "certificate",
        ("一次性初始化，自签证书卷",),
        "edge",
    )
    text(svg, 214, 348, "HTTPS / WSS", size=15, color="#53667b")
    text(svg, 337, 213, "演示 8096 直连", size=14, color="#53667b")
    text(svg, 211, 572, "证书卷", size=15, color="#53667b")

    card(
        svg,
        455,
        286,
        387,
        145,
        "web · Django ASGI",
        (
            "演示 Daphne · 生产 Uvicorn 双工作进程",
            "DRF REST · SSE 阶段事件",
            "Channels 推送订单变化",
            "修订白名单补丁与行锁复核",
        ),
        "app",
    )
    card(svg, 455, 505, 180, 106, "beat", ("Celery 定时调度", "任务提交到 Redis"), "app")
    card(
        svg,
        664,
        505,
        190,
        130,
        "worker",
        ("过期关单", "Outbox 中继", "执行定时对账"),
        "app",
    )
    text(svg, 481, 662, "Redis Broker → Worker · Channels", size=16, color="#40526a")
    text(svg, 481, 686, "Outbox 事务内落库 · 提交后投递", size=16, color="#40526a")

    card(
        svg,
        1004,
        213,
        238,
        116,
        "model · 8097",
        ("llama.cpp · Qwen3.5-0.8B", "单并发槽位，核心与增强分段"),
        "ai",
    )
    card(
        svg,
        1281,
        213,
        244,
        116,
        "embed · 8098",
        ("bge-small-zh-v1.5 · 512 维", "TF-IDF 回退与失败冷却"),
        "ai",
    )

    card(
        svg,
        1004,
        425,
        238,
        173,
        "MySQL 8.4",
        ("商品、预订与模拟支付", "复式凭证 · Outbox", "卖家草稿与修订审计", "行锁 + 版本号 + 唯一索引"),
        "data",
    )
    card(
        svg,
        1281,
        425,
        244,
        173,
        "Redis 7",
        ("列表缓存、限流、向量缓存", "Channels 通道层", "Celery Broker", "向量默认缓存 24 小时"),
        "data",
    )
    text(svg, 1017, 636, "复式凭证 · 对账 8 项", size=17, color="#40526a")
    text(svg, 1017, 665, "AI 工具只读 · 卖家审核后确认发布", size=17, color="#40526a")

    card(
        svg,
        80,
        804,
        321,
        94,
        "采集端点",
        ("Web /metrics/ · 18 族指标", "Worker 9101 · 私网采集"),
        "observability",
    )
    card(svg, 563, 804, 352, 94, "Prometheus", ("抓取 Web 与 Worker", "5 条告警规则"), "observability")
    card(svg, 1120, 804, 397, 94, "Grafana", ("查询 Prometheus", "拾集总览 · 13 个面板"), "observability")
    text(svg, 481, 835, "抓取", size=15, anchor="middle")
    text(svg, 1018, 835, "查询", size=15, anchor="middle")

    text(svg, 54, 954, "生产覆盖层仅暴露 Nginx，模型与监控服务留在 Compose 私网。", size=16, color="#53667b")
    text(svg, 54, 977, "演示监控仅绑定本机 · Prometheus 9090 / Grafana 3000", size=16, color="#53667b")
    text(svg, 1546, 976, "虚线表示演示直连、证书来源或采集端点", size=15, color="#53667b", anchor="end")
    ET.indent(svg, space="  ")
    return b'<?xml version="1.0" encoding="UTF-8"?>' + b"\n" + ET.tostring(svg, encoding="utf-8") + b"\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT, help="Destination SVG")
    parser.add_argument("--check", action="store_true", help="Check that the rendered bytes match the SVG")
    args = parser.parse_args()
    expected = draw()
    if args.check:
        if not args.output.is_file():
            print("architecture SVG missing; run ops/build_architecture_svg.py")
            return 1
        actual = args.output.read_bytes()
        if actual != expected:
            print(f"architecture SVG differs ({len(actual)} bytes on disk; {len(expected)} expected)")
            return 1
        print(f"architecture SVG matches ({len(expected)} bytes)")
    else:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_bytes(expected)
        print(f"wrote architecture SVG ({len(expected)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
