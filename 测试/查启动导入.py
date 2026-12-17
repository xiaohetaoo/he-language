# -*- coding: utf-8 -*-
"""启动导入的轻量性回归。

为什么要有这条：
`核._库目录们()` 在导入器注册/执行源码之前只该算一个路径。它以前
直接 import 包管理器，而包管理器为了下载解压还带着 zipfile 等依赖，
结果只是打开工坊、连一个 .xht 都还没跑，就先加载了整套包管理器。
现在路径策略在 `库路径.py`，这里用子进程确认：导入 核 不会顺手把
包管理器拉进 sys.modules，且库目录仍能正确读到环境变量。

用法：python 测试/查启动导入.py
"""

import os
import subprocess
import sys

这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
sys.path.insert(0, 这里)

from 测试工具 import 临时目录, 清理目录, 检查器  # noqa: E402

临时 = 临时目录("核启动导入_")
库 = os.path.join(临时, "库")
环境 = dict(os.environ)
环境["核语言_库目录"] = 库
环境["PYTHONIOENCODING"] = "utf-8"

验 = 检查器("启动导入")


def 检(说明, 条件, 详情=""):
    return 验.检(条件, 说明, 详情)


代码 = (
    "import sys\n"
    "import 核\n"
    "import 核工坊Qt\n"
    "print('包管理器加载=' + str('包管理器' in sys.modules))\n"
    "print('静态检查加载=' + str('静态检查' in sys.modules))\n"
    "print('库路径=' + str(核._库目录们()[0]))\n"
)

print("== 启动导入不拉包管理器 ==")
try:
    结果 = subprocess.run(
        [sys.executable, "-c", 代码],
        cwd=根目录, env=环境,
        capture_output=True, text=True, encoding="utf-8", timeout=30,
    )
    检("导入 核 成功", 结果.returncode == 0,
       "码=%d，错=%r" % (结果.returncode, (结果.stderr or "")[-300:]))
    检("包管理器没有被导入", "包管理器加载=False" in (结果.stdout or ""),
       "输出=%r" % (结果.stdout or ""))
    检("静态检查没有被导入", "静态检查加载=False" in (结果.stdout or ""),
       "输出=%r" % (结果.stdout or ""))
    检("库目录仍按环境变量解析", ("库路径=" + os.path.abspath(库)) in (结果.stdout or ""),
       "输出=%r" % (结果.stdout or ""))
finally:
    清理目录(临时)

print()
sys.exit(验.结束())
