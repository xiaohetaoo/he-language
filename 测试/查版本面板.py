# -*- coding: utf-8 -*-
"""版本控制面板：只读 diff 视图。

要点：
  · 面板**仍然只读** —— 不能有暂存/提交/推送的入口（推送有硬约定）；
  · 点一行能看到那个文件的 diff，不是只有文件名；
  · 未跟踪文件也要能看到内容（git diff 对它们完全不出声）；
  · 已暂存的改动要能看到暂存区相对 HEAD 的差异；
  · diff 的增/删行上色，且换主题后颜色要跟着换（字符格式不会自动跟着 QSS 走）；
  · 大 diff 要截断，不能把几万行塞进文本框卡住界面；
  · 没有 git、不是仓库时面板要降级，不崩。

用法：python 测试/查版本面板.py
"""

import os
import shutil
import subprocess
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("核工坊_配置目录", tempfile.mkdtemp(prefix="核工坊版本面板_"))

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtWidgets import QApplication  # noqa: E402

import 核工坊Qt  # noqa: E402
import 版本控制  # noqa: E402
import 版本控制窗口  # noqa: E402

应用 = QApplication.instance() or QApplication(sys.argv)
主 = 核工坊Qt.主窗()

问题 = []


def 检(说明, 条件, 详情=""):
    if 条件:
        print("  OK  %s" % 说明)
    else:
        问题.append((说明, 详情))
        print("  !! %s" % 说明)
        if 详情:
            print("       %s" % 详情)


def 有git():
    return 版本控制.找git() is not None


def 造仓库():
    """建一个真的 git 仓库，带三种状态的改动。"""
    目录 = tempfile.mkdtemp(prefix="核工坊面板仓库_")

    def git(*参数):
        subprocess.run(
            [版本控制.找git(), "-C", 目录] + list(参数),
            capture_output=True,
            timeout=30,
            creationflags=版本控制.无窗口标志(),
        )

    git("init")
    git("config", "user.email", "测试@example.com")
    git("config", "user.name", "测试")
    # 改名要用到，先给一个稳定的默认分支名
    git("checkout", "-b", "main")

    改过 = os.path.join(目录, "改过.xht")
    with open(改过, "w", encoding="utf-8") as f:
        f.write("核说(1)\n核说(2)\n")
    跟踪 = os.path.join(目录, "跟踪.xht")
    with open(跟踪, "w", encoding="utf-8") as f:
        f.write("核说(旧)\n")
    git("add", ".")
    git("commit", "-m", "初始")

    # 1) 工作区已修改
    with open(改过, "w", encoding="utf-8") as f:
        f.write("核说(1)\n核说(3)\n")
    # 2) 已暂存的改动 —— 而且**暂存之后又改了一笔**。
    # 这正是以前看不全的那种情况：git diff 只看工作区相对暂存区，
    # 非空就不再看 --cached，暂存那部分就藏起来了。
    with open(跟踪, "w", encoding="utf-8") as f:
        f.write("核说(旧)\n核说(新)\n")
    git("add", "跟踪.xht")
    with open(跟踪, "w", encoding="utf-8") as f:
        f.write("核说(旧)\n核说(新)\n核说(再改)\n")
    新的 = os.path.join(目录, "新来的.xht")
    with open(新的, "w", encoding="utf-8") as f:
        f.write("核说(未跟踪)\n")
    return 目录


def _等到(窗, 期望行数=None):
    """触发 QTimer(0) 后等后台 diff 真正回填。"""
    for _ in range(3):
        应用.processEvents()
    if hasattr(窗, "等待差异"):
        窗.等待差异(3.0)
    else:
        for _ in range(5):
            应用.processEvents()


# ---------------------------------------------------------------------------

print("== 一、只读：面板里没有任何写操作入口 ==")
with open(
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "版本控制窗口.py"),
    encoding="utf-8",
) as f:
    源码 = f.read()
# 「暂存」「提交」这些词在面板源码里只应出现在说明文字中（比如
# 「本面板只做展示，暂存/提交请去 git 客户端」），绝不能是命令调用。
# 所以判据不是「有没有这个词」，而是「有没有 subprocess 调用这些子命令」。
检("面板里没有任何 subprocess 调用", "subprocess" not in 源码)
检("面板里没有 git 命令拼接", '"git"' not in 源码 and '"add"' not in 源码)
检(
    "版本控制.py 没有实现提交/推送函数",
    not any(名 in dir(版本控制) for 名 in ("提交", "推送", "暂存")),
)
# 取差异 里只该出现只读子命令。直接扫源码里 _跑(...) 用到的参数词。
with open(
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "版本控制.py"),
    encoding="utf-8",
) as f:
    控制源码 = f.read()
