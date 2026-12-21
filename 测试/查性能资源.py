# -*- coding: utf-8 -*-
"""性能与资源基线：热路径耗时门槛 + 50 轮编辑器生命周期无泄漏压测。"""

import datetime
import gc
import hashlib
import json
import os
import platform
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


def 读快照(路径):
    """读取性能快照 JSON；损坏或结构不对返回 None。"""
    try:
        with open(路径, encoding="utf-8") as f:
            数据 = json.load(f)
    except (OSError, ValueError) as e:
        print("读不了快照 %s：%s" % (路径, e))
        return None
    if not isinstance(数据, dict) or 数据.get("schema") != 1:
        print("快照结构不对（缺少 schema=1）：%s" % 路径)
        return None
    return 数据


def 源码指纹():
    """按 文件清单.核心代码 计算当前源码整体指纹；缺失文件也会进入指纹。"""
    try:
        import 文件清单
        文件们 = sorted(文件清单.核心代码)
    except (ImportError, AttributeError):
        return ""
    摘要 = hashlib.sha256()
    for 名 in 文件们:
        路径 = os.path.join(根目录, 名)
        摘要.update(名.encode("utf-8"))
        try:
            with open(路径, "rb") as f:
                摘要.update(f.read())
        except OSError:
            摘要.update(b"<missing>")
    return 摘要.hexdigest()


def 环境信息():
    """采集快照可比对的运行环境信息。"""
    try:
        import PySide6
        pyside = getattr(PySide6, "__version__", "")
    except ImportError:
        pyside = ""
    return {
        "系统": platform.system(),
        "系统版本": platform.release(),
        "CPU线程": os.cpu_count() or 0,
        "Python": platform.python_version(),
        "PySide6": str(pyside),
        "架构": platform.machine(),
    }


def 当前内存MB():
    """当前进程 RSS 内存（MB）；平台不支持或失败返回 0.0。"""
    try:
        if sys.platform.startswith("win"):
            import ctypes
            from ctypes import wintypes

            class _计数器(ctypes.Structure):
                _fields_ = [
                    ("cb", wintypes.DWORD),
                    ("PageFaultCount", wintypes.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t),
                ]

            计 = _计数器()
            计.cb = ctypes.sizeof(计)
            内核 = ctypes.WinDLL("kernel32", use_last_error=True)
            进程 = ctypes.WinDLL("psapi", use_last_error=True)
            内核.GetCurrentProcess.restype = wintypes.HANDLE
            进程.GetProcessMemoryInfo.argtypes = [
                wintypes.HANDLE, ctypes.POINTER(_计数器), wintypes.DWORD]
            进程.GetProcessMemoryInfo.restype = wintypes.BOOL
            句柄 = 内核.GetCurrentProcess()
            if 进程.GetProcessMemoryInfo(句柄, ctypes.byref(计), 计.cb):
                return round(计.WorkingSetSize / 1024.0 / 1024.0, 2)
            return 0.0
        with open("/proc/self/statm", encoding="utf-8") as f:
            页 = int(f.read().split()[1])
        return round(页 * os.sysconf("SC_PAGE_SIZE") / 1024.0 / 1024.0, 2)
    except Exception:  # noqa: BLE001 - 内存采集失败不能影响性能测试
        return 0.0


def 构造快照(耗时, 压测=None):
    """构造 schema=1 的性能快照；耗时保留 4 位小数。"""
    压测 = 压测 or {}
    return {
        "schema": 1,
        "时间": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "环境": 环境信息(),
        "源码指纹": 源码指纹(),
        "耗时": {k: round(float(v), 4) for k, v in 耗时.items()},
        "压测": dict(压测),
        "内存MB": 当前内存MB(),
    }


def 保存快照(路径, 快照):
    """原子写快照 JSON（临时文件 + os.replace），自动创建父目录。"""
    目录 = os.path.dirname(os.path.abspath(路径))
    os.makedirs(目录, exist_ok=True)
    临时 = 路径 + ".tmp"
    with open(临时, "w", encoding="utf-8", newline="\n") as f:
        json.dump(快照, f, ensure_ascii=False, indent=2)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(临时, 路径)
    return 路径


