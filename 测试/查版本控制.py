# -*- coding: utf-8 -*-
"""版本控制接入验证（只读）。

要点：
  · 仓库里能读到分支和改动；非仓库要降级成「未启用」而不是报错；
  · 中文路径不能变成 \346\240\270 那种八进制转义；
  · 面板和顶行按钮都要能刷新；
  · 绝不能真的执行提交/推送 —— 这里连命令都不该发出。

用法：python 测试/查版本控制.py
"""

import os
import sys
import subprocess
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from 测试工具 import 临时目录  # noqa: E402
os.environ.setdefault("核工坊_配置目录", 临时目录(prefix="核工坊版本_"))

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtWidgets import QApplication  # noqa: E402

import 版本控制  # noqa: E402
import 核工坊Qt  # noqa: E402

根 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

应用 = QApplication.instance() or QApplication(sys.argv)
窗 = 核工坊Qt.主窗()

from 测试工具 import 检查器, 临时目录  # noqa: E402

验 = 检查器("查版本控制")

问题 = []


def 检(说明, 条件, 详情=""):
    return 验.检(条件, 说明, 详情)


print("== 一、git 探测 ==")
git = 版本控制.找git()
检("找到 git 可执行文件", bool(git), "git=%r" % git)

print("== 二、仓库目录 ==")
真实 = os.path.join(根, "版本控制.py")
s = 版本控制.状态(根)
检("识别为可用仓库", s["可用"], "原因=%r" % s.get("原因"))
检("读到分支名", bool(s["分支"]), "分支=%r" % s["分支"])
检("改动是列表", isinstance(s["改动"], list))
检("摘要格式正确", s["可用"] and s["摘要" if False else "分支"] in 版本控制.摘要(s),
   "摘要=%r" % 版本控制.摘要(s))
print("      摘要：%s" % 版本控制.摘要(s))

print("== 三、中文路径不能被转义成八进制 ==")
中文改动 = [p for _, p in s["改动"] if p.endswith(".py")]
八进制 = [p for _, p in s["改动"] if "\\3" in p or "\\4" in p]
检("没有八进制转义路径", not 八进制, "可疑：%r" % 八进制[:3])
if 中文改动:
    print("      样例：%r" % 中文改动[0])

print("== 四、非仓库目录要降级 ==")
s2 = 版本控制.状态(os.path.join(tempfile.gettempdir()))
检("非仓库 → 不可用", not s2["可用"], "可用=%r" % s2["可用"])
检("给出了原因", bool(s2.get("原因")), "原因=%r" % s2.get("原因"))
检("摘要显示未启用", "未启用" in 版本控制.摘要(s2), "摘要=%r" % 版本控制.摘要(s2))
s3 = 版本控制.状态("")
检("空路径不崩", isinstance(s3, dict) and not s3["可用"])
s4 = 版本控制.状态(os.path.join(tempfile.gettempdir(), "绝对不存在的目录_x9"))
检("不存在目录不崩", isinstance(s4, dict) and not s4["可用"])

print("== 四之二、git status 失败不能伪装成「工作区干净」==")
# 回归（第八轮）：status 超时/失败时改动列表是空的，面板以前照样显示
# 「0 个文件有改动 · 工作区干净」，用户会以为可以放心提交。
from unittest import mock  # noqa: E402

import 版本控制窗口  # noqa: E402


def _假跑(_目录, 参数):
    if 参数 and 参数[0] == "status":
        return 1, ""
    if 参数 and 参数[0] == "rev-parse":
        if "--is-inside-work-tree" in 参数:
            return 0, "true\n"
        return 0, "main\n"
    return 0, ""


with mock.patch.object(版本控制, "_跑", side_effect=_假跑):
    s5 = 版本控制.状态(tempfile.gettempdir())
    检("分支仍可用", s5["可用"] and s5["分支"] == "main", "状态=%r" % s5)
    检("标出改动读取失败", s5.get("改动读失败") is True, "状态=%r" % s5)
    检("给出失败原因", "status" in (s5.get("原因") or ""), "原因=%r" % s5.get("原因"))
    检("摘要带警告标记", "⚠" in 版本控制.摘要(s5), "摘要=%r" % 版本控制.摘要(s5))
    _原目录 = 窗.项目目录
    try:
        窗.项目目录 = tempfile.gettempdir()
        窗._版本状态好了(s5, 窗.项目目录)
        检("按钮提示说明改动读取失败",
           "读取失败" in 窗.顶行.版本钮.toolTip(),
           "提示=%r" % 窗.顶行.版本钮.toolTip())
    finally:
        窗.项目目录 = _原目录
    _面板 = 版本控制窗口.版本控制窗口(窗, tempfile.gettempdir())
    _面板.等待刷新()
    检("面板不显示「工作区干净」", "工作区干净" not in _面板.空提示.text(),
       "提示=%r" % _面板.空提示.text())
    检("面板明确说读不到改动", "读不到改动列表" in _面板.概要.text()
       or "读不到改动列表" in _面板.空提示.text(),
       "概要=%r 提示=%r" % (_面板.概要.text(), _面板.空提示.text()))
    _面板.close()

