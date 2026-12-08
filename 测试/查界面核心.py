# -*- coding: utf-8 -*-
"""Qt/Tk 共用纯逻辑的最小回归。

这组函数原本在 `核工坊Qt.py` 和 `核工坊.py` 里各有一份。两份实现
一旦漂移，就会出现「Qt 认得出同一个文件、Tk 认不出」这类只有切界面
才复现的问题。现在统一到 `界面核心.py`，这里锁住三个口径：
路径规范、磁盘签名、行尾判断。

用法：python 测试/查界面核心.py
"""

import os
import sys
import tempfile

根目录 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, 根目录)

import 界面核心  # noqa: E402

坏 = []


def 检(条件, 说明):
    print(("  ok   " if 条件 else "  !!   ") + 说明)
    if not 条件:
        坏.append(说明)


目录 = tempfile.mkdtemp(prefix="核界面核心_")
旧目录 = os.getcwd()
try:
    os.chdir(目录)
    print("== 一、规范路径：相对/绝对/大小写都指向同一处 ==")
    实际 = "甲.xht"
    a = 界面核心.规范路径(实际)
    b = 界面核心.规范路径(os.path.abspath(实际))
    检(a is not None and a == b, "相对路径与绝对路径规范后相同（%r）" % (a,))
    检(界面核心.规范路径(实际.upper()) == a, "Windows 大小写不影响比较")
    检(界面核心.规范路径(None) is None, "None 返回 None，不抛异常")
    检(界面核心.规范路径("") is not None, "空字符串不抛异常（返回当前目录）")

    print("== 二、磁盘签名：mtime_ns + size，缺失返回 None ==")
    with open(实际, "wb") as f:
        f.write("核说(1)\n".encode("utf-8"))
    签 = 界面核心.取磁盘签名(实际)
    检(签 is not None and len(签) == 2, "存在文件返回二元组")
    检(签[1] == os.path.getsize(实际), "第二项是字节大小")
    检(isinstance(签[0], int) and 签[0] > 0, "第一项是纳秒整数")
    with open(实际, "ab") as f:
        f.write(b"x")
    检(界面核心.取磁盘签名(实际)[1] == 签[1] + 1, "内容变长后大小跟着变")
    检(界面核心.取磁盘签名(os.path.join(目录, "不存在.xht")) is None,
       "不存在返回 None")
    检(界面核心.取磁盘签名(None) is None, "None 路径返回 None，不抛异常")

    print("== 三、行尾判断：CRLF 优先，纯 LF/空文本回 LF ==")
    检(界面核心.认行尾("甲\r\n乙\r\n") == "\r\n", "CRLF 文本")
    检(界面核心.认行尾("甲\n乙\n") == "\n", "LF 文本")
    检(界面核心.认行尾("") == "\n", "空文本默认 LF")
    检(界面核心.认行尾(None) == "\n", "None 不抛异常")
    检(界面核心.认行尾("甲\r乙") == "\n", "孤立 CR 不当作 CRLF")

    print("== 四、两套界面壳确实委托给共用实现 ==")
    # 只导入模块、不建窗口：这里验的是静态/纯逻辑方法。
    import 核工坊Qt as Qt版  # noqa: E402
    import 核工坊 as Tk版  # noqa: E402

    当前 = 界面核心.取磁盘签名(实际)
    检(Qt版.主窗._规范路径(None, 实际) == a,
       "Qt 版 _规范路径 与共用实现一致")
    检(Qt版.主窗._取磁盘签名(实际) == 当前,
       "Qt 版 _取磁盘签名 与共用实现一致")
    检(Qt版.主窗._认行尾("甲\r\n乙") == "\r\n",
       "Qt 版 _认行尾 与共用实现一致")
    检(Tk版.主窗口._取磁盘签名(实际) == 当前,
       "Tk 版 _取磁盘签名 与共用实现一致")

    print("== 五、后缀与隐藏项也只有一份 ==")
    # 这四类入口必须共用同一份表：项目树、拖放、打开对话框、快速打开。
    检(Qt版.可打开后缀 == 界面核心.可打开后缀,
       "Qt 版可打开后缀委托给共用表")
    for _项 in ("build_v001", "release", "工坊配置.json", "未定义.txt"):
        检(_项 in 界面核心.项目隐藏项, "隐藏项包含 %s" % _项)
    检(Qt版._隐藏项 == 界面核心.项目隐藏项,
       "Qt 版隐藏项委托给共用表")
finally:
    os.chdir(旧目录)
    import shutil

    shutil.rmtree(目录, ignore_errors=True)

print()
print("界面共用纯逻辑：%d 处问题" % len(坏))
sys.exit(1 if 坏 else 0)
