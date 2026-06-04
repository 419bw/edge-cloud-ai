"""Dashboard 模块的导入测试（确保所有页面能正常加载）。"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


def test_dashboard_api_imports():
    """dashboard.utils.api 应能 import。"""
    from dashboard.utils import api
    assert hasattr(api, "get_health")
    assert hasattr(api, "get_stats")
    assert hasattr(api, "get_events")
    assert hasattr(api, "chat")
    assert hasattr(api, "clear_chat")


def test_dashboard_api_health_offline_returns_dict():
    """API 不在线时不应崩。"""
    from dashboard.utils.api import get_health
    import os
    os.environ["CLOUD_API_URL"] = "http://127.0.0.1:9999"  # 不存在的端口
    h = get_health()
    assert isinstance(h, dict)


def test_dashboard_mqtt_subscriber_creates_buffer():
    """MQTT 订阅器应能创建 buffer（即使没连上）。"""
    import os
    from dashboard.utils.mqtt_sub import start_subscriber, stop_subscriber
    buf = start_subscriber(host="127.0.0.1", port=19999)  # 错的端口
    assert buf is not None
    # 写入一条测试数据
    buf.push({"device_id": "test", "reason": "test", "ts": 0})
    recent = buf.recent(10)
    assert len(recent) == 1
    assert recent[0]["device_id"] == "test"
    stop_subscriber()


def test_dashboard_app_imports():
    """dashboard/app.py 应能 import（不启动 streamlit）。"""
    # 直接 import 会触发 set_page_config，可能报 warning 但不应崩
    import importlib
    try:
        mod = importlib.import_module("dashboard.app")
        assert mod is not None
    except Exception as e:
        raise AssertionError(f"dashboard.app import 失败: {e}")


def test_dashboard_pages_exist():
    """四个分页应存在。"""
    pages_dir = PROJECT_ROOT / "dashboard" / "pages"
    assert pages_dir.exists()

    expected = [
        "1_📹_实时监控.py",
        "2_📋_任务日志.py",
        "3_💬_智能助手.py",
        "4_📊_系统状态.py",
    ]
    for p in expected:
        full_path = pages_dir / p
        assert full_path.exists(), f"分页文件不存在: {p}"


def test_dashboard_pages_importable():
    """四个分页都能 import。"""
    import importlib
    for p in ["1_📹_实时监控", "2_📋_任务日志", "3_💬_智能助手", "4_📊_系统状态"]:
        try:
            mod = importlib.import_module(f"dashboard.pages.{p}")
            assert mod is not None
        except Exception as e:
            raise AssertionError(f"分页 {p} import 失败: {e}")


def test_dashboard_streamlit_config_exists():
    """Streamlit 配置文件应存在。"""
    cfg = PROJECT_ROOT / "dashboard" / ".streamlit" / "config.toml"
    assert cfg.exists()
    content = cfg.read_text(encoding="utf-8")
    assert "primaryColor" in content
    assert "port" in content
