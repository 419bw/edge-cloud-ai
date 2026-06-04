"""云端 LLM 工厂的回归测试。

包含：
- 单元测试：配置解析、消息构造（不调真实 API）
- 集成测试：真实调商汤 API（设 RUN_SENSENOVA_TEST=1 启用）
"""

import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


def _skip_if_no_real_api_key():
    """检查是否设置了真实的 API Key。"""
    key = os.environ.get("SENSENOVA_API_KEY", "")
    if not key or key.startswith("sk-your-"):
        print(f"  [SKIP] 需设置真实 SENSENOVA_API_KEY 才能跑")
        return True
    return False


# --------------------- 配置解析 ---------------------

def test_default_base_url():
    """未设环境变量时使用默认 base_url。"""
    saved = os.environ.get("SENSENOVA_BASE_URL")
    os.environ.pop("SENSENOVA_BASE_URL", None)
    try:
        from cloud.agent.llm_factory import get_base_url
        assert get_base_url() == "https://token.sensenova.cn/v1"
    finally:
        if saved is not None:
            os.environ["SENSENOVA_BASE_URL"] = saved


def test_default_model():
    """未设环境变量时使用默认模型。"""
    saved = os.environ.get("SENSENOVA_MODEL")
    os.environ.pop("SENSENOVA_MODEL", None)
    try:
        from cloud.agent.llm_factory import get_model
        assert get_model() == "sensenova-6.7-flash-lite"
    finally:
        if saved is not None:
            os.environ["SENSENOVA_MODEL"] = saved


def test_get_api_key_missing_raises():
    """未设 API Key 时应抛 RuntimeError。"""
    saved = os.environ.get("SENSENOVA_API_KEY")
    os.environ.pop("SENSENOVA_API_KEY", None)
    try:
        from cloud.agent.llm_factory import get_api_key
        try:
            get_api_key()
            raise AssertionError("应该抛 RuntimeError")
        except RuntimeError as e:
            assert "SENSENOVA_API_KEY" in str(e)
    finally:
        if saved is not None:
            os.environ["SENSENOVA_API_KEY"] = saved


def test_get_api_key_present():
    """设了 API Key 时能正常读取。"""
    saved = os.environ.get("SENSENOVA_API_KEY")
    os.environ["SENSENOVA_API_KEY"] = "sk-test-12345"
    try:
        from cloud.agent.llm_factory import get_api_key
        assert get_api_key() == "sk-test-12345"
    finally:
        if saved is None:
            os.environ.pop("SENSENOVA_API_KEY", None)
        else:
            os.environ["SENSENOVA_API_KEY"] = saved


# --------------------- 消息构造 ---------------------

def test_get_vision_messages_basic():
    """视觉消息应包含 text + image_url。"""
    from cloud.agent.llm_factory import get_vision_messages

    msgs = get_vision_messages("图中有什么？", "abc123")
    assert len(msgs) == 1
    assert msgs[0]["role"] == "user"
    content = msgs[0]["content"]
    assert isinstance(content, list)
    assert len(content) == 2
    assert content[0]["type"] == "text"
    assert content[0]["text"] == "图中有什么？"
    assert content[1]["type"] == "image_url"
    assert content[1]["image_url"]["url"].startswith("data:image/jpeg;base64,abc123")


def test_get_vision_messages_with_data_uri():
    """如果 b64 已含 data: 前缀，不重复添加。"""
    from cloud.agent.llm_factory import get_vision_messages

    b64 = "data:image/png;base64,abc123"
    msgs = get_vision_messages("?", b64)
    assert msgs[0]["content"][1]["image_url"]["url"] == b64


def test_get_vision_messages_with_system():
    """带 system prompt 时应有 2 条消息。"""
    from cloud.agent.llm_factory import get_vision_messages

    msgs = get_vision_messages("?", "abc", system_prompt="你是助手")
    assert len(msgs) == 2
    assert msgs[0]["role"] == "system"
    assert msgs[0]["content"] == "你是助手"
    assert msgs[1]["role"] == "user"


# --------------------- 客户端构造（不实例化） ---------------------

def test_sensenova_client_init():
    """构造客户端不报错。"""
    os.environ["SENSENOVA_API_KEY"] = "sk-test-123"
    from cloud.agent.llm_factory import SensenovaClient
    client = SensenovaClient()
    assert client.api_key == "sk-test-123"
    assert client.base_url == "https://token.sensenova.cn/v1"
    assert client.model == "sensenova-6.7-flash-lite"


def test_singleton_pattern():
    """get_llm 应返回同一实例。"""
    os.environ["SENSENOVA_API_KEY"] = "sk-test-singleton"
    from cloud.agent import llm_factory
    llm_factory.reset_singleton()
    c1 = llm_factory.get_llm()
    c2 = llm_factory.get_llm()
    assert c1 is c2


# --------------------- 真实 API 集成测试 ---------------------

def test_real_text_chat():
    """真实文本对话测试。"""
    if _skip_if_no_real_api_key():
        return
    from cloud.agent.llm_factory import get_llm

    llm = get_llm()
    resp = llm.chat([
        {"role": "user", "content": "用一句话介绍你自己（不超过 30 字）"},
    ], max_tokens=2048, temperature=0.1)
    assert "choices" in resp
    assert len(resp["choices"]) > 0
    text = resp["choices"][0]["message"]["content"]
    assert text, f"模型未输出文本，可能 finish_reason={resp['choices'][0].get('finish_reason')}"
    assert "SenseNova" in text or "商汤" in text or "AI" in text or "助手" in text, \
        f"应提到 SenseNova/商汤/AI/助手，实际: {text}"
    print(f"\n[真实 API 响应] {text}")


def test_real_vision_chat():
    """真实视觉问答测试。"""
    if _skip_if_no_real_api_key():
        return
    from cloud.agent.llm_factory import get_llm

    # 用 PIL 生成一张合法的 32x32 红色 PNG
    try:
        from PIL import Image
        import io
        import base64

        img = Image.new("RGB", (32, 32), color=(255, 0, 0))  # 纯红
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        red_png_b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    except ImportError:
        print("  [SKIP] 需要 Pillow 库")
        return

    llm = get_llm()
    text = llm.vision_chat(
        user_text="这是什么颜色？只回答颜色名。",
        image_b64=red_png_b64,
        max_tokens=2048,
        temperature=0.1,
    )
    assert text, "模型应输出文本"
    assert "红" in text or "red" in text.lower(), f"应识别红色，实际: {text}"
    print(f"\n[真实视觉 API 响应] {text}")
