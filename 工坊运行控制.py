# -*- coding: utf-8 -*-
"""工坊运行与检查助手：解释器进程控制、控制台输出、输入补全、历史记录与语法检查定位。"""

import codecs
import os
import queue
import subprocess
import sys
import threading
import time

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QTextCursor

import 错误记录
import 版本控制
import 工坊运行
import 核
from 编辑器 import 编辑器
from 工坊公共 import 还活着 as _还活着, 取静态检查 as _取静态检查
from 异常边界 import 可恢复异常

记错误 = 错误记录.记录
这里 = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, 这里)


class 运行控制助手:
    """工坊运行与检查助手：解释器进程控制、控制台输出、输入补全、历史记录与语法检查定位。"""

    def _等外部库探测(self, 超时=2.0):
        """F5 前短暂等待后台外部库探测（正常早已完成，无感）。"""
        状态 = getattr(self, "_外部库探测", None)
        if not 状态:
            return
        事件 = 状态.get("事件")
        if 事件 is not None:
            try:
                事件.wait(max(0.0, float(超时)))
            except (TypeError, ValueError):
                pass
        if not 状态.get("完成"):
            self.状态("本机 Python 库仍在后台探测，本次先按现有路径运行")
            return
        if getattr(self, "_外部库探测", None) is 状态:
            self._外部库探测 = None
        if 状态.get("包"):
            self.状态("已挂载本机 Python 库：%s" % "；".join(状态["包"]))


    def _内核命令(self, 文件):
        if getattr(sys, "frozen", False):
            return [sys.executable, "--内核", 文件]
        # 从 pythonw.exe 启动界面时，sys.executable 是 pythonw：它没有
        # stdout/stderr，Popen 的管道收不到程序输出，控制台会一直空着。
        # Tk 旧版一直会换成同目录的 python.exe，这里对齐。
        可执行 = sys.executable
        if os.path.basename(可执行).lower() == "pythonw.exe":
            候选 = os.path.join(os.path.dirname(可执行), "python.exe")
            if os.path.isfile(候选):
                可执行 = 候选
        return [可执行, os.path.join(这里, "核.py"), 文件]


    def 运行(self):
        if self.当前 is None:
            self.状态("没有打开的文档，先新建（Ctrl+N）或打开文件（Ctrl+O）")
            return
        # 没保存过的文档不能直接运行 —— 但只弹一句状态栏提示太弱：
        # 用户按 F5 后会在状态栏看到「请先保存再运行」一闪，不知道下一步该做什么。
        # 改为直接弹出保存对话框，选好路径存盘后立刻运行，一步到位。
        if not self.当前.文件路径:
            if not self.另存为(self.当前):
                # 用户点了取消：保持原样，不运行
                self.状态("已取消运行")
                return
        if self.当前.已改:
            # 运行前必须把最新内容写盘，否则跑的是磁盘上的旧版本。
            # 这里不能静默失败：保存可能因为没有权限而失败，
            # 那样运行结果会莫名其妙地对不上编辑区。
            #
            # **必须 弹窗=True**：F5 是用户主动按的交互动作，不是关机收尾。
            # 传 False 会跳过「磁盘被外部改过 / 文件已被删除」两道询问，
            # 于是按一下 F5 就把别的程序刚写的内容悄悄盖掉、
            # 或者把用户刚删掉的文件在原路径复活 —— 和 Ctrl+S 走同一条
            # 保护路才说得通（保存() 的注释里也把 False 限定给
            # 「关机保存、批量收尾」这类问不了用户的路）。
            if not self.保存(self.当前, 弹窗=True):
                self.状态("保存未完成，已取消运行")
                return
        # 跑完的输出、启动失败的报错都要落在这块控制台里；面板若被
        # 手动关掉，F5 就变成「按了没反应」。运行前先把它露出来。
        self._露出运行窗()
        self.停止(静默=True)
        if self.运行前清空:
            self.清空控制台()
        # 开跑前撤掉上一次的出错行标记，免得旧红线留到新一轮
        if self.当前 is not None:
            self.当前.清除错误行()
        # 队列要在开新进程之前换一个新的：旧读线程可能已经在关流前读到了
        # 数据、只是还没被 _吸输出 取走，那些残留会打在新一轮运行的开头。
        换队列 = getattr(self, "_输出", None)
        self._输出 = queue.Queue(maxsize=工坊运行.输出队列上限)
        # 解码器也要跟着这一轮走：_再捞管道 补捞尾巴时要用**同一个**，
        # 否则读线程攥着的半个汉字和补捞到的后半个会各变成一个替换符。
        self._输出解码 = codecs.getincrementaldecoder("utf-8")("replace")
        # 本轮输出另存一份纯文本：进程结束后解析报错行号用（见 _定位报错）。
        self._本轮输出 = []
        self._本轮输出字 = 0
        self._本轮运行路径 = self.当前.文件路径
        if 换队列 is not None:
            while True:
                try:
                    换队列.get_nowait()
                except queue.Empty:
                    break
        self._等外部库探测(2.0)
        命令 = self._内核命令(self.当前.文件路径)
        self._写控制台("> " + " ".join(命令[1:]) + "\n", 记入本轮=False)

        环境 = os.environ.copy()
        环境.update(
            {"PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1", "PYTHONUTF8": "1"}
        )
        try:
            self.进程 = subprocess.Popen(
                命令,
                cwd=os.path.dirname(self.当前.文件路径) or 这里,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                env=环境,
                # 开发模式下（用 pythonw 跑核工坊）不加这个标志，子进程
                # python.exe 会弹一个黑色控制台窗口。打包版是 GUI 子系统
                # 不受影响。git 调用早就有这个处理，统一用同一份实现。
                creationflags=版本控制.无窗口标志(),
            )
        except OSError as e:
            self._写控制台("启动失败：%s\n" % e, 记入本轮=False)
            self.进程 = None
            # 上面 停止(静默=True) 不会动界面状态（它默认还要给新进程用），
            # 但启动失败就没人来改「运行中…」了：状态点一直亮着、停止按钮
            # 按下去只会说「当前没有在运行」。这里把它退回就绪。
            self.运行状态.setText("就绪")
            self._刷新运行状态样式("就绪")
            self.竖条.设状态点("空闲")
            return
        self.运行状态.setText("运行中…")
        self._刷新运行状态样式("运行")
        self.竖条.设状态点("运行")
        self._读线程 = threading.Thread(
            target=self._读输出,
            args=(self.进程, self._输出, self._输出解码),
            daemon=True,
        )
        self._读线程.start()
        if self._轮询 is None:
            self._轮询 = QTimer(self)
            self._轮询.timeout.connect(self._检查进程)
        self._轮询.start(80)


    def _读输出(self, 进程, 队列, 解码=None):
        """把子进程的输出搬进 队列。

        队列**按参数传进来**，不是每次读 self._输出 —— 运行() 开新一轮时会
        换一个新队列，而上一轮的读线程可能还活着一瞬间。如果它按属性取，
        就会把上一轮的残留写进**新**队列，等于没清干净。
        """
        try:
            os.set_blocking(进程.stdout.fileno(), False)
        except (AttributeError, OSError, ValueError):
            pass
        空读 = 0
        # **增量解码**：read1 是按字节切的，一个汉字的 3 个字节很可能
        # 正好被 65536 的边界劈开。每块各自 decode("utf-8","replace")
        # 会把那半个字变成两个替换符 —— 输出超过 64KB 的中文程序，
        # 控制台里就会零星冒出「」。增量解码器会把半截字节留到下一块。
        解码 = 解码 if 解码 is not None else codecs.getincrementaldecoder("utf-8")("replace")
        try:
            while True:
                try:
                    块 = 进程.stdout.read1(65536)
                except (BlockingIOError, InterruptedError):
                    块 = b""
                except (OSError, ValueError):
                    break
                if 块:
                    工坊运行.队列入队(队列, 解码.decode(块))
                    空读 = 0
                    continue
                已结束 = 进程.poll() is not None
                if not 已结束:
                    # 进程还活着时读到空是**正常**的（它还没打印）。
                    # 这种空读绝不能计入 空读 —— 以前不分状态一律累加，
                    # 于是子进程启动慢一点（机器负载高时半秒以上）就攒出
                    # 几十次空读；等它刚退出、最后一包还在管道里没被取走
                    # 的那一瞬间，read1 仍可能返回空，"已结束 and 空读 >= 3"
                    # 当场成立直接 break，那包输出就永远丢了。
                    # 实测表现：控制台里有「[程序结束，返回 0]」，
                    # 却看不到程序自己打印的内容。
                    空读 = 0
                    time.sleep(0.03)
                    continue
                # 进程结束后才计「连续空读」，并且每次之间让出 CPU，
                # 给系统留出把管道尾包交付过来的时间。
                空读 += 1
                if 空读 >= 5:
                    break
                time.sleep(0.01)
        finally:
            # 收尾：把解码器里攒着的最后半截字节吐出来（正常 UTF-8 流里
            # 没有残留；真有的话让它变成替换符，总比悄悄丢掉强）。
            尾 = 解码.decode(b"", True)
            if 尾:
                工坊运行.队列入队(队列, 尾)


    def _检查进程(self):
        self._吸输出()
        if self.进程 is not None and self.进程.poll() is not None:
            码 = self.进程.returncode
            读 = getattr(self, "_读线程", None)
            if 读 is not None and 读.is_alive():
                读.join(timeout=0.6)
            # 读线程万一没能在超时内排空（负载高、输出量大），这里再主动
            # 捞一次管道 —— _收尾 会把流关掉，关掉之后残留就再也拿不到了。
            # 实测过「有结束码、没有程序输出」的回归，漏的就是这一手。
            self._再捞管道()
            self._吸输出(全部=True)
            self._收尾()
            # _收尾 会关流并短暂 join 读线程；这段时间里读线程可能
            # 把最后一块/解码器尾字节塞进队列。再吸一次，别让「程序结束」
            # 先打印出来、程序自己最后一行却永远没机会显示。
            self._吸输出(全部=True)
            self._写控制台("\n[程序结束，返回 %d]\n" % 码, 记入本轮=False)
            self.运行状态.setText("就绪")
            self._刷新运行状态样式("就绪")
            self.竖条.设状态点("空闲")
            self.状态("运行结束（返回 %s）" % 码)
            # 本轮跑完了：只有非零返回码才可能是真报错，避免成功程序把
            # 自己打印的测试输出误认成错误；从输出里找报错行号并跳过去标红。
            # 放在「运行结束」之后；不覆盖状态栏提示（调用方已经写了运行结果）。
            if 码 != 0:
                try:
                    self._定位报错("".join(getattr(self, "_本轮输出", [])))
                except 可恢复异常 as e:  # noqa: BLE001
                    记错误("运行后定位报错", e)
            if self._轮询:
                self._轮询.stop()


    def _再捞管道(self):
        """把 stdout 里剩下的字节直接塞进当前队列，不依赖读线程。

        只在进程已结束、准备收尾之前调用 —— 此时已无并发写入，
        读到的是读线程剩下的尾巴。
        """
        队列 = getattr(self, "_输出", None)
        进程 = self.进程
        if 队列 is None or 进程 is None:
            return
        流 = getattr(进程, "stdout", None)
        if 流 is None:
            return
        # 读线程还活着时不能在这里再 read()：同一个文件对象被两个线程同时读，
        # 轻则两边各抢到一半、输出顺序乱掉，重则一边把 buf 读空另一边抛异常。
        # 它在 0.03s 周期里自己会把管道尾包收完；这里只在它确认收工后才补捞。
        读 = getattr(self, "_读线程", None)
        if 读 is not None and 读.is_alive():
            return
        try:
            剩余 = 流.read()
        except (OSError, ValueError):
            return
        if 剩余:
            读 = getattr(self, "_读线程", None)
            共 = getattr(self, "_输出解码", None)
            if 共 is not None and (读 is None or not 读.is_alive()):
                # 读线程已经收工，可以安全接着用它的解码器：
                # 半个汉字的字节还在里面，这样拼起来才是完整的字。
                工坊运行.队列入队(队列, 共.decode(剩余, True))
            else:
                工坊运行.队列入队(队列, 剩余.decode("utf-8", "replace"))


    @staticmethod
    def _杀进程树(进程):
        """结束子进程**以及它的整棵子进程树**。

        为什么不能只用 进程.kill()：打包成 exe 之后，运行用户程序的命令是

            [核工坊Qt.exe, "--内核", 用户程序.xht"]

        也就是让 exe **自我重新调用**。PyInstaller 的单文件 exe 是
        「引导进程 + 真正跑应用的子进程」两层结构 ——
        kill() 只杀得掉引导进程，真正在跑用户代码的那个子进程会变成孤儿：
        它继续跑（死循环、无限输出），用户按了「停止」却发现程序没停，
        而且那个孤儿还**锁着 exe 文件**，导致下次打包失败。
        （测试/验exe界面.py 早就踩过同一个坑，用 taskkill /T 才解决。）

        开发模式（python.exe 跑 核.py）只有一层，kill() 就够；
        但从 exe 里运行时必须用 taskkill /T 连整棵树一起杀。
        这里统一按「打包模式优先用 taskkill，失败再退回 kill」处理。
        """
        return 工坊运行.杀进程树(进程)


    def _刷新运行状态样式(self, 状态):
        """按运行状态给「运行中 / 就绪」那个标签换色。

        为什么统一走一个方法：以前 运行() / _检查进程() / 停止() 三处
        各自写 setStyleSheet("color: …") 和 setStyleSheet("")，
        三处的「回到就绪」写法还不完全一样。现在只在这里决定：
        · 运行中 → 主题的「强调」色（和顶栏运行按钮同一套观感）
        · 就绪   → 空样式表，回落到 #runStatus 的 __次要文本__
        只改这一个控件的行内样式，不会覆盖主题里的其它规则。
        """
        if 状态 == "运行":
            self.运行状态.setStyleSheet("color: %s;" % self.主题["强调"])
        else:
            self.运行状态.setStyleSheet("")


    def _收尾(self, 进程=None, 读线程=None, 清引用=True):
        """关掉子进程的管道，并把进程/读线程引用一起清干净。

        `进程/读线程` 可显式传入（异步停止 worker 使用：此时主线程已把
        `self.进程` 置 None，worker 只处理自己抓到的那一份）。
        """
        进程 = self.进程 if 进程 is None else 进程
        线程 = getattr(self, "_读线程", None) if 读线程 is None else 读线程
        if 进程 is None:
            if 清引用:
                self._读线程 = None
            return
        剩余线程 = 工坊运行.收尾进程(进程, 线程)
        if 清引用:
            self.进程 = None
            # 还没退干净的读线程要保留引用：_再捞管道 靠它判断「管道能不能
            # 直接读」。这里一律置 None 的话，_再捞管道 会以为读线程已经收工，
            # 去和仍在 read1 上的线程抢同一个流。
            self._读线程 = 剩余线程


    def _后台收尾进程(self, 进程, 读线程, 杀=True):
        """在后台线程杀进程并收尾，绝不阻塞 GUI 线程。"""
        def 工作():
            try:
                if 杀:
                    工坊运行.杀进程树(进程)
            except 可恢复异常 as e:  # noqa: BLE001 - 收尾失败要留诊断，但不能崩线程
                记错误("停止运行进程", e)
            try:
                工坊运行.收尾进程(进程, 读线程)
            except 可恢复异常 as e:  # noqa: BLE001
                记错误("进程收尾", e)
            finally:
                with self._清理锁:
                    try:
                        self._清理线程们.remove(当前)
                    except ValueError:
                        pass

        当前 = threading.Thread(target=工作, name="运行收尾", daemon=True)
        with self._清理锁:
            self._清理线程们.append(当前)
        当前.start()
        return 当前


    def _等后台收尾(self, 超时=2.5):
        """退出/重跑前短暂等待后台收尾线程（通常几十毫秒就结束）。"""
        with self._清理锁:
            线程们 = list(self._清理线程们)
        if not 线程们:
            return
        截止 = time.monotonic() + max(0.0, float(超时))
        for 线 in 线程们:
            剩余 = 截止 - time.monotonic()
            if 剩余 <= 0:
                break
            try:
                线.join(timeout=剩余)
            except RuntimeError:
                pass


    def 停止(self, 静默=False):
        """停止当前运行的子进程。

        杀进程树（Windows 的 taskkill /T 最坏要等超时）与 join/wait 全部
        丢到后台线程；GUI 线程立即清空引用并恢复界面状态，不卡界面。
        """
        进程 = self.进程
        线程 = getattr(self, "_读线程", None)
        if 进程 is None:
            if not 静默:
                self.状态("当前没有在运行的程序")
            return
        self.进程 = None
        self._读线程 = None
        if self._轮询:
            self._轮询.stop()
        self._后台收尾进程(进程, 线程, 杀=True)
        if not 静默:
            self._写控制台("\n[已停止]\n", 记入本轮=False)
            self.运行状态.setText("就绪")
            self._刷新运行状态样式("就绪")
            self.竖条.设状态点("空闲")
            self.状态("已停止")


    def _记控制台历史(self, 文):
        """记一条输入历史。空行不记，连续重复的不记。"""
        文 = (文 or "").strip()
        if not 文:
            return
        if self._控制台历史 and self._控制台历史[-1] == 文:
            return          # 连续重复：命令历史的老规矩，不记第二次
        self._控制台历史.append(文)
        # 上限：只留最近 200 条，防止长会话吃内存
        if len(self._控制台历史) > 200:
            del self._控制台历史[:-200]
        self._历史位置 = -1


    def 历史上一条(self):
        """↑：翻到更早的一条。返回要显示在输入框里的文本。"""
        if not self._控制台历史:
            return self.输入框.text()
        if self._历史位置 < 0:
            # 第一次往上翻：先把当前没发出去的草稿存起来
            self._历史草稿 = self.输入框.text()
            self._历史位置 = len(self._控制台历史) - 1
        elif self._历史位置 > 0:
            self._历史位置 -= 1
        # 已经到最老的，停在原地
        文 = self._控制台历史[self._历史位置]
        self.输入框.setText(文)
        # 光标放末尾，方便接着改（QLineEdit 位置按 UTF-16 单元计）
        self.输入框.setCursorPosition(编辑器._UTF16宽(文))
        return 文


    def 历史下一条(self):
        """↓：翻到更近的一条；翻过最新一条就回到草稿。"""
        if not self._控制台历史 or self._历史位置 < 0:
            return self.输入框.text()
        self._历史位置 += 1
        if self._历史位置 >= len(self._控制台历史):
            # 翻过最新 → 回到开始翻之前的那行草稿
            self._历史位置 = -1
            文 = self._历史草稿
        else:
            文 = self._控制台历史[self._历史位置]
        self.输入框.setText(文)
        self.输入框.setCursorPosition(编辑器._UTF16宽(文))
        return 文


    def 补全候选(self, 前缀=None):
        """Tab 补全的候选集（去重、排序）。

        来源三项（用户指定）：
        1. **关键词**（`核` 关键字 + 函数名 + 方法名…）
        2. **模块表 键**（`核正则库` / `正则库` …）
        3. **当前文件顶层名**（编辑器里这篇的顶层定义）

        `前缀` 为 None 时取输入框里「光标前那一段」。
        """
        if 前缀 is None:
            前缀 = self._当前词()
        池 = set()
        # ① 关键词 / 函数 / 方法 / 模块成员
        for 表名 in ("关键词表", "函数表", "方法表", "参数表",
                     "异常表", "库成员表"):
            表 = self._控制台补全表(表名)
            池 |= set(表.keys())
        # ② 模块表（标准库中文名）
        池 |= set(self._控制台补全表("模块表").keys())
        # ③ 当前文件顶层名
        #
        # 编辑器没有现成的「列出顶层名」接口，这里用它已读到的文本
        # 喂给 `静态检查.收集定义` —— 那张表本来就在算「哪些名字被定义过」，
        # 只是不区分层级。对补全来说够用（多几个局部名不影响，
        # 反正还要按前缀过滤）。
        try:
            # `self.当前` 是当前文档编辑器；没有文档时是 None。
            # 编辑器有 `取文本()`；空文档页只是个 QWidget，没有它 ——
            # 所以先用 hasattr 挡一下，而不是靠 try 兜
            # （那样会把真 bug 也一起吞掉）。
            if self.当前 is not None and hasattr(self.当前, "取文本"):
                取符号 = getattr(self.当前, "符号名们", None)
                if 取符号 is not None:
                    池 |= set(取符号())
                else:
                    定义 = _取静态检查().收集定义(self.当前.取文本())
                    池 |= set(定义.keys())
        except 可恢复异常 as e:  # noqa: BLE001 - 编辑器内部出错不该拖垮补全
            记错误("控制台补全", e)
        if 前缀:
            池 = {x for x in 池 if x.startswith(前缀) and x != 前缀}
        return sorted(池)


    def _控制台补全表(self, 表名):
        """安全地取 核 里的某张表。拿不到返回空字典。"""
        try:
            return getattr(核, 表名, {}) or {}
        except 可恢复异常 as e:  # noqa: BLE001
            记错误("控制台补全词表", e)
            return {}


    def _当前词(self):
        """输入框里光标前的那一段（补全的前缀）。

        只补**最后一个词** —— 用户可能已经敲了 `核导入 核`，
        补全该针对 `核` 而不是整行。
        """
        文 = self.输入框.text()
        位 = 编辑器._码点列(文, self.输入框.cursorPosition())
        前 = 文[:位]
        # 往前找到不属于标识符的字符为止
        i = len(前)
        while i > 0 and (前[i - 1].isalnum() or 前[i - 1] == "_"
                         or 前[i - 1].isidentifier()):
            i -= 1
        return 前[i:]


    def 补全(self):
        """Tab：补全当前词。

        唯一候选 → 直接补上；多候选 → 列出全部，**输入框内容不动**。
        返回 (候选列表, 是否已补上)。
        """
        前缀 = self._当前词()
        # 空行按 Tab 不列候选：池子里有四百多个名字，列出来既刷屏
        # 又看不出该选哪个。提示一句「先打字」比列 40 个更有用。
        if not 前缀:
            self._写控制台("先在输入框里写几个字，再按 Tab 补全\n", 记入本轮=False)
            return [], False
        候选 = self.补全候选(前缀)
        if not 候选:
            return [], False
        if len(候选) == 1:
            文 = self.输入框.text()
            位 = 编辑器._码点列(文, self.输入框.cursorPosition())
            前缀起点 = 位 - len(前缀)
            新 = 文[:前缀起点] + 候选[0] + 文[位:]
            self.输入框.setText(新)
            # QLineEdit.setCursorPosition 也按 UTF-16 代码单元计
            新光标 = 前缀起点 + len(候选[0])
            self.输入框.setCursorPosition(编辑器._UTF16宽(新[:新光标]))
            return 候选, True
        # 多候选：列出来，输入框不动（用户接着看/接着敲）
        return 候选, False


    def _控制台按键(self, 对象, 事件):
        """输入框上的 ↑ / ↓ / Tab：历史与补全。

        以前这里是一个**独立的 eventFilter**，但同一个类里后面又定义了
        一个（无边框窗口拖边缩放那个），Python 只保留最后一个 ——
        于是这段历史/补全的拦截从来没生效过（↑ 不动、Tab 切焦点）。
        现在由唯一的 eventFilter 转调，不要再写成同名方法。
        """
        if 对象 is getattr(self, "输入框", None) and 事件.type() == QEvent.KeyPress:
            键 = 事件.key()
            if 键 == Qt.Key_Up:
                self.历史上一条()
                return True
            if 键 == Qt.Key_Down:
                self.历史下一条()
                return True
            if 键 == Qt.Key_Tab:
                候选, 已补 = self.补全()
                if 候选 and not 已补:
                    self._写控制台("候选：" + "  ".join(候选[:40]) + "\n", 记入本轮=False)
                return True       # Tab 不再切焦点
        return False


    def 发送输入(self):
        文 = self.输入框.text()
        if self.进程 is None or self.进程.poll() is not None:
            # 先别清输入框：程序刚结束、这句没发出去时，用户还想把这行
            # 复制出来重跑；Tk 旧版也是只在发送成功后才清空。
            self._写控制台("（程序已结束，这句没发出去）\n", 记入本轮=False)
            return
        try:
            self.进程.stdin.write((文 + "\n").encode("utf-8"))
            self.进程.stdin.flush()
            # 回显也要走 _写控制台：程序刚打印的提示语（多半不带换行）
            # 后面就该紧接着用户输入，appendPlainText 会把它挤到下一行。
            self._写控制台(文 + "\n", 记入本轮=False)
            self.输入框.clear()
            # 记历史（发送**成功**才记 —— 发失败的那句用户还要重发）。
            self._记控制台历史(文)
        except (OSError, ValueError) as e:
            # 写失败也保留输入框内容，别让用户刚敲的一整行凭空消失。
            self._写控制台("发送失败：%s\n" % e, 记入本轮=False)


    def _写控制台(self, 文本, 记入本轮=True):
        """把文本原样接进运行窗口，**保留它自己的换行结构**。

        以前统一用 appendPlainText(文本.rstrip("\\n"))：QPlainTextEdit 的
        appendPlainText 每次都新起一段，于是程序里不带 \\n 的输出
        （input 的提示语、核尾="" 的打印、进度提示）都被硬生生截成两行 ——
        实测 `请输入：` 和随后回显的 `小明` 明明该在同一行，却分成了两行。
        改法：直接 insertPlainText，光标先移到文末；要不要换行由文本自己决定。

        `记入本轮=False` 用于界面自己的提示（命令回显、F9 检查结果、输入
        回显、状态标记）：它们进控制台，但不属于子进程输出，不能混进
        `_本轮输出` 让 `_定位报错` 把行号标到错误的来源上。进程输出
        （`_吸输出`）保持默认 True。
        """
        if not 文本:
            return
        # 本轮输出缓冲（报错定位用）：最多留 50 万字，别让死循环打印把内存吃光。
        # 超长时丢**最旧**的块、保尾部：报错回溯总在输出的最后，留前 50 万字
        # 会让话痨程序运行到最后才出错时永远解析不到报错位置。
        缓 = getattr(self, "_本轮输出", None)
        if 记入本轮 and 缓 is not None:
            缓.append(文本)
            self._本轮输出字 = getattr(self, "_本轮输出字", 0) + len(文本)
            限 = 500000
            while self._本轮输出字 > 限 and 缓:
                多 = self._本轮输出字 - 限
                头 = 缓[0]
                if len(头) <= 多:
                    self._本轮输出字 -= len(缓.pop(0))
                else:
                    缓[0] = 头[多:]
                    self._本轮输出字 -= 多
        # 先记下「用户原来是不是停在底部附近」，再插入。
        #
        # 以前无条件 setValue(条.maximum())：用户把日志往上翻着看，
        # 每来一行输出就被拽回底部，根本没法读（实测 201/201 次都被拉回）。
        # 只有本来就贴着底部时才跟随；已经翻上去的，保持用户的位置。
        条 = self.控制台.verticalScrollBar()
        if 条 is not None:
            贴底 = 条.value() >= 条.maximum() - 4
        else:
            贴底 = True
        游 = self.控制台.textCursor()
        游.movePosition(QTextCursor.End)
        self.控制台.setTextCursor(游)
        self.控制台.insertPlainText(文本)
        self._裁剪控制台文档()
        if 贴底 and 条 is not None:
            条.setValue(条.maximum())


    def _裁剪控制台文档(self):
        """可见控制台文档有上限：超出最大行数/字符数时裁掉最旧部分。"""
        try:
            文档 = self.控制台.document()
            总字 = 文档.characterCount()
            总块 = 文档.blockCount()
            if 总块 <= 工坊运行.可见最大行 and 总字 <= 工坊运行.可见最大字符:
                return
            剪 = QTextCursor(文档)
            剪.movePosition(QTextCursor.Start)
            if 总块 > 工坊运行.可见最大行:
                目标块 = 文档.findBlockByNumber(总块 - 工坊运行.可见最大行)
                if 目标块.isValid():
                    剪.setPosition(目标块.position(), QTextCursor.KeepAnchor)
            else:
                多余 = 总字 - 工坊运行.可见最大字符
                剪.setPosition(max(0, min(多余, 总字 - 1)), QTextCursor.KeepAnchor)
            剪.removeSelectedText()
        except (AttributeError, RuntimeError):
            pass


    def 清空控制台(self):
        self.控制台.clear()
        # 报错定位用的本轮输出缓冲也要跟着清掉：用户点「清空」后再出错，
        # 解析器不该还从已经不在界面上的旧输出里翻出过期的假报错。
        缓 = getattr(self, "_本轮输出", None)
        if isinstance(缓, list):
            缓.clear()
            self._本轮输出字 = 0


    def _吸输出(self, 全部=False):
        """把读线程送来的输出写进控制台。

        默认一次最多消费一批（块数/字符数双阈值），剩余留到下一轮事件循环，
        避免程序狂刷输出时 GUI 被同步写几千块卡死；进程收尾时传 全部=True
        一次排空，保证「程序结束」标记不会抢在最后一行输出前面。
        """
        已处理 = 0
        已写 = 0
        while True:
            try:
                文本 = self._输出.get_nowait()
            except queue.Empty:
                return
            self._写控制台(文本)
            已处理 += 1
            已写 += len(文本)
            if not 全部 and (已处理 >= 工坊运行.每批最多块
                             or 已写 >= 工坊运行.每批最多字符):
                break
        if not self._输出.empty():
            QTimer.singleShot(0, self._吸输出)


    def _取检查池(self):
        if self._检查池 is None:
            import 后台任务
            # 最多两路并发：最新的 F9 可以马上开跑，旧任务被取消标记顶掉；
            # 再多请求在队列里会因取消事件在 run() 入口直接退出。
            self._检查池 = 后台任务.后台池(self, 最大线程=2)
        return self._检查池


    def 检查语法(self):
        # 语法检查编译的是编辑区里的当前文本（见下面 编译源码 的入参），
        # 根本不需要文件已保存 —— 原来那句「先保存文件再检查语法」是多余的限
        # 制，用户在未命名标签里按 F9 会被挡住。只有在需要路径做错误前缀时
        # 才用一个占位名。
        if self.当前 is None:
            self.状态("没有打开的文档")
            return
        # 先清掉上一次的错误行高亮：本轮若检查通过、报错位置解析不出来，
        # 或检查器自己出错，都不该继续挂着一条过期的红线。
        self.当前.清除错误行()
        self._启动语法检查()


    def _启动语法检查(self):
        if not _还活着(self):
            return
        文档 = self.当前
        if 文档 is None:
            return
        路径 = 文档.文件路径 or os.path.join(self.项目目录, "未命名%s" % self.内核.扩展名)
        # 未定义清单写到**这个源文件所在的目录** —— 和 运行() 里内核自己
        # 写清单的位置保持同一个口径（见 核.默认报告路径）。
        写在哪里 = (
            os.path.dirname(os.path.abspath(文档.文件路径))
            if 文档.文件路径
            else (self.项目目录 or "")
        )
        有处可写 = os.path.isdir(写在哪里)
        报告 = self.内核.取报告(
            self.内核.默认报告路径(路径) if 有处可写 else None
        )
        文本 = 文档.取文本()
        编译 = self.内核.编译源码
        # 新请求立即顶掉旧请求：旧任务只靠代次校验与取消标记丢弃，
        # 不再排队等旧检查跑完才重查（大文件时用户按 F9 能马上看到新一轮）。
        旧取消 = getattr(self, "_检查取消", None)
        if 旧取消 is not None:
            旧取消.set()
        取消 = threading.Event()
        self._检查取消 = 取消
        self._检查代 = getattr(self, "_检查代", 0) + 1
        代 = self._检查代
        self._检查中 = True

        def 做检查():
            import io

            缓冲 = io.StringIO()
            代码 = None
            意外 = None
            try:
                代码, _ = 编译(文本, 路径, 报告, 缓冲)
            except 可恢复异常 as e:  # noqa: BLE001
                意外 = e
            finally:
                try:
                    报告.保存()
                except 可恢复异常 as e:  # noqa: BLE001
                    if 意外 is None:
                        意外 = e
            return 代码 is not None, 缓冲.getvalue(), 意外

        def 完成(结果):
            self._语法检查完成(代, 文档, 文本, 结果)

        def 失败(错误说明):
            self._语法检查完成(
                代, 文档, 文本,
                (False, "", RuntimeError(错误说明 or "后台检查任务失败")),
            )

        self._取检查池().跑(做检查, 完成, 失败, 取消=取消)
        self.状态("正在检查语法…")


    def _语法检查完成(self, 代, 文档, 文本, 结果):
        if not _还活着(self):
            return
        if 代 != getattr(self, "_检查代", 0):
            # 旧任务的信号晚到：最新请求已经开始了，绝不能覆盖它的状态。
            return
        self._检查中 = False
        if self._检查取消 is not None and self._检查取消.is_set():
            return
        if not _还活着(文档) or 文档 is not self.当前:
            self.状态("检查已取消（文档已切换）")
            return
        if 文档.取文本() != 文本:
            # 检查期间编辑区变了：旧结果不能拿来标错误行、也不能报「通过」。
            self.状态("文档已修改，请重新检查语法")
            return
        成功, 详情, 意外 = 结果
        if 意外 is not None:
            self._露出运行窗()
            self._写控制台(
                "语法检查出错（这是核工坊自己的问题，不是你代码的错）："
                "%s: %s\n" % (type(意外).__name__, 意外),
                记入本轮=False,
            )
            self.状态("语法检查内部出错：%s" % 意外)
        elif not 成功:
            self._露出运行窗()
            self._写控制台(
                (详情.rstrip("\n") if 详情 else "语法有误") + "\n",
                记入本轮=False,
            )
            self.状态("语法有误，详情见运行窗口")
            try:
                self._定位报错(详情 or "")
            except 可恢复异常 as e:  # noqa: BLE001
                记错误("语法检查定位报错", e)
        else:
            if 详情.strip():
                self._露出运行窗()
                self._写控制台(详情.rstrip("\n") + "\n", 记入本轮=False)
            self.状态("检查通过")


    def _定位报错(self, 输出文本):
        """从运行/语法检查的输出里解析报错行号，切到对应文档并标红那一行。

        语法错误带文件名直接比对；运行错误没有文件名，按本轮运行的文件
        （`_本轮运行路径`）找还开着的标签。找不到对应文档就不硬跳，
        免得把行号标到别的文件上。
        """
        try:
            import 报错定位

            位 = 报错定位.解析出错位置(输出文本)
        except 可恢复异常 as e:  # noqa: BLE001
            记错误("解析报错位置", e)
            return False
        if not 位:
            return False
        行号, 文件 = 位
        目标 = None
        if 文件:
            try:
                规范 = self._规范路径(文件)
            except 可恢复异常:  # noqa: BLE001
                规范 = None
            if 规范 is not None:
                for d in self.文档集:
                    if d.文件路径 and self._规范路径(d.文件路径) == 规范:
                        目标 = d
                        break
        else:
            运行路径 = getattr(self, "_本轮运行路径", None)
            规范 = None
            if 运行路径:
                try:
                    规范 = self._规范路径(运行路径)
                except 可恢复异常:  # noqa: BLE001
                    规范 = None
            if 规范 is not None:
                for d in self.文档集:
                    if d.文件路径 and self._规范路径(d.文件路径) == 规范:
                        目标 = d
                        break
        if 目标 is None:
            # 没见过这个报错文件（比如导入的 .xht 模块）就别拿当前文档凑数：
            # 行号对不上文件，标出来是误导。只有报错文件就是当前文档
            # （未保存的文档按 检查语法 的占位名 未命名.xht 编译）时才回退。
            if 文件:
                现 = None
                if self.当前 is not None:
                    现 = self.当前.文件路径 or os.path.join(
                        self.项目目录 or "",
                        "未命名%s" % getattr(self.内核, "扩展名", ".xht"),
                    )
                if 现 is None:
                    return False
                try:
                    if self._规范路径(文件) != self._规范路径(现):
                        return False
                except 可恢复异常:  # noqa: BLE001
                    return False
            elif getattr(self, "_本轮运行路径", None):
                # 知道本轮跑的是哪个文件，但它已经不在打开的标签里（用户中途
                # 关了标签/另存改名了）—— 不能把行号标到当前恰好打开的别的文件上。
                # 只有 _本轮运行路径 未知（None/空，直接调用或未命名兜底）才退回当前文档。
                return False
            目标 = self.当前
        if 目标 is None:
            return False
        if 目标 is not self.当前:
            self._显示文档(目标)
        try:
            if 目标.跳到行(行号):
                # 不在这里改状态栏：调用方（运行结束 / 语法有误）已经写了自己的
                # 提示，覆盖掉会让「语法有误，详情见运行窗口」这类关键信息消失。
                目标.标出错行(行号)
                return True
        except (TypeError, ValueError):
            pass
        return False