print("== 五、状态码翻译（两列含义不同）==")
for 码, 期望 in (
    ("??", "未跟踪"),
    (" M", "已修改"),      # 工作区改了，没暂存
    ("M ", "已暂存"),      # 暂存区里有改动
    ("MM", "已暂存"),      # 两处都改了，按暂存区说
    (" D", "已删除"),
    ("A ", "新增已暂存"),
    ("UU", "冲突"),
    ("!!", "已忽略"),
):
    说明, _色 = 版本控制.说明状态(码)
    检("%r → %s" % (码, 期望), 说明 == 期望, "实际 %r" % 说明)

print("== 六、主窗按钮与面板 ==")
窗.刷新版本状态()
文字 = 窗.顶行.版本钮.text()
检("顶行按钮文字已更新", 文字 != "" and ("⎇" in 文字), "文字=%r" % 文字)
检("按钮不再是死占位", "尚未接入" not in 窗.顶行.版本钮.toolTip(),
   "提示=%r" % 窗.顶行.版本钮.toolTip())
print("      按钮：%r　提示：%r" % (文字, 窗.顶行.版本钮.toolTip()))

print("== 六之二、git 查询必须在后台线程（不能卡界面）==")
# 版本控制.状态() 要串行跑 4 个 git 子进程，每个超时上限 6 秒。
# 以前 保存() 末尾同步调它 —— 每按一次 Ctrl+S 都在 GUI 线程上等 git 返回，
# 本仓库实测单次 272ms，仓库变大或放在网络盘上就是秒级冻结。
import time  # noqa: E402

起点 = time.perf_counter()
同步耗时 = 版本控制.状态(根)
同步毫秒 = (time.perf_counter() - 起点) * 1000

起点 = time.perf_counter()
窗.刷新版本状态()
返回毫秒 = (time.perf_counter() - 起点) * 1000
检("刷新版本状态 立刻返回（不等 git）", 返回毫秒 < 同步毫秒 / 3,
   "刷新 %.1fms / 直接查 %.1fms" % (返回毫秒, 同步毫秒))
检("返回时先显示「正在读取」", "正在读取" in 窗.顶行.版本钮.toolTip(),
   "提示=%r" % 窗.顶行.版本钮.toolTip())
# 等后台线程把结果送回来
截止 = time.time() + 10
while time.time() < 截止:
    应用.processEvents()
    if "正在读取" not in 窗.顶行.版本钮.toolTip():
        break
    time.sleep(0.02)
检("后台结果回填到按钮", "正在读取" not in 窗.顶行.版本钮.toolTip(),
   "提示=%r" % 窗.顶行.版本钮.toolTip())
检("回填后的文字与直接查一致", 窗.顶行.版本钮.全文() == 版本控制.摘要(同步耗时),
   "按钮=%r 直接查=%r" % (窗.顶行.版本钮.全文(), 版本控制.摘要(同步耗时)))
# 连点多次不该堆出一串并发查询：
起点 = time.perf_counter()
for _ in range(30):
    窗.刷新版本状态()
连点毫秒 = (time.perf_counter() - 起点) * 1000
检("连点 30 次也几乎不耗时（请求被合并）", 连点毫秒 < 同步毫秒,
   "%.1fms / 单次直接查 %.1fms" % (连点毫秒, 同步毫秒))

try:
    import 版本控制窗口

    面板 = 版本控制窗口.版本控制窗口(窗, 根)
    面板.等待刷新()
    行数 = 面板.树.topLevelItemCount()
    检("面板能构造", True)
    检("面板列数与仓库改动一致", 行数 == len(s["改动"]),
       "面板 %d 行 / 状态 %d 项" % (行数, len(s["改动"])))
    检("概要非空", bool(面板.概要.text()), "概要=%r" % 面板.概要.text())
    面板.刷新()
    # 0.2.7 起「刷新」走后台线程（避免大仓库点一下白屏几秒），
    # 结果由信号回填。这里等它填回来再比对 —— 语义仍然是
    # 「刷新之后表格内容依然正确」，只是不再假设它是同步的。
    截止 = time.time() + 10
    while time.time() < 截止:
        应用.processEvents()
        if not 面板.树.topLevelItemCount():
            time.sleep(0.02)
            continue
        break
    检("刷新后仍正常", 面板.树.topLevelItemCount() == 行数,
       "刷新后=%d 行 / 原=%d 行" % (面板.树.topLevelItemCount(), 行数))
    面板.close()
    面板.deleteLater()
