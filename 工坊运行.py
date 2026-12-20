# -*- coding: utf-8 -*-
"""运行控制台的非界面底层工具（纯 Python，不依赖 Qt）。

从 `核工坊Qt.py` 抽出的三块热路径逻辑：
1. 有界输出队列的入队策略（满了丢最旧、保留最新尾巴）；
2. 结束进程树（Windows 用 taskkill /T /F，失败退回 kill）；
3. 子进程收尾（关流、wait/poll 收尸、join 读线程）。

界面层仍保留同名薄方法 / 常量，旧测试与调用方不需要改。
"""

import queue
import subprocess
import sys
from 异常边界 import 可恢复异常

#: 输出队列最多缓存的块数（读线程与 GUI 之间）。
输出队列上限 = 2048
#: 控制台可见文档的上限（行数与字符数，超出裁掉最旧内容）。
可见最大行 = 20000
可见最大字符 = 900000
#: 每次轮询最多消费的块数 / 字符数，超出留到下一轮事件循环，避免大输出卡 UI。
每批最多块 = 128
每批最多字符 = 200000


def 队列入队(队列, 文本):
    """往有界队列塞输出：满了丢最旧的一条再试，不阻塞读线程、保留最新输出。"""
    if not 文本:
        return
    try:
        队列.put_nowait(文本)
        return
    except queue.Full:
        pass
    while True:
        try:
            队列.get_nowait()
        except queue.Empty:
            pass
        try:
            队列.put_nowait(文本)
            return
        except queue.Full:
            continue


def 无窗口标志():
    try:
        import 版本控制
        return 版本控制.无窗口标志()
    except 可恢复异常:  # noqa: BLE001 - 取不到就退化为无额外标志
        if sys.platform == "win32":
            return getattr(subprocess, "CREATE_NO_WINDOW", 0)
        return 0


def 杀进程树(进程, 超时=5.0):
    """结束进程及其整棵子进程树；进程已结束则什么都不做。"""
    try:
        if 进程 is None or 进程.poll() is not None:
            return
    except (OSError, ValueError):
        return
    码 = None
    if sys.platform == "win32":
        try:
            r = subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(进程.pid)],
                capture_output=True,
                timeout=超时,
                creationflags=无窗口标志(),
            )
            码 = r.returncode
        except (OSError, subprocess.SubprocessError):
            码 = None
    if 码 != 0:
        try:
            进程.kill()
        except OSError:
            pass


def 收尾进程(进程, 读线程=None, 等待秒=0.5, 线程等待秒=0.3):
    """关闭管道、等待进程收尸并 join 读线程；返回仍然活着的读线程或 None。

    与旧 `主窗._收尾` 语义一致：读线程没退干净时把引用返回给调用方保留，
    避免 _再捞管道 误判可以和仍在 read1 的线程抢同一个流。
    """
    if 进程 is None:
        return None
    for 名 in ("stdin", "stdout"):
        流 = getattr(进程, 名, None)
        if 流:
            try:
                流.close()
            except (OSError, ValueError):
                pass
    try:
        进程.wait(timeout=等待秒)
    except subprocess.TimeoutExpired:
        try:
            进程.poll()
        except (OSError, ValueError):
            pass
    except (OSError, ValueError):
        pass
    if 读线程 is not None and 读线程.is_alive():
        try:
            读线程.join(timeout=线程等待秒)
        except RuntimeError:
            pass
    return 读线程 if (读线程 is not None and 读线程.is_alive()) else None