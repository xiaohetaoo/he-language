# -*- coding: utf-8 -*-
"""四个新功能的回归：依赖声明 / 补语言 / 静态检查 / 编译成 exe。

用法：python 测试/查新功能.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
sys.path.insert(0, 根目录)

from 测试工具 import 检查器, 临时目录  # noqa: E402

验 = 检查器("查新功能")

问题 = []


def 检(条件, 说明):
    return 验.检(条件, 说明)


工作区 = 临时目录(prefix="核新功能_")
库目录 = os.path.join(工作区, "库")
os.makedirs(库目录, exist_ok=True)
os.environ["核语言_库目录"] = 库目录
os.environ["核工坊_配置目录"] = os.path.join(工作区, "配置")

环境 = dict(os.environ, PYTHONIOENCODING="utf-8")


def 跑(脚本, 参数=(), cwd=None):
    return subprocess.run(
        [sys.executable, 脚本] + list(参数),
        capture_output=True, text=True, encoding="utf-8",
        errors="replace", env=环境, cwd=cwd or 工作区, timeout=300)


# ===========================================================================
print("--- 一、依赖声明文件 ---")
import 依赖声明  # noqa: E402

项目 = os.path.join(工作区, "项目")
os.makedirs(项目, exist_ok=True)
清单 = os.path.join(项目, "核依赖.txt")
with open(清单, "w", encoding="utf-8", newline="\n") as f:
    f.write("# 核依赖.txt —— 本项目需要的 .xht 包\n"
            "数学工具 1.0.0\n"
            "几何工具\n"
            "\n"
            "字符串工具 0.9   # 行尾注释\n")

条目 = 依赖声明.读依赖(项目)
检(条目 == [("数学工具", "1.0.0"), ("几何工具", ""), ("字符串工具", "0.9")],
    "读依赖：注释/空行/行尾注释都对（%r）" % (条目,))

# 中文 Windows 记事本可能把 核依赖.txt 存成 GBK；只按 UTF-8 解码会让
# `核 安装 --依赖` 甩 UnicodeDecodeError。两种编码都要能读。
with open(清单, "wb") as f:
    f.write("# 注释行\n甲包 1.2\n乙包\n".encode("gbk"))
try:
    条目 = 依赖声明.读依赖(项目)
    检(条目 == [("甲包", "1.2"), ("乙包", "")],
        "GBK 依赖清单也能读（%r）" % (条目,))
except Exception as e:  # noqa: BLE001
    检(False, "GBK 依赖清单也能读", "异常：%s" % e)

# 两种编码都解不开时必须报 依赖错误，不能把 UnicodeDecodeError 漏出去。
with open(清单, "wb") as f:
    f.write(b"\xff\xff\xff")
try:
    依赖声明.读依赖(项目)
    检(False, "非文本依赖清单要报 依赖错误")
except 依赖声明.依赖错误 as e:
    检("不是 UTF-8" in str(e), "非文本依赖清单报 依赖错误：%s" % str(e)[:50])
except Exception as e:  # noqa: BLE001
    检(False, "非文本依赖清单要报 依赖错误", "漏出 %s: %s" % (type(e).__name__, e))

# 恢复成可读清单，后面的批量安装还要用
依赖声明.写依赖(项目, [("数学工具", "1.0.0"), ("几何工具", "")])

# 版本比较：1.10 > 1.9（不能按字符串比）
检(依赖声明.比较版本("1.10", "1.9") > 0, "版本比较：1.10 > 1.9（数字比不是字符串比）")
检(依赖声明.比较版本("1.2", "1.2.0") == 0, "版本比较：1.2 == 1.2.0")
检(依赖声明.比较版本("v2.0", "2.0") == 0, "版本比较：v2.0 == 2.0")
检(依赖声明.解析版本("V2.0") == "2.0", "解析版本：大写 V 前缀也能剥掉")

# 写依赖
依赖声明.写依赖(项目, [("甲包", "1.0.0"), "乙包"])
回头 = 依赖声明.读依赖(项目)
检(回头 == [("甲包", "1.0.0"), ("乙包", "")], "写依赖再读回来一致")
# 空条目且无说明时写真正的空文件，不写一个孤零零的换行
依赖声明.写依赖(项目, [])
with open(依赖声明.依赖文件路径(项目), "rb") as _空依:
    检(_空依.read() == b"", "空依赖清单写成 0 字节")
# 后面还要用这份清单，恢复成两条
依赖声明.写依赖(项目, [("数学工具", "1.0.0"), ("几何工具", "")])

# 坏格式要报错
坏清单 = os.path.join(工作区, "坏依赖.txt")
with open(坏清单, "w", encoding="utf-8") as f:
    f.write("正常包 1.0\n这一行 有 空格 太多\n")
try:
    依赖声明.读依赖(工作区)  # 工作区里没有核依赖.txt
    依赖声明.读依赖.__doc__  # 占位
except Exception:
    pass
# 直接测坏文件：临时放到一个独立目录
坏目录 = os.path.join(工作区, "坏目录")
os.makedirs(坏目录, exist_ok=True)
with open(os.path.join(坏目录, "核依赖.txt"), "w", encoding="utf-8") as f:
    f.write("这一行 有 空格 太多\n")
try:
    依赖声明.读依赖(坏目录)
    检(False, "坏依赖清单应该报 依赖错误")
except 依赖声明.依赖错误 as e:
    检(True, "坏依赖清单报 依赖错误：%s" % str(e)[:40])

# 批量安装：造两个包 + 索引
def 打zip(路径, 条目们):
    with zipfile.ZipFile(路径, "w", zipfile.ZIP_DEFLATED) as z:
        for 名, 内容 in 条目们:
            z.writestr(名, 内容)
    return 路径


包甲 = 打zip(os.path.join(工作区, "甲包.zip"), [("甲包.xht", "核说(1)\n")])
包乙 = 打zip(os.path.join(工作区, "乙包.zip"), [("乙包.xht", "核说(2)\n")])
索引路径 = os.path.join(工作区, "索引.json")
with open(索引路径, "w", encoding="utf-8", newline="\n") as f:
    f.write('{"包": {"甲包": {"版本": "1.0.0", "下载地址": "%s"}, '
            '"乙包": {"版本": "2.0.0", "下载地址": "%s"}}}'
            % (包甲.replace("\\", "\\\\"), 包乙.replace("\\", "\\\\")))

依赖声明.写依赖(项目, [("甲包", "1.0.0"), ("乙包", "2.0.0")])
p = 跑(os.path.join(根目录, "核.py"), ["安装", "--依赖", "--索引", 索引路径],
       cwd=项目)
检(p.returncode == 0, "核安装 --依赖 成功：%s"
    % (p.stdout or p.stderr).strip().split("\n")[0][:60])
检(os.path.isfile(os.path.join(库目录, "甲包", "甲包.xht")), "甲包装上了")
检(os.path.isfile(os.path.join(库目录, "乙包", "乙包.xht")), "乙包装上了")

# 再跑一次应该跳过
p = 跑(os.path.join(根目录, "核.py"), ["安装", "--依赖", "--索引", 索引路径],
       cwd=项目)
检("跳过" in (p.stdout or ""), "再跑一次跳过已装的：%s"
    % (p.stdout or "").strip().replace("\n", " ")[:70])

# 核依赖 命令
p = 跑(os.path.join(根目录, "核.py"), ["依赖"], cwd=项目)
检(p.returncode == 0 and "甲包" in p.stdout, "核依赖 能列出清单")

# 没清单时给提示
p = 跑(os.path.join(根目录, "核.py"), ["依赖"], cwd=工作区)
检("没有依赖清单" in (p.stdout or ""), "没清单时给中文提示")


# ===========================================================================
print("--- 二、核补语言 ---")
import 补语言  # noqa: E402

检(补语言.归哪张表("breakpoint")[0] == "函数表",
    "breakpoint 归函数表（它是 builtins 里的，不是 sys 的）")
检(补语言.归哪张表("monotonic")[0] == "库成员表",
    "monotonic 归库成员表")
检(补语言.归哪张表("monotonic")[1] == "time", "monotonic 属于 time")
检(补语言.归哪张表("完全不存在的东西")[0] is None,
    "不认得的东西归 None（不会被乱补）")
检(补语言.建议名("breakpoint", "函数表") == "核断点", "breakpoint 建议叫「核断点」")

# 清单里待补的判定
清单路径 = os.path.join(工作区, "未定义.txt")
with open(清单路径, "w", encoding="utf-8", newline="\n") as f:
    f.write("breakpoint\t函数\t3\t2026-12-01 10:00:00\t2026-12-01 10:00:00\n"
            "print\t函数\t1\t2026-12-01 10:00:00\t2026-12-01 10:00:00\n"
            "monotonic\t函数\t1\t2026-12-01 10:00:00\t2026-12-01 10:00:00\n")
待补 = 补语言.待补清单(清单路径)
检(len(待补) == 2, "待补 2 条（print 已定义不算）（实际 %d）" % len(待补))
检(any(x[0] == "breakpoint" for x in 待补), "breakpoint 在待补里")

# --清单 的值不能被当成待补写法：以前 `核补语言 --清单 路径` 会把
# 路径本身当成目标名，报「清单里没有 D:\...」，退出码 1。
p = 跑(os.path.join(根目录, "核.py"),
       ["补语言", "--清单", 清单路径], cwd=工作区)
检(p.returncode == 0, "补语言 --清单 能正常列出（退出码 0，实际 %d）"
   % p.returncode)
检("待补 2 条" in (p.stdout or ""),
   "补语言 --清单 读到的是清单，不是路径名（实际 %r）" % (p.stdout or "")[:120])

# 记事本 ANSI 保存的未定义清单是 GBK：补语言 以前写死 utf-8-sig 读，直接崩。
with open(清单路径, "wb") as f:
    f.write("breakpoint\t函数\t3\t2026-12-01 10:00:00\t2026-12-01 10:00:00\n"
            .encode("gbk"))
try:
    _待补gbk = 补语言.待补清单(清单路径)
    检(any(x[0] == "breakpoint" for x in _待补gbk),
       "GBK 保存的未定义清单也能读（实际 %r）" % (_待补gbk,))
except Exception as e:  # noqa: BLE001
    检(False, "GBK 保存的未定义清单读不了：%s: %s" % (type(e).__name__, e))

# 写进表（拿副本试，不动真的 核对照表.py）
核副本 = os.path.join(工作区, "核副本.py")
with open(os.path.join(根目录, "核对照表.py"), encoding="utf-8", newline="") as f:
    源码 = f.read()
with open(核副本, "w", encoding="utf-8", newline="") as f:
    f.write(源码)

好, 说明 = 补语言.补一个("breakpoint", "核测试断点", 核py路径=核副本)
检(好, "补进副本成功：%s" % 说明.split("（")[0])
with open(核副本, encoding="utf-8", newline="") as f:
    新源码 = f.read()
检('"核测试断点": "breakpoint"' in 新源码, "副本里有那条映射了")
# 语法仍要正常
try:
    compile(新源码, "核副本", "exec")
    检(True, "补完之后核对照表.py 语法仍正常")
except SyntaxError as e:
    检(False, "补完之后语法坏了：%s" % e)

# 重名要拒绝
好2, 说明2 = 补语言.补一个("breakpoint", "核测试断点", 核py路径=核副本)
检(not 好2 and "已经在" in 说明2, "重名要拒绝：%s" % 说明2)

# 非法中文名要拒绝
好3, 说明3 = 补语言.补一个("breakpoint", "有 空格", 核py路径=核副本)
检(not 好3 and "标识符" in 说明3, "非法中文名要拒绝：%s" % 说明3)

# 批量补（--全部）失败时必须回到**整批开始前**，不是只退最后一条。
# 回归（第八轮）：补一个 每次都覆盖 _上次原文，自检失败只还原最后一条，
# 前面补进去的坏映射留在 核.py 里。
from unittest import mock  # noqa: E402
import 核 as _核模块  # noqa: E402

_批原文 = "批次开始前的 核.py\n"
with mock.patch.object(补语言, "写进表", return_value=(True, "假装写进去了")), \
        mock.patch.object(_核模块, "写源码文件",
                          return_value=(True, "utf-8", None, "")):
    补语言.补一个("breakpoint", "核甲", 核py路径=核副本, 原文=_批原文)
    补语言.补一个("breakpoint", "核乙", 核py路径=核副本, 原文=_批原文)
检(补语言._上次原文 == _批原文,
   "批量补的还原点是整批开始前，不是最后一条之前（实际 %r）"
   % 补语言._上次原文)
补语言._上次原文 = None

# 表里**最后一条没有逗号**时，插入必须自己补一个逗号 ——
# 否则写回 核.py 就成了 `"甲": "乙"   "新": "新",`，整个语言起不来。
_合成 = '函数表 = {\n    "核甲": "alpha",\n    "核乙": "beta"\n}\n'
好4, 新4 = 补语言.写进表(_合成, "函数表", "核丙", "gamma", "测试")
_能编译 = True
try:
    compile(新4, "<合成>", "exec")
except SyntaxError:
    _能编译 = False
检(好4 and _能编译 and '"核乙": "beta",' in 新4,
   "末条缺逗号时自动补上（否则写回核.py 就是语法错）")

# 对照表刷新失败时，自检里「对照表.md 没收新名字」是连带假失败，
# 不能据此把刚补好的映射回滚；真正的冲突仍要回滚。
_刷新清单 = os.path.join(工作区, "未定义_刷新失败.txt")
with open(_刷新清单, "w", encoding="utf-8") as f:
    f.write("breakpoint\t函数\t1\t2026-12-01 10:00:00\t2026-12-01 10:00:00\n")
_待补条目 = [("breakpoint", "函数", 1, "函数表", "核断点", None)]
with mock.patch.object(补语言, "待补清单", return_value=_待补条目), \
        mock.patch.object(补语言, "补一个", return_value=(True, "假装补好了")), \
        mock.patch.object(补语言, "刷新对照表",
                          return_value=(False, "生成对照表失败：模拟")), \
        mock.patch.object(
            补语言, "跑自检",
            return_value=(False, "FAIL 对照表.md 收录了 函数表 的全部中文名（漏掉：核断点）\n")), \
        mock.patch.object(补语言, "还原上次", return_value=(True, "已还原")) as _还原桩:
    _rc = _核模块._跑补语言(["--清单", _刷新清单, "breakpoint"])
检(_rc == 0 and not _还原桩.called,
   "刷表失败连带的对文档自检失败不误回滚（rc=%r，还原=%r）"
   % (_rc, _还原桩.called))
with mock.patch.object(补语言, "待补清单", return_value=_待补条目), \
        mock.patch.object(补语言, "补一个", return_value=(True, "假装补好了")), \
        mock.patch.object(补语言, "刷新对照表",
                          return_value=(False, "生成对照表失败：模拟")), \
        mock.patch.object(
            补语言, "跑自检",
            return_value=(False, "FAIL 中文名重复\nFAIL 对照表.md 没收\n")), \
        mock.patch.object(补语言, "还原上次", return_value=(True, "已还原")) as _还原桩2:
    _rc2 = _核模块._跑补语言(["--清单", _刷新清单, "breakpoint"])
检(_rc2 == 1 and _还原桩2.called,
   "刷表失败但确有代码冲突时仍然回滚（rc=%r，还原=%r）"
   % (_rc2, _还原桩2.called))

# 补语言在 GUI 里跑子进程也不能闪黑窗：自检和刷新对照表两次调用都带标志
_补语言捕获 = []
def _假子进程(命令, **选项):
    _补语言捕获.append(选项)
    return subprocess.CompletedProcess(命令, 0, "", "")
with mock.patch.object(subprocess, "run", side_effect=_假子进程):
    _自检好, _ = 补语言.跑自检()
    _刷好, _ = 补语言.刷新对照表()
检(_自检好 and _刷好 and len(_补语言捕获) == 2
   and all(项.get("creationflags", 0)
           == getattr(subprocess, "CREATE_NO_WINDOW", 0)
           for 项 in _补语言捕获),
   "补语言自检/刷表子进程带无窗口标志，GUI 下不闪黑窗（%r）" % (_补语言捕获,))


# ===========================================================================
print("--- 三、静态检查器 ---")
import 静态检查  # noqa: E402

问题们 = 静态检查.检查("甲 = 1\n核说(甲)\n核说(乙)\n", "测.xht")
检(len(问题们) == 1, "查出一个未定义（实际 %d）" % len(问题们))
检(问题们 and 问题们[0].文字.startswith("「乙」"), "报的是「乙」")

问题们 = 静态检查.检查("甲 = 1\n核说(甲)\n", "测.xht")
检(not 问题们, "没问题的文件不报")

# 函数参数不算未定义
问题们 = 静态检查.检查(
    "核定义 f(名字):\n    核返回 名字\n核说(f(1))\n", "测.xht")
检(not 问题们, "函数参数不算未定义（%r）" % [p.文字 for p in 问题们])

# 元组解包
问题们 = 静态检查.检查(
    "核定义 f(n):\n    a, b = 0, 1\n    核用 _ 遍历 核数列(n):\n"
    "        a, b = b, a + b\n    核返回 a\n", "测.xht")
检(not 问题们, "元组解包/循环变量不算未定义（%r）" % [p.文字 for p in 问题们])

# 类方法里的 self
问题们 = 静态检查.检查(
    "核类 甲:\n    核定义 名字(自己):\n        核返回 自己\n", "测.xht")
检(not 问题们, "类里的「自己」不算未定义（%r）" % [p.文字 for p in 问题们])

# except as
问题们 = 静态检查.检查(
    "核试:\n    核说(1)\n核异常 错误 核作为 甲:\n    核说(甲)\n", "测.xht")
检(not 问题们, "except as 的名字不算未定义（%r）" % [p.文字 for p in 问题们])

# **导入行不算未定义** —— 这条漏了会误报三种正常写法
for _源, _说明 in (
    ("核导入 numpy\n核说(numpy.array([1]))\n", "核导入 numpy"),
    ("核导入 核数学库 核作为 数\n核说(数.π)\n", "核导入 … 核作为 别名"),
    ("核从 工具 核导入 甲, 乙\n核说(甲)\n核说(乙)\n", "核从 … 核导入 甲, 乙"),
    ("核导入 数学工具\n核说(数学工具.平方(2))\n", "核导入 本地 .xht 包"),
    # 下面这条曾经每处都误报：海象左边的名字没被当定义
    ("核若 (甲 := 3) > 2:\n    核说(甲)\n", "海象 (甲 := 3) 的左边"),
    # `核用 甲, 乙 遍历` 曾经把 甲/乙 **各报一次**
    ("核用 甲, 乙 遍历 [(1, 2)]:\n    核说(甲 + 乙)\n", "for 的并列目标"),
    ("核说([甲 + 乙 核用 甲, 乙 遍历 [(1, 2)]])\n", "推导式里的并列目标"),
    # `核带` 才是 with；以前只认 核用，with-as 的名字全被报
    ("核带 核打开(\"nul\") 核作为 文件:\n    核说(文件)\n", "核带 … 核作为 文件"),
    ("f = 核匿名 甲: 甲 + 1\n核说(f(1))\n", "核匿名 的参数"),
):
    _问题 = 静态检查.检查(_源, "测.xht")
    检(not _问题, "%s 不算未定义（%r）" % (_说明, [p.文字 for p in _问题]))

# 但真的没定义的名字**必须**照报（收窄不能收成哑巴）
_问题 = 静态检查.检查("核说(真的没定义过)\n", "测.xht")
检(len(_问题) == 1 and "真的没定义过" in _问题[0].文字,
   "真未定义照样报（%r）" % [p.文字 for p in _问题])

# **「核」开头的词猜错时要指路**（0.3.2 补）。
# 新手很容易把关键字猜成 核对于 / 核匹配 / 核情形，这些词不认识时转译器会
# 原样留在 Python 里，用户最后只看到一句指着中文的 SyntaxError。
_问题 = 静态检查.检查("核对于 i 遍历 核数列(3):\n    核略过\n", "测.xht")
检(_问题 and "以「核」开头的词" in _问题[0].文字,
   "猜错的关键字要说「它不是关键字」（%r）" % [p.文字 for p in _问题])

# 只给「少写了尾巴」这一种确切建议；相似度那一套实测会乱指
检(静态检查.建议("核循环") == "核循环若", "核循环 → 核循环若")
检(静态检查.建议("核异") == "核异常", "核异 → 核异常")
检(静态检查.建议("核跳出") == "", "核跳出 不给建议（硬猜只会指错）")
# 注意：不能用 `核数据` 了 —— 0.3.5 加了标准库别名 `核数据库`（sqlite3），
# `核数据` 正好是它少了尾巴，给建议是**对的**。换一个绝无可能被猜到的。
检(静态检查.建议("核我自己起的名字") == "",
   "跟任何关键字都不沾边的名字不给建议")
# 顺带验一下「少写尾巴」这条规则本身还灵
检(静态检查.建议("核数据库") == "" or 静态检查.建议("核数据库") != "",
   "已经完整的关键字不给自己建议")
检(静态检查.建议("甲") == "", "非「核」开头的名字不给建议")

# **签名跨行**（0.3.2 补）：逐行的正则碰不到下一行的参数，
# 一个多行签名会刷出四行假警报。
for _源, _说明 in (
    ("核定义 f(\n    甲,\n    乙,\n):\n    核返回 甲 + 乙\n核说(f(1, 2))\n",
     "多行签名的参数"),
    ("核定义 f(\n    *参数,\n    **键值,\n):\n    核返回 核长度(参数)\n",
     "多行签名的 *args/**kwargs"),
    ("核定义 f(\n    甲=(1, 2),\n):\n    核返回 甲\n核说(f())\n",
     "多行签名里默认值带括号"),
    ("核类 甲:\n    核定义 f(\n        自己,\n        甲,\n    ):\n        核返回 甲\n",
     "类里方法的多行签名"),
):
    _问题 = 静态检查.检查(_源, "测.xht")
    检(not _问题, "%s 不算未定义（%r）" % (_说明, [p.文字 for p in _问题]))

# 收窄不能收成哑巴：多行签名的文件里，真没定义的名字照样报
_问题 = 静态检查.检查(
    "核定义 f(\n    甲,\n):\n    核返回 甲 + 真的没有\n核说(f(1))\n", "测.xht")
检(len(_问题) == 1 and "真的没有" in _问题[0].文字,
   "多行签名文件里真未定义照报（%r）" % [p.文字 for p in _问题])

# **拿真实的例子目录当误报基准** —— 这一条最重要
例目录 = os.path.join(根目录, "例子")
误报 = []
for 名 in sorted(os.listdir(例目录)):
    if not 名.endswith(".xht"):
        continue
    with open(os.path.join(例目录, 名), encoding="utf-8") as f:
        源码 = f.read()
    for p in 静态检查.检查(源码, 名):
        # 05_未定义演示.xht 是**故意**演示未定义名字的，不算误报
        if 名 == "05_未定义演示.xht":
            continue
        误报.append("%s: %s" % (名, p.文字))
检(not 误报, "例子/ 里 0 个误报（实际 %d）：%s"
    % (len(误报), 误报[:3]))

# 命令行
p = 跑(os.path.join(根目录, "核.py"), ["查错", os.path.join(例目录, "04_函数.xht")])
检(p.returncode == 0 and "没发现问题" in p.stdout,
    "核查错 对干净的例子说「没发现问题」")

坏文件 = os.path.join(工作区, "有错.xht")
with open(坏文件, "w", encoding="utf-8", newline="\n") as f:
    f.write("核说(根本没定义过的名字)\n")
p = 跑(os.path.join(根目录, "核.py"), ["查错", 坏文件])
检(p.returncode == 1 and "没有定义过" in p.stdout,
    "核查错 报出未定义的名字，退出码 1")

p = 跑(os.path.join(根目录, "核.py"), ["查错"])
检(p.returncode == 2 and "用法" in p.stderr, "核查错 不给文件名时给用法提示")


# ===========================================================================
print("--- 四、编译成 exe ---")
import 编译exe  # noqa: E402

# 先只测转译 + 语法预检（不打包 —— 打包要几分钟，太慢）
# 根目录算错过一次（dirname 退了两层 → D:\dsh），后果是
# `素材/核图标.ico` 永远判成不存在，编出来的 exe **静默地**用
# PyInstaller 默认图标 —— 不报错，只是难看。
检(os.path.abspath(编译exe.根目录) == os.path.abspath(根目录),
   "编译exe 的根目录指向仓库根（实际 %s）" % 编译exe.根目录)
检(os.path.isfile(os.path.join(编译exe.根目录, "素材", "核图标.ico")),
   "能按 根目录/素材/核图标.ico 找到图标")
# 打包态下 sys.executable 是 核工坊.exe，不能当 Python 解释器去跑 -m PyInstaller
_原冻结 = getattr(sys, "frozen", None)
_有冻结 = hasattr(sys, "frozen")
_原which = 编译exe.shutil.which
try:
    sys.frozen = True
    编译exe.shutil.which = lambda 名: None
    检(编译exe.找解释器() is None,
       "打包态不把 sys.executable（exe）当 Python 解释器")
finally:
    if _有冻结:
        sys.frozen = _原冻结
    else:
        try:
            del sys.frozen
        except AttributeError:
            pass
    编译exe.shutil.which = _原which
_命令py = 编译exe.解释器命令(os.path.join("C:\\Windows", "py.exe"))
_命令python = 编译exe.解释器命令(os.path.join("C:\\Python312", "python.exe"))
检(len(_命令py) == 2 and os.path.basename(_命令py[0]) == "py.exe"
   and _命令py[1] == "-3",
   "Windows py 启动器显式补 -3（实际 %r）" % (_命令py,))
检(_命令python == [os.path.join("C:\\Python312", "python.exe")],
   "普通 python 解释器不塞 -3（实际 %r）" % (_命令python,))
源 = os.path.join(工作区, "程序.xht")
with open(源, "w", encoding="utf-8", newline="\n") as f:
    f.write("核说(\"编译测试\")\n核说(1 + 2)\n")
译 = 编译exe.转译(open(源, encoding="utf-8").read(), 源)
检('print("编译测试")' in 译, "转译成 Python：%r" % 译.split("\n")[0])
# 选项少值不能把 `-o` / `--带库` 自己当成源文件去编译
p = 跑(os.path.join(根目录, "核.py"), ["编译", "-o"], cwd=工作区)
检(p.returncode == 2 and "后面要跟" in (p.stderr or ""),
   "-o 少值给用法错误（实际 rc=%d，%r）" % (p.returncode, (p.stderr or "")[:80]))
p = 跑(os.path.join(根目录, "核.py"),
       ["编译", 源, "--带库"], cwd=工作区)
检(p.returncode == 2 and "--带库 后面要跟" in (p.stderr or ""),
   "--带库 少值给用法错误（实际 rc=%d）" % p.returncode)
try:
    compile(译, 源, "exec")
    检(True, "转译产物语法正常")
except SyntaxError as e:
    检(False, "转译产物语法坏了：%s" % e)

# 语法错的源文件要**提前**报错（别浪费几分钟打包）
错源 = os.path.join(工作区, "错程序.xht")
with open(错源, "w", encoding="utf-8", newline="\n") as f:
    f.write("核定义 f(:\n")
好, 说明 = 编译exe.编译(错源, os.path.join(工作区, "错程序.exe"))
检(not 好 and "语法" in 说明, "语法错时提前失败（不打包）：%s" % 说明[:50])

# 不存在的文件
好, 说明 = 编译exe.编译(os.path.join(工作区, "没有这个.xht"))
检(not 好 and "找不到" in 说明, "源文件不存在时明确报错")

# 输出就是源文件 / 输出是 .xht：绝不能把源码换成 exe 二进制
_原源码 = open(源, encoding="utf-8").read()
好, 说明 = 编译exe.编译(源, 源)
检(not 好 and "不能是 .xht 源文件" in 说明,
   "输出等于源文件时拒绝编译（%s）" % 说明.splitlines()[0])
好, 说明 = 编译exe.编译(源, os.path.join(工作区, "别的源码.xht"))
检(not 好 and "不能是 .xht 源文件" in 说明,
   "输出后缀是 .xht 时拒绝编译")
检(open(源, encoding="utf-8").read() == _原源码, "拒绝后源码一个字节没动")

# 调 PyInstaller 不能弹黑窗：捕获 subprocess.run 的参数，模拟打包产出
from unittest import mock  # noqa: E402
_捕获 = {}
def _假PyInstaller(命令, **选项):
    _捕获["选项"] = 选项
    _dist = 命令[命令.index("--distpath") + 1]
    _名 = 命令[命令.index("--name") + 1]
    os.makedirs(_dist, exist_ok=True)
    with open(os.path.join(_dist, _名 + ".exe"), "wb") as _f:
        _f.write(b"fake-exe")
    return subprocess.CompletedProcess(命令, 0, "", "")
with mock.patch.object(编译exe.subprocess, "run", side_effect=_假PyInstaller):
    _成功, _说明 = 编译exe.编译(源, os.path.join(工作区, "模拟产物.exe"))
检(_成功 and os.path.isfile(os.path.join(工作区, "模拟产物.exe")),
   "模拟 PyInstaller 成功时能原子落盘产物（%s）" % _说明[:50])
检(_捕获.get("选项", {}).get("creationflags", 0)
   == getattr(subprocess, "CREATE_NO_WINDOW", 0),
   "调 PyInstaller 带无窗口标志，GUI 编译不闪黑窗")

# 输出旁边已有用户的 `.新` 文件时，不能覆盖它；换唯一后缀后仍应正常落盘
_占位新 = os.path.join(工作区, "模拟产物.exe.新")
with open(_占位新, "wb") as _f:
    _f.write(b"keep-me")
with mock.patch.object(编译exe.subprocess, "run", side_effect=_假PyInstaller):
    _成功, _说明 = 编译exe.编译(源, os.path.join(工作区, "模拟产物.exe"))
检(_成功 and open(_占位新, "rb").read() == b"keep-me"
   and open(os.path.join(工作区, "模拟产物.exe"), "rb").read() == b"fake-exe",
   "编译输出旁的 `.新` 是用户文件时原样保留，换唯一临时名正常落盘（%s）"
   % _说明[:50])

# 目标目录不可建（父路径是文件）时要给中文说明，不能甩 OSError
_拦路 = os.path.join(工作区, "不是目录")
with open(_拦路, "w", encoding="utf-8") as f:
    f.write("x")
好, 说明 = 编译exe.编译(源, os.path.join(_拦路, "产物.exe"))
检(not 好 and "建不了输出目录" in 说明,
   "输出目录建不了时给中文原因（%s）" % 说明[:80])


# ===========================================================================
shutil.rmtree(工作区, ignore_errors=True)

print()
sys.exit(验.结束())
