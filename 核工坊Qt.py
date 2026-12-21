# -*- coding: utf-8 -*-
"""核工坊 Qt 版主窗口 —— 严格模仿 PyCharm 新 UI。

布局（自上而下、自左而右）：
    顶部单行：图标 | ☰ 菜单 | 项目名 | 版本控制 | …… | ▶ 运行 | ⚙ | 搜索 | 窗口按钮
    主体：左侧竖条(项目/结构/运行/设置) | 项目树 | 编辑器 | 右侧对照表
    底部：运行窗口（含输入行）
    状态栏：项目 | 提示 | 行/列 | 编码 | 缩进

内核（转译/执行）全部复用 核.py，一行不改。
"""

import os
import queue
import sys
import threading

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication, QFileDialog, QMainWindow, QMenu, QMessageBox,
)

import 主题
import 配置
import 错误记录
import 工坊运行
import 工坊外部库
import 工坊菜单
import 工坊关闭
import 界面核心
from 编辑器 import 编辑器

记错误 = 错误记录.记录

这里 = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, 这里)

import 核  # noqa: E402

#: 公共小工具与静态检查惰性导入统一在 工坊公共.py，主窗保留旧名字。
import 工坊公共  # noqa: E402

_取静态检查 = 工坊公共.取静态检查


from 版本查询 import 版本查询器  # noqa: E402 - 旧名字兼容调用方


_还活着 = 工坊公共.还活着


def _判定保存答复(答):
    """把 QMessageBox 的各种返回统一成三条明确的路：save / discard / cancel。

    **这里是数据丢失级 bug 的根治点**：用户点标题栏的 X 或按 Esc 关掉
    「要保存吗」对话框时，QMessageBox 返回的是 `NoButton`（值是 0），
    不是 `Cancel`。老代码写的是 `if 答 == QMessageBox.Cancel: return False`
    －－ 0 不等于 Cancel，于是「关掉对话框」被当成「继续」，
    未保存的改动**无声无息丢掉**。多文档时还会把当前这份当「不保存」
    继续去问下一个。

    所以判定一律走白名单：只认 Save/Discard（以及等价的 Yes/No），
    其余（含 NoButton、以及将来新增的任何返回值）一律按取消处理。
    """
    if 答 in (QMessageBox.Save, QMessageBox.Yes):
        return "save"
    if 答 in (QMessageBox.Discard, QMessageBox.No):
        return "discard"
    return "cancel"


