# -*- coding: utf-8 -*-
"""验证 git 查询的全局并发上限。

背景：主窗状态、版本面板状态、版本面板 diff 各自有一个单线程后台池；
三个入口同时工作时，仍可能同时起三条以上的 git 子进程。版本控制._跑
现在用全局信号量把同时运行的 git 限制为 2 条，既能让状态查询和单文件
diff 并行，也不会在大仓库或网络盘上压出一串子进程。

本测试不调用真实 git：把 找git 和 subprocess.run 换成内存里的假实现，
用栅栏保证四个线程同时起跑，再记录 subprocess.run 的最大并发数。

用法：python 测试/查版本控制并发.py
"""

import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import 版本控制  # noqa: E402

问题 = []


def 检(说明, 条件, 详情=""):
    if 条件:
        print("  OK  %s" % 说明)
    else:
        问题.append((说明, 详情))
        print("  !! %s" % 说明)
        if 详情:
            print("        %s" % 详情)


class 假结果:
    returncode = 0
    stdout = b""


活动 = 0
峰值 = 0
锁 = threading.Lock()


def 假run(*_参数, **_关键字):
    """模拟一条会占用几十毫秒的 git 命令，并记录并发峰值。"""
    global 活动, 峰值
    with 锁:
        活动 += 1
        峰值 = max(峰值, 活动)
    time.sleep(0.08)
    with 锁:
        活动 -= 1
    return 假结果()


栅栏 = threading.Barrier(4)
结果 = []
结果锁 = threading.Lock()


def 工作():
    栅栏.wait()
    值 = 版本控制._跑("假目录", ["status", "--porcelain"])
    with 结果锁:
        结果.append(值)


print("== git 查询并发上限 ==")
原找git = 版本控制.找git
原run = 版本控制.subprocess.run
try:
    版本控制.找git = lambda: "git"
    版本控制.subprocess.run = 假run
    线程们 = [threading.Thread(target=工作) for _ in range(4)]
    for 线 in 线程们:
        线.start()
    for 线 in 线程们:
        线.join(3.0)
    检("四个查询都结束", all(not 线.is_alive() for 线 in 线程们))
    检("四个查询都返回成功", len(结果) == 4 and all(x == (0, "") for x in 结果),
       "结果=%r" % (结果,))
    检("同时最多两个 git 子进程", 峰值 <= 2, "峰值=%d" % 峰值)
    检("确实发生过并行（不是意外串行）", 峰值 == 2, "峰值=%d" % 峰值)
finally:
    版本控制.找git = 原找git
    版本控制.subprocess.run = 原run

print()
if 问题:
    print("失败 %d 项：" % len(问题))
    for 说明, 详情 in 问题:
        print("  - %s%s" % (说明, ("：" + 详情) if 详情 else ""))
    sys.exit(1)
print("git 查询并发上限通过")