写命令 = [名 for 名 in ("add", "commit", "push", "reset", "checkout", "merge", "rebase", "stash")]
检(
    "版本控制.py 里没有任何写操作的子命令",
    not any(('"%s"' % 名) in 控制源码 for 名 in 写命令),
    "命中=%r" % [名 for 名 in 写命令 if ('"%s"' % 名) in 控制源码],
)

print("== 二、取差异：四种状态都要有内容 ==")
if not 有git():
    print("  --  跳过：这台机器上没有 git")
else:
    目录 = 造仓库()

    文本, 说明 = 版本控制.取差异(目录, "改过.xht")
    检("已修改的文件能取到 diff", bool(文本), repr(说明))
    检("diff 里有减号行", any(l.startswith("-") for l in 文本.splitlines()))
    检("diff 里有加号行", any(l.startswith("+") for l in 文本.splitlines()))

    文本2, 说明2 = 版本控制.取差异(目录, "跟踪.xht")
    检("已暂存的文件能取到 diff", bool(文本2), repr(说明2))
    # 关键回归：暂存那一笔（核说(新)）和暂存后新改的一笔（核说(再改)）
    # 必须同时出现在同一个 diff 里。以前用 git diff（工作区相对暂存区），
    # 只能看到「再改」，看不到「新」—— 用户以为就改了那么多。
    检("暂存部分的改动也在 diff 里", "核说(新)" in 文本2, repr(文本2[:200]))
    检("暂存后新改的也在 diff 里", "核说(再改)" in 文本2, repr(文本2[:200]))

    文本3, 说明3 = 版本控制.取差异(目录, "新来的.xht")
    检("未跟踪文件能看到内容", "核说(未跟踪)" in 文本3, repr(文本3[:60]))
    检("未跟踪的文件头按新增格式", "--- /dev/null" in 文本3, repr(文本3[:60]))

    文本4, 说明4 = 版本控制.取差异(目录, "根本不存在.xht")
    检("不存在的文件给说明而不是崩溃", not 文本4 and bool(说明4), repr(说明4))

    大 = os.path.join(目录, "巨大.xht")
    with open(大, "w", encoding="utf-8") as f:
        for i in range(版本控制.diff行数上限 + 500):
            f.write("核说(%d)\n" % i)
    文本5, 说明5 = 版本控制.取差异(目录, "巨大.xht")
    行数5 = len(文本5.splitlines())
    检(
        "未跟踪的超大文件被截断",
        "已截断" in 文本5 and 行数5 <= 版本控制.diff行数上限 + 10,
        "行数=%d 说明=%r" % (行数5, 说明5),
    )


print("== 三、面板界面：选中就能看到 diff ==")
if not 有git():
    print("  --  跳过：这台机器上没有 git")
