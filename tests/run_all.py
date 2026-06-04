"""零依赖回归测试运行器（替代 pytest）。

用法：
    python tests/run_all.py                  # 跑所有测试
    python tests/run_all.py --module shared  # 跑单个模块
    python tests/run_all.py --verbose        # 详细模式

设计目标：
- 不依赖 pytest / unittest discover，0 配置
- 失败立即停止（CI 友好），可选 --no-fail-fast
- 输出每条测试 PASS/FAIL + 失败原因
- 退出码：0=全部通过，1=有失败

支持的"伪 fixture"（参数注入）：
- tmp_path:  自动注入一个临时目录 Path 对象
- tmp_dir:   同上（仅改名）
"""

import argparse
import importlib
import inspect
import sys
import tempfile
import traceback
from pathlib import Path
from typing import Callable, get_type_hints

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


# 颜色（Windows Terminal 支持 ANSI）
GREEN = "\033[92m"
RED = "\033[91m"
YELLOW = "\033[93m"
CYAN = "\033[96m"
RESET = "\033[0m"


def _build_fixtures(func: Callable) -> dict:
    """根据函数签名构造 fixture。"""
    sig = inspect.signature(func)
    fixtures = {}
    for pname, param in sig.parameters.items():
        ann = param.annotation
        # tmp_path / tmp_dir：Path
        if pname in ("tmp_path", "tmp_dir") or ann is Path:
            fixtures[pname] = Path(tempfile.mkdtemp(prefix="test_"))
    return fixtures


def discover_test_functions(module) -> list[tuple[str, Callable]]:
    """从模块中收集 test_ 开头的方法。"""
    tests = []
    for name, obj in inspect.getmembers(module, inspect.isfunction):
        if name.startswith("test_"):
            tests.append((name, obj))
    tests.sort(key=lambda x: x[0])
    return tests


def run_module(module_name: str, verbose: bool = False, fail_fast: bool = True) -> tuple[int, int]:
    """跑一个测试模块。返回 (passed, failed)。"""
    print(f"\n{CYAN}=== {module_name} ==={RESET}")
    try:
        module = importlib.import_module(module_name)
    except Exception as e:
        print(f"{RED}✗ 模块导入失败: {e}{RESET}")
        traceback.print_exc()
        return (0, 1)

    tests = discover_test_functions(module)
    if not tests:
        print(f"{YELLOW}(无 test_ 函数){RESET}")
        return (0, 0)

    # 收集 class 内的测试方法
    test_classes = []
    for name, obj in inspect.getmembers(module, inspect.isclass):
        if name.startswith("Test") and obj.__module__ == module_name:
            for method_name, method in inspect.getmembers(obj, inspect.isfunction):
                if method_name.startswith("test_"):
                    test_classes.append((f"{name}.{method_name}", method))

    all_tests = tests + test_classes
    passed = 0
    failed = 0

    for test_name, test_func in all_tests:
        if verbose:
            print(f"  {CYAN}→{RESET} {test_name} ...", end=" ", flush=True)
        try:
            fixtures = _build_fixtures(test_func)
            test_func(**fixtures)
            if verbose:
                print(f"{GREEN}PASS{RESET}")
            else:
                print(f"  {GREEN}✓{RESET} {test_name}")
            passed += 1
        except Exception as e:
            if verbose:
                print(f"{RED}FAIL{RESET}")
                print(f"    {RED}{type(e).__name__}: {e}{RESET}")
            else:
                print(f"  {RED}✗{RESET} {test_name}: {type(e).__name__}: {e}")
            failed += 1
            if fail_fast:
                return (passed, failed)

    return (passed, failed)


def main():
    parser = argparse.ArgumentParser(description="边云协同系统 - 回归测试")
    parser.add_argument("--module", "-m", help="只跑指定模块，如 tests.test_shared")
    parser.add_argument("--verbose", "-v", action="store_true", help="详细输出")
    parser.add_argument("--no-fail-fast", action="store_true", help="失败不停止")
    args = parser.parse_args()

    print("=" * 60)
    print("  边云协同智能系统 - 回归测试")
    print("=" * 60)

    all_modules = [
        "tests.test_shared",
        "tests.test_config",
        "tests.test_scheduler",
        "tests.test_scheduler_image",
        "tests.test_detector",
        "tests.test_camera",
        "tests.test_video_server",
        "tests.test_mqtt_client",
        "tests.test_llm_factory",
        "tests.test_agent",
        "tests.test_api",
        "tests.test_dashboard",
    ]

    if args.module:
        modules = [args.module]
    else:
        modules = all_modules

    total_pass = 0
    total_fail = 0
    failed_modules = []

    for mod in modules:
        p, f = run_module(mod, verbose=args.verbose, fail_fast=not args.no_fail_fast)
        total_pass += p
        total_fail += f
        if f > 0:
            failed_modules.append(mod)

    print("\n" + "=" * 60)
    print(f"  汇总: {GREEN}{total_pass} passed{RESET}, {RED}{total_fail} failed{RESET}")
    if failed_modules:
        print(f"  失败模块: {', '.join(failed_modules)}")
    print("=" * 60)

    sys.exit(0 if total_fail == 0 else 1)


if __name__ == "__main__":
    main()
