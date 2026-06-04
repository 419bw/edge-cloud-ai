"""用真实图片测试云端 Agent。

用法：
    # 1. 用本地图片
    python scripts/test_with_real_image.py --image /path/to/your.jpg

    # 2. 用 URL 下载图片
    python scripts/test_with_real_image.py --url https://example.com/cat.jpg

    # 3. 用我们准备的示例图片
    python scripts/test_with_real_image.py
"""

import argparse
import base64
import io
import json
import os
import sys
import time
from pathlib import Path

import requests

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

CLOUD_API = os.environ.get("CLOUD_API_URL", "http://127.0.0.1:9000")


def load_image_from_file(path: str) -> bytes:
    """从文件加载图片。"""
    return Path(path).read_bytes()


def load_image_from_url(url: str) -> bytes:
    """从 URL 下载图片。"""
    r = requests.get(url, timeout=30)
    r.raise_for_status()
    return r.content


def create_sample_image() -> bytes:
    """生成一张示例图片（红绿蓝三色块 + 文字）。"""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        raise SystemExit("需要 pip install Pillow")

    # 800x600 彩色图
    img = Image.new("RGB", (800, 600), color=(245, 245, 245))
    draw = ImageDraw.Draw(img)

    # 三个彩色块（模拟多个目标）
    draw.rectangle([(80, 100), (280, 400)], fill=(220, 50, 50), outline="black", width=3)  # 红色块
    draw.rectangle([(320, 100), (520, 400)], fill=(50, 200, 50), outline="black", width=3)  # 绿色块
    draw.rectangle([(560, 100), (760, 400)], fill=(50, 80, 220), outline="black", width=3)  # 蓝色块

    # 文字标注
    try:
        # 尝试加载系统字体
        font = ImageFont.truetype("arial.ttf", 28)
        small = ImageFont.truetype("arial.ttf", 20)
    except OSError:
        font = ImageFont.load_default()
        small = font

    draw.text((100, 450), "Person A", fill="black", font=font)
    draw.text((340, 450), "Vehicle", fill="black", font=font)
    draw.text((580, 450), "Equipment", fill="black", font=font)
    draw.text((150, 50), "Edge-Cloud Test Scene", fill="black", font=font)
    draw.text((150, 530), f"Generated at {time.strftime('%Y-%m-%d %H:%M:%S')}",
              fill="gray", font=small)

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return buf.getvalue()


def downscale_image(img_bytes: bytes, max_size: int = 224) -> bytes:
    """缩小图片到 max_size（用于 crop_b64）。"""
    from PIL import Image
    img = Image.open(io.BytesIO(img_bytes))
    img.thumbnail((max_size, max_size), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=80)
    return buf.getvalue()


def send_alert(image_bytes: bytes, reason: str = "behavior_analysis",
               cls: str = "person", conf: float = 0.88,
               extra_prompt: str = "") -> dict:
    """发送告警到云端 API。

    参数：
        image_bytes: 原始图片字节
        reason: 告警原因
        cls: 类别
        conf: 置信度
        extra_prompt: 附加提示（自定义场景描述）

    返回：
        响应 JSON
    """
    # 缩放为 crop
    crop = downscale_image(image_bytes, 224)
    crop_b64 = base64.b64encode(crop).decode("ascii")
    thumb_b64 = base64.b64encode(downscale_image(image_bytes, 320)).decode("ascii")

    alert = {
        "device_id": "manual-test",
        "ts": int(time.time() * 1000),
        "frame_id": int(time.time() % 10000),
        "reason": reason,
        "detections": [
            {
                "cls": cls,
                "cls_id": 0,
                "conf": conf,
                "bbox": [50, 50, 250, 250],
            }
        ],
        "crop_b64": crop_b64,
        "thumb_b64": thumb_b64,
    }

    print(f"\n[发送告警] 类别={cls} 置信度={conf} 原因={reason}")
    if extra_prompt:
        print(f"  场景描述: {extra_prompt}")
    print(f"  图像大小: {len(image_bytes)} bytes")
    print(f"  等待 Agent 分析...")

    r = requests.post(f"{CLOUD_API}/alerts", json=alert, timeout=60)
    r.raise_for_status()
    return r.json()


def test_scenarios():
    """测试多个场景。"""
    print("=" * 70)
    print(" 边云协同系统 - 真实图片测试")
    print("=" * 70)
    print(f"云端 API: {CLOUD_API}\n")

    # 检查 API 健康
    try:
        r = requests.get(f"{CLOUD_API}/health", timeout=3)
        health = r.json()
        print(f"[健康检查] {health}")
        if not health.get("ok"):
            print("⚠️  云端 API 不健康，请检查日志")
            return
        if not health.get("agent_ready"):
            print("⚠️  Agent 未就绪，请检查 SENSENOVA_API_KEY")
            return
    except Exception as e:
        print(f"❌ 无法连接云端 API: {e}")
        return

    # 场景 1: 自定义图片
    if args.image or args.url:
        print("\n--- 场景 1: 使用指定图片 ---")
        if args.image:
            img_bytes = load_image_from_file(args.image)
            print(f"  加载本地: {args.image}")
        else:
            img_bytes = load_image_from_url(args.url)
            print(f"  下载 URL: {args.url}")
        result = send_alert(img_bytes, reason=args.reason, cls=args.cls, conf=args.conf)
        print_response(result)
        return

    # 场景 2: 自动生成示例
    print("\n--- 场景 2: 自动生成的示例图（红绿蓝三色块） ---")
    print("  提示：用 --image 传你自己的图片可以测真实场景")
    img_bytes = create_sample_image()
    result = send_alert(
        img_bytes,
        reason="behavior_analysis",
        cls="person",
        conf=0.92,
        extra_prompt="图中包含 3 个色块：红/绿/蓝，模拟多个目标",
    )
    print_response(result)

    # 场景 3: 黑名单测试
    print("\n\n--- 场景 3: 黑名单告警测试 ---")
    result = send_alert(
        img_bytes,
        reason="blacklist",
        cls="knife",
        conf=0.78,
        extra_prompt="模拟黑名单告警",
    )
    print_response(result)


def print_response(result: dict):
    """打印响应结果。"""
    print(f"\n[响应] 状态: ok, 事件 ID: {result.get('event_id')}")
    print("=" * 70)
    print("【Agent 分析报告】")
    print("=" * 70)
    print(result.get("reply", "(无回复)"))
    print("=" * 70)


# --------------------- 入口 ---------------------

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="用真实图片测试云端 Agent")
    parser.add_argument("--image", "-i", help="本地图片路径")
    parser.add_argument("--url", "-u", help="图片 URL")
    parser.add_argument("--reason", default="behavior_analysis",
                        choices=["behavior_analysis", "blacklist", "low_confidence", "manual"],
                        help="告警原因")
    parser.add_argument("--cls", default="person", help="检测类别")
    parser.add_argument("--conf", type=float, default=0.88, help="置信度")
    parser.add_argument("--api", default="http://127.0.0.1:9000", help="云端 API 地址")
    args = parser.parse_args()

    os.environ["CLOUD_API_URL"] = args.api
    test_scenarios()
