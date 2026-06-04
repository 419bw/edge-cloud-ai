#!/usr/bin/env python
"""PC 边缘模拟器启动脚本。

包装 edge/main.py，自动注入 EDGE_BACKEND=pc 等环境变量，
无需命令行输入任何参数。

用法：
    python pc_simulator/start_edge_simulator.py            # 自动模式（USB→fallback 视频）
    python pc_simulator/start_edge_simulator.py --video    # 强制 fallback 视频
    python pc_simulator/start_edge_simulator.py --device   # 强制 USB 0
    python pc_simulator/start_edge_simulator.py --headless # 无头模式（不弹窗）
"""

import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


def main():
    import argparse
    parser = argparse.ArgumentParser(description="PC 边缘模拟器")
    parser.add_argument("--video", action="store_true",
                        help="强制使用 fallback 视频（无需摄像头）")
    parser.add_argument("--device", type=int, default=0,
                        help="USB 摄像头索引，默认 0")
    parser.add_argument("--headless", action="store_true",
                        help="无头模式（不弹窗，常用于服务器/容器）")
    parser.add_argument("--no-mqtt", action="store_true",
                        help="禁用 MQTT")
    parser.add_argument("--no-video-server", action="store_true",
                        help="禁用视频流服务")
    args = parser.parse_args()

    # 注入环境变量
    os.environ["EDGE_BACKEND"] = "pc"
    os.environ["ENABLE_VIDEO_SERVER"] = "0" if args.no_video_server else "1"
    os.environ["ENABLE_MQTT"] = "0" if args.no_mqtt else "1"
    os.environ["ENABLE_SCHEDULER"] = "0" if args.no_mqtt else "1"  # 没 MQTT 也不调度
    if args.headless:
        os.environ["SHOW_WINDOW"] = "0"

    # 构造 main.py 的命令行参数
    main_args = ["--source", "video" if args.video else "auto"]
    if args.no_mqtt:
        main_args.append("--no-mqtt")
    if args.no_video_server:
        main_args.append("--no-video-server")
    if args.headless:
        main_args.append("--no-display")

    # 替换 sys.argv 复用 main.main()
    sys.argv = ["edge.main"] + main_args

    from edge import main
    main.main()


if __name__ == "__main__":
    main()
