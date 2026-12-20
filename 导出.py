# -*- coding: utf-8 -*-
"""导出：把 .xht 源码转成 Python 文件。

两种入口
--------
命令行（内核已有 `核 转译 文件 -o 输出.py`）：
    核 转译 例子/01_你好.xht -o 你好.py

界面（这次新加）：
    文件 → 导出为 Python…   （Ctrl+Alt+E）

导出的是**当前编辑器里的内容**，不是磁盘上的文件 ——
用户改了没保存，导出的就该是改过的版本（这才符合「导出」的直觉）。

几个要考虑的地方
----------------
1. **文件名**：默认 `xxx.py`，放在源文件旁边；没保存过的文档
   用「未命名.py」。
2. **不能覆盖源文件**：`-o` 指向 .xht 本身就是灾难（源码没了）。
   界面里选了 .xht 当输出名会**直接拒绝并说明原因**，不偷偷改成
   `.xht.py` —— 那样等于多出一个名字迷惑的文件，而且看起来像是成功了。
3. **编码**：写 UTF-8（Python 3 的默认）。源文件是 GBK 的话，
   转译出来的 Python 一定是 UTF-8（转译器内部就是 UTF-8）。
4. **未定义清单**：导出时也要生成 —— 用户拿到的 Python 在别的机器上跑，
   那些没定义的名字照样要能查。
5. **行尾**：写 LF。Python 源码用 LF 最稳。
6. **原子写**：复用内核的 `写源码文件`（已处理编码回退、目录检查、
   UTF-16/32 字节序）—— 不另写一份，免得两处不一致。
"""
import os
import sys
from 异常边界 import 可恢复异常

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def 默认导出名(源路径, 扩展名=".xht"):
    """源路径 → 默认的 .py 文件名。

    `例子/01_你好.xht` → `01_你好.py`
    没有源路径（未命名文档）→ `未命名.py`
    """
    if not 源路径:
        return "未命名.py"
    基 = os.path.basename(源路径)
    # 打开的是 .md/.py/.txt 时，默认导出名不能再保留原后缀，
    # 否则会得到 `说明.md.py` 这种看起来像「多打了一段」的名字。
    # 对 .xht 来说行为和以前完全一样（只去掉 .xht）。
    根, 后缀 = os.path.splitext(基)
    if 后缀:
        基 = 根
    if not 基:
        基 = "未命名"
    # 打开的本来就是 .py 文件时，默认导出名不能还是它自己 ——
    # 那会让保存对话框一打开就指着源文件，导出守卫只能报错拦下。
    if (后缀 or "").lower() == ".py":
        基 += "_导出"
    return 基 + ".py"


def 是同一文件(路径甲, 路径乙):
    """两个路径是否指向同一个文件（含符号链接/硬链接/大小写差异）。"""
    if not 路径甲 or not 路径乙:
        return False
    try:
        甲 = os.path.abspath(路径甲)
        乙 = os.path.abspath(路径乙)
        if os.path.normcase(甲) == os.path.normcase(乙):
            return True
        if os.path.normcase(os.path.realpath(甲)) == os.path.normcase(
                os.path.realpath(乙)):
            return True
        if os.path.exists(甲) and os.path.exists(乙):
            return os.path.samefile(甲, 乙)
    except (OSError, ValueError):
        return False
    return False


def 默认导出路径(源路径, 扩展名=".xht"):
    """默认导出到哪：源文件旁边。源路径为空时用当前目录。"""
    名 = 默认导出名(源路径, 扩展名)
    if not 源路径:
        return os.path.abspath(名)
    目录 = os.path.dirname(os.path.abspath(源路径))
    return os.path.join(目录, 名)


def 导出(源码, 源路径=None, 报告=None):
    """把核语言源码转成 Python 源码。

    返回 (成功, 说明文字, Python源码)。
    报告是可选的「未定义报告」对象 —— 传了就顺带记录未定义的名字。
    """
    import 核

    try:
        译 = 核.转译(源码, 源路径 or "<导出>", 报告)
    except 可恢复异常 as e:  # noqa: BLE001 - 语法错误也要给用户看得懂的提示
        return False, "转译失败：%s" % e, ""
    if not 译.endswith("\n"):
        译 += "\n"
    return True, "转译完成", 译


def 写出(译, 目标路径, 编码="utf-8"):
    """把 Python 源码写到磁盘。返回 (成功, 说明)。

    走内核的 `写源码文件` —— 那边已经处理了原子写、目录检查、
    编码回退、UTF-16/32 字节序。这里不另写一份，
    免得「保存」和「导出」两处的行为不一致。
    """
    import 核

    好, 实际编码, 被换掉, 错误 = 核.写源码文件(目标路径, 译, 编码=编码)
    if not 好:
        return False, 错误
    说明 = "已导出：%s" % 目标路径
    if 被换掉:
        说明 += "（%s 存不下这个内容，已改用 %s）" % (被换掉, 实际编码)
    return True, 说明