except Exception as e:  # noqa: BLE001
    检("面板能构造", False, repr(e))

print("== 七、非仓库时面板要给提示 ==")
try:
    面板2 = 版本控制窗口.版本控制窗口(窗, tempfile.gettempdir())
    面板2.等待刷新()
    检("非仓库面板能构造", True)
    检("非仓库面板给了提示", "未启用" in 面板2.概要.text(), 面板2.概要.text())
    检("非仓库面板列出 0 行", 面板2.树.topLevelItemCount() == 0)
    面板2.close()
    面板2.deleteLater()
except Exception as e:  # noqa: BLE001
    检("非仓库面板能构造", False, repr(e))

print("== 七之二、刚 git init 的空仓库要能用（未出生分支）==")
# `git init` 之后还没 commit 时 rev-parse HEAD 是失败的。以前面板判死
# 「读不到当前分支」整块不可用 —— 用户看不到刚放进项目的未跟踪文件。
_空库 = 临时目录()
subprocess.run([版本控制.找git() or "git", "init", "-q", _空库],
               capture_output=True)
_新文件 = os.path.join(_空库, "甲 文件.xht")
with open(_新文件, "w", encoding="utf-8") as f:
    f.write("核说(1)\n")
_状态 = 版本控制.状态(_空库)
检(_状态["可用"], "空仓库也算可用（原因：%r）" % _状态["原因"])
检(bool(_状态["分支"]) and "读不到" not in _状态["分支"],
   "空仓库有分支名（%r）" % _状态["分支"])
检(("??", "甲 文件.xht") in _状态["改动"],
   "能列出未跟踪文件（%r）" % (_状态["改动"],))
subprocess.run([版本控制.找git() or "git", "-C", _空库, "add", "甲 文件.xht"],
               capture_output=True)
_空正文, _空说明 = 版本控制.取差异(_空库, "甲 文件.xht")
检("空仓库里已暂存的新文件也能看到 diff（%r）" % (_空说明,),
   "核说(1)" in _空正文)
try:
    _面板3 = 版本控制窗口.版本控制窗口(窗, _空库)
    _面板3.等待刷新()
    检("空仓库面板能构造", True, "行数 %d" % _面板3.树.topLevelItemCount())
    _面板3.close()
    _面板3.deleteLater()
except Exception as e:  # noqa: BLE001
    检("空仓库面板能构造", False, repr(e))

print("== 七之三、未跟踪文件不能读出仓库外 ==")
# 取差异() 是公开函数，调用方可能把 `../外部.txt` 这类路径直接传进来；
# 真读出来就等于把仓库外的文件内容显示在版本面板里。
_仓库外 = os.path.join(根, "..", "核外部读取探测.txt")
检("拒绝读取仓库外的未跟踪路径",
   版本控制._未跟踪内容(根, _仓库外) is None)

# 仓库内指向仓库内目标的符号链接也按「不是普通文件」跳过。
# 以前 islink 写在 realpath 之后，realpath 已经解析掉链接，那条检查恒为假。
_链目标 = os.path.join(_空库, "链目标.txt")
with open(_链目标, "w", encoding="utf-8") as f:
    f.write("链接目标内容\n")
_链接 = os.path.join(_空库, "链文件.txt")
try:
    os.symlink(_链目标, _链接)
except (OSError, NotImplementedError) as _e:
    print("  --   建不出符号链接，跳过真实链接测试：%r" % (_e,))
    # 权限受限时用替换路径函数来验证「realpath 之前检查链接」的回归：
    # 旧代码只查 realpath 之后的结果（已经解析成普通文件），会漏掉链接。
    with open(_链接, "w", encoding="utf-8") as f:
        f.write("占位链接文件\n")
    _原islink = 版本控制.os.path.islink
    _原realpath = 版本控制.os.path.realpath

    def _同一路径(a, b):
        return os.path.normcase(os.path.abspath(a)) == os.path.normcase(
            os.path.abspath(b))

    def _模拟islink(路径):
        return _同一路径(路径, _链接)

    def _模拟realpath(路径):
        if _同一路径(路径, _链接):
            return _链目标
        return _原realpath(路径)

    版本控制.os.path.islink = _模拟islink
    版本控制.os.path.realpath = _模拟realpath
    try:
        检("符号链接检查发生在 realpath 之前",
           版本控制._未跟踪内容(_空库, "链文件.txt") is None)
    finally:
        版本控制.os.path.islink = _原islink
        版本控制.os.path.realpath = _原realpath
