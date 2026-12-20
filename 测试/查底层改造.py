# -*- coding: utf-8 -*-
"""底层改造回归：共享语法层、错误记录、运行底层工具、外部库缓存。

纯逻辑测试（不导入 PySide6），登记在 跑全部.快测脚本，改完代码秒级确认。
用法：python 测试/查底层改造.py
"""

import os
import queue
import shutil
import subprocess
import sys
import time

这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
for _路 in (根目录, 这里):
    if _路 not in sys.path:
        sys.path.insert(0, _路)

from 测试工具 import 临时目录, 清理目录, 检查器  # noqa: E402

验 = 检查器("底层改造")


def 检(条件, 说明, 详情=""):
    return 验.检(条件, 说明, 详情)


# ---------------------------------------------------------------------------
print("== 一、共享语法扫描层 ==")
import 核  # noqa: E402
import 语法扫描  # noqa: E402
import 大纲  # noqa: E402
import 补全  # noqa: E402
import 静态检查  # noqa: E402
import 作用域  # noqa: E402

检("PySide6" not in sys.modules, "导入纯逻辑层没有顺带加载 Qt")
for 样本 in ('核说("好")', "核若 甲：", "核核 注释", '"核定义 假"', "def 函数(甲):",
             "class 盒子：", "  核异步 def 跑()："):
    try:
        期望 = 核.扫描行(样本)
    except TypeError:
        期望 = 核.扫描行(样本, None)
    实际 = 语法扫描.扫描行(样本)
    检(实际 == 期望, "扫描行与内核同口径：%r" % 样本, (实际, 期望))
检(语法扫描.匹配行首定义("核定义 甲：") == ("核定义", "甲"), "识别行首核定义")
检(语法扫描.匹配行首定义("  class 甲：") == ("核类", "甲"), "识别行首 class")
检(语法扫描.匹配行首定义("核说(1)") is None, "普通语句不是定义")
检(语法扫描.缩进列数("\t", 4) == 4 and 语法扫描.缩进列数("　", 4) == 2,
   "Tab 按制表位、全角空格按 2 列")
源码 = (
    "核定义 甲(参数)：\n"
    "    核定义 乙()：\n"
    "        核返回 1\n"
    "核类 盒子：\n"
    "    核定义 方法(自己)：\n"
    "        核返回 自己\n"
    "核异步 def 跑()：\n"
    "    核说('核定义 字符串里')  # 核定义 注释里\n"
)
大纲条 = 大纲.取大纲(源码)
检([x[2] for x in 大纲条] == ["甲", "乙", "盒子", "方法", "跑"],
   "大纲从共享层取定义", [x[2] for x in 大纲条])
定义 = 补全.文档定义名(源码)
检({"甲", "乙", "盒子", "方法", "跑"} <= set(定义), "补全文档定义与共享层一致",
   sorted(定义))
检("字符串里" not in str(定义) and "注释里" not in str(定义),
   "补全不把串/注释里的假定义当真")
绑 = 作用域.作用域分析(源码).绑定表
检(isinstance(绑, dict) and any(绑.values()), "作用域分析可从共享层正常运行", 绑)
检查结果 = 静态检查.收集定义(源码)
检({"甲", "乙", "盒子", "方法", "跑"} <= set(检查结果.keys()),
   "静态检查定义收集与共享层一致", sorted(检查结果.keys()))


# ---------------------------------------------------------------------------
print("== 二、错误记录（有界、原子落盘、失败静默） ==")
临时 = 临时目录("核底层改造_")
旧配置 = os.environ.get("核工坊_配置目录")
os.environ["核工坊_配置目录"] = 临时
try:
    import 配置  # noqa: E402
    import 错误记录  # noqa: E402

    错误记录.清空()
    条 = 错误记录.记录("单元测试", ValueError("坏值"), 说明="上下文")
    检(isinstance(条, dict) and 条.get("来源") == "单元测试",
       "记录返回结构完整的字典", 条)
    检(条.get("异常类型") == "ValueError" and "坏值" in 条.get("消息", ""),
       "记录包含异常类型和消息", 条)
    最近 = 错误记录.取最近(1)
    检(len(最近) == 1 and 最近[0].get("来源") == "单元测试", "取最近按新到旧返回")
    文本 = 错误记录.格式化(条)
    检("单元测试" in 文本 and "ValueError" in 文本, "格式化可读", 文本)
    文件 = os.path.join(临时, "错误记录.jsonl")
    检(os.path.isfile(文件), "错误记录.jsonl 已落盘")
    if os.path.isfile(文件):
        with open(文件, encoding="utf-8") as f:
            行数 = len(f.readlines())
        检(行数 >= 1, "落盘文件含记录", 行数)
    检(错误记录.记录("无异常", 说明="只是说明") is not None,
       "不带异常对象也能记录说明")
    检(错误记录.记录("异常对象为 None", None) is not None, "None 异常不崩")
    for i in range(230):
        错误记录.记录("环形", ValueError("第%d条" % i))
    检(len(错误记录.取最近(1000)) <= 错误记录.上限,
       "内存环形记录不超过上限", len(错误记录.取最近(1000)))
    检(len(错误记录.取最近(1)) == 1 and "229" in 错误记录.取最近(1)[0]["消息"],
       "环形溢满后保留最新一条", 错误记录.取最近(1))
    if os.path.isfile(文件):
        with open(文件, encoding="utf-8") as f:
            文件行数 = len(f.readlines())
        检(文件行数 <= 错误记录.上限 + 2, "落盘文件会裁剪，不无限增长", 文件行数)
    错误记录.清空()
    检(错误记录.取最近(10) == [], "清空后内存为空")
