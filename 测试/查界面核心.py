# -*- coding: utf-8 -*-
"""Qt/Tk 共用纯逻辑的最小回归。

这组函数原本在 `核工坊Qt.py` 和 `核工坊.py` 里各有一份。两份实现
一旦漂移，就会出现「Qt 认得出同一个文件、Tk 认不出」这类只有切界面
才复现的问题。现在统一到 `界面核心.py`，这里锁住三个口径：
路径规范、磁盘签名、行尾判断。

用法：python 测试/查界面核心.py
"""

import os
import subprocess
import sys
import threading

这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
sys.path.insert(0, 根目录)
sys.path.insert(0, 这里)

import 界面核心  # noqa: E402
from 测试工具 import 临时目录, 清理目录, 检查器  # noqa: E402

验 = 检查器("界面核心")


def 检(条件, 说明):
    return 验.检(条件, 说明)


目录 = 临时目录("核界面核心_")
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
    检(界面核心.规范路径("甲\x00乙") is None,
       "含 NUL 的非法路径返回 None，不抛异常")
    检(界面核心.规范路径("") is not None, "空字符串不抛异常（返回当前目录）")

    # 目录联接/符号链接：同一个文件从「链接路径」和「真实路径」打开时，
    # 必须得到同一个规范路径；否则两个标签指向同一个文件，后保存覆盖
    # 先保存。abspath 不会解析链接，这里用真实联接验一次。
    print("== 一·补：链接路径与真实路径必须算同一个文件 ==")
    真目录 = os.path.join(目录, "真目录")
    os.makedirs(真目录, exist_ok=True)
    真文件 = os.path.join(真目录, "同一.xht")
    with open(真文件, "w", encoding="utf-8") as f:
        f.write("核说(1)\n")
    链目录 = os.path.join(目录, "链目录")
    if sys.platform == "win32":
        r = subprocess.run(
            ["cmd", "/c", "mklink", "/J", 链目录, 真目录],
            capture_output=True, text=True)
        建成 = r.returncode == 0
    else:
        try:
            os.symlink(真目录, 链目录, target_is_directory=True)
            建成 = True
        except OSError:
            建成 = False
    if 建成:
        try:
            检(界面核心.规范路径(os.path.join(链目录, "同一.xht"))
               == 界面核心.规范路径(真文件),
               "链接路径与真实路径规范后相同")
            检(界面核心.是链接或目录联接(链目录), "目录联接能被识别")
            # 快速打开/项目内查找走 收集项目文件；不能跟着联接扫到项目外，
            # 更不能在“联接指向项目自己”时无限递归。
            收集 = 界面核心.收集项目文件(目录)
            检(not any(os.path.normcase(相对).startswith(
                os.path.normcase("链目录" + os.sep)) for 相对, _全 in 收集),
               "项目文件扫描不跟随目录联接")
            检(any(os.path.normcase(相对) == os.path.normcase(
                os.path.join("真目录", "同一.xht")) for 相对, _全 in 收集),
               "真实目录里的文件仍被扫描到")
        finally:
            # 只摘联接点本身，别让临时目录清理时穿过它
            try:
                os.rmdir(链目录)
            except OSError:
                pass
    else:
        print("  -- 当前系统建不了目录联接，跳过")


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

    print("== 六、项目隐藏规则：带版本号的构建目录也不能漏 ==")
    检(界面核心.是项目隐藏目录("build_v002"), "build_v002 被识别为构建目录")
    检(界面核心.是项目隐藏目录("release_2026"), "release_2026 被识别为发布目录")
    检(not 界面核心.是项目隐藏目录("src"), "src 不被误伤")
    检(not 界面核心.是项目隐藏目录("版本"), "项目树仍能看到 版本/")
    检(界面核心.是项目隐藏目录("版本", 扫描=True), "扫描入口跳过 版本/")
    检(界面核心.是隐藏文件("_私有.xht"), "下划线开头的文件不进入快速打开")
    检(界面核心.是隐藏文件("未定义.txt"), "项目隐藏项里的文件也不进入快速打开")

    扫描根 = os.path.join(目录, "扫描根")
    os.makedirs(os.path.join(扫描根, "src"), exist_ok=True)
    os.makedirs(os.path.join(扫描根, "build_v002"), exist_ok=True)
    os.makedirs(os.path.join(扫描根, "版本"), exist_ok=True)
    for _相对 in ("src/main.xht", "build_v002/产物.xht", "版本/旧.xht", "笔记.md"):
        with open(os.path.join(扫描根, _相对), "w", encoding="utf-8") as f:
            f.write("核说(1)\n")
    扫到 = 界面核心.收集项目文件(扫描根)
    _扫到相对 = [x[0].replace("\\", "/") for x in 扫到]
    检("src/main.xht" in _扫到相对, "扫描收进当前源码")
    检("笔记.md" in _扫到相对, "扫描收进项目笔记")
    检("build_v002/产物.xht" not in _扫到相对, "扫描跳过带版本号的构建目录")
    检("版本/旧.xht" not in _扫到相对, "扫描跳过历史归档")
    _取消事件 = threading.Event()
    _取消事件.set()
    检(界面核心.收集项目文件(扫描根, _取消事件) == [], "取消事件已置位时立即返回空")
    检(界面核心.收集项目文件(os.path.join(扫描根, "不存在")) == [],
       "根目录不存在返回空，不抛异常")

    print("== 七、按拼音排只设一次 locale，strxfrm 异常退回码点序 ==")
    import locale as _locale  # noqa: E402
    原设区域 = _locale.setlocale
    原转换 = _locale.strxfrm
    原缓存 = 界面核心._拼音区域已设
    调用数 = {"n": 0}

    def 计数设区域(_类别, 名):
        调用数["n"] += 1
        return 名

    try:
        _locale.setlocale = 计数设区域
        界面核心._拼音区域已设 = False
        第一次 = 界面核心.按拼音排([("乙", "b"), ("甲", "a")])
        次数 = 调用数["n"]
        第二次 = 界面核心.按拼音排([("乙", "b"), ("甲", "a")])
        检(次数 == 1 and 调用数["n"] == 1,
           "locale 设置成功一次后不再重复调用（次数=%d/%d）"
           % (次数, 调用数["n"]))
        检(第一次 == 第二次, "重复排序结果稳定")
        界面核心._拼音区域已设 = True

        def 坏转换(_文):
            raise ValueError("模拟 strxfrm 不可用")

        _locale.strxfrm = 坏转换
        检(界面核心.按拼音排([("乙", "b"), ("甲", "a")])
           == sorted([("乙", "b"), ("甲", "a")]),
           "strxfrm 异常时退回码点序")
    finally:
        _locale.setlocale = 原设区域
        _locale.strxfrm = 原转换
        界面核心._拼音区域已设 = 原缓存
finally:
    os.chdir(旧目录)
    清理目录(目录)

print()
sys.exit(验.结束())