else:
    检("仓库内符号链接不当成普通未跟踪文件读取",
       版本控制._未跟踪内容(_空库, "链文件.txt") is None)

print("== 七之四、git 引号路径里的转义要还原 ==")
检(版本控制._去引号('"a\\tb.xht"') == "a\tb.xht", "\\t 还原成制表符")
检(版本控制._去引号('"a\\\\b.xht"') == "a\\b.xht", "\\\\ 还原成单个反斜杠")
检(版本控制._去引号('"a\\"b.xht"') == 'a"b.xht', "\\\" 还原成引号")
检(版本控制._去引号('"a\\001b"') == "a\x01b", "八进制 \\001 还原成控制字符")
检(版本控制._去引号('"\\344\\270\\255.xht"') == "中.xht",
   "连续八进制 UTF-8 字节还原成中文")
检(版本控制._改名后路径('"旧\\"名.xht" -> "新\\t名.xht"') == "新\t名.xht",
   "改名串里旧名带转义引号也能定位箭头并还原新名")
检(版本控制._改名后路径('"a -> b.xht"') == "a -> b.xht",
   "普通带引号文件名里含「 -> 」不会被误当重命名切开")

print("== 七之五、未跟踪单行超长文本要封顶 ==")
_超长名 = "超长单行.txt"
with open(os.path.join(_空库, _超长名), "w", encoding="utf-8") as _f:
    _f.write("甲" * 250000)
_超长结果 = 版本控制._未跟踪内容(_空库, _超长名)
检(_超长结果 is not None and len(_超长结果) < 210000,
   "250k 字符的单行未跟踪文件不会整段塞给面板", str(len(_超长结果 or "")))
检("单行太长" in (_超长结果 or ""),
   "单行截断时给出说明")

print("== 七之六、项目在仓库子目录时路径要相对项目目录 ==")
_父库 = 临时目录(prefix="核父库_")
_子项 = os.path.join(_父库, "子项目")
os.makedirs(_子项)
_git = 版本控制.找git() or "git"
subprocess.run([_git, "-C", _父库, "init", "-q"], capture_output=True)
with open(os.path.join(_子项, "甲.xht"), "w", encoding="utf-8") as _f:
    _f.write("核说(1)\n")
with open(os.path.join(_父库, "外部.txt"), "w", encoding="utf-8") as _f:
    _f.write("仓库根目录的另一个文件\n")
subprocess.run([_git, "-C", _父库, "add", "子项目/甲.xht", "外部.txt"], capture_output=True)
subprocess.run(
    [_git, "-C", _父库, "-c", "user.name=测试", "-c", "user.email=t@e.x",
     "commit", "-q", "-m", "初始"], capture_output=True,
)
with open(os.path.join(_子项, "甲.xht"), "a", encoding="utf-8") as _f:
    _f.write("核说(2)\n")
with open(os.path.join(_父库, "外部.txt"), "a", encoding="utf-8") as _f:
    _f.write("不该出现在子项目面板里\n")
_子状态 = 版本控制.状态(_子项)
检("仓库子目录也能读到改动", (" M", "甲.xht") in _子状态["改动"],
   "改动=%r" % (_子状态["改动"],))
检(_子状态["改动"] == [(" M", "甲.xht")],
   "父仓库里项目目录之外的改动不会混进子项目列表",
   "改动=%r" % (_子状态["改动"],))
_子正文, _子说明 = 版本控制.取差异(_子项, "甲.xht")
检("子目录里的 diff 能正常读出来", "+核说(2)" in _子正文,
   "说明=%r 正文=%r" % (_子说明, _子正文[:200]))

print("== 八、绝不能有写操作（只读保证）==")
with open(os.path.join(根, "版本控制.py"), encoding="utf-8") as f:
    源码 = f.read()
危险 = ["commit", "push", "add", "checkout", "reset", "clean", "stash", "merge",
        "rebase", "rm ", "fetch", "pull", "tag"]
命中 = []
for 词 in 危险:
    # 只看真正拼进命令列表的地方
    if '"%s"' % 词 in 源码 or "'%s'" % 词 in 源码:
        命中.append(词)
检("源码里没有写操作命令", not 命中, "命中：%r" % 命中)

print()
print("=" * 62)
sys.exit(验.结束())
