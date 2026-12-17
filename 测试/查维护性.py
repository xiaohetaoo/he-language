# -*- coding: utf-8 -*-
"""维护性护栏：拆分后的依赖方向、清单登记与窄接口协议。

只验结构约定，不跑 Qt 界面：
  1. 核文件.py 可以独立导入，不反向依赖 核.py；
  2. 核.py 仍重新导出旧的读写入口，旧调用方不破；
  3. 未定义清单直接依赖 核文件.读源码；
  4. 对话框的窄宿主 Protocol 存在；
  5. 文件清单与架构说明登记完整。
"""

import inspect
import os
import sys

这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
sys.path.insert(0, 根目录)
sys.path.insert(0, 这里)

from 测试工具 import 检查器, 临时目录, 清理目录  # noqa: E402

验 = 检查器("维护性护栏")

# 先只导入底层模块：此时 核.py 不应被加载，证明没有反向依赖。
import 核文件  # noqa: E402

验.检("核" not in sys.modules, "核文件.py 可独立导入，不依赖 核.py")
验.检(all(hasattr(核文件, 名) for 名 in (
    "读编码顺序", "读失败说明", "写源码文件", "读源码")),
    "核文件.py 暴露完整的读写入口")

临时 = 临时目录("核维护性_")
try:
    样例 = os.path.join(临时, "子目录", "样例.xht")
    好, 实编码, 换编码, 错 = 核文件.写源码文件(样例, "核说（1）\r\n", "utf-8", "\n")
    验.检(好 and 实编码 == "utf-8" and 换编码 == "" and 错 == "",
        "核文件.写源码文件 可原子写入并自动建目录", repr((好, 实编码, 错)))
    文本, 读编码 = 核文件.读源码(样例, 返回编码=True)
    验.检(文本 == "核说（1）\n" and 读编码 == "utf-8",
        "核文件.读源码 返回文本与编码", repr((文本, 读编码)))
    # 编码探测：UTF-16BE 带 BOM 读写后字节序不能翻转
    BE = os.path.join(临时, "大端.xht")
    with open(BE, "wb") as f:
        f.write(b"\xfe\xff" + "核说（2）\n".encode("utf-16-be"))
    文, 编 = 核文件.读源码(BE, 返回编码=True)
    好2, 实2, _换2, _错2 = 核文件.写源码文件(BE, 文, 编, "\n")
    with open(BE, "rb") as f:
        头 = f.read(2)
    验.检(好2 and 实2 == "utf-16-be" and 头 == b"\xfe\xff",
        "UTF-16BE 往返保存仍保留大端 BOM", repr((实2, 头)))
finally:
    清理目录(临时)

import 核  # noqa: E402

验.检(核.读源码 is 核文件.读源码 and 核.写源码文件 is 核文件.写源码文件
      and 核.读失败说明 is 核文件.读失败说明
      and 核.读编码顺序 is 核文件.读编码顺序,
      "核.py 重新导出的旧读写名字指向同一实现")

import 未定义清单  # noqa: E402

验.检(未定义清单.读源码 is 核文件.读源码,
      "未定义清单直接依赖 核文件.读源码（无循环导入）")

import 界面核心  # noqa: E402

验.检(hasattr(界面核心, "快速打开宿主") and hasattr(界面核心, "项目查找宿主"),
      "界面核心暴露对话框窄宿主 Protocol")
from 快速打开 import 快速打开  # noqa: E402
from 项目查找窗口 import 项目查找对话框  # noqa: E402

_快注 = inspect.signature(快速打开.__init__).parameters["主窗"].annotation
_项注 = inspect.signature(项目查找对话框.__init__).parameters["主窗"].annotation
验.检(_快注 is 界面核心.快速打开宿主, "快速打开构造函数标注窄宿主",
      repr(_快注))
验.检(_项注 is 界面核心.项目查找宿主, "项目查找构造函数标注窄宿主",
      repr(_项注))

import 文件清单  # noqa: E402

验.检("核文件.py" in 文件清单.核心代码, "核文件.py 已登记进核心代码清单")
验.检("架构说明.md" in 文件清单.文档, "架构说明.md 已登记进文档清单")
文档 = os.path.join(根目录, "架构说明.md")
with open(文档, encoding="utf-8") as f:
    正文 = f.read()
验.检(all(词 in 正文 for 词 in (
    "核文件.py", "界面核心.py", "旧 Tk 版", "测试/文件清单.py", "测试\\跑全部.py")),
    "架构说明覆盖分层、旧 Tk 冻结区、清单来源与本地检查命令")
验.检(界面核心.可打开后缀 and 界面核心.可打开后缀[0] == 核.扩展名,
      "界面可打开后缀表包含内核源文件后缀", repr(界面核心.可打开后缀))
验.检(界面核心.是项目隐藏目录("build_v001") and not 界面核心.是项目隐藏目录("源码"),
      "隐藏目录规则按同一份模式表派生")

sys.exit(验.结束())