finally:
    if 旧配置 is None:
        os.environ.pop("核工坊_配置目录", None)
    else:
        os.environ["核工坊_配置目录"] = 旧配置
    清理目录(临时)


# ---------------------------------------------------------------------------
print("== 三、运行底层工具（有界队列 / 进程树 / 收尾） ==")
import 工坊运行  # noqa: E402

q = queue.Queue(maxsize=3)
for 序 in range(6):
    工坊运行.队列入队(q, "行%d" % 序)
剩 = []
while True:
    try:
        剩.append(q.get_nowait())
    except queue.Empty:
        break
检(剩 == ["行3", "行4", "行5"], "有界队列满时丢最旧、保留最新", 剩)
工坊运行.队列入队(q, "")
检(q.empty(), "空文本不入队")
检(isinstance(工坊运行.无窗口标志(), int), "无窗口标志返回整数")

进程 = subprocess.Popen(
    [sys.executable, "-c", "import time; time.sleep(30)"],
    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
)
try:
    工坊运行.杀进程树(进程, 超时=5.0)
    结束 = False
    截止 = time.time() + 5.0
    while time.time() < 截止:
        if 进程.poll() is not None:
            结束 = True
            break
        time.sleep(0.02)
    检(结束, "杀进程树能结束子进程")
finally:
    if 进程.poll() is None:
        进程.kill()
        进程.wait(timeout=3)


class _假流:
    def __init__(self):
        self.关 = False

    def close(self):
        self.关 = True


class _假线程:
    def __init__(self, 活=True):
        self.活 = 活
        self.joined = False

    def is_alive(self):
        return self.活

    def join(self, timeout=None):
        self.joined = True
        self.活 = False


class _假进程:
    def __init__(self):
        self.stdin = _假流()
        self.stdout = _假流()
        self.wait调用 = 0

    def wait(self, timeout=None):
        self.wait调用 += 1
        return 0

    def poll(self):
        return 0


假 = _假进程()
线 = _假线程()
结果 = 工坊运行.收尾进程(假, 线, 等待秒=0.01, 线程等待秒=0.01)
检(假.stdin.关 and 假.stdout.关, "收尾关闭管道")
检(假.wait调用 == 1, "收尾等待进程")
检(线.joined and 结果 is None, "收尾 join 读线程")
检(工坊运行.收尾进程(None) is None, "收尾 None 安全返回")


# ---------------------------------------------------------------------------
print("== 四、外部库缓存与挂载（纯逻辑部分） ==")
import 工坊外部库  # noqa: E402

临时 = 临时目录("核外部库底层_")
旧配置 = os.environ.get("核工坊_配置目录")
os.environ["核工坊_配置目录"] = 临时
旧冻结 = getattr(sys, "frozen", None)
try:
    假包 = os.path.join(临时, "site-packages")
    另一个 = os.path.join(临时, "不存在")
    os.makedirs(假包, exist_ok=True)
    sys.frozen = True
    工坊外部库.写缓存([假包, 另一个])
    读回 = 工坊外部库.读缓存()
    检(读回 == [假包], "缓存只返回真实存在且去重的目录", 读回)
    路径 = 工坊外部库.缓存路径()
    检(os.path.isfile(路径), "缓存文件写在配置目录下", 路径)
    import json  # noqa: E402
    with open(路径, encoding="utf-8") as f:
        缓存数据 = json.load(f)
    检(缓存数据.get("Python") == "%d.%d" % sys.version_info[:2]
       and 假包 in (缓存数据.get("路径") or []),
       "缓存记录 Python 版本和路径", 缓存数据)
    前 = list(sys.path)
    新增 = 工坊外部库.挂外部路径([假包, 假包, 另一个])
    检(新增 == [假包] and sys.path[-1] == 假包, "挂载去重并追加到末尾", 新增)
    检(工坊外部库.挂外部路径([假包]) == [], "已在 sys.path 的路径不重复挂")
    sys.path = 前
    sys.frozen = False
    检(工坊外部库.读缓存() == [], "非打包版不读缓存")
finally:
    if 旧冻结 is None:
        try:
            del sys.frozen
        except AttributeError:
            pass
    else:
        sys.frozen = 旧冻结
    if 旧配置 is None:
        os.environ.pop("核工坊_配置目录", None)
    else:
        os.environ["核工坊_配置目录"] = 旧配置
    清理目录(临时)

print()
sys.exit(验.结束())