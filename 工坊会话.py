# -*- coding: utf-8 -*-
"""核工坊主窗的会话恢复、最近打开与关机存盘逻辑（从 核工坊Qt.py 拆出）。

以组合方式使用：``会话助手`` 显式持有 ``主窗``（实现 ``会话宿主`` 协议），
不再继承主窗；主窗只保留薄转发方法以维持旧调用入口。
"""

import os
import tempfile
import time
from typing import Any, Protocol

from PySide6.QtGui import QAction
from PySide6.QtCore import QTimer

import 核
import 配置
from 异常边界 import 可恢复异常


def _还活着(对象):
    if 对象 is None:
        return False
    try:
        from shiboken6 import isValid
    except ImportError:
        return True
    try:
        return bool(isValid(对象))
    except RuntimeError:
        return False


class 会话宿主(Protocol):
    """主窗提供给 会话助手 的最小接口（显式列依赖，避免隐式混入）。"""

    文档集: Any
    配置: dict
    主题名: str
    字号: int
    制表宽: int
    显示缩进线: bool
    显示行号: bool
    自动高亮: bool
    自动补全: bool
    运行前清空: bool
    最近: list
    项目目录: str
    _持久项目目录: str
    _待恢复标签: Any
    _待恢复当前: Any
    当前: Any
    _最近菜单: Any
    状态左: Any

    def 状态(self, 文本: str) -> None: ...
    def 保存(self, 编: Any = None, 弹窗: bool = True) -> bool: ...
    def 打开(self, 路径: str, 记最近: bool = True,
           延迟: bool = False) -> Any: ...
    def 新建(self) -> Any: ...
    def _规范路径(self, 路径: str) -> Any: ...
    def _显示文档(self, 编: Any) -> None: ...
    def _加动作(self, 菜单: Any, 文本: str, 命令: Any,
             提示: Any = None, 键: Any = None) -> Any: ...
    def _写恢复文件(self, 编: Any) -> Any: ...
    def _记录恢复文件(self, 路径们: list) -> None: ...
    def 存配置(self, 强制: bool = False) -> None: ...
    def isMaximized(self) -> bool: ...
    def isFullScreen(self) -> bool: ...
    def isMinimized(self) -> bool: ...
    def normalGeometry(self) -> Any: ...
    def geometry(self) -> Any: ...