def 对比快照(旧, 新):
    """比较两次快照：源码指纹/环境差异 + 耗时与压测数值变化。"""
    旧耗时 = 旧.get("耗时") if isinstance(旧.get("耗时"), dict) else {}
    新耗时 = 新.get("耗时") if isinstance(新.get("耗时"), dict) else {}
    耗时变化 = {}
    for 键 in sorted(set(旧耗时) | set(新耗时)):
        try:
            前 = float(旧耗时.get(键, 0.0))
            后 = float(新耗时.get(键, 0.0))
        except (TypeError, ValueError):
            continue
        差 = round(后 - 前, 4)
        百分比 = round((后 - 前) / 前 * 100.0, 1) if 前 > 0 else None
        耗时变化[键] = {"旧": 前, "新": 后, "差": 差, "变化百分比": 百分比}
    旧环境 = 旧.get("环境") if isinstance(旧.get("环境"), dict) else {}
    新环境 = 新.get("环境") if isinstance(新.get("环境"), dict) else {}
    环境变化 = {
        键: [旧环境.get(键), 新环境.get(键)]
        for 键 in sorted(set(旧环境) | set(新环境))
        if 旧环境.get(键) != 新环境.get(键)
    }
    旧压测 = 旧.get("压测") if isinstance(旧.get("压测"), dict) else {}
    新压测 = 新.get("压测") if isinstance(新.get("压测"), dict) else {}
    压测变化 = {
        键: [旧压测.get(键), 新压测.get(键)]
        for 键 in sorted(set(旧压测) | set(新压测))
        if 旧压测.get(键) != 新压测.get(键)
    }
    旧指纹, 新指纹 = str(旧.get("源码指纹", "")), str(新.get("源码指纹", ""))
    return {
        "源码指纹相同": bool(旧指纹) and 旧指纹 == 新指纹,
        "源码指纹旧": 旧指纹,
        "源码指纹新": 新指纹,
        "环境变化": 环境变化,
        "耗时变化": 耗时变化,
        "压测变化": 压测变化,
    }


def 打印对比(结果):
    if 结果["源码指纹相同"]:
        print("源码指纹：一致（%s）" % 结果["源码指纹新"][:12])
    else:
        print("源码指纹：不同（旧 %s / 新 %s）—— 结果可能包含代码差异"
              % (结果["源码指纹旧"][:12] or "无", 结果["源码指纹新"][:12] or "无"))
    if 结果["环境变化"]:
        print("环境变化：")
        for 键, 值 in 结果["环境变化"].items():
            print("  %s：%s -> %s" % (键, 值[0], 值[1]))
    else:
        print("环境：一致")
    print("耗时变化：")
    耗时表 = 结果["耗时变化"]
    if not 耗时表:
        print("  （无耗时数据）")
    for 键, 项 in 耗时表.items():
        百分 = ("%+0.1f%%" % 项["变化百分比"]) if 项["变化百分比"] is not None else "—"
        print("  %-18s %8.4fs -> %8.4fs  %+8.4fs  %s"
              % (键, 项["旧"], 项["新"], 项["差"], 百分))
    if 结果["压测变化"]:
        print("压测变化：")
        for 键, 值 in 结果["压测变化"].items():
            print("  %s：%s -> %s" % (键, 值[0], 值[1]))


# ---- 快照模式：--对比 只读两份已存快照，不跑性能测试 ----
参数字 = sys.argv[1:]
if "--对比" in 参数字:
    _位 = 参数字.index("--对比")
    _路们 = [x for x in 参数字[_位 + 1:_位 + 3] if not x.startswith("-")]
    if len(_路们) < 2:
        print("用法：py -3 测试/查性能资源.py --对比 旧快照.json 新快照.json")
        sys.exit(2)
    旧快照, 新快照 = 读快照(_路们[0]), 读快照(_路们[1])
    if 旧快照 is None or 新快照 is None:
        sys.exit(2)
    打印对比(对比快照(旧快照, 新快照))
    sys.exit(0)

快照路径 = ""
if "--快照" in 参数字:
    _位 = 参数字.index("--快照")
    快照路径 = os.path.join(根目录, "docs", "性能快照.json")
    if _位 + 1 < len(参数字) and not 参数字[_位 + 1].startswith("-"):
        快照路径 = 参数字[_位 + 1]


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
压测数据 = {}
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
    压测数据 = {"50轮秒": round(压测秒, 4),
             "文档变化": [基文档, 末文档],
             "编辑器变化": [基编, 末编],
             "定时器变化": [基定时, 末定时],
             "存活对象": len(存活)}
finally:
    if 窗 is not None:
        窗._收尾退出(真退出=True)
        窗.close()
        应用.processEvents()
    清理目录(临时数据)

if 快照路径:
    try:
        快照 = 构造快照(耗时, 压测数据)
        保存快照(快照路径, 快照)
        print("== 三、性能快照已写入：%s（源码指纹 %s）=="
              % (快照路径, 快照["源码指纹"][:12]))
    except OSError as e:
        检(False, "写入性能快照失败", e)

清理目录(配置临时)
raise SystemExit(验.结束())