else:
    窗 = 版本控制窗口.版本控制窗口(主, 目录)
    窗.等待刷新()
    检("面板有 diff 视图", hasattr(窗, "差异"))
    检("diff 视图是只读的", 窗.差异.isReadOnly())
    检("面板跟主题走", getattr(窗, "跟主题", False))
    检("刷新按钮可被读取", hasattr(窗, "刷新按钮"))
    检("读取完成后刷新按钮恢复", 窗.刷新按钮.isEnabled() and 窗.刷新按钮.text() == "刷新")
    窗.刷新()
    检("读取中刷新按钮禁用", not 窗.刷新按钮.isEnabled(), 窗.刷新按钮.text())
    窗.等待刷新()
    检("这次读取完成后按钮再次恢复", 窗.刷新按钮.isEnabled() and 窗.刷新按钮.text() == "刷新")
    检("列出的改动不是空的", 窗.树.topLevelItemCount() >= 3, "行数=%d" % 窗.树.topLevelItemCount())

    # 选中第一行（已修改那个）
    窗.树.setCurrentItem(窗.树.topLevelItem(0))
    _等到(窗)
    内容 = 窗.差异.toPlainText()
    检("选中后 diff 视图有内容", bool(内容.strip()), repr(内容[:60]))
    检("diff 视图里有增删行", "-核说(2)" in 内容 or "+核说(3)" in 内容, repr(内容[:120]))

    # 增量：换一行，内容要跟着换
    窗.树.setCurrentItem(窗.树.topLevelItem(1))
    _等到(窗)
    内容2 = 窗.差异.toPlainText()
    检("换一行后 diff 内容变了", 内容2 != 内容, repr(内容2[:60]))

    print("== 四、上色与换主题 ==")
    from PySide6.QtGui import QTextFormat

    # 文件头必须有空格才算头：`---flag` 是「被删掉的一行以 -- 开头」，
    # 不是文件头。旧判据只看前缀三个字符，会把它染成头色、丢掉删除底色。
    # 文件头只可能在 hunk 之前；进入 hunk 后，新增内容以 `++ ` 开头的行
    # 会显示成 `+++ `，也是内容行，不能当文件头丢掉增行底色。
    窗.差异.setPlainText(
        "--- a/x\n+++ b/x\n@@ -1 +1 @@\n---flag\n++extra\n--- extra\n+++ extra\n"
    )
    窗._上色()

    def 取格式(行文本):
        """返回 (是否有底色, 前景色名)，格式对象本身出了循环就失效。"""
        for 选 in 窗.差异.extraSelections():
            if 选.cursor.block().text() == 行文本:
                return (
                    bool(选.format.hasProperty(QTextFormat.BackgroundBrush)),
                    选.format.foreground().color().name(),
                )
        return None

    删行 = 取格式("---flag")
    检(
        "内容以 -- 开头的删除行仍带删除底色",
        删行 is not None and 删行[0],
        repr(删行),
    )
    头行 = 取格式("--- a/x")
    检(
        "文件头不带内容底色",
        头行 is not None and not 头行[0],
        repr(头行),
    )
    增特殊行 = 取格式("+++ extra")
    检(
        "hunk 里以 +++ 开头的新增行仍带新增底色",
        增特殊行 is not None and 增特殊行[0],
        repr(增特殊行),
    )
    删特殊行 = 取格式("--- extra")
    检(
        "hunk 里以 --- 开头的删除行仍带删除底色",
        删特殊行 is not None and 删特殊行[0],
        repr(删特殊行),
    )
    # 后续断言依赖真实 diff，重新选一次把它填回来
    窗.树.setCurrentItem(窗.树.topLevelItem(0))
    _等到(窗)

    # 底色/字色挂在 **extraSelections** 上（FullWidthSelection，整行铺满），
    # 不再是逐块的字符格式 —— 所以要按 extraSelections 取色。
    def 行色(视图):
        集 = set()
        for 选 in 视图.extraSelections():
            块文本 = 选.cursor.block().text()
            if 块文本.startswith(("+", "-")):
                集.add(选.format.foreground().color().name())
        return 集

    色集 = 行色(窗.差异)
    检("增/删行有两种以上颜色", len(色集) >= 2, "颜色=%r" % (色集,))
    # 底色要铺满整行：格式里必须带 FullWidthSelection
    铺满 = [
        选 for 选 in 窗.差异.extraSelections()
        if 选.format.hasProperty(QTextFormat.BackgroundBrush)
    ]
    检(
        "有底色的行都带 FullWidthSelection（整行铺满，不是一截短横条）",
        bool(铺满) and all(选.format.property(QTextFormat.FullWidthSelection) for 选 in 铺满),
        "带底色行数=%d" % len(铺满),
    )

    # 切到一个「没有 diff」的文件（不存在 / 未跟踪的二进制）时，不能把
    # 上一次的红绿 extraSelections 留在提示文字上。
    窗._待看 = "根本不存在.xht"
    窗._显示差异()
    检(
        "没有差异的文件不残留上一次的染色",
        not 窗.差异.extraSelections(),
        "仍有 %d 条 extraSelections" % len(窗.差异.extraSelections()),
    )

    主.换主题("浅色")
    应用.processEvents()
    窗.树.setCurrentItem(窗.树.topLevelItem(0))
    _等到(窗)
    新集 = 行色(窗.差异)
    检("换主题后 diff 行颜色跟着变", 新集 != 色集, "深色=%r 浅色=%r" % (色集, 新集))

    # 刷新时如果刚好有一条 diff 在后台读，旧结果必须被丢弃，并且
    # “差异中”状态要一起放下 —— 否则等待方会永远以为还在读。
    窗._待看 = "改过.xht"
    窗._显示差异()
    窗.刷新()
    检("刷新中断在飞的 diff 后，等待不会卡住", 窗.等待差异(1.0))
    检("刷新后旧 diff 不会回填", not 窗.差异.toPlainText().strip(),
       repr(窗.差异.toPlainText()[:60]))
    窗.等待刷新()

    主.换主题("深色")
    应用.processEvents()
    窗.close()

print("== 五、已跟踪的超大改动也截断 ==")
if not 有git():
    print("  --  跳过：这台机器上没有 git")