class 会话助手:
    def __init__(self, 主窗):
        self.主窗 = 主窗

    def _会话要关机(self, _管理器=None):
        """桌面要关机/注销了：把还没保存的文档尽快写盘。

        这里不弹框、不等用户 —— 会话管理器给的窗口期只有几秒，
        弹一个框必然来不及回答，反而把文件全丢掉。
        存盘失败也继续走，不能因为一个文件写不进去就卡住关机。

        **两条硬规矩**（P1-15）：

        1. 这里只做「尽快保存」，**不许永久停后台**。
           桌面是**可能取消关机**的（Windows 会问「还有程序没关，要强制关机吗」）。
           老实现存完盘直接调 收尾退出(真退出=True) → 停止(静默=True)
           + 版本查询器.停()，然后把 _正在退出 复位了事。用户点「取消」之后
           程序还在，但运行进程和版本查询器已经死了 —— 之后再点运行没反应、
           版本状态永远停在旧值，只能重启。停后台要留到真正关窗时做。
        2. **未命名文档不能静默丢**。老实现 `if not 编.文件路径: continue`
           就跳过了：用户写了一屏没保存的新文件，关个机什么都没了。
           现在先落一份恢复文件到临时目录，并在状态栏/日志里给出路径。

        真正退出（窗口销毁）时 closeEvent → 收尾退出 才会停那些东西。
        """
        self.主窗._正在退出 = True
        恢复了 = []
        try:
            for 编 in list(self.主窗.文档集):
                if not _还活着(编) or not 编.已改:
                    continue
                if 编.文件路径:
                    try:
                        成功 = self.主窗.保存(编, 弹窗=False)
                    except 可恢复异常:  # noqa: BLE001
                        成功 = False
                    if not 成功:
                        # 关机保存失败（只读、盘满、路径失效）不能当作已保存继续
                        # 往下走：写一份恢复副本，至少让用户下次还能找回内容。
                        恢复 = self.主窗._写恢复文件(编)
                        if 恢复:
                            恢复了.append(恢复)
                    continue
                # 未命名：写一份恢复文件，别让它跟关机一起消失
                恢复 = self.主窗._写恢复文件(编)
                if 恢复:
                    恢复了.append(恢复)
            # 这里**只写配置**，不碰运行进程与版本查询器（见规矩 1）。
            self.主窗.存配置(强制=True)
            if 恢复了:
                self.主窗._记录恢复文件(恢复了)
        finally:
            # 必须复位。
            #
            # `_正在退出` 的作用是「已经问过一轮了，closeEvent 直接放行」——
            # 它只在真正关窗那一瞬间成立。而 commitDataRequest 发出来时
            # 桌面**还可能取消关机**（Windows 会问用户「还有程序没关，要强制
            # 关机吗」）。一旦用户选了取消，程序继续用，但这个标志留着 True：
            # 之后再编辑、再关窗时 closeEvent 看到它就直接 accept，
            # **关机存盘之后的新改动被静默丢弃**（实测：关机后残留 True，
            # 再关窗弹框次数 0）。
            # 所以存完盘就把标志放下来，让窗口回到「正常可关闭」状态。
            self.主窗._正在退出 = False

    def _写恢复文件(self, 编):
        """把文档当前内容写到临时目录，返回路径；失败返回 None。"""
        try:
            目录 = os.path.join(tempfile.gettempdir(), "核工坊-恢复")
            os.makedirs(目录, exist_ok=True)
            时刻 = time.strftime("%Y%m%d-%H%M%S")
            标记 = getattr(编, "未命名标题", "") or ""
            if not 标记 and getattr(编, "文件路径", ""):
                标记 = os.path.splitext(os.path.basename(编.文件路径))[0]
            标记 = 标记 or "未命名"
            # Windows 单段文件名上限 255；恢复前缀已经占掉约 30 个字符，
            # 长文件名再原样拼进去会写不出去，反而丢掉恢复副本。
            标记 = 标记[:80]
            名 = "恢复_%s_%s.xht" % (时刻, 标记)
            # 标题里可能有空格/序号/控制字符；控制字符在 Windows 上
            # 会让 open 直接失败，恢复副本就悄悄丢了。先逐字替换，
            # 再清掉尾部空格和点（Windows 同样不允许）。
            名 = "".join(
                "_" if ord(字) < 32 else 字 for 字 in 名
            )
            for 字 in '<>:"/\\|?*':
                名 = 名.replace(字, "_")
            名 = 名.rstrip(" .")
            if not 名:
                名 = "恢复_%s_未命名.xht" % 时刻
            路径 = os.path.join(目录, 名)
            # 同一秒里恢复多份同名文档时不能互相覆盖
            序 = 2
            基名, 后缀 = os.path.splitext(路径)
            while os.path.lexists(路径):
                路径 = "%s_%d%s" % (基名, 序, 后缀)
                序 += 1
            # 恢复文件本身也要原子写：写到一半断电/崩溃留下半截文件，
            # 下次用户按这个路径找回内容时反而更糟。走内核的原子写，
            # 编码固定 UTF-8、行尾固定 LF（恢复副本不是用户原文件）。
            好, _实, _换, _错 = 核.写源码文件(路径, 编.取文本(), "utf-8", "\n")
            return 路径 if 好 else None
        except (OSError, RuntimeError):
            return None

    def _记录恢复文件(self, 路径们):
        """把恢复文件的路径写进日志并在状态栏提示（不能只留在内存里）。"""
        行 = "关机时未能保存的文档已另存到：\n" + "\n".join(路径们) + "\n"
        try:
            日志 = os.path.join(tempfile.gettempdir(), "核工坊-恢复", "恢复说明.txt")
            with open(日志, "a", encoding="utf-8") as f:
                f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + 行)
        except OSError:
            pass
        try:
            self.主窗.状态("关机：%d 个未能保存的文档已存到 %s" % (
                len(路径们), os.path.dirname(路径们[0])))
        except (AttributeError, RuntimeError):
            pass

    def _标记退出中(self):
        self.主窗._收到退出信号 = True

    def _恢复标签页(self):
        """按配置里的「上次标签」恢复文件标签；没有就开一页空白未命名。

        只恢复有路径的文件（未命名的草稿不落盘，无从恢复），文件已被
        删掉/改名/打不开的跳过；最后停在「上次当前标签」那个文件上。
        """
        路径们 = getattr(self.主窗, "_待恢复标签", None)
        if not isinstance(路径们, list):
            路径们 = []
        已开 = []
        for 路径 in 路径们[:20]:
            if not isinstance(路径, str) or not 路径.strip():
                continue
            try:
                if not os.path.isfile(路径):
                    continue
                # 启动恢复不是用户主动打开：不能把上次会话的标签按打开顺序
                # 重新塞进「最近打开」，否则 20 个恢复标签会把原有最近记录
                # 全部挤掉。
                编 = self.主窗.打开(路径, 记最近=False, 延迟=True)
            except 可恢复异常:  # noqa: BLE001
                continue
            if 编 is not None:
                已开.append(编)
        if not 已开:
            self.主窗.新建()
            self.主窗._会话已恢复 = True
            return
        上次当前 = getattr(self.主窗, "_待恢复当前", "")
        选中 = 已开[-1]
        if isinstance(上次当前, str) and 上次当前.strip():
            try:
                规范 = self.主窗._规范路径(上次当前)
            except 可恢复异常:  # noqa: BLE001
                规范 = None
            if 规范 is not None:
                for 编 in 已开:
                    if 编.文件路径 and self.主窗._规范路径(编.文件路径) == 规范:
                        选中 = 编
                        break
        # 只在全部占位建完后显示一次：_显示文档 只给当前标签排延迟读取，
        # 其余标签保持空壳，切过去时再读盘，启动不再同步读 20 个大文件。
        self.主窗._显示文档(选中)
        self.主窗._会话已恢复 = True

    def 存配置(self, 强制=False):
        """把界面状态写盘，下次启动还原。

        **设置窗口预览期间不写盘**（P1-6）。
        设字号 / 设制表宽 / 设行号 / 设缩进线 / 设自动高亮 每个都会调到这里，
        而它们正是设置窗口里每动一下就调的预览入口：拖动字号滑条一次
        就写一次盘。等用户按「取消」，磁盘上早已是一串预览过的值 ——
        程序崩一次、或者还原逻辑漏了某一项，设置就被永久改掉了。
        现在预览只改内存，落盘统一在 应用 / 确定 / 取消 里做（那时它们
        会先把 _设置预览中 复位）。
        """
        if getattr(self.主窗, "_设置预览中", False) and not 强制:
            return
        # 最大化/全屏/最小化时，geometry() 是「被系统改过」的尺寸和位置：
        # 直接存下去，下次启动会得到一个几乎铺满屏幕、却**没有最大化**的
        # 普通窗口（位置还可能带负坐标）。normalGeometry() 才是「还原后」
        # 的那一档，和资源管理器/浏览器记忆窗口的习惯一致。
        if self.主窗.isMaximized() or self.主窗.isFullScreen() or self.主窗.isMinimized():
            几 = self.主窗.normalGeometry()
        else:
            几 = self.主窗.geometry()
        # 上次会话恢复完成前不写「上次标签」：启动途中 装载项目树() 也会
        # 调 存配置()，那时文档集还是空的，写了会把用户上次的标签记录冲掉。
        if getattr(self.主窗, "_会话已恢复", False):
            当前 = getattr(self.主窗, "当前", None)
            当前路径 = (
                当前.文件路径 if 当前 is not None and getattr(当前, "文件路径", None) else ""
            )
            路径们 = [
                d.文件路径 for d in self.主窗.文档集 if getattr(d, "文件路径", None)
            ][:20]
            # 超过 20 个标签时当前标签可能落在截断范围外，恢复后就会跳到别人身上；
            # 把它补进列表（替换最后一项），保证「上次当前标签」一定可恢复。
            if 当前路径 and 当前路径 not in 路径们:
                if len(路径们) >= 20:
                    路径们[-1] = 当前路径
                else:
                    路径们.append(当前路径)
            self.主窗.配置["上次标签"] = 路径们
            self.主窗.配置["上次当前标签"] = 当前路径
        self.主窗.配置.update({
            "主题": self.主窗.主题名,
            "字号": self.主窗.字号,
            "制表宽": self.主窗.制表宽,
            "缩进线": self.主窗.显示缩进线,
            "行号": self.主窗.显示行号,
            "自动高亮": self.主窗.自动高亮,
            "自动补全": self.主窗.自动补全,
            "运行前清空": self.主窗.运行前清空,
            "最近": self.主窗.最近[:12],
            # **写持久值，不写会话值**（P1-14）。
            # 拖一个文件夹进来只是想看看，self.主窗.项目目录 变成了它，
            # 但「下次启动打开哪个项目」不该因此改变。以前这里写
            # self.主窗.项目目录，于是下一次 存配置（退出、改字号、应用设置）
            # 就把临时拖进来的目录永久写死了 —— 用户完全没被告知。
            "项目目录": getattr(self.主窗, "_持久项目目录", self.主窗.项目目录),
            "窗口尺寸": "%dx%d" % (几.width(), 几.height()),
            "窗口位置": "%d,%d" % (几.x(), 几.y()),
            # 上次退出时是不是最大化 —— 只记布尔值，尺寸仍按还原状态存。
            # 不记的话，最大化退出 → 下次得到一个「几乎全屏的普通窗口」，
            # 用户还得再点一次最大化。
            #
            # 窗口还没 show 时（初始化里的 装载项目树 会调到这里）不能
            # 拿 isMaximized() 当答案：它一定是 False，会把刚读进来的
            # True 直接覆盖掉，启动末尾那句 showMaximized() 永远读不到。
            # 没显示就沿用配置里已有的值，显示之后再以真实状态为准。
            # 注意不能用 isVisible() 判断：退出流程会先 accept() 把窗口
            # 藏起来再问保存，那时 isVisible() 也是 False，但窗口其实
            # 已经显示过、当前最大化状态必须照实记。所以用「显示过一次」
            # 这个一次性标志区分「还没启动」和「已经藏起来」。
            "窗口最大化": (
                bool(self.主窗.isMaximized())
                if getattr(self.主窗, "_已显示过", False)
                else bool(self.主窗.配置.get("窗口最大化"))
            ),
        })
        配置.存配置(self.主窗.配置)

    def _填最近菜单(self, 说失效=True, 清理=True):
        """按 self.主窗.最近 重填「最近打开」菜单（失效路径按需摘掉）。

        点菜单项会走 打开() → 加最近()。若在信号处理当中立刻
        clear() 掉这个 QAction，等于把正在发信号的 C++ 对象当场删掉；
        所以 加最近() 用 QTimer.singleShot(0, …) 延后到这里执行。

        `清理=False` 用于会话中途刷新：只在**显示**时滤掉失效路径，
        不动 self.主窗.最近 —— 否则用户只是打开一个文件，就会把配置里
        别的失效项一起删掉（下次启动才清理，口径与以前一致）。
        """
        菜单 = getattr(self.主窗, "_最近菜单", None)
        if 菜单 is None:
            return
        try:
            菜单.clear()
        except RuntimeError:
            # 菜单已经被 deleteLater 回收（弹主菜单 退出后）。
            # 下次 _建主菜单 会按 self.主窗.最近 重建，这里直接作废指针。
            self.主窗._最近菜单 = None
            return
        存活 = [p for p in self.主窗.最近 if isinstance(p, str) and os.path.isfile(p)]
        失效数 = len(self.主窗.最近) - len(存活)
        if 清理:
            self.主窗.最近 = 存活
        for 路径 in 存活[:10]:
            菜单.addAction(
                self.主窗._加动作(菜单, os.path.basename(路径),
                             lambda p=路径: self.主窗.打开(p), 路径)
            )
        if 失效数:
            菜单.addSeparator()
            清 = QAction(
                ("清理失效项（%d 条）" % 失效数) if 清理
                else ("另有 %d 条失效路径未显示" % 失效数),
                菜单,
            )
            清.setEnabled(False)
            菜单.addAction(清)
            if 说失效 and hasattr(self.主窗, "状态左"):
                self.主窗.状态("已从「最近打开」里清理 %d 条失效路径" % 失效数)
        if not 菜单.actions():
            空 = QAction("（空）", 菜单)
            空.setEnabled(False)
            菜单.addAction(空)

    def 加最近(self, 路径):
        路径 = os.path.abspath(路径)
        self.主窗.最近 = [p for p in self.主窗.最近 if os.path.normcase(p) != os.path.normcase(路径)]
        self.主窗.最近.insert(0, 路径)
        self.主窗.最近 = self.主窗.最近[:12]
        # 菜单在本次会话里也要跟着变：以前只改 self.主窗.最近，用户打开
        # 三个文件后去看「最近打开」，还是启动时那一份（P3-?）。
        # 延后一拍，避免正在响应菜单项时把它自己删掉。
        QTimer.singleShot(
            0, lambda: self.主窗._填最近菜单(说失效=False, 清理=False))