def _问保存三选(父, 标题, 文本, 默认=QMessageBox.Save):
    """模态地问「保存 / 不保存 / 取消」，返回 save / discard / cancel。

    与 `QMessageBox.question` 的区别：
      · 按钮文字是中文（保存 / 不保存 / 取消）；
      · **显式 setEscapeButton(Cancel)**：按 Esc 一定落到「取消」，
        而不是靠平台默认（有的平台默认是 No，等于悄悄放弃改动）；
      · 返回的是三选之一的语义值，不再让调用方去比标准按钮枚举。
    """
    框 = QMessageBox(父)
    框.setWindowTitle(标题)
    框.setText(文本)
    框.setIcon(QMessageBox.Question)
    框.setStandardButtons(QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
    框.setDefaultButton(默认)
    框.setEscapeButton(QMessageBox.Cancel)
    框.button(QMessageBox.Save).setText("保存")
    框.button(QMessageBox.Discard).setText("不保存")
    框.button(QMessageBox.Cancel).setText("取消")
    return _判定保存答复(框.exec())


# 顶行、左竖条、图标绘制等纯 UI 部件已独立到 工坊Qt部件.py；
# 因为测试和旧调用方会从 `核工坊Qt.顶行` 这类路径取类，这里保留同名导入。
from 工坊Qt部件 import (
    _按拼音排, _默认项目目录, 安装控件样式, 省略标签,
    图标路径, 可打开后缀, 顶行, 缩放品牌图, 画图标, 左竖条,
)
import 工坊Qt部件  # noqa: E402
from 工坊会话 import 会话助手  # noqa: E402
from 工坊项目树 import 项目树助手  # noqa: E402

# 这四个类只在部件模块内部使用，但旧测试/调用方会从 核工坊Qt 取；
# 用模块属性转成兼容别名，既不限制 __all__，也不会被当成死导入。
_隐藏项 = 工坊Qt部件._隐藏项
_控件样式 = 工坊Qt部件._控件样式
窗口钮 = 工坊Qt部件.窗口钮
带箭头下拉框 = 工坊Qt部件.带箭头下拉框
栏钮 = 工坊Qt部件.栏钮
_兼容导出 = (
    编辑器, _按拼音排, 安装控件样式, 省略标签, 图标路径, 可打开后缀,
    顶行, 缩放品牌图, 画图标, 左竖条,
)


class 主窗(QMainWindow):
    def __init__(self, 延迟项目树=False):
        super().__init__()
        self._初始化基础状态(延迟项目树)
        self._初始化外观()
        # 自动更新检查：仅在用户开启时启动 6 小时轮询；默认关闭，不静默替换文件。
        # 真正的定时器在 启动() 里等窗口显示后再挂，这里只登记状态。
        self._更新轮询 = None
        self._初始化启动流程()

    def _初始化基础状态(self, 延迟项目树):
        self._会话助手 = 会话助手(self)
        self._项目树助手 = 项目树助手(self)
        self.内核 = 核
        self.配置 = 配置.读配置()
        self.主题名 = self.配置.get("主题", "深色")
        self.主题 = 主题.取主题(self.主题名)
        # 配置里存的值可能来自旧版本（旧范围只到 22）或被手改过，
        # 一律夹进当前允许范围，否则会拿到 60pt 这种排不下的字号。
        self.字号 = 主题.夹字号(self.配置.get("字号", 12))
        # 配置.py 已经做过 schema 校验，这里再兜一层强制转换。
        # 不是多此一举：配置对象在运行期也会被 应用设置/设制表宽 等
        # 直接改写，代码里任何一处写进坏值，都该在用的地方挡住，
        # 而不是指望上游永远干净（P1-7 的崩溃就是从 int("abc") 来的）。
        self.制表宽 = self._安全制表宽(self.配置.get("制表宽", 4))
        self.显示缩进线 = self.配置.get("缩进线", True) is not False
        self.显示行号 = self.配置.get("行号", True) is not False
        self.自动高亮 = self.配置.get("自动高亮", True) is not False
        self.自动补全 = self.配置.get("自动补全", True) is not False
        self.运行前清空 = self.配置.get("运行前清空", True) is not False
        self.启动自检 = self.配置.get("启动自检", True) is not False
        self.自动检查更新 = self.配置.get("自动检查更新", False) is True
        self._自检结果 = None
        self._自检上下文 = None
        self._自检池 = None
        self._自检中 = False
        self._更新池 = None
        self._更新首次 = None
        self._更新中 = False
        self._最新更新 = None
        self.最近 = [x for x in self.配置.get("最近", [])
                     if isinstance(x, str)] if isinstance(
            self.配置.get("最近", []), list) else []
        self.文档集 = []
        self.当前 = None
        项目 = self.配置.get("项目目录")
        self.项目目录 = 项目 if isinstance(项目, str) and 项目.strip() else _默认项目目录()
        #: 「持久配置里的项目目录」与「本次会话正在看的项目目录」分开记（P1-14）。
        #: 拖一个文件夹进来只是想看看，不该把它永久写进配置；
        #: 以前拖放路径先把 self.配置["项目目录"] 还原、再 存配置()，
        #: 但 self.项目目录 已经被 装载项目树() 改掉了 —— 下一次
        #: 存配置()（退出、改字号、应用设置）又把会话值写回磁盘。
        self._持久项目目录 = self.项目目录
        self.进程 = None
        self._输出 = queue.Queue(maxsize=工坊运行.输出队列上限)
        self._轮询 = None
        self._读线程 = None
        # 后台收尾 worker（异步停止/退出用）：持有引用，退出时短暂等待。
        self._清理线程们 = []
        self._清理锁 = threading.Lock()
        # 程序是不是正在退出。closeEvent 里靠它判断「该不该弹模态框」——
        # 退出流程中弹模态框会把事件循环卡死。
        self._正在退出 = False
        #: 收到 aboutToQuit 信号（任何人调 QApplication.quit() 都会发）
        self._收到退出信号 = False
        self._项目可见 = True
        self._对照可见 = True
        self._运行可见 = True
        #: 启动首屏是否把项目树扫描推迟到窗口显示之后。
        #: 默认 False，测试/截图脚本仍能在构造完立即读树；
        #: `启动()` 在没有文件参数时传 True，避免大项目同步扫盘挡住首屏。
        self._项目树待装 = bool(延迟项目树)
        #: 窗口是否已经显示过一次（用于 存配置 区分「初始化未 show」
        #: 和「退出流程里先藏起来，其实已经显示过」）。
        self._已显示过 = False
        # 上次会话（开着哪些标签、停在哪个）：必须在任何 存配置() 之前读出来，
        # 否则启动时 装载项目树() 里的 存配置() 会拿空文档集把它冲掉。
        self._待恢复标签 = self.配置.get("上次标签")
        self._待恢复当前 = self.配置.get("上次当前标签")
        self._会话已恢复 = False
        # F9 语法检查：后台执行，避免大文件卡住界面；同一时间只跑一份，
        # 运行期间再按 F9 记为「待重跑」，当前结果回来后按最新文本再查一次。
        self._检查池 = None
        self._检查中 = False
        self._检查代 = 0
        self._检查取消 = None

    def _初始化外观(self):
        self.setWindowTitle("核工坊 v%s" % 核.版本)
        self._还原窗口尺寸()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window)
        self.setAcceptDrops(True)
        if os.path.exists(图标路径("核图标.ico")):
            self.setWindowIcon(QIcon(图标路径("核图标.ico")))

        # 自绘复选框指示器（P2-24）必须在建界面之前装好，
        # 否则设置窗口里的勾选框会先按 QSS 的纯色方块画一次。
        样式 = 安装控件样式()
        if 样式 is not None:
            样式.配色 = self.主题

        self._建界面()
        # 大纲刷新节流：连续输入时不必每个字符都重建整棵树
        self._大纲定时器 = QTimer(self)
        self._大纲定时器.setSingleShot(True)
        self._大纲定时器.setInterval(220)
        self._大纲定时器.timeout.connect(self._刷新大纲)
        self._绑快捷键()
        self._套样式()
        self._应用窗口外观()
        self._刷新图标()

    def _初始化启动流程(self):
        # 配置里有字段被清洗掉了 → 启动后说一句（P1-7）。
        # 悄悄回退默认最糟：用户看到字号/主题/项目目录变了，
        # 却不知道是自己手改配置改坏了，会以为软件在乱改设置。
        # 延到事件循环起来再提示，避免在建界面途中还碰状态栏。
        坏字段 = list(getattr(配置, "上次问题", []))
        if 坏字段:
            QTimer.singleShot(0, lambda: self._提示坏配置(坏字段))

        if self._项目树待装:
            QTimer.singleShot(0, self._装项目树首屏)
        else:
            self.装载项目树(self.项目目录)
        # 恢复上次打开的文件标签（只恢复磁盘上还在的文件，不恢复未保存改动）；
        # 一个都恢复不了时照旧给一页空白「未命名」，和以前行为一致。
        self._恢复标签页()
        self._刷新标题()
        # 三个面板默认都是显示状态：竖条按钮的按下态要跟它们对齐
        self._同步栏钮()
        # 顶行的版本控制按钮：启动时读一次 git 状态。
        # 查询走后台线程（版本查询器）—— 读 git 要起好几个子进程，
        # 同步跑会让窗口晚一秒多才显示出来，而且以后每次保存都要再等一次。
        self._版本查询 = 版本查询器(self)
        self._版本查询.好了.connect(self._版本状态好了)
        QTimer.singleShot(0, self.刷新版本状态)
        # 记住「程序层面要退了」：任何人调 QApplication.quit() 都会发这个信号。
        # closeEvent 里靠它判断「该不该弹模态框」——
        # 退出流程中弹模态框，事件循环已经在收尾，那个框永远等不到回答，
        # 整个程序就卡死退不出去。
        try:
            QApplication.instance().aboutToQuit.connect(self._标记退出中)
        except (AttributeError, RuntimeError):
            pass
        # 系统关机 / 注销：桌面会话管理器不会等我们弹确认框。
        # 默认行为是「拒绝 commitDataRequest」→ 桌面直接强杀进程，
        # 未保存的改动无声无息消失（这条以前只是推演，一直没实证）。
        # 正确做法是**接受请求**（让系统以为我们准备好了），
        # 然后在 isSavingSession() 为真的这段时间里赶紧把有改动的文档
        # 落盘 —— 用户没机会点任何按钮，能保住数据只有这一条路。
        try:
            应用 = QApplication.instance()
            应用.commitDataRequest.connect(self._会话要关机)
        except (AttributeError, RuntimeError):
            pass
        # 无边框窗口的边缘缩放在 MainWindow.event() 里处理，但 Qt 的鼠标事件
        # 先送到最深的子控件（编辑器/项目树/顶栏都会接住），父窗口根本收不到 ——
        # 结果只有控件之间的缝能拖大小，贴着窗口边的那些位置反而拖不动。
        # 装一个应用级事件过滤器，在任何属于本窗口的子控件上先判断是否落在
        # 窗口边缘，是就交给系统原生缩放。对话框不属于本窗口（部件.window()
        # 不是 self），不会被误伤。
        try:
            应用 = QApplication.instance()
            if 应用 is not None:
                应用.installEventFilter(self)
        except (AttributeError, RuntimeError):
            pass
    # —— 会话助手 / 项目树助手 薄转发（显式组合，不再继承 mixin）——
    def _会话要关机(self, _管理器=None):
        return self._会话助手._会话要关机(_管理器)

    def _写恢复文件(self, 编):
        return self._会话助手._写恢复文件(编)

    def _记录恢复文件(self, 路径们):
        return self._会话助手._记录恢复文件(路径们)

    def _标记退出中(self):
        return self._会话助手._标记退出中()

    def _恢复标签页(self):
        return self._会话助手._恢复标签页()

    def 存配置(self, 强制=False):
        return self._会话助手.存配置(强制)

    def _填最近菜单(self, 说失效=True, 清理=True):
        return self._会话助手._填最近菜单(说失效, 清理)

    def 加最近(self, 路径):
        return self._会话助手.加最近(路径)

    def _装项目树首屏(self):
        return self._项目树助手._装项目树首屏()

    def 装载项目树(self, 目录, 记住=True):
        return self._项目树助手.装载项目树(目录, 记住)

    def _记展开的项目目录(self):
        return self._项目树助手._记展开的项目目录()

    def _恢复展开的项目目录(self, 项, 展开目录):
        return self._项目树助手._恢复展开的项目目录(项, 展开目录)

    def _取文件图标(self):
        return self._项目树助手._取文件图标()

    def _取文件夹图标(self):
        return self._项目树助手._取文件夹图标()

    def _刷新项目树图标(self):
        return self._项目树助手._刷新项目树图标()

    def _填目录(self, 节点, 目录):
        return self._项目树助手._填目录(节点, 目录)

    def _展开树(self, 项):
        return self._项目树助手._展开树(项)

    def _双击树(self, 项, _列):
        return self._项目树助手._双击树(项, _列)

    def _树右键(self, 位置):
        return self._项目树助手._树右键(位置)



    # ================= 建界面 =================






















    # ================= 文档管理 =================

















    def 关闭文档(self, 编, 强制=False):
        if 编.已改 and not 强制:
            # 只有「保存」和「不保存」才允许继续；X / Esc → 取消。
            # 老写法 `if 答 == QMessageBox.Cancel: return False` 漏掉了
            # NoButton(0)，于是点标题栏 X 等于「不保存」，改动直接丢。
            答 = _问保存三选(
                self, "保存确认",
                "「%s」已修改，要保存吗？" % self._文件名(编),
            )
            if 答 == "cancel":
                return False
            if 答 == "save" and not self.保存(编):
                return False
        try:
            索引 = self.文档集.index(编)
        except ValueError:
            return False
        self.文档集.remove(编)
        self.标签栏.removeTab(索引)
        # 关后台标签不会走 _显示文档，少了这次重算，标签变少后还会停在中间截断
        self._调标签截断()
        编.setParent(None)
        try:
            释放 = getattr(编, "释放资源", None)
            if 释放 is not None:
                释放()
        except RuntimeError:
            pass
        编.deleteLater()
        if self.当前 is 编:
            self.当前 = None
            if self.文档集:
                self._显示文档(self.文档集[min(索引, len(self.文档集) - 1)])
            else:
                self.无文档提示.show()
                self._刷新标题()
                self.更新状态栏()
                self._刷新大纲()
        return True


    # ================= 文件操作 =================



    def _规范路径(self, 路径):
        """比较两个路径「是不是同一个文件」用的规范形式。"""
        return 界面核心.规范路径(路径)



    @staticmethod
    def _取磁盘签名(路径):
        """磁盘上这个文件的 (mtime_ns, 大小)；拿不到返回 None。

        口径统一在 `界面核心.取磁盘签名`，Tk 版也走同一处：
        只比 mtime 秒级精度不够，同一秒内被外部改写看不出来。
        """
        return 界面核心.取磁盘签名(路径)




    @staticmethod
    def _认行尾(内容):
        """这份文件原本用的是 CRLF 还是 LF。

        编辑器内部一律 LF，保存时按原行尾写回。判断口径统一在
        `界面核心.认行尾`，避免 Qt/Tk 各写一份后行为漂移。
        """
        return 界面核心.认行尾(内容)






    # ================= 项目树 =================


















    # ================= 运行 =================













    # —— 控制台历史与补全（任务 C）——
    #
    # 这两块都做成**纯方法**（不依赖事件对象），这样测试可以直接调，
    # 不必用 QTest.keyClicks 模拟按键 —— 中文输入在离屏下会崩。




















    # ================= 帮助 =================







    # ================= 视图与主题 =================










    # ================= 代码折叠 =================





    # ================= 版本控制（只读） =================



















    # ================= 菜单 =================

    @staticmethod
    def _加动作(菜单, 文本, 命令, 提示=None, 键=None):
        return 工坊菜单.加动作(菜单, 文本, 命令, 提示=提示, 键=键)


    def 弹主菜单(self, 锚):
        菜单 = self._建主菜单()
        self._最近菜单 = 菜单
        try:
            菜单.exec(锚.mapToGlobal(锚.rect().bottomLeft()))
        finally:
            # 菜单用完即弃：里面的 QAction 都以菜单为父对象，
            # 菜单一销毁，它们跟着回收，不会在主窗里越堆越多。
            # **指针也要清掉**：deleteLater 之后 self._最近菜单 就是
            # 一个已删除的 C++ 对象，之后 加最近() 再往里填会抛
            # RuntimeError（窗口看起来「保存没反应」）。
            self._最近菜单 = None
            菜单.deleteLater()

    def _建主菜单(self):
        """把主菜单建好并返回（不弹出），实现见 工坊菜单.py。"""
        return 工坊菜单.建主菜单(self)


    def _刷新菜单勾选(self):
        for 动作, 取值 in getattr(self, "_勾选回填", []):
            try:
                动作.setChecked(bool(取值()))
            except (AttributeError, RuntimeError):
                continue

    def 弹出项目菜单(self, 锚):
        菜单 = QMenu(self)
        菜单.addAction(self._加动作(菜单, "切换项目文件夹…", self.选择项目目录))
        菜单.addAction(
            self._加动作(菜单, "刷新项目树", lambda: self.装载项目树(self.项目目录))
        )
        菜单.exec(锚.mapToGlobal(锚.rect().bottomLeft()))
        菜单.deleteLater()

    def 选择项目目录(self):
        起点 = self.项目目录 if os.path.isdir(self.项目目录 or "") else os.path.expanduser("~")
        目录 = QFileDialog.getExistingDirectory(self, "选择项目文件夹", 起点)
        if 目录:
            self.装载项目树(目录)
            self.状态("项目：%s" % 目录)

    # ================= 标题与外观 =================


    def resizeEvent(self, 事件):
        super().resizeEvent(事件)
        # 标签截断方式由 标签栏 自己的 Resize 事件触发（见 eventFilter）：
        # 主窗 resizeEvent 里读到的还是旧宽度。
        self._更新状态路径可见性()




    def changeEvent(self, 事件):
        """最大化/还原时重算圆角与 DWM 圆角偏好。

        `_应用窗口外观()` 连调两次：
          · 第一次立即调 —— DWM 属性对窗口状态最敏感，必须当场改，
            否则会看到「先圆角、后跳成直角」的闪一下；
          · 第二次用 QTimer.singleShot(0) 排到事件队列末尾 ——
            此时 Qt 的窗口状态才算真正切换完，
            属性选择器（QSS 圆角）必须在这之后才能拿到正确值。
        """
        super().changeEvent(事件)
        from PySide6.QtCore import QEvent, QTimer

        if 事件.type() == QEvent.WindowStateChange:
            self._应用窗口外观()
            QTimer.singleShot(0, self._应用窗口外观)
            # 顶栏「最大化/还原」字形跟着真实窗态走：Win+↑、贴边吸附、
            # 任务栏还原这些路径不经过 顶行.切最大化，不回填就会一直画着 □。
            try:
                self.顶行.同步窗口钮()
                QTimer.singleShot(0, self.顶行.同步窗口钮)
            except (AttributeError, RuntimeError):
                pass

    # —— 无边框窗口的边缘缩放 ——

    #: 边缘判定宽度（逻辑像素）。太窄不好抓，太宽会误伤内容区。
    边缘距 = 6


    @staticmethod
    def _边缘光标(边):
        """边缘对应的缩放光标，让用户看得出来这里能拖。"""
        if 边 is None:
            return None
        左右 = bool(边 & (Qt.LeftEdge | Qt.RightEdge))
        上下 = bool(边 & (Qt.TopEdge | Qt.BottomEdge))
        if 左右 and 上下:
            # 左上/右下 用主对角线，右上/左下 用副对角线
            主对角 = bool(边 & Qt.LeftEdge) == bool(边 & Qt.TopEdge)
            return Qt.SizeFDiagCursor if 主对角 else Qt.SizeBDiagCursor
        if 左右:
            return Qt.SizeHorCursor
        return Qt.SizeVerCursor

    def showEvent(self, 事件):
        # 第一次真正显示之后，窗口尺寸/最大化状态就该以真实值为准；
        # 之后再 hide()（退出确认流程）也不能退回「沿用配置旧值」。
        self._已显示过 = True
        super().showEvent(事件)



    def _尝试开始拖边缩放(self, 部件, 事件):
        try:
            属于本窗口 = 部件.window() is self
        except (AttributeError, RuntimeError):
            属于本窗口 = False
        if not 属于本窗口 or self.isMaximized() or self.isFullScreen():
            return False
        try:
            边 = self._落在边缘(事件.globalPosition().toPoint())
        except (AttributeError, RuntimeError):
            边 = None
        if 边 is None:
            return False
        句柄 = self.windowHandle()
        return 句柄 is not None and 句柄.startSystemResize(边)

    def _更新拖边光标(self, 部件, 事件):
        try:
            属于本窗口 = 部件.window() is self
        except (AttributeError, RuntimeError):
            属于本窗口 = False
        if not 属于本窗口:
            self._恢复缩放光标()
            return
        边 = None
        if not (self.isMaximized() or self.isFullScreen()):
            try:
                边 = self._落在边缘(事件.globalPosition().toPoint())
            except (AttributeError, RuntimeError):
                边 = None
        光标 = self._边缘光标(边)
        if 光标 is not None:
            self._设缩放光标(光标)
        else:
            self._恢复缩放光标()

    def eventFilter(self, 部件, 事件):
        """唯一的应用级过滤器：控制台输入 + 无边框窗口拖边缩放。"""
        from PySide6.QtCore import QEvent

        if (部件 is getattr(self, "标签栏", None)
                and 事件.type() == QEvent.Resize):
            self._调标签截断()
            return False
        if self._控制台按键(部件, 事件):
            return True
        类型 = 事件.type()
        if 类型 == QEvent.MouseButtonPress and 事件.button() == Qt.LeftButton:
            if self._尝试开始拖边缩放(部件, 事件):
                return True
        elif 类型 == QEvent.MouseMove:
            self._更新拖边光标(部件, 事件)
        elif 类型 == QEvent.Leave:
            self._恢复缩放光标()
        return super().eventFilter(部件, 事件)


    def event(self, 事件):
        """把边缘按下交给系统做原生缩放。

        无边框窗口（FramelessWindowHint）默认既不能拖边改大小、
        也没有系统的缩放光标 —— 用户会觉得「窗口尺寸锁死了」。
        这里在边缘按下时调用 startSystemResize，交给 Windows 自己处理，
        缩放体验和普通窗口完全一致（含贴边分屏）。
        """
        from PySide6.QtCore import QEvent

        if 事件.type() == QEvent.MouseButtonPress and 事件.button() == Qt.LeftButton:
            if self.isMaximized() or self.isFullScreen():
                return super().event(事件)
            边 = self._落在边缘(事件.globalPosition().toPoint())
            if 边 is not None:
                句柄 = self.windowHandle()
                if 句柄 is not None and 句柄.startSystemResize(边):
                    return True
        return super().event(事件)

    def mouseMoveEvent(self, 事件):
        """鼠标靠近边缘时换成缩放光标。

        只有真正能拖的时候光标才会变 —— 否则用户根本不知道无边框窗口
        还能改大小（系统不会替 FramelessWindowHint 做这件事）。
        """
        if self.isMaximized() or self.isFullScreen():
            self.unsetCursor()
            super().mouseMoveEvent(事件)
            return
        边 = self._落在边缘(事件.globalPosition().toPoint())
        光标 = self._边缘光标(边)
        if 光标 is not None:
            self.setCursor(光标)
        else:
            self.unsetCursor()
        super().mouseMoveEvent(事件)

    def 退出(self):
        """顶栏 ✕ 按钮走的路径：先问要不要保存，再关窗口。

        **不要在这里自己 quit()** —— 只要调 self.close()，
        Qt 会走 closeEvent，而 closeEvent 里已经包含了
        「确认 → 收尾 → 关闭」的完整逻辑。
        以前两个都做：先弹一遍模态框问保存，再 quit()，
        而 quit() 又会触发 closeEvent 再问一遍 —— 用户会被问两次；
        更糟的是第一次用的是模态框，在退出流程里会卡死。
        现在统一只走一条路：close() → closeEvent。
        """
        self.close()

    def _关掉辅助浮窗(self):
        """关掉挂在主窗上的非模态辅助窗口。

        它们是独立的顶层窗口，主窗关闭不会连带收起；留着会让最后一个
        顶层窗口仍然可见，程序退不出去，只剩一个孤儿窗口挂在桌面上。
        """
        for 名 in ("_项目查找窗", "_查找窗", "_版本窗", "_版本历史", "_关于"):
            窗 = getattr(self, 名, None)
            if 窗 is None:
                continue
            try:
                if _还活着(窗) and 窗.isVisible():
                    窗.close()
            except RuntimeError:
                continue

    def _收尾退出(self, 真退出=True):
        """停子进程、停后台线程、写配置（顺序与兜底集中于 工坊关闭.py）。

        `真退出=False` 用于「先把窗口 accept 掉、再问要不要保存」的那一步：
        那时用户可能点「取消」把窗口拉回来继续用，所以**只写配置，
        不碰任何还活着的后台东西** —— 一旦停了就再也起不来了。
        """
        return 工坊关闭.收尾(self, 真退出=真退出)

    def closeEvent(self, 事件):
        """关窗口（Alt+F4、任务栏右键关闭、系统关机）也要先问要不要保存。

        这里以前**根本没有 closeEvent**：顶栏那个「✕」按钮走的是 退出()，
        有保存确认；但用户按 Alt+F4、点任务栏的关闭、或者系统要关机时，
        Qt 直接把窗口关掉 —— 未保存的修改无声无息全丢。
        实测：编辑器里改了内容、标了「已改」，再调 窗.close()，
        弹都不弹，窗口就没了。

        **两条硬规矩**（都是实测踩出来的）：

        1. 绝不能在这里弹**模态**对话框（QMessageBox.question 是模态的）。
           程序自己调 应用.quit() 时，Qt 会**同步**派发
           QEvent.WindowCloseRequest 给顶层窗口 —— 也就是走到这里。
           实测顺序（offscreen 下打点确认）：
               quit() 开始 → closeEvent → aboutToQuit → quit() 返回
           closeEvent 跑在 aboutToQuit **之前**，那时 closingDown() 还是
           False、aboutToQuit 也还没发 —— 没有任何标志能区分
           「用户按了 Alt+F4」和「程序自己在退」。而在退出流程里弹模态框，
           那个框永远等不到回答：程序就**卡死在那里退不出去**。
           实测：改完代码直接 QApplication.quit()，程序停在
           「要保存吗？」上不动，事件循环再也不退出。
           所以一律用**非模态**的确认框（QMessageBox.open()）。

        2. 绝不能 事件.ignore()。程序 quit() 时，closeEvent 里 ignore() 会
           **把整个退出流程卡住** —— 实测（最小复现：closeEvent 里只写
           事件.ignore()）应用.quit() 之后事件循环再也不返回。
           Qt 把 quit() 实现成「给所有顶层窗口发关闭请求」，
           任何一个窗口拒绝关闭，退出就停在那里。
           安全的做法：先 accept() 让窗口关掉，**然后**再弹非模态框；
           用户点「取消」就把窗口重新 show() 回来。
        """
        # 已经问过一轮了（_真正关窗 里置的位）→ 直接放行，别再盘问一遍。
        # 不认这个标志的话，用户点「不保存」之后 _真正关窗 的 close()
        # 会再触发一次本函数，把刚问完的文档**又弹一遍**。
        if getattr(self, "_正在退出", False):
            self._收尾退出()
            事件.accept()
            return

        # 没有未保存的改动 → 直接关，不用打扰用户
        if not any(编.已改 for 编 in self.文档集):
            self._收尾退出()
            事件.accept()
            return

        # 关之前先把窗口状态拍下来：用户随时可能点「取消」，
        # 那时要按原样还原（P3-3）。必须在 accept() 之前拍 ——
        # accept() 返回、窗口藏起来之后 isMaximized() 就不可靠了。
        self._关窗窗口状态 = (
            "fullscreen" if self.isFullScreen()
            else "maximized" if self.isMaximized()
            else "normal"
        )
        # 有未保存的改动 → 先让窗口关掉（accept），再弹非模态框问。
        # 不能 ignore()：那会把程序自己的 quit() 也卡住。
        # ⚠️ 这里**不能**调 查询器.停()：用户随时可能点「取消」把窗口拉回来，
        # 那时版本状态就再也不刷新了（实测「取消」后 查() 被 _停 挡掉，
        # 顶行版本号与保存后的刷新全部失效）。真正停线程放到 _真正关窗。
        事件.accept()
        self._收尾退出(真退出=False)
        if getattr(self, "_关窗确认中", False):
            return          # 已经在问了，别再弹第二个
        self._关窗确认中 = True
        # 一次性拍下「这一轮要问哪些文档」。
        #
        # 不能每轮都重新扫 self.文档集：点「不保存」只是放弃内存里的改动，
        # 文档本身还留着（用户可能点「取消」把窗口拉回来继续编辑），
        # 它的 已改 仍是 True —— 于是下一轮又把同一个文档问一遍，
        # 无限重弹，用户永远退不出去。实测连弹 6 次同一个框。
        # 拍成快照之后，每个文档在这一轮里只问一次，答完就出队。
        self._关窗待问 = [d for d in self.文档集 if _还活着(d) and d.已改]
        self._问要不要保存()

    def _问要不要保存(self):
        """非模态地问「要不要保存」，答完再决定关不关。

        为什么不用 QMessageBox.question：那是模态的，会开自己的事件循环。
        在 closeEvent 里调它会和外层的退出流程抢事件循环 —— 程序卡死。
        这里用 QMessageBox 实例 + open()（非模态），完事再关掉。

        用户选「取消」时把窗口重新显示出来 —— 刚才为了不卡住退出流程
        已经 accept() 让它关上了。
        """
        # 从 closeEvent 拍下的快照里取下一份要问的。
        # 快照本身每轮都在出队（见 选好了），所以同一个文档只会被问一次 ——
        # 这是「点不保存后无限重弹」的根治点。
        # 顺便判活：用户在确认框开着时关掉了某份文档，它的包装对象
        # 已经被 deleteLater 销毁，读 已改 会抛 RuntimeError。
        待处理 = [d for d in getattr(self, "_关窗待问", []) if _还活着(d)]
        self._关窗待问 = 待处理
        if not 待处理:
            self._关窗待问 = []
            self._关窗确认中 = False
            self._真正关窗()
            return

        编 = 待处理[0]
        框 = QMessageBox(self)
        框.setWindowTitle("未保存的修改")
        框.setText("「%s」还没保存，要保存吗？" % self._文件名(编))
        框.setIcon(QMessageBox.Question)
        框.setStandardButtons(QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
        框.setDefaultButton(QMessageBox.Save)
        # Esc 必须落到「取消」。不设的话，平台默认可能是「不保存」——
        # 用户按 Esc 想反悔，结果改动被丢掉。
        框.setEscapeButton(QMessageBox.Cancel)
        框.button(QMessageBox.Save).setText("保存")
        框.button(QMessageBox.Discard).setText("不保存")
        框.button(QMessageBox.Cancel).setText("取消")

        def 拉回来():
            """用户反悔了 —— 把窗口重新显示出来，**并恢复原来的窗口状态**。

            以前固定 showNormal()：关窗前窗口是最大化（甚至全屏）的，
            点「取消」之后变成一个普通大小的窗口，布局、滚动位置、
            面板宽度全都变了样 —— 用户只是不想关，不是想把窗口缩小（P3-3）。
            状态在 closeEvent 里就拍下来了（_关窗窗口状态），这里照着还原。
            """
            状态 = getattr(self, "_关窗窗口状态", "normal")
            if 状态 == "fullscreen":
                self.showFullScreen()
            elif 状态 == "maximized":
                self.showMaximized()
            else:
                self.showNormal()
            self.raise_()
            self.activateWindow()

        def 选好了(答):
            # 这个回调是**异步**的：确认框开着的期间用户完全可以继续操作主窗口 ——
            # 关掉别的标签、把这一份删掉、甚至换项目目录。
            # 实测：确认框开着时把这份文档关掉，再点「保存」，
            # 编 背后的 C++ 对象已被 deleteLater 销毁，取文本时抛出
            #   RuntimeError: libshiboken: Internal C++ object (编辑器) already deleted
            # 而且异常打断流程、_关窗确认中 卡在 True ——
            # 之后每次关窗 accept 完就直接 return，**不再弹框**，改动静默丢失。
            # 所以：入口先判活，复位一律放 finally。
            交班 = False
            框.deleteLater()
            try:
                # X / Esc 会让 finished 拿到 NoButton(0)。必须按「取消」处理：
                # 老写法只判 `答 == QMessageBox.Cancel`，0 不等于 Cancel，
                # 于是落进下面「这一份问过了」的分支 —— 窗口关掉、改动丢失。
                判定 = _判定保存答复(答)
                if 判定 == "cancel":
                    拉回来()
                    return
                if _还活着(编) and 判定 == "save" and not self.保存(编):
                    拉回来()
                    return
                # 这一份问过了（保存了 / 放弃了 / 它已经不在了）→ 出队，
                # 然后接着问剩下那些文档。
                #
                # **必须延迟到下一轮事件循环**，不能在这里直接递归调 ——
                # 这里还在那个确认框自己的事件循环里，直接再 open() 一个框
                # 会形成嵌套的模态/非模态循环，退出流程就卡在里面出不来。
                # 实测（冒烟测试）就是这样挂死的：栈上是
                #   收 → closeEvent → _问要不要保存 → 选好了 → _问要不要保存
                交班 = True
                # 已经处理过这一份了，从待问清单里摘掉 —— 不摘的话下一轮
                # 又会把它当成「还没问」的文档，点「不保存」后无限重弹。
                self._关窗待问 = [d for d in getattr(self, "_关窗待问", []) if d is not 编]
                QTimer.singleShot(0, self._问要不要保存)
            finally:
                # 没交班就说明这一轮结束了（取消 / 保存失败拉回来 / 抛异常），
                # 守卫必须松开 —— 松不开守卫会让下次关窗静默丢改动。
                # 交班那条腿的下一轮由 _问要不要保存 自己维护标志，这里别碰。
                if not 交班:
                    self._关窗确认中 = False

        框.finished.connect(选好了)
        框.open()
        self._关窗框 = 框

    def _真正关窗(self):
        """确认完了：收尾并关掉窗口。

        ⚠️ `_正在退出` 必须先置位**再** close()：close() 会同步回调
        closeEvent，而 closeEvent 看到还有「已改」的文档就会再问一轮 ——
        点「不保存」的文档内存里仍是 已改=True，于是刚问完的窗口
        又弹一次。实测：单份文档点「不保存」弹 2 次，三份文档弹 8 次。
        closeEvent 开头靠这个标志直接放行，不再重复盘问。
        """
        # 先置位再 close()：closeEvent 的 _正在退出 分支负责唯一一次
        # _收尾退出() 并 accept。以前这里先手动调一次 _收尾退出()，close()
        # 又触发 closeEvent 再调一次，会导致配置连写两遍、后台线程重复等。
        self._正在退出 = True
        self.close()

    # ================= 拖放 =================



    def _装载项目树不存配置(self, 目录):
        """装载项目树，但**不**把项目目录变成持久设置（拖放专用，P1-14）。

        旧实现是「装载之后把 配置["项目目录"] 还原回装载前的值」。
        那治不了根：装载项目树 已经把 `self.项目目录` 改成了新目录，
        而 存配置() 写盘用的是 `self.项目目录` —— 下一次存配置
        （退出、改字号、应用设置）照样把临时目录写死了。
        现在拆成两个字段：会话值 `self.项目目录`（只影响本次显示）、
        持久值 `self._持久项目目录`（只有它进配置文件）。
        """
        self.装载项目树(目录, 记住=False)


# 拆分后的职责方法以显式类属性挂回主窗：调用入口、monkeypatch 点与
# 旧测试里的 `主窗.方法名` 全部保持不变，方法体各自独立成模块便于审查。
from 工坊界面 import 界面助手  # noqa: E402
from 工坊文档 import 文档助手  # noqa: E402
from 工坊运行控制 import 运行控制助手  # noqa: E402
from 工坊窗口 import 窗口助手  # noqa: E402
from 异常边界 import 可恢复异常


def _挂载方法(目标, 来源, 名列表):
    for _名 in 名列表:
        setattr(目标, _名, 来源.__dict__[_名])


_挂载方法(主窗, 界面助手, [
    "_提示坏配置",
    "_解析窗口尺寸",
    "_夹窗口尺寸",
    "_还原窗口位置",
    "_还原窗口尺寸",
    "_建界面",
    "_取面板图标",
    "_刷新面板图标",
    "_建项目树",
    "_大纲跳到",
    "_大纲_排队刷新",
    "_刷新大纲",
    "_建编辑区",
    "_建对照表",
    "_显示宽度",
    "_补到宽",
    "_填对照表",
    "_建运行窗",
    "_建状态栏",
    "_绑快捷键",
    "_轮换标签",
])

_挂载方法(主窗, 文档助手, [
    "_合法文件名",
    "_文件名基础错误",
    "_文件名保留或字符错误",
    "_保存前确认",
    "_保存后收尾",
    "_询问重命名",
    "_改名候选名",
    "_重命名目标冲突",
    "_执行重命名",
    "_重命名后同步",
    "导出为Python",
    "_导出规范化目标",
    "_导出目标确认",
    "_导出源码并写出",
    "重命名当前",
    "在项目中查找",
    "跳到查找命中",
    "新建",
    "_未命名标题",
    "_确保文档已载入",
    "_丢弃延迟失败文档",
    "_显示文档",
    "_标签按下",
    "_标签右键",
    "_关闭其他标签",
    "_复制路径",
    "_在管理器显示",
    "_标签移动",
    "_切标签",
    "_关标签",
    "刷新标签",
    "_调标签截断",
    "_文件名",
    "关闭当前",
    "打开文件",
    "打开文件过滤器",
    "_另一个标签占了这路径",
    "_安全制表宽",
    "_问覆盖外部修改",
    "_问文件已消失",
    "_问磁盘已变",
    "_重新加载",
    "打开",
    "_查找已开标签",
    "_核对已开标签磁盘",
    "_挂延迟占位",
    "_丢弃编辑器",
    "_读新文档内容",
    "保存",
    "保存当前",
    "另存为",
    "_另存默认路径",
    "_另存校验收尾",
    "_另存目标确认",
    "_另存还原归属",
    "_另存后刷新项目树",
    "_关掉初始空白",
    "_在管理器显示路径",
])

_挂载方法(主窗, 运行控制助手, [
    "_等外部库探测",
    "_内核命令",
    "运行",
    "_读输出",
    "_检查进程",
    "_再捞管道",
    "_杀进程树",
    "_刷新运行状态样式",
    "_收尾",
    "_后台收尾进程",
    "_等后台收尾",
    "停止",
    "_记控制台历史",
    "历史上一条",
    "历史下一条",
    "补全候选",
    "_控制台补全表",
    "_当前词",
    "补全",
    "_控制台按键",
    "发送输入",
    "_写控制台",
    "_裁剪控制台文档",
    "清空控制台",
    "_吸输出",
    "_取检查池",
    "检查语法",
    "_启动语法检查",
    "_语法检查完成",
    "_找已开文档",
    "_回退报错目标",
    "_定位报错",
])

_挂载方法(主窗, 窗口助手, [
    "收起项目树",
    "切换项目栏",
    "切换对照表",
    "切换运行窗",
    "_露出运行窗",
    "_同步栏钮",
    "切换行号",
    "设行号",
    "切换缩进线",
    "设缩进线",
    "设制表宽",
    "设自动高亮",
    "设自动补全",
    "设运行前清空",
    "设启动自检",
    "设自动检查更新",
    "_启动更新轮询",
    "_停止更新轮询",
    "环境自检窗口",
    "_取自检上下文",
    "_更新自检徽标",
    "启动环境自检",
    "_环境自检好了",
    "_环境自检失败",
    "检查更新",
    "手动检查更新",
    "_更新检查好了",
    "_更新检查失败了",
    "应用设置",
    "打开未定义清单",
    "打开说明文档",
    "_找文档",
    "打开版本记录",
    "版本历史",
    "关于",
    "语法速查",
    "_焦点文本控件",
    "_操作目标",
    "撤销",
    "重做",
    "剪切",
    "复制",
    "粘贴",
    "全选",
    "切换注释",
    "折叠当前",
    "展开当前",
    "全部折叠",
    "全部展开",
    "刷新版本状态",
    "_版本状态好了",
    "版本控制面板",
    "快速打开",
    "搜索回车",
    "查找",
    "跳到行",
    "改字号",
    "设字号",
    "_应用字号",
    "等宽字体名",
    "_套样式",
    "_同步对话框样式",
    "换主题",
    "_刷新图标",
    "打开设置",
    "状态",
    "更新状态栏",
    "_更新状态路径可见性",
    "_刷新标题",
    "_看起来最大化",
    "_应用窗口外观",
    "_落在边缘",
    "_恢复缩放光标",
    "_设缩放光标",
    "dragEnterEvent",
    "dropEvent",
])


def 装中文翻译(应用):
    """把 Qt 自带的那套界面文字也换成中文。

    为什么需要（本轮补）：核工坊自己的文字都是中文，但**Qt 内置控件**
    的文案来自 Qt 的翻译文件，不装 QTranslator 就一直是英文 ——
    最显眼的是编辑器/输入框的右键菜单（Undo / Redo / Cut / Copy /
    Paste / Select All），还有 QLineEdit 的标准右键菜单、标准对话框里
    的 OK / Cancel。用户在一水儿中文的界面里右键，弹出一排英文，看着
    像「这个菜单没做完」。
    PySide6 自带 qtbase_zh_CN.qm，装上即可；找不到就静默跳过
    （宁可英文，也不能因为翻译文件缺失而开不了程序）。
    """
    if getattr(装中文翻译, "_已装", False):
        return True
    from PySide6.QtCore import QLibraryInfo, QTranslator

    目录们 = []
    try:
        目录们.append(QLibraryInfo.path(QLibraryInfo.TranslationsPath))
    except 可恢复异常:  # noqa: BLE001 - 老版本/裁剪版可能没有这个枚举
        pass
    try:
        import PySide6

        目录们.append(os.path.join(os.path.dirname(PySide6.__file__), "translations"))
    except 可恢复异常:  # noqa: BLE001
        pass
    保持 = getattr(装中文翻译, "_保持", [])
    已装 = False
    for 目录 in 目录们:
        if not 目录 or not os.path.isdir(目录):
            continue
        for 名 in ("qtbase_zh_CN", "qt_zh_CN"):
            译 = QTranslator(应用)
            if 译.load(名, 目录):
                应用.installTranslator(译)
                保持.append(译)      # 防被 GC：installTranslator 不持有所有权
                装中文翻译._保持 = 保持
                装中文翻译._已装 = True
                已装 = True
                break
        if 已装:
            # 只装第一份能加载的中文翻译：qtbase_zh_CN 与 qt_zh_CN
            # 同时装会叠加两层同文目录，后者还可能盖掉更完整的那份。
            break
    if 保持:
        装中文翻译._保持 = 保持
    return getattr(装中文翻译, "_已装", False)


def _外部库缓存路径():
    return 工坊外部库.缓存路径()


_读外部库缓存 = 工坊外部库.读缓存
_写外部库缓存 = 工坊外部库.写缓存
_挂外部路径 = 工坊外部库.挂外部路径


def _找本机site包():
    """薄封装：保留模块级函数，测试可 monkeypatch。"""
    return 工坊外部库.找本机site包()




def _装外部site包(仅缓存=False):
    """把本机 site-packages 加进 `sys.path`（A-4）。

    只在**打包版**里做 —— 源码运行时本来就能 import 本机的库。
    判断依据：`getattr(sys, "frozen", False)`（PyInstaller 会设它）。

    `仅缓存=True` 只读上次缓存、绝不起子进程探测：启动首屏先用这一条，
    没缓存时由 `_启动外部库后台探测` 在窗口显示后后台补探，避免
    QApplication 之前被最多 3 次 `subprocess.run(timeout=10)` 卡住。
    """
    if not getattr(sys, "frozen", False):
        return []
    路径们 = _读外部库缓存() if 仅缓存 else _找本机site包()
    return _挂外部路径(路径们)


def _启动外部库后台探测(窗):
    """打包版无缓存时，在后台探测本机 site-packages 并挂载。"""
    if not getattr(sys, "frozen", False) or getattr(窗, "_外部库探测", None) is not None:
        return
    状态 = {"事件": threading.Event(), "包": [], "完成": False, "线程": None}
    窗._外部库探测 = 状态

    def 工作():
        包 = []
        try:
            包 = _挂外部路径(_找本机site包())
        except 可恢复异常 as e:  # noqa: BLE001 - 探测失败绝不能影响界面
            记错误("外部库探测", e)
        finally:
            状态["包"] = 包
            状态["完成"] = True
            状态["事件"].set()

    线程 = threading.Thread(target=工作, name="外部库探测", daemon=True)
    状态["线程"] = 线程
    线程.start()

    def 轮询():
        if not _还活着(窗):
            return
        if 状态["完成"]:
            if getattr(窗, "_外部库探测", None) is 状态:
                窗._外部库探测 = None
            if 状态["包"]:
                try:
                    窗.状态("已挂载本机 Python 库：%s" % "；".join(状态["包"]))
                except RuntimeError:
                    pass
            return
        QTimer.singleShot(80, 轮询)

    QTimer.singleShot(80, 轮询)


def _打印启动提示(文本):
    """windowed 打包的 exe 里 sys.stdout 可能是 None，print 会直接抛异常。"""
    if sys.stdout is None:
        return
    try:
        print(文本)
    except 可恢复异常:  # noqa: BLE001 - 提示输出失败不能拖垮启动
        pass


def _打开启动参数(窗, 参数):
    """按启动参数依次打开目录/文件；返回是否成功打开过文件。"""
    开过 = False
    for 项 in 参数:
        try:
            if os.path.isdir(项):
                窗.装载项目树(os.path.abspath(项))
            elif os.path.isfile(项) and 窗.打开(项) is not None:
                开过 = True
        except OSError:
            continue
    return 开过


def _安排启动后任务(窗, 跳过自检):
    if not 跳过自检:
        QTimer.singleShot(0, 窗.启动环境自检)
    if getattr(窗, "自动检查更新", False):
        窗._启动更新轮询()


def 启动(参数=None):
    # 打包版先只读缓存挂载；无缓存时等窗口显示后再后台探测。
    外部包 = _装外部site包(仅缓存=True)
    if 外部包:
        _打印启动提示("已挂载本机 Python 库：%s" % "；".join(外部包))
    应用 = QApplication.instance() or QApplication(sys.argv)
    应用.setApplicationName("核工坊")
    装中文翻译(应用)
    参数 = list(参数 if 参数 is not None else sys.argv[1:])
    跳过自检 = "--跳过自检" in 参数
    参数 = [项 for 项 in 参数 if 项 != "--跳过自检"]
    # 无参数时延迟装树；有参数时同步装树，后续打开才能找到根。
    窗 = 主窗(延迟项目树=not bool(参数))
    if getattr(sys, "frozen", False) and not 外部包:
        _启动外部库后台探测(窗)
    if _打开启动参数(窗, 参数):
        窗._关掉初始空白()
        窗.刷新标签()
    if 窗.配置.get("窗口最大化") is True:
        窗.showMaximized()
    else:
        窗.show()
    _安排启动后任务(窗, 跳过自检)
    return 应用.exec()


if __name__ == "__main__":
    sys.exit(启动())