else:
    # 先提交大文件，再整体改写 → 走 git diff 那条路（不是未跟踪路径）
    subprocess.run(
        [版本控制.找git(), "-C", 目录, "add", "巨大.xht"],
        capture_output=True,
        timeout=30,
        creationflags=版本控制.无窗口标志(),
    )
    subprocess.run(
        [版本控制.找git(), "-C", 目录, "commit", "-m", "大文件"],
        capture_output=True,
        timeout=30,
        creationflags=版本控制.无窗口标志(),
    )
    with open(大, "w", encoding="utf-8") as f:
        for i in range(版本控制.diff行数上限 + 500):
            f.write("核说(%d 改)\n" % i)
    文本6, 说明6 = 版本控制.取差异(目录, "巨大.xht")
    行数6 = len(文本6.splitlines())
    检(
        "已跟踪的超大改动被截断",
        "已截断" in 文本6 and 行数6 <= 版本控制.diff行数上限 + 10,
        "行数=%d 说明=%r" % (行数6, 说明6),
    )

print("== 五·五、带空格的重命名路径不带引号 ==")
if not 有git():
    print("  --  跳过：这台机器上没有 git")
else:
    改目录 = tempfile.mkdtemp(prefix="核工坊改名仓库_")

    def 改git(*参数):
        subprocess.run(
            [版本控制.找git(), "-C", 改目录] + list(参数),
            capture_output=True,
            timeout=30,
            creationflags=版本控制.无窗口标志(),
        )

    with open(os.path.join(改目录, "a b.xht"), "w", encoding="utf-8") as f:
        f.write("核说(1)\n")
    改git("init")
    改git("config", "user.email", "测试@example.com")
    改git("config", "user.name", "测试")
    改git("add", ".")
    改git("commit", "-m", "初始")
    os.rename(
        os.path.join(改目录, "a b.xht"),
        os.path.join(改目录, "c d.xht"),
    )
    改git("add", "-A")
    状态 = 版本控制.状态(改目录)
    改名 = [路径 for 码位, 路径 in 状态.get("改动", []) if "R" in 码位]
    检(
        "带空格的重命名只留新名、不带引号",
        改名 == ["c d.xht"],
        "改名项=%r" % (改名,),
    )
    # 未跟踪目录：git status 默认折叠成 `新目录/`，不逐个展开 ——
    # 巨大未跟踪目录（node_modules / 构建产物）用 -uall 会把每个文件都塞进
    # 输出，老实现刷一次面板就能卡死；这里去掉末尾斜杠显示目录项，
    # 版本面板双击它时能识别「这是文件夹」，不会误报文件不在了。
    新目录 = os.path.join(改目录, "新目录")
    os.makedirs(新目录, exist_ok=True)
    with open(os.path.join(新目录, "新文件.xht"), "w", encoding="utf-8") as f:
        f.write("核说(未跟踪目录)\n")
    状态2 = 版本控制.状态(改目录)
    未跟踪路径 = [路径 for 码位, 路径 in 状态2.get("改动", [])
              if "??" in 码位]
    检(
        "未跟踪目录默认折叠成目录项，不展开全部文件",
        "新目录" in 未跟踪路径 and "新目录/新文件.xht" not in 未跟踪路径,
        "未跟踪项=%r" % (未跟踪路径,),
    )

    class _假主:
        def __init__(self):
            self.状态们 = []

        def 状态(self, 文本):
            self.状态们.append(文本)

    class _假窗:
        def __init__(self):
            self.目录 = 改目录
            self.主窗 = _假主()

    class _假项:
        def data(self, *_参数):
            return "新目录"

    _假窗对象 = _假窗()
    版本控制窗口.版本控制窗口._双击(_假窗对象, _假项(), 0)
    检(
        "双击目录项提示这是文件夹，不误报文件不在了",
        bool(_假窗对象.主窗.状态们)
        and _假窗对象.主窗.状态们[-1] == "这是文件夹：新目录",
        repr(_假窗对象.主窗.状态们),
    )
    shutil.rmtree(改目录, ignore_errors=True)

print("== 六、没有 git / 不是仓库时降级 ==")
空目录 = tempfile.mkdtemp(prefix="核工坊空目录_")
窗2 = 版本控制窗口.版本控制窗口(主, 空目录)
检("非仓库时不崩", 窗2.树.topLevelItemCount() == 0)
检("非仓库时给了原因", bool(窗2.概要.text()), repr(窗2.概要.text()))
窗2.close()

print()
print("=" * 62)
if 问题:
    print("发现 %d 个问题：" % len(问题))
    for 说明, _ in 问题:
        print("  · %s" % 说明)
    sys.exit(1)
print("版本控制面板全部正常")
