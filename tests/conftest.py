"""pytest 公共 fixtures。"""

import sys
from pathlib import Path

# 把项目根加到 sys.path，让 `from shared.xxx` 能工作
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
