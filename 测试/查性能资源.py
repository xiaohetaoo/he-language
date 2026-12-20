# -*- coding: utf-8 -*-
"""性能与资源基线：热路径耗时门槛 + 50 轮编辑器生命周期无泄漏压测。"""

import gc
import json
import os
import subprocess
import sys
import time
import weakref

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
for _路 in (根目录, 这里):
    if _路 not in sys.path:
        sys.path.insert(0, _路)

from PySide6.QtCore import QEvent, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from 测试工具 import 检查器, 临时目录, 清理目录, 计时倍率  # noqa: E402

配置临时 = 临时目录(prefix="核性能配置_")
os.environ["核工坊_配置目录"] = 配置临时
应用 = QApplication.instance() or QApplication([])

import 核  # noqa: E402
import 大纲  # noqa: E402
import 作用域  # noqa: E402
import 静态检查  # noqa: E402
import 补全  # noqa: E402
import 格式化  # noqa: E402
import 语法扫描  # noqa: E402
import 编辑器  # noqa: E402
import 核工坊Qt  # noqa: E402

验 = 检查器("查性能资源")
基线路径 = os.path.join(这里, "性能基线.json")
默认阈值 = {
    "转译2000行秒": 3.0,
    "静态检查2000行秒": 3.0,
    "大纲2000行秒": 1.0,
    "作用域2000行秒": 2.0,
    "补全2000行秒": 1.5,
    "格式化2000行秒": 1.5,
    "语法扫描2000行秒": 1.0,
    "导入主窗秒": 5.0,
}


def 检(条件, 说明, 详情=""):
    return 验.检(条件, 说明, 详情)


def 量(函数):
    t0 = time.perf_counter()
    结果 = 函数()
    间隔 = time.perf_counter() - t0
    return 间隔, 结果


def 写基线(实测):
    数据 = {
        "schema": 1,
        "说明": "性能门槛按 CI/本机可接受上限设定；实测值仅作参考记录。",
        "阈值": 默认阈值,
        "本机实测": {k: round(v, 4) for k, v in 实测.items()},
    }
    with open(基线路径, "w", encoding="utf-8", newline="\n") as f:
        json.dump(数据, f, ensure_ascii=False, indent=2)
        f.write("\n")


阈值 = dict(默认阈值)
if os.path.isfile(基线路径):
    with open(基线路径, encoding="utf-8") as f:
        阈值.update(json.load(f).get("阈值", {}))

print("== 一、热路径耗时门槛 ==")
# 生成 2000 行带定义/调用/中文引号注释的核源码，避免只测简单重复行。
行们 = []
for i in range(400):
    行们.append("核定义 函%d(甲):" % i)
    行们.append("    乙 = 甲 + %d  # 注释" % i)
    行们.append('    核说("值", 乙)')
    行们.append("核说(函%d(1))" % i)
    行们.append("")
    if len(行们) >= 2000:
        break
源 = "\n".join(行们[:2000]) + "\n"

耗时 = {}
耗时["转译2000行秒"], 译文 = 量(lambda: 核.转译(源))
检("print" in 译文, "2000 行转译有结果")
耗时["静态检查2000行秒"], 问题 = 量(lambda: 静态检查.检查(源))
检(isinstance(问题, list), "2000 行静态检查返回列表")
耗时["大纲2000行秒"], 纲 = 量(lambda: 大纲.取大纲(源))
检(len(纲) >= 400, "2000 行大纲提取出全部定义", len(纲))
耗时["作用域2000行秒"], _ = 量(lambda: 作用域.作用域分析(源))
耗时["补全2000行秒"], 候选 = 量(lambda: 补全.候选(源, "函"))
检(len(候选) > 0, "2000 行补全有候选", len(候选))
耗时["格式化2000行秒"], 格式化结果 = 量(lambda: 格式化.格式化(源))
检(bool(格式化结果.新文.strip()), "2000 行格式化有输出")
耗时["语法扫描2000行秒"], 扫描定义 = 量(lambda: 语法扫描.文档定义名(源))
检(len(扫描定义) >= 400, "2000 行语法扫描提取全部定义", len(扫描定义))

启动码 = (
    "import time;t=time.perf_counter();"
    "import 核工坊Qt;"
    "print('IMPORT_SECONDS', time.perf_counter()-t)"
)
env = dict(os.environ)
env["QT_QPA_PLATFORM"] = "offscreen"
env["PYTHONIOENCODING"] = "utf-8"
env["PYTHONUTF8"] = "1"
env["核工坊_配置目录"] = 配置临时
完成 = subprocess.run(
    [sys.executable, "-c", 启动码], cwd=根目录, env=env,
    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    encoding="utf-8", errors="replace")
导入秒 = None
for 行 in (完成.stdout or "").splitlines():
    if 行.startswith("IMPORT_SECONDS "):
        导入秒 = float(行.split()[1])
耗时["导入主窗秒"] = 导入秒 if 导入秒 is not None else 999.0
检(导入秒 is not None, "子进程导入主窗成功", (完成.stdout or "")[-400:])

for 键, 秒 in 耗时.items():
    上限 = float(阈值.get(键, 默认阈值[键])) * 计时倍率()
    print("  %-18s %6.3fs（上限 %.1fs）" % (键, 秒, 上限))
    检(秒 <= 上限, "%s 耗时 %.3fs ≤ %.1fs" % (键, 秒, 上限))

if "--更新基线" in sys.argv:
    写基线(耗时)

print("== 二、50 轮新建/置文本/强制关闭编辑器：无对象/定时器残留 ==")
临时数据 = 临时目录(prefix="核性能数据_")
窗 = None
try:
    窗 = 核工坊Qt.主窗()
    窗.show()
    应用.processEvents()
    for _ in range(3):
        应用.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        应用.processEvents()
    基文档 = len(窗.文档集)
    基编 = len(窗.findChildren(编辑器.编辑器))
    基定时 = len(窗.findChildren(QTimer))
    弱引用们 = []
    样本 = "\n".join("核说(%d)" % i for i in range(80)) + "\n"
    t0 = time.perf_counter()
    for i in range(50):
        编 = 窗.新建()
        编.置文本(样本 + "# 轮 %d\n" % i)
        编.释放资源()
        窗.关闭文档(编, 强制=True)
        弱引用们.append(weakref.ref(编))
        if i % 5 == 0:
            应用.processEvents()
    压测秒 = time.perf_counter() - t0
    编 = None  # 释放循环变量，避免最后一个编辑器被测试自身引用
    for _ in range(5):
        应用.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        应用.processEvents()
    gc.collect()
    应用.processEvents()
    末文档 = len(窗.文档集)
    末编 = len(窗.findChildren(编辑器.编辑器))
    末定时 = len(窗.findChildren(QTimer))
    存活 = [i for i, w in enumerate(弱引用们) if w() is not None]
    print("  50 轮耗时 %.2fs；文档 %d→%d，编辑器 %d→%d，定时器 %d→%d"
          % (压测秒, 基文档, 末文档, 基编, 末编, 基定时, 末定时))
    检(末文档 == 基文档, "50 轮后文档集数量回到基线", (基文档, 末文档))
    检(末编 == 基编, "50 轮后编辑器子对象回到基线", (基编, 末编))
    检(末定时 == 基定时, "50 轮后 QTimer 数回到基线", (基定时, 末定时))
    检(not 存活, "关闭的 50 个编辑器对象均被回收", 存活[:10])
finally:
    if 窗 is not None:
        窗._收尾退出(真退出=True)
        窗.close()
        应用.processEvents()
    清理目录(临时数据)

清理目录(配置临时)
raise SystemExit(验.结束())