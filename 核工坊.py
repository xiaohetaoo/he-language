#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""核工坊 —— 核语言的图形界面（PyCharm 风格，第一版）

功能：项目管理、标签页编辑器、语法高亮、行号、运行/停止、控制台交互输入、
语法检查、查找替换、语法对照表、深/浅色主题。只依赖标准库 tkinter。

启动：核 工坊     或     python 核工坊.py [文件.xht]

维护边界：Qt 版是主界面；这套 tkinter 版保留为无 Qt 环境的回退壳，
不再新增界面功能，只修数据安全、崩溃和与 Qt 共用规则不一致的问题。
避免两套完整 UI 继续各写一份、改一处漏一处。
"""

import codecs
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, font as tkfont, messagebox, ttk

def _资源根目录():
    """源码运行时是脚本所在目录；PyInstaller 单文件下是解包临时目录。"""
    打包目录 = getattr(sys, "_MEIPASS", None)
    if 打包目录:
        return 打包目录
    return os.path.dirname(os.path.abspath(__file__))


这里 = _资源根目录()
if 这里 not in sys.path:
    sys.path.insert(0, 这里)

import 核 as 内核  # noqa: E402
import 圆角  # noqa: E402
import 配置  # noqa: E402   # 与 Qt 版共用：配置目录 / schema 清洗 / 原子写
import 界面核心  # noqa: E402   # 与 Qt 版共用：路径规范 / 磁盘签名 / 行尾判断

#: 打包成 exe 时由 启动器.py 填入自身路径；源码运行时为 None。
宿主EXE = None

标题 = "核工坊"
副标题 = "核语言 集成开发环境"

#: 编辑器字号范围 —— 与 Qt 版 主题.py 的 字号最小/最大 同一口径。
#: 以前 Tk 这里写 8~28、设置窗口又写 9~22，三处各说各话；用户配置里
#: 从 Qt 版带过来一个 30，Tk 一按「+」反而被压回 28。
字号最小 = 8
字号最大 = 40

# ---------------------------------------------------------------------------
# 主题
# ---------------------------------------------------------------------------

深色 = {
    "名": "深色",
    # PyCharm 2024 Darcula 的真实取值：
    # 编辑器 #1E1F22 与 面板 #2B2D30 是两档，靠 1px 分隔线（#393B40）过渡，
    # 而不是把两者调成近似色 —— 那样会显得发灰、没层次。
    "窗口": "#2B2D30",
    "编辑器": "#1E1F22",
    "面板": "#2B2D30",
    "面板2": "#2B2D30",
    "边框": "#393B40",
    "文本": "#DFE1E5",
    "次要文本": "#9DA0A8",
    "行号底": "#1E1F22",
    "行号字": "#868B95",
    # 当前行高亮 / 缩进线：这两个值是**算过对比度**的，别随手改。
    # 原来 当前行 #22252A 压 #1E1F22 只有 1.07:1、缩进线 #313438 只有 1.32:1
    # —— 等于没画（Qt 版那两处早就按 1.6–1.8:1 调过了，Tk 这边漏了）。
    # 现在 当前行 #42464E = 1.74:1、缩进线 #40444C = 1.69:1，与 Qt 版同档。
    "当前行": "#42464E",
    "选区": "#2E436E",
    "光标": "#DFE1E5",
    "关键字": "#CF8E6D",
    "内置": "#D5B778",
    "方法": "#D5B778",
    "字符串": "#6AAB73",
    "数字": "#2AACB8",
    # 注释原来是 #7A7E85（4.04:1，略低于正文 4.5 的线）。
    # #8A8F98 = 5.07:1，和 Qt 版的 #9197A0 基本一致。
    "注释": "#8A8F98",
    "函数名": "#56A8F5",
    "控制台底": "#1E1F22",
    "控制台字": "#BCBEC4",
    "错误": "#F75464",
    "输入": "#6AAB73",
    "命令": "#7A7E85",
    "按钮": "#393B40",
    "按钮热": "#43454A",
    "选中行": "#2E436E",
    # Treeview 选中行的文字色。深色底用亮字；浅色底必须用深字，
    # 不能和 QSS 以前那样写死白色（浅蓝 #d5e5ff 上白字几乎看不见）。
    "选中行字": "#DFE1E5",
    "标签未选": "#2B2D30",
    "强调": "#3574F0",
    "标题栏": "#2B2D30",
    "工具条": "#2B2D30",
    "工具条热": "#393B40",
    "工具条选中": "#393B40",
    "缩进线": "#40444C",
    "面包屑": "#1E1F22",
    "面包屑字": "#9DA0A8",
    "标签选中底线": "#3574F0",
    "运行条": "#1E1F22",
    "状态栏": "#2B2D30",
    "分组标题": "#DFE1E5",
    "圆角": 10,
    "圆角小": 6,
    "按钮圆角": 8,
}

浅色 = {
    "名": "浅色",
    "窗口": "#eceef1",
    "编辑器": "#fbfcfd",
    "面板": "#f4f6f8",
    "面板2": "#f1f3f6",
    "边框": "#d6dae0",
    "文本": "#1f2329",
    "次要文本": "#5f6672",
    "行号底": "#f7f8fa",
    "行号字": "#676D76",
    # 当前行 / 缩进线：和深色一样按对比度取值，别退回「几乎看不见」：
    # 原来 当前行 #f2f6fc 压 #fbfcfd 只有 1.06:1、缩进线 #e3e6ea 只有 1.22:1。
    # 现在 当前行 #B9C6E1 = 1.67:1、缩进线 #BCC8E2 = 1.64:1。
    "当前行": "#B9C6E1",
    "选区": "#cfe2ff",
    "光标": "#1f2329",
    "关键字": "#8f4e00",
    "内置": "#8a6d00",
    "方法": "#8a6d00",
    "字符串": "#067d17",
    "数字": "#1750eb",
    "注释": "#6d737b",
    "函数名": "#005fab",
    "控制台底": "#ffffff",
    "控制台字": "#3a3f45",
    "错误": "#c7221f",
    "输入": "#067d17",
    "命令": "#6d737b",
    "按钮": "#e6e9ed",
    "按钮热": "#d8dce2",
    "选中行": "#d5e5ff",
    "选中行字": "#1f2329",
    "标签未选": "#f2f4f6",
    "强调": "#3574f0",
    "标题栏": "#f7f8fa",
    "工具条": "#f7f8fa",
    "工具条热": "#e6e9ed",
    "工具条选中": "#e6e9ed",
    "缩进线": "#BCC8E2",
    "面包屑": "#ffffff",
    "面包屑字": "#60666e",
    "标签选中底线": "#3574f0",
    "运行条": "#ffffff",
    "状态栏": "#f7f8fa",
    "分组标题": "#3a3f45",
    "圆角": 10,
    "圆角小": 6,
    "按钮圆角": 8,
}

主题集 = {"深色": 深色, "浅色": 浅色}

界面字体 = ("Microsoft YaHei UI", 9)
等宽字体候选 = ("Cascadia Mono", "Consolas", "Courier New")

# ---------------------------------------------------------------------------
# 语法高亮的规则
# ---------------------------------------------------------------------------


def _构造高亮式():
    中文词 = sorted(
        (set(内核.关键词表) | {"核核"}) - {""}, key=len, reverse=True
    )
    中文内置 = sorted(set(内核.函数表) | set(内核.方法表), key=len, reverse=True)

    def 带边界(词集):
        """给中文词加右边界：长词优先，且不允许后面继续接标识符字符。

        不加边界时，`核全表` 会被切成 `核全`+`表`、`核删属` 切成 `核删`+`属`，
        高亮会把半个词染色。这里用负向断言挡住「后面还接着中文/字母/数字」的情况。
        同时排除前面紧贴 `.` 的（那是方法，交给「方法」组处理）。
        """
        return "|".join("(?<![\\.\u4e00-\u9fff\\w])%s(?![\\u4e00-\\u9fff\\w])" % 词 for 词 in 词集)

    英文词 = sorted(
        set(内核.英文关键词) | {"print", "input", "len", "range", "int", "float", "str"},
        key=len,
        reverse=True,
    )
    片段 = [
        r"(?P<注释>核核[^\n]*|#[^\n]*)",
        r"""(?P<字符串>核?[rRbBuUfF]{0,2}(?:'''[\s\S]*?'''|""\"[\s\S]*?""\"|"[^"\n]*"|'[^'\n]*'))""",
        r"(?P<数字>\b0[xX][0-9a-fA-F]+\b|\b0[bB][01]+\b|\b\d[\d_]*(?:\.\d+)?(?:[eE][+-]?\d+)?\b)",
        r"(?P<函数名>(?<=核定义\s)[^\s(（:：]+|(?<=def\s)[A-Za-z_\u4e00-\u9fff][\w\u4e00-\u9fff]*)",
        r"\.\s*(?P<方法>[A-Za-z_\u4e00-\u9fff][\w\u4e00-\u9fff]*)",
        r"(?P<关键字>" + 带边界(中文词) + r"|\b(?:" + "|".join(英文词) + r")\b)",
        r"(?P<内置>" + 带边界(中文内置) + r"|\b(?:" + "|".join(内核.英文内置) + r")\b)",
    ]
    return __import__("re").compile("|".join(片段))


高亮式 = _构造高亮式()

# ---------------------------------------------------------------------------
# 小工具
# ---------------------------------------------------------------------------


def _无窗口标志():
    """Windows 上起子进程别闪黑窗。

    GUI 程序里 subprocess.Popen 不带这个标志，每起一个子进程都会
    弹一下 cmd 黑窗。Qt 版早就统一走 版本控制.无窗口标志()，
    但 tkinter 这条链路（运行用户程序、杀进程树）一直漏着 ——
    实测打包后点「运行」会闪一个黑窗口。
    """
    if sys.platform != "win32":
        return 0
    return getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)


def 默认项目目录():
    """启动时默认打开哪个目录当项目。

    打包版不要用工作目录：用户双击 dist 里的 exe 时工作目录就是 dist，
    项目树里只会孤零零一个 dist，看着像「界面没变」。优先用 exe 所在目录；
    若该目录叫 dist（打包产物目录），改用它的上级，这样能看到源码与例子。
    """
    if getattr(sys, "frozen", False):
        目录 = os.path.dirname(os.path.abspath(sys.executable))
        if os.path.basename(目录).lower() in ("dist", "release", "build", "build_v001"):
            父 = os.path.dirname(目录)
            if os.path.isdir(父):
                return 父
        if os.path.isdir(目录):
            return 目录
    return os.getcwd()


def 配置目录():
    """配置应该存在一个「重启后还在」的地方。

    打包成单文件后 sys._MEIPASS 是每次启动新建、退出即删的临时目录，
    配置写进去下次运行就读不到了（改的主题、字号全会丢）。
    所以打包版存到用户配置目录，源码版仍存在脚本目录，方便调试。

    **统一走 配置.py**：Qt 版早就把这一套（含测试用的
    核工坊_配置目录 覆盖、schema 清洗、原子写）收进那个模块了，
    Tk 版却还留着自己的一份 —— 同一个 工坊配置.json 两套读法，
    Qt 那边认为「坏字段丢掉」的输入，Tk 这边直接 int() 炸在启动里。
    """
    return 配置.配置目录()


def 配置路径():
    return 配置.配置路径()


def 读配置():
    """读配置。坏 JSON / 坏类型一律回退默认，绝不把异常抛到启动流程里。

    以前这里是「json.load 成功就原样返回」，于是手改过的配置能让
    主窗口.__init__ 直接崩：
        字号="abc"  → ValueError: invalid literal for int()
        字号=null   → TypeError: int() argument must be …
        顶层是列表  → AttributeError: 'list' object has no attribute 'get'
        窗口尺寸=123 → TypeError: argument of type 'int' is not iterable
    （四种都实测复现过。）现在与 Qt 版共用同一份清洗规则。
    """
    return 配置.读配置()


def 存配置(配置表):
    """写配置。原子替换由 配置.py 负责，写到一半崩溃不会留下半截 JSON。"""
    配置.存配置(配置表)


def 规范化路径(p):
    return os.path.normpath(os.path.abspath(p))


def 挑选等宽字体(根):
    可选 = set(tkfont.families(根))
    for 名 in 等宽字体候选:
        if 名 in 可选:
            return 名
    return "Courier New"


def 生成图标(根, 类型):
    """用 PhotoImage 画 16×16 的小图标（工具栏/项目树用）。"""
    图 = tk.PhotoImage(width=16, height=16)
    if 类型 == "文件夹":
        图.put("#e8c26a", to=(1, 4, 15, 14))
        图.put("#d9b25a", to=(1, 4, 7, 7))
        图.put("#b98f35", to=(1, 13, 15, 14))
    elif 类型 == "核":
        图.put("#4a88c7", to=(3, 1, 13, 15))
        图.put("#ffffff", to=(5, 4, 11, 5))
        for y in (7, 9, 11):
            图.put("#ffffff", to=(5, y, 10, y + 1))
    elif 类型 == "打开":
        图.put("#4a88c7", to=(2, 5, 14, 14))
        图.put("#7fb3e0", to=(2, 5, 14, 7))
        图.put("#ffffff", to=(4, 9, 12, 10))
    elif 类型 == "运行":
        图.put("#5ca45c", to=(4, 2, 6, 14))
        图.put("#5ca45c", to=(7, 4, 9, 12))
        图.put("#5ca45c", to=(10, 5, 12, 11))
    elif 类型 == "停止":
        图.put("#cf5b56", to=(4, 4, 12, 12))
    elif 类型 == "保存":
        图.put("#8fbcbb", to=(3, 2, 13, 14))
        图.put("#2b2b2b", to=(5, 3, 11, 7))
        图.put("#e6e6e6", to=(4, 9, 12, 14))
    elif 类型 == "设置":
        颜色 = "#9da0a8"
        图.put(颜色, to=(7, 1, 9, 15))
        图.put(颜色, to=(1, 7, 15, 9))
        图.put(颜色, to=(3, 3, 5, 5))
        图.put(颜色, to=(11, 3, 13, 5))
        图.put(颜色, to=(3, 11, 5, 13))
        图.put(颜色, to=(11, 11, 13, 13))
        图.put("#1e1f22", to=(6, 6, 10, 10))
    return 图


#: 项目自带的图标文件（原子轨道 + 彩色立方体）。
图标目录 = os.path.join(这里, "素材")
图标PNG = os.path.join(图标目录, "核图标.png")
图标ICO = os.path.join(图标目录, "核图标.ico")
_图标缓存 = {}


#: 图标缓存按「Tk 根窗口」分开存：PhotoImage 绑定到创建它的解释器，
#: 若全局共用，第一个窗口销毁后缓存的图片会失效（image doesn't exist）。
_图标缓存 = {}


def 缩放图标(根, 边长):
    """按目标边长缩放项目图标；超出 tkinter 缩放能力时用 PIL，最后退回 subsample。

    缓存挂在根窗口自己的属性上（_图标缓存表），不用 id(根) 做键：
    id 会在对象回收后被复用，且缓存放模块级全局时，窗口销毁后
    PhotoImage 会失效或误删，打包版曾因此丢过欢迎页图标。
    """
    表 = getattr(根, "_图标缓存表", None)
    if 表 is None:
        表 = {}
        根._图标缓存表 = 表  # 由根窗口持有引用，窗口在则图在
    if 边长 in 表:
        return 表[边长]

    原图 = None
    try:
        from PIL import Image, ImageTk

        图 = Image.open(图标PNG).convert("RGBA")
        图.thumbnail((边长, 边长), Image.LANCZOS)
        原图 = ImageTk.PhotoImage(图, master=根)
    except Exception:
        原图 = None
    if 原图 is None and os.path.exists(图标PNG):
        try:
            基 = tk.PhotoImage(file=图标PNG, master=根)
            倍 = max(1, max(基.width(), 基.height()) // max(1, 边长))
            if 倍 > 1:
                基 = 基.subsample(倍, 倍)
            原图 = 基
        except tk.TclError:
            原图 = None
    表[边长] = 原图
    return 原图


def 界面图标尺寸(根, 逻辑边长):
    """按当前 DPI 缩放取合适像素尺寸（高 DPI 下 20 逻辑像素 = 30 实际像素）。"""
    try:
        倍 = max(1.0, 根.winfo_fpixels("1i") / 96.0)
    except tk.TclError:
        倍 = 1.0
    return 缩放图标(根, int(round(逻辑边长 * 倍)))


def 设窗口图标(根, 尝试=0):
    """把语言图标设成标题栏/任务栏图标。

    必须在窗口真正显示之后再调用：窗口处于 withdraw 状态时设置，
    Tk 在重新映射时会丢掉。窗口初始化过程中会被重新映射多次
    （pack 布局变化、PanedWindow 首次排布、分栏调整），因此这里
    安排几次重试，确保最终标题栏用的是我们的图标。
    """
    成功 = False
    for 尺寸 in (16, 32, 48, 64, 128, 256):
        路径 = os.path.join(图标目录, "核图标_%d.png" % 尺寸)
        if not os.path.exists(路径):
            continue
        try:
            图 = tk.PhotoImage(file=路径, master=根)
            根.iconphoto(True, 图)
            根._图标图 = 图  # 必须持有引用，否则会被回收
            成功 = True
            break
        except tk.TclError:
            continue
    if os.path.exists(图标ICO):
        try:
            根.iconbitmap(default=图标ICO)
            成功 = True
        except (tk.TclError, OSError):
            pass

    根._图标已设 = 成功
    if 成功 and 尝试 < 4:
        # 布局仍在变化时图标可能被重置，隔一段时间再设一遍
        try:
            根.after(200 + 尝试 * 300, lambda: 设窗口图标(根, 尝试 + 1))
        except tk.TclError:
            pass
    return 成功


class 圆角按钮(tk.Canvas):
    """真正画圆角的工具栏按钮。

    Tk 8.6 没有原生圆角控件，这里用 Canvas 画圆角底 + 文本/图标，
    悬停时换底色，和 PyCharm 新 UI 的按钮观感一致。
    """

    def __init__(self, 父, 文本, 命令, 主题, 图标=None, 提示=None, 内边距=(10, 5)):
        self.配置 = 主题
        self.命令 = 命令
        self.文本 = 文本
        self.图标 = 图标
        字体 = 界面字体
        测 = tkfont.Font(font=字体)
        图宽 = 图标.width() + 6 if 图标 is not None else 0
        宽 = 测.measure(文本) + 图宽 + 内边距[0] * 2
        高 = max(测.metrics("linespace"), 图标.height() if 图标 else 0) + 内边距[1] * 2
        super().__init__(
            父,
            width=宽,
            height=高,
            bg=主题["工具条"],
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        self._画(主题["工具条"], 主题["文本"])
        self.bind("<Button-1>", lambda e: self.命令())
        self.bind("<Enter>", self._进入)
        self.bind("<Leave>", self._离开)

    def _画(self, 底色, 前景):
        主题 = self.配置
        self.delete("all")
        self.configure(bg=主题["工具条"])
        宽 = int(self.cget("width"))
        高 = int(self.cget("height"))
        半径 = 主题.get("按钮圆角", 8)
        圆角.圆角矩形(
            self, 1, 1, 宽 - 1, 高 - 1, 半径, fill=底色, outline=""
        )
        测 = tkfont.Font(font=界面字体)
        文本宽 = 测.measure(self.文本)
        图宽 = self.图标.width() + 6 if self.图标 is not None else 0
        起 = (宽 - (文本宽 + 图宽)) / 2
        if self.图标 is not None:
            self.create_image(
                起, 高 / 2, image=self.图标, anchor="w"
            )
            self.image = self.图标
        起点 = 起 + 图宽
        self.create_text(
            起点, 高 / 2, text=self.文本, anchor="w", fill=前景, font=界面字体
        )

    def _进入(self, _e=None):
        self._画(self.配置["按钮热"], self.配置["文本"])

    def _离开(self, _e=None):
        self._画(self.配置["工具条"], self.配置["文本"])

    def 换主题(self, 主题):
        self.配置 = 主题
        self._画(主题["工具条"], 主题["文本"])


def 挂提示(控件, 文本):
    """轻量气泡提示。"""
    if not 文本:
        return
    提示 = {"窗": None}

    def 显示(_e=None):
        if 提示["窗"] is not None:
            return
        x = 控件.winfo_rootx() + 12
        y = 控件.winfo_rooty() + 控件.winfo_height() + 8
        窗 = tk.Toplevel(控件)
        窗.wm_overrideredirect(True)
        窗.wm_geometry("+%d+%d" % (x, y))
        标签 = tk.Label(
            窗,
            text=文本,
            bg="#4a4a4a",
            fg="#f0f0f0",
            padx=8,
            pady=4,
            font=("Microsoft YaHei UI", 9),
            relief="flat",
        )
        标签.pack()
        提示["窗"] = 窗

    def 隐藏(_e=None):
        if 提示["窗"] is not None:
            提示["窗"].destroy()
            提示["窗"] = None

    控件.bind("<Enter>", 显示, add="+")
    控件.bind("<Leave>", 隐藏, add="+")
    控件.bind("<ButtonPress>", 隐藏, add="+")


# ---------------------------------------------------------------------------
# 编辑器
# ---------------------------------------------------------------------------


class 编辑器(tk.Frame):
    def __init__(self, 主窗, 文件路径=None):
        super().__init__(主窗.编辑器容器, bg=主窗.主题["编辑器"], bd=0, highlightthickness=0)
        self.主窗 = 主窗
        self.文件路径 = 文件路径
        self.已改 = False
        self.换行标记 = "\n"

        self.行号画布 = tk.Canvas(
            self, width=56, bg=主窗.主题["行号底"], highlightthickness=0, bd=0
        )
        self.行号画布.pack(side="left", fill="y")

        # 用经典 tk.Scrollbar 而不是 ttk.Scrollbar：
        # clam 主题下 ttk 滚动条的滑块会被系统画成深色，浅色主题里会留一条
        # 黑柱，且很难用 Style 覆盖干净。经典滚动条直接吃 bg/troughcolor。
        self.滚动 = tk.Scrollbar(
            self,
            orient="vertical",
            bg=主窗.主题["按钮"],
            troughcolor=主窗.主题["面板"],
            activebackground=主窗.主题["按钮热"],
            bd=0,
            relief="flat",
            highlightthickness=0,
            elementborderwidth=0,
            width=12,
        )
        self.滚动.pack(side="right", fill="y")

        self.文本 = tk.Text(
            self,
            wrap="none",
            undo=True,
            maxundo=-1,
            autoseparators=True,
            bd=0,
            highlightthickness=0,
            bg=主窗.主题["编辑器"],
            fg=主窗.主题["文本"],
            insertbackground=主窗.主题["光标"],
            insertwidth=2,
            selectbackground=主窗.主题["选区"],
            # 选中文字用主题正文色：以前按「深色主题就白、浅色主题就黑」写死，
            # 且只在创建时设一次。启动时深色、之后切到浅色，选区里的字仍是
            # 白的，压在 #cfe2ff 上几乎看不见。_配置标签 换主题时会重新设。
            selectforeground=主窗.主题["文本"],
            font=主窗.等宽字体,
            padx=8,
            pady=6,
            spacing1=1,
            spacing3=1,
            tabs=("%d" % (主窗.制表宽 * 主窗.字宽,)),
        )
        self.文本.pack(side="left", fill="both", expand=True)
        self.滚动.configure(command=self._滚动)
        self.文本.configure(yscrollcommand=self._同步滚动)
        self.横向滚动 = tk.Scrollbar(
            self,
            orient="horizontal",
            bg=主窗.主题["按钮"],
            troughcolor=主窗.主题["面板"],
            activebackground=主窗.主题["按钮热"],
            bd=0,
            relief="flat",
            highlightthickness=0,
            elementborderwidth=0,
            width=12,
        )
        self.横向滚动.pack(side="bottom", fill="x")
        self.横向滚动.configure(command=self.文本.xview)
        self.文本.configure(xscrollcommand=self.横向滚动.set)
        self.文本.configure(wrap="none")

        self._配置标签()
        self._绑定()
        self.行号画布.bind("<Button-1>", lambda e: None)
        self.文本.focus_set()

    # —— 颜色与标签 ——

    def _配置标签(self):
        主题 = self.主窗.主题
        文本 = self.文本
        文本.tag_configure("关键字", foreground=主题["关键字"])
        文本.tag_configure("内置", foreground=主题["内置"])
        文本.tag_configure("方法", foreground=主题["方法"])
        文本.tag_configure("字符串", foreground=主题["字符串"])
        文本.tag_configure("数字", foreground=主题["数字"])
        文本.tag_configure("注释", foreground=主题["注释"])
        文本.tag_configure("函数名", foreground=主题["函数名"], font=self.主窗.粗体)
        文本.tag_configure("当前行", background=主题["当前行"])
        文本.tag_configure(
            "查找结果", background=主题["选中行"],
            # 浅色主题的“选中行”是淡蓝底，白字几乎看不见；用正文色两套都够。
            foreground=主题["文本"],
        )
        文本.tag_configure(
            "缩进线",
            foreground=主题["缩进线"],
            font=(self.主窗.等宽字体[0], self.主窗.等宽字体[1]),
        )
        文本.tag_lower("当前行")
        文本.tag_lower("缩进线")
        文本.configure(
            bg=主题["编辑器"],
            fg=主题["文本"],
            insertbackground=主题["光标"],
            selectbackground=主题["选区"],
            selectforeground=主题["文本"],
        )
        self.行号画布.configure(bg=主题["行号底"])

    # —— 绑定 ——

    def _绑定(self):
        t = self.文本
        t.bind("<KeyRelease>", self._键松开)
        t.bind("<ButtonRelease-1>", self._键松开)
        t.bind("<<Modified>>", self._被修改)
        t.bind("<Return>", self._回车)
        t.bind("<Tab>", self._制表)
        t.bind("<Shift-Tab>", self._反制表)
        t.bind("<Control-z>", self._撤销)
        t.bind("<Control-y>", self._重做)
        t.bind("<Control-/>", lambda e: self.主窗.注释切换())
        t.bind("<MouseWheel>", self._滚轮, add="+")
        self.行号画布.bind("<MouseWheel>", self._滚轮)
        t.bind("<Control-MouseWheel>", self._缩放, add="+")
        self.行号画布.bind("<Configure>", lambda e: self._画行号())
        t.bind("<Configure>", lambda e: self._画行号())

    def _滚轮(self, 事件):
        self.文本.yview_scroll(int(-事件.delta / 120) or 0, "units")
        self._画行号()
        return "break"

    def _缩放(self, 事件):
        self.主窗.改字号(1 if 事件.delta > 0 else -1)
        return "break"

    def _撤销(self, _e=None):
        try:
            self.文本.edit_undo()
        except tk.TclError:
            pass
        return "break"

    def _重做(self, _e=None):
        try:
            self.文本.edit_redo()
        except tk.TclError:
            pass
        return "break"

    def _被修改(self, _e=None):
        if self.文本.edit_modified():
            self.已改 = True
            self.主窗.刷新标签(self)
            if getattr(self.主窗, "自动高亮", True):
                self.主窗.高亮延时(self)
            else:
                # 高亮关掉时，高亮入口会直接 return，缩进参考线原先跟着
                # 高亮一起被挡掉了 —— 打字后竖线还停在旧位置。缩进线和
                # 语法着色是两件事，这里单独补画。
                self.主窗._画缩进线(self)
            self.文本.edit_modified(False)

    def _键松开(self, _e=None):
        self.主窗.更新状态栏()
        if getattr(self.主窗, "自动高亮", True):
            self.主窗.高亮延时(self)
        self._当前行()
        self._画行号()

    def _回车(self, _e=None):
        self.文本.edit_separator()
        行号 = self.文本.index("insert").split(".")[0]
        本行 = self.文本.get(行号 + ".0", 行号 + ".end")
        缩进 = ""
        for 字 in 本行:
            if 字 in " \t":
                缩进 += 字
            else:
                break
        新增 = ""
        if 本行.rstrip().endswith((":", "：", "(", "[", "{", "（", "［", "｛")):
            新增 = " " * self.主窗.制表宽
        self.文本.insert("insert", "\n" + 缩进 + 新增)
        self.文本.see("insert")
        self.文本.edit_separator()
        return "break"

    def _制表(self, _e=None):
        if self.文本.tag_ranges("sel"):
            self.主窗.缩进行(1)
            return "break"
        self.文本.insert("insert", " " * (self.主窗.制表宽 - self._列偏移()))
        return "break"

    def _反制表(self, _e=None):
        self.主窗.缩进行(-1)
        return "break"

    def _列偏移(self):
        列 = int(self.文本.index("insert").split(".")[1])
        return 列 % self.主窗.制表宽

    # —— 滚动与行号 ——

    def _滚动(self, *参数):
        self.文本.yview(*参数)
        self._画行号()

    def _同步滚动(self, 首, 末):
        self.滚动.set(首, 末)
        self._画行号()

    def _画行号(self):
        画布 = self.行号画布
        画布.delete("all")
        if not self.主窗.显示行号 or 画布.winfo_width() <= 1:
            return
        主题 = self.主窗.主题
        画布.configure(bg=主题["行号底"])
        行高 = self.主窗.行高
        高 = max(画布.winfo_height(), 行高)
        try:
            首行 = int(self.文本.index("@0,0").split(".")[0])
            末行 = int(self.文本.index("@0,%d" % 高).split(".")[0])
        except tk.TclError:
            return
        if 首行 < 1:
            首行 = 1
        当前 = int(self.文本.index("insert").split(".")[0])
        宽 = 画布.winfo_width()
        for 行 in range(首行, 末行 + 2):
            try:
                info = self.文本.dlineinfo("%d.0" % 行)
            except tk.TclError:
                info = None
            if not info:
                continue
            y = info[1]
            颜色 = 主题["文本"] if 行 == 当前 else 主题["行号字"]
            if 行 == 当前:
                画布.create_rectangle(0, y, 宽, y + info[3], fill=主题["行号底"], outline="")
            画布.create_text(
                宽 - 8,
                y + 2,
                anchor="ne",
                text=str(行),
                fill=颜色,
                font=self.主窗.行号字体,
            )

    def _当前行(self):
        self.文本.tag_remove("当前行", "1.0", "end")
        if not self.主窗.显示行号:
            return
        行 = self.文本.index("insert").split(".")[0]
        self.文本.tag_add("当前行", "%s.0" % 行, "%s.0+1line" % 行)

    # —— 内容 ——

    def 取文本(self):
        return self.文本.get("1.0", "end-1c")

    def 置文本(self, 内容):
        self.文本.delete("1.0", "end")
        self.文本.insert("1.0", 内容)
        self.文本.edit_reset()
        self.文本.edit_modified(False)
        self.已改 = False
        self.主窗.高亮(self)
        self._画行号()
        self._当前行()

    def 行数(self):
        return int(self.文本.index("end-1c").split(".")[0])

    def 换主题(self):
        主题 = self.主窗.主题
        self.configure(bg=主题["编辑器"])
        for 滚动条 in (self.滚动, self.横向滚动):
            try:
                滚动条.configure(
                    bg=主题["按钮"],
                    troughcolor=主题["面板"],
                    activebackground=主题["按钮热"],
                )
            except tk.TclError:
                pass
        self._配置标签()
        self.主窗.高亮(self)
        self._画行号()
        self._当前行()

    def 加粗(self):
        self.文本.tag_configure("函数名", font=self.主窗.粗体)

    def 画缩进参考线(self, 开启, 制表宽, 主题):
        """在正文背后画竖线。

        Tk 的 Text 不能直接画线，这里用「文本同级 + 逐字符着色」的轻量方案：
        给每级缩进的最后一个空格上色，视觉上就是一条竖点线，且不影响编辑。
        """
        文本 = self.文本
        文本.tag_remove("缩进线", "1.0", "end")
        文本.tag_configure("缩进线", foreground=主题["缩进线"])
        if not 开启 or 制表宽 <= 0:
            return
        try:
            首行 = int(文本.index("@0,0").split(".")[0])
            末行 = int(文本.index("@0,%d" % max(1, 文本.winfo_height())).split(".")[0])
        except tk.TclError:
            return
        for 行 in range(首行, min(末行 + 1, 首行 + 400)):
            原文 = 文本.get("%d.0" % 行, "%d.end" % 行)
            if not 原文.strip():
                continue
            缩进 = len(原文) - len(原文.lstrip(" "))
            for 列 in range(制表宽, 缩进 + 1, 制表宽):
                文本.tag_add("缩进线", "%d.%d" % (行, 列 - 1), "%d.%d" % (行, 列))


class 查找框(tk.Toplevel):
    def __init__(self, 主窗):
        super().__init__(主窗.根)
        self.主窗 = 主窗
        self.title("查找 / 替换")
        self.transient(主窗.根)
        self.resizable(False, False)
        self.主题 = 主窗.主题
        self.configure(bg=self.主题["面板"])
        self.属性 = {"查找": tk.StringVar(), "替换": tk.StringVar(), "区分": tk.BooleanVar(value=False)}

        框 = tk.Frame(self, bg=self.主题["面板"], padx=12, pady=10)
        框.pack(fill="both", expand=True)
        行1 = tk.Frame(框, bg=self.主题["面板"])
        行1.pack(fill="x", pady=2)
        tk.Label(行1, text="查找：", bg=self.主题["面板"], fg=self.主题["文本"], font=界面字体).pack(side="left")
        self.查找框 = tk.Entry(
            行1,
            textvariable=self.属性["查找"],
            width=34,
            bg=self.主题["编辑器"],
            fg=self.主题["文本"],
            insertbackground=self.主题["光标"],
            relief="flat",
        )
        self.查找框.pack(side="left", ipady=3)

        行2 = tk.Frame(框, bg=self.主题["面板"])
        行2.pack(fill="x", pady=2)
        tk.Label(行2, text="替换：", bg=self.主题["面板"], fg=self.主题["文本"], font=界面字体).pack(side="left")
        tk.Entry(
            行2,
            textvariable=self.属性["替换"],
            width=34,
            bg=self.主题["编辑器"],
            fg=self.主题["文本"],
            insertbackground=self.主题["光标"],
            relief="flat",
        ).pack(side="left", ipady=3)

        行3 = tk.Frame(框, bg=self.主题["面板"])
        行3.pack(fill="x", pady=(6, 2))
        tk.Checkbutton(
            行3,
            text="区分大小写",
            variable=self.属性["区分"],
            bg=self.主题["面板"],
            fg=self.主题["文本"],
            selectcolor=self.主题["编辑器"],
            activebackground=self.主题["面板"],
            activeforeground=self.主题["文本"],
            font=界面字体,
        ).pack(side="left")

        按钮行 = tk.Frame(框, bg=self.主题["面板"])
        按钮行.pack(fill="x", pady=(8, 0))
        for 文本, 命令 in (
            ("查找下一个", self.查找下一个),
            ("替换", self.替换),
            ("全部替换", self.全部替换),
            ("关闭", self.destroy),
        ):
            tk.Button(
                按钮行,
                text=文本,
                command=命令,
                bg=self.主题["按钮"],
                fg=self.主题["文本"],
                relief="flat",
                padx=10,
                pady=3,
                font=界面字体,
                activebackground=self.主题["按钮热"],
                activeforeground=self.主题["文本"],
                bd=0,
            ).pack(side="left", padx=3)

        self.bind("<Return>", lambda e: self.查找下一个())
        self.bind("<Escape>", lambda e: self.destroy())
        self.查找框.focus_set()
        # 所有标签都关掉后 当前编辑器() 是 None；以前直接 .文本.get，
        # 抛 AttributeError（只 catch TclError 接不住），Ctrl+F 直接报错。
        编 = 主窗.当前编辑器()
        if 编 is not None:
            try:
                选中 = 编.文本.get("sel.first", "sel.last")
                if 选中:
                    # 和 Qt 版一样只取单行、且别把整段长文塞进输入框；
                    # 预填后全选，用户直接打字就替换搜索词。
                    self.属性["查找"].set(选中.split("\n")[0][:500])
                    self.查找框.selection_range(0, "end")
                    self.查找框.icursor("end")
            except tk.TclError:
                pass

    def _编辑器(self):
        return self.主窗.当前编辑器()

    def 查找下一个(self):
        编 = self._编辑器()
        if 编 is None:
            return
        文本 = 编.文本
        词 = self.属性["查找"].get()
        if not 词:
            return
        开始 = 文本.index("insert")
        # 上一次命中会留下 sel 选区，insert 仍停在命中**开头**。
        # 若还从 insert 开始搜，Text.search 会原样再命中同一处 —— 连按
        # 「查找下一个」永远不动。有选区时从选区末尾往后找。
        try:
            选区 = 文本.tag_ranges("sel")
        except tk.TclError:
            选区 = ()
        if 选区:
            开始 = 文本.index("sel.last")
        位置 = 文本.search(词, 开始, stopindex="end", nocase=not self.属性["区分"].get())
        if not 位置:
            位置 = 文本.search(词, "1.0", stopindex="end", nocase=not self.属性["区分"].get())
        if not 位置:
            self.bell()
            return
        文本.tag_remove("sel", "1.0", "end")
        文本.mark_set("insert", 位置)
        文本.see(位置)
        文本.tag_add("sel", 位置, "%s+%dc" % (位置, len(词)))
        文本.focus_set()

    def 替换(self):
        编 = self._编辑器()
        if 编 is None:
            return
        文本 = 编.文本
        try:
            选中 = 文本.get("sel.first", "sel.last")
        except tk.TclError:
            选中 = ""
        if 选中 and (
            选中 == self.属性["查找"].get()
            or (not self.属性["区分"].get() and 选中.lower() == self.属性["查找"].get().lower())
        ):
            文本.insert("sel.first", self.属性["替换"].get())
        self.查找下一个()

    def 全部替换(self):
        编 = self._编辑器()
        if 编 is None:
            return
        词 = self.属性["查找"].get()
        新词 = self.属性["替换"].get()
        if not 词:
            return
        文本 = 编.文本
        原文 = 文本.get("1.0", "end-1c")
        if self.属性["区分"].get():
            次数 = 原文.count(词)
            新文 = 原文.replace(词, 新词)
        else:
            import re as _re

            新文, 次数 = _re.subn(_re.escape(词), 新词.replace("\\", "\\\\"), 原文, flags=_re.I)
        if 次数:
            文本.delete("1.0", "end")
            文本.insert("1.0", 新文)
            编.已改 = True
        self.主窗.状态("替换了 %d 处" % 次数)


# ---------------------------------------------------------------------------
# 主窗口
# ---------------------------------------------------------------------------


class 主窗口:
    def __init__(self):
        self.这里 = 这里
        self.根 = tk.Tk()
        self.根.withdraw()
        self.根.title(标题)
        self.配置 = 读配置()
        self.主题 = 主题集.get(self.配置.get("主题", "深色"), 深色)
        self.字号 = int(self.配置.get("字号", 12))
        # 配置里可能存着旧版/手改的越界字号；和 Qt 版一样在入口夹一次，
        # 否则 100px 字体会把标签栏、行号、项目树全部撑坏。
        self.字号 = max(字号最小, min(字号最大, self.字号))
        self.制表宽 = self._安全制表宽(self.配置.get("制表宽", 4))
        self.显示行号 = self.配置.get("行号", True) is not False
        self.显示项目树 = self.配置.get("项目树", True) is not False
        self.显示对照表 = self.配置.get("对照表", False) is not False
        self.显示缩进线 = self.配置.get("缩进线", True) is not False
        self.自动高亮 = self.配置.get("自动高亮", True) is not False
        self.运行前清空 = self.配置.get("运行前清空", True) is not False
        # 双击 exe 时工作目录是 dist（exe 所在处），拿它当项目目录只会看到 dist。
        # 打包版默认落到 exe 所在目录，源码版仍用工作目录。
        self.项目目录 = self.配置.get("项目目录") or 默认项目目录()
        # 拖文件夹进来只切「本次会话」的项目：退出/存配置时写回这里记的
        # 原项目，下次启动仍回到用户主动选择的那一个（与 Qt 版 P1-14 同规则）。
        self._持久项目目录 = self.项目目录
        self.最近 = self.配置.get("最近", [])
        self.文档集 = []
        self.当前 = None
        self.进程 = None
        self.输出队列 = queue.Queue()
        self._输出解码 = codecs.getincrementaldecoder("utf-8")("replace")
        self.运行标记 = 0
        self._读线程 = None
        self.查找窗 = None
        self._高亮任务 = None
        self._高亮文档 = None
        self._轮询任务 = None
        self._缩放任务 = None
        self._分栏比例 = None
        self._已退出 = False
        self._构建字体()
        self._建界面()
        self._绑快捷键()
        self.根.protocol("WM_DELETE_WINDOW", self.退出)
        self.根.bind("<Configure>", self._窗口缩放)
        # 用户拖动分隔条后，记下新比例，缩放窗口时按它还原
        for 序列 in ("<ButtonRelease-1>", "<B1-Motion>"):
            self.分栏.bind(序列, self._记分栏比例, add="+")
        self.根.deiconify()
        self._设窗口尺寸()
        self._轮询任务 = self.根.after(60, self._轮询输出)
        self._初始打开()
        self.根.after(60, self._定分栏)
        self.根.after(400, self._定分栏)
        # 拖放立刻启用：以前排在 after(80)，窗口刚开的那一小会儿拖入是没反应的，
        # 用户会觉得「拖进去没动静」。这里先立即启用，再补一次，防止句柄尚未就绪。
        self.根.after(10, self._启用拖放)
        self.根.after(300, self._启用拖放)
        self.根.after(40, self._应用窗口圆角)
        # 去掉原生标题栏要在窗口真正显示之后；失败会安静退回原生栏
        self.根.after(55, self._去掉原生标题栏)
        # 图标必须在窗口真正显示之后再设，否则会被 Tk 丢掉
        self.根.after(10, lambda: 设窗口图标(self.根))
        self._刷新标题()

    def _应用窗口圆角(self):
        """Win11 上使用原生圆角窗口，并把边框染成主题色。"""
        try:
            标题色 = self.主题["标题栏"]
            圆角.窗口圆角(
                self.根,
                标题栏色=圆角.hex转rgb(标题色),
                边框色=圆角.hex转rgb(self.主题["边框"]),
                深色=(self.主题["名"] == "深色"),
            )
        except Exception:
            pass

    def _去掉原生标题栏(self):
        """隐藏 Windows 原生标题栏，改用自绘顶栏。

        必须在窗口 map 之后调用；失败时安静退回原生标题栏，不影响使用。
        """
        try:
            self._原生栏已去 = bool(圆角.隐藏标题栏(self.根))
        except Exception:
            self._原生栏已去 = False
        # 去掉原生栏后窗口高度会多出约 30px，重排一次让内容贴合
        if self._原生栏已去:
            try:
                self.根.update_idletasks()
                self._定分栏()
            except tk.TclError:
                pass

    def _启用拖放(self):
        """接受把文件/文件夹拖进窗口。"""
        try:
            import 拖放
        except ImportError:
            return
        结果 = 拖放.启用拖放(self.根, self._处理拖入)
        self._拖放就绪 = bool(结果)
        if 结果:
            self.状态("提示：可以把 .xht 等文本文件或项目文件夹拖进窗口")

    def _处理拖入(self, 路径集):
        """处理拖入的路径：目录→设为项目，.xht→打开，其它→提示。"""
        # 拖入时窗口常被别的窗口盖住，用户看不到任何变化，会以为「拖了没反应」。
        # 所以先把窗口提到前面，再处理。
        try:
            self.根.deiconify()
            self.根.lift()
            self.根.attributes("-topmost", True)
            self.根.after(120, lambda: self.根.attributes("-topmost", False))
            self.根.focus_force()
        except tk.TclError:
            pass

        已开 = 0
        首个错误 = ""
        for 路径 in 路径集:
            if os.path.isdir(路径):
                self.项目目录 = 规范化路径(路径)
                self._装载项目树(self.项目目录)
                self.状态("项目已切换为 %s（仅本次会话，下次启动回到原项目）"
                          % self.项目目录)
            elif 路径.lower().endswith(界面核心.可打开后缀):
                # 和 Qt 版同一份后缀表（项目树、拖放、快速打开共用一个口径）：
                # 说明.md、核.py 这类文本在「打开文件」里本来就选得开，
                # 拖进来却被判「不是源文件」而拒绝，同一个动作两套规则。
                if self.打开(路径):
                    已开 += 1
                else:
                    首个错误 = 首个错误 or os.path.basename(路径)
            else:
                self.状态(
                    "只能打开 %s，已忽略：%s"
                    % (" / ".join(界面核心.可打开后缀), os.path.basename(路径))
                )
        if 已开:
            self.状态("已打开 %d 个文件" % 已开)
        elif 首个错误:
            self.状态("打开失败：%s" % 首个错误)

    def _终止子进程(self):
        """杀掉正在运行的子进程，并等读线程收工后关闭管道。

        顺序很重要：必须先等读线程结束，再关管道。
        反过来的话，读线程会在已关闭的管道上读取，异常与残留输出
        会穿插到「已停止」之类的提示后面。
        """
        进程 = self.进程
        if 进程 is None:
            return False
        if 进程.poll() is None:
            # 打包成 exe 之后必须**连整棵进程树一起杀**。
            #
            # PyInstaller 的单文件 exe 是「引导进程 + 真正跑应用的子进程」
            # 两层结构，而 核工坊.exe 运行用户程序的方式正是自我重新调用
            # （[exe, "--内核", 用户程序]）。只 kill() 引导层，真正在跑用户
            # 代码的那个子进程会变成孤儿：继续死循环、继续吐输出，
            # 还一直锁着 exe 文件。
            #
            # Qt 版早就踩过这个坑并修了（核工坊Qt._杀进程树 → taskkill /T），
            # 但 tkinter 这条链路一直只 kill() 引导层 —— 于是测试/打包.py
            # 打出来的 exe 仍带同一个缺陷。
            杀干净 = False
            if sys.platform == "win32":
                try:
                    跑 = subprocess.run(
                        ["taskkill", "/T", "/F", "/PID", str(进程.pid)],
                        capture_output=True,
                        timeout=15,
                        creationflags=_无窗口标志(),
                    )
                    杀干净 = 跑.returncode == 0
                except (OSError, subprocess.SubprocessError):
                    杀干净 = False
            if not 杀干净:
                # taskkill 不可用 / 进程已经没了 / 非 Windows → 退回普通 kill
                try:
                    进程.kill()
                except Exception:  # noqa: BLE001
                    pass
        收 = getattr(self, "_读线程", None)
        if 收 is not None and 收.is_alive():
            收.join(timeout=1.0)
        self._收尾进程(进程)
        self.进程 = None
        self._读线程 = None
        return True

    def 销毁(self):
        """清理定时任务与子进程后销毁窗口（供测试/脚本安全关闭）。"""
        self._已退出 = True
        for 名 in ("_缩放任务", "_高亮任务", "_轮询任务"):
            任务 = getattr(self, 名, None)
            if 任务:
                try:
                    self.根.after_cancel(任务)
                except (tk.TclError, ValueError):
                    pass
                setattr(self, 名, None)
        self._终止子进程()
        self._丢弃队列()
        try:
            import 拖放 as _拖放

            _拖放.释放拖放(self.根)
        except Exception:  # noqa: BLE001
            pass
        try:
            self.根.destroy()
        except tk.TclError:
            pass

    def _窗口缩放(self, 事件=None):
        """窗口尺寸变化时，按比例保住用户设定的分栏位置。

        以前这里无条件按 30% 重算，导致两个问题：
          1. 用户拖过分隔条后，点一下窗口就被还原；
          2. 拖动窗口边缘时，Tk 先按旧布局重排、120ms 后才纠正，
             视觉上像「撕裂」。

        现在：记住用户拖动后的比例（_分栏比例），缩放时按比例还原；
        用户没拖过时用默认 0.30。
        """
        if 事件 is not None and 事件.widget is not self.根:
            return
        # 防抖：拖动窗口时事件很密集，合并成一次处理，避免反复重排
        if getattr(self, "_缩放任务", None):
            try:
                self.根.after_cancel(self._缩放任务)
            except tk.TclError:
                pass
        self._缩放任务 = self.根.after(60, self._定分栏)

    def _记分栏比例(self, _e=None):
        """用户拖动分隔条后，记住下方占整栏的比例。"""
        try:
            总高 = self.分栏.winfo_height()
            if 总高 < 200:
                return
            y = self.分栏.sash_coord(0)[1]
            下 = 总高 - y
            # 比例夹在合理区间，免得拖到极端后缩放时看不到编辑区
            self._分栏比例 = max(0.12, min(0.72, 下 / float(总高)))
        except (tk.TclError, IndexError):
            pass

    def _定分栏(self):
        """把分栏放到「用户设定比例」对应的位置。

        只在启动时设默认值；之后完全跟随用户的拖动，缩放时按比例换算，
        不再每次都强制拉回 30%。
        """
        self._缩放任务 = None
        try:
            self.根.update_idletasks()
            总高 = self.分栏.winfo_height()
            if 总高 < 320:
                return
            # 中部有 minsize=220，目标位置不能越过它，否则 sash_place 会被静默拒绝
            上格最小 = 220
            下格最小 = 90
            比例 = getattr(self, "_分栏比例", None)
            if 比例 is None:
                下限 = max(130, min(190, int(总高 * 0.26)))
                上限 = max(下限, min(340, int(总高 * 0.42)))
                下 = max(下限, min(上限, int(总高 * 0.30)))
                self._分栏比例 = 下 / float(总高)
            else:
                下 = int(总高 * 比例)
            下 = max(下格最小, min(总高 - 上格最小, 下))
            目标 = 总高 - 下
            当前 = self.分栏.sash_coord(0)[1]
            if abs(当前 - 目标) > 1:
                self.分栏.sash_place(0, 0, 目标)
        except (tk.TclError, IndexError):
            pass

    def _设窗口尺寸(self):
        保存 = self.配置.get("窗口尺寸", "")
        宽 = 高 = None
        if 保存 and "x" in 保存:
            try:
                尺寸 = 保存.split("+")[0].split("x")
                宽, 高 = int(尺寸[0]), int(尺寸[1])
            except (ValueError, IndexError):
                宽 = 高 = None
        if 宽 is None or 宽 < 800 or 高 is None or 高 < 560:
            宽, 高 = 1380, 860
        屏宽 = self.根.winfo_screenwidth()
        屏高 = self.根.winfo_screenheight()
        宽 = max(min(宽, 屏宽 - 80), 900)
        高 = max(min(高, 屏高 - 100), 620)
        # 小屏（1024x600 上网本、150% 缩放后的 1280x720）上，上面的
        # 900/620 下限会把窗口撑出可用区：底边状态栏/运行输入行落到
        # 屏幕外，鼠标点不到。和 Qt 版一样，最后再按屏幕尺寸收一次。
        宽 = min(宽, 屏宽)
        高 = min(高, 屏高)
        x = max(0, (屏宽 - 宽) // 2)
        y = max(0, (屏高 - 高) // 2 - 20)
        self.根.geometry("%dx%d+%d+%d" % (宽, 高, x, y))

    def _当前尺寸(self):
        """保存窗口尺寸；窗口还没映射时返回配置里的旧值。"""
        try:
            宽 = self.根.winfo_width()
            高 = self.根.winfo_height()
        except tk.TclError:
            return self.配置.get("窗口尺寸", "1380x860")
        if 宽 < 400 or 高 < 300:
            return self.配置.get("窗口尺寸", "1380x860")
        return "%dx%d+%d+%d" % (宽, 高, self.根.winfo_rootx(), self.根.winfo_rooty())

    # —— 字体与尺寸 ——

    @staticmethod
    def _安全制表宽(宽):
        """配置/设置窗口给的制表宽统一夹到 1–16，坏值回退 4。"""
        if isinstance(宽, bool):
            return 4
        try:
            n = int(宽)
        except (TypeError, ValueError):
            return 4
        return n if 1 <= n <= 16 else 4

    def _构建字体(self):
        根 = self.根
        try:
            dpi = 根.winfo_fpixels("1i")
            根.tk.call("tk", "scaling", dpi / 72.0)
        except Exception:
            pass
        族 = 挑选等宽字体(根)
        self.等宽字体 = (族, self.字号)
        self.行号字体 = (族, max(8, self.字号 - 1))
        self.粗体 = (族, self.字号, "bold")
        测 = tkfont.Font(font=self.等宽字体)
        self.字宽 = 测.measure("0") or 8
        self.行高 = 测.metrics("linespace") or 18
        self.界面字体 = 界面字体
        # 顶栏品牌图标的实际像素边长，用来推算工具栏高度
        try:
            倍 = max(1.0, 根.winfo_fpixels("1i") / 96.0)
        except tk.TclError:
            倍 = 1.0
        self.品牌高 = int(round(26 * 倍))

    def 改字号(self, 差, 存配置=True):
        self.字号 = max(字号最小, min(字号最大, self.字号 + 差))
        self._构建字体()
        for 文档 in self.文档集:
            文档.文本.configure(
                font=self.等宽字体,
                # 字号一变，字符宽度就变；tabs 存的是像素数，不跟着重算的话
                # 同一个制表宽在界面上会比缩进参考线宽/窄一截。
                tabs=("%d" % (self.制表宽 * self.字宽,)),
            )
            文档.行号字体 = self.行号字体
            文档.加粗()
            文档._画行号()
            文档.画缩进参考线(self.显示缩进线, self.制表宽, self.主题)
            self.高亮(文档)
        控制台 = getattr(self, "控制台", None)
        if 控制台 is not None:
            控制台.configure(font=self.等宽字体)
            控制台.tag_configure("命令", font=self.等宽字体)
        self.状态("字号 %d" % self.字号)
        if 存配置:
            self.存配置()

    # —— 界面搭建 ——

    def _建界面(self):
        根 = self.根
        主题 = self.主题
        根.configure(bg=主题["窗口"])

        self.图标 = {
            "运行": 生成图标(根, "运行"),
            "停止": 生成图标(根, "停止"),
            "保存": 生成图标(根, "保存"),
            "文件夹": 生成图标(根, "文件夹"),
            "核": 界面图标尺寸(根, 16),
            "打开": 界面图标尺寸(根, 18),
            "品牌": 界面图标尺寸(根, 22),
            "设置": 生成图标(根, "设置"),
        }

        self._建标题栏()
        self._建主工具条()

        # 主体：左工具条 | 中部三栏（编辑器 + 底部运行窗口）
        self.主体 = tk.Frame(根, bg=主题["窗口"])
        self.主体.pack(fill="both", expand=True)

        self._建左工具条()

        self.分栏 = tk.PanedWindow(
            self.主体,
            orient="vertical",
            bg=主题["窗口"],
            bd=0,
            sashwidth=5,
            sashrelief="flat",
            # 拖动分隔条时不实时重排内容（松手才重排），
            # 否则每移动 1 像素就重绘一次编辑器与运行窗口，看起来像撕裂。
            opaqueresize=False,
        )
        self.分栏.pack(side="left", fill="both", expand=True)

        self.中部 = tk.Frame(self.分栏, bg=主题["窗口"])
        self.分栏.add(self.中部, stretch="always", minsize=220)

        self.中部.grid_rowconfigure(0, weight=1)
        self.中部.grid_columnconfigure(0, weight=0)
        self.中部.grid_columnconfigure(1, weight=1)
        self.中部.grid_columnconfigure(2, weight=0)
        self.中部.grid_columnconfigure(2, minsize=280)
        self._建项目树(self.中部)
        self._建编辑区(self.中部)
        self._建侧栏(self.中部)
        self._建控制台()
        self._建状态栏()
        self._建菜单()
        self.应用主题()

    # —— 顶部：集成式标题栏 + 工具条 + 左侧竖排 → 严格模仿 PyCharm 新 UI ——

    def _建标题栏(self):
        """自绘标题栏：应用标 + 菜单 + 文件名 + 搜索 + 窗口按钮。

        与 PyCharm 新 UI 一致：整条顶栏由应用自己画，Windows 原生标题栏被隐藏
        （见 _去掉原生标题栏），这样配色、圆角、图标都能统一。
        """
        主题 = self.主题
        self.标题栏 = 条 = tk.Frame(self.根, bg=主题["标题栏"], height=40)
        条.pack(side="top", fill="x")
        条.pack_propagate(False)

        # 左侧：品牌图标
        self.品牌图 = tk.Label(
            条,
            image=self.图标["品牌"] if self.图标["品牌"] else None,
            bg=主题["标题栏"],
            bd=0,
        )
        if self.图标["品牌"] is None:
            self.品牌图.configure(
                text="核",
                fg=主题["文本"],
                font=("Microsoft YaHei UI", 11, "bold"),
            )
        self.品牌图.pack(side="left", padx=(14, 10))

        # 汉堡菜单
        self.汉堡 = tk.Label(
            条,
            text="☰",
            bg=主题["标题栏"],
            fg=主题["次要文本"],
            font=("Microsoft YaHei UI", 12),
            padx=10,
            pady=4,
            cursor="hand2",
        )
        self.汉堡.pack(side="left", padx=(0, 4))
        挂提示(self.汉堡, "主菜单（文件 / 编辑 / 运行 / 视图 / 帮助）")

        # 右侧：窗口按钮（关闭 / 最大化 / 最小化），PyCharm 风格自绘
        self.窗口钮 = {}
        for 键, 字, 命令, 提示 in (
            ("关闭", "✕", self._关闭窗口, "关闭"),
            ("最大化", "□", self._切换最大化, "最大化 / 还原"),
            ("最小化", "—", self._最小化, "最小化"),
        ):
            钮 = tk.Label(
                条,
                text=字,
                bg=主题["标题栏"],
                fg=主题["次要文本"],
                font=("Microsoft YaHei UI", 10),
                width=4,
                pady=8,
                cursor="hand2",
            )
            钮.pack(side="right", padx=0)
            钮.bind("<Button-1>", lambda e, c=命令: c())
            # 悬停高亮：关闭按钮用红色，其余用灰底（与 PyCharm 一致）
            if 键 == "关闭":
                钮.bind("<Enter>", lambda e, b=钮: b.configure(bg="#C42B1C", fg="#FFFFFF"))
                钮.bind("<Leave>", lambda e, b=钮: b.configure(bg=主题["标题栏"], fg=主题["次要文本"]))
            else:
                钮.bind("<Enter>", lambda e, b=钮: b.configure(bg=主题["工具条热"]))
                钮.bind("<Leave>", lambda e, b=钮: b.configure(bg=主题["标题栏"]))
            self.窗口钮[键] = 钮

        # 搜索框（Find Anything）
        self.搜索框 = tk.Entry(
            条,
            bg=主题["面板"],
            fg=主题["文本"],
            insertbackground=主题["光标"],
            relief="flat",
            bd=0,
            highlightthickness=1,
            highlightbackground=主题["边框"],
            highlightcolor=主题["强调"],
            font=界面字体,
            width=20,
        )
        self.搜索框.pack(side="right", padx=(0, 10), pady=9, ipady=2)
        self.搜索框.bind("<Return>", lambda e: self.查找替换())
        挂提示(self.搜索框, "搜索（直接按回车打开查找框）")

        # 中间：当前文件名（替代原生标题栏的标题）
        self.标题文字 = tk.Label(
            条,
            text="核工坊",
            bg=主题["标题栏"],
            fg=主题["文本"],
            font=("Microsoft YaHei UI", 9),
            anchor="center",
        )
        self.标题文字.pack(side="left", fill="x", expand=True, padx=(10, 10))

        # 拖动标题栏移动窗口；双击最大化/还原
        for 控件 in (条, self.标题文字):
            控件.bind("<Button-1>", self._拖窗开始)
            控件.bind("<B1-Motion>", self._拖窗移动)
            控件.bind("<Double-1>", lambda e: self._切换最大化())

    # —— 自绘标题栏的窗口操作 ——

    def _拖窗开始(self, 事件):
        self._拖窗偏移 = (事件.x_root - self.根.winfo_x(), 事件.y_root - self.根.winfo_y())

    def _拖窗移动(self, 事件):
        偏移 = getattr(self, "_拖窗偏移", None)
        if not 偏移:
            return
        if self.根.state() == "zoomed":
            return
        self.根.geometry("+%d+%d" % (事件.x_root - 偏移[0], 事件.y_root - 偏移[1]))

    def _最小化(self):
        try:
            self.根.iconify()
        except tk.TclError:
            pass

    def _切换最大化(self):
        try:
            if self.根.state() == "zoomed":
                self.根.state("normal")
                self.窗口钮["最大化"].configure(text="□")
            else:
                self.根.state("zoomed")
                self.窗口钮["最大化"].configure(text="❐")
        except tk.TclError:
            pass

    def _关闭窗口(self):
        self.退出()

    def _建主工具条(self):
        """文件操作 + 运行控制 + 右侧面包屑。

        职责划分：这里放「动作」，左侧竖条管「面板开关」，
        运行窗口工具条只在有输出时才用。
        """
        主题 = self.主题
        self.主工具条 = 条 = tk.Frame(self.根, bg=主题["工具条"])
        条.pack(side="top", fill="x")

        self.按钮集 = []
        定义 = (
            ("运行", self.运行, self.图标["运行"], "运行当前文件（F5）"),
            ("停止", self.停止, self.图标["停止"], "停止运行（Shift+F5）"),
            ("保存", self.保存当前文档, self.图标["保存"], "保存当前文件（Ctrl+S）"),
            ("打开", self.打开文件, self.图标["打开"], "打开 .xht 文件（Ctrl+O）"),
            ("设置", self.打开设置, self.图标["设置"], "设置（Ctrl+,）"),
        )
        for 文本, 命令, 图标, 提示 in 定义:
            钮 = 圆角按钮(条, 文本, 命令, 主题, 图标=图标)
            钮.pack(side="left", padx=2, pady=5)
            挂提示(钮, 提示)
            self.按钮集.append(钮)

        # 右侧：面包屑（项目 / 文件 / 光标所在函数），模仿 PyCharm 的路径条
        self.面包屑 = tk.Label(
            条,
            text="",
            bg=主题["工具条"],
            fg=主题["面包屑字"],
            font=界面字体,
            anchor="e",
            padx=10,
        )
        self.面包屑.pack(side="right")

    def _建左工具条(self):
        """最左侧竖排图标条：项目 / 结构 / 对照表 / 运行 / 设置。"""
        主题 = self.主题
        self.左条 = 条 = tk.Frame(
            self.主体 if hasattr(self, "主体") else self.根,
            bg=主题["工具条"],
            width=34,
        )
        条.pack(side="left", fill="y")
        条.pack_propagate(False)
        self.左按钮 = {}
        定义 = (
            ("项目", "◱", "项目栏（Ctrl+1）", self.切换项目树),
            ("对照表", "☰", "语法对照表", self.切换对照表),
        )
        for 键, 字, 提示, 命令 in 定义:
            钮 = tk.Label(
                条,
                text=字,
                bg=主题["工具条"],
                fg=主题["面包屑字"],
                font=("Microsoft YaHei UI", 12),
                pady=7,
                cursor="hand2",
            )
            钮.pack(fill="x")
            钮.bind("<Button-1>", lambda e, c=命令: c())
            钮.bind("<Enter>", lambda e, w=钮: w.configure(bg=self.主题["工具条热"]))
            钮.bind("<Leave>", lambda e, w=钮: w.configure(bg=self.主题["工具条"]))
            挂提示(钮, 提示)
            self.左按钮[键] = 钮

        底 = tk.Frame(条, bg=主题["工具条"])
        底.pack(side="bottom", fill="x")
        for 字, 提示, 命令 in (("⚙", "设置（Ctrl+,）", self.打开设置),):
            钮 = tk.Label(
                底, text=字, bg=主题["工具条"], fg=主题["面包屑字"],
                font=("Microsoft YaHei UI", 12), pady=6, cursor="hand2",
            )
            钮.pack(fill="x")
            钮.bind("<Button-1>", lambda e, c=命令: c())
            挂提示(钮, 提示)


    def _建项目树(self, 父):
        主题 = self.主题
        self.项目框 = tk.Frame(父, bg=主题["面板2"], width=230, height=120)
        self.项目框.grid(row=0, column=0, sticky="nsew")
        self.项目框.grid_propagate(False)
        self.项目框.pack_propagate(False)
        self.项目标题 = 标题行 = tk.Frame(self.项目框, bg=主题["面板"])
        标题行.pack(fill="x")
        tk.Label(
            标题行,
            text="∨  项目",
            bg=主题["面板"],
            fg=主题["分组标题"],
            font=("Microsoft YaHei UI", 9, "bold"),
            anchor="w",
            padx=6,
            pady=5,
        ).pack(side="left")
        # PyCharm 分组标题右侧的小按钮：全部收起 / 更多
        for 字, 命令, 提示 in (
            ("⊟", self.收起项目树, "全部收起"),
            ("⋯", self.打开文件夹, "打开文件夹"),
        ):
            钮 = tk.Label(
                标题行, text=字, bg=主题["面板"], fg=主题["次要文本"],
                font=("Microsoft YaHei UI", 10), padx=5, cursor="hand2",
            )
            钮.pack(side="right")
            钮.bind("<Button-1>", lambda e, c=命令: c())
            挂提示(钮, 提示)
        self.项目路径标签 = tk.Label(
            标题行,
            text="",
            bg=主题["面板"],
            fg=主题["次要文本"],
            font=("Microsoft YaHei UI", 8),
        )
        self.项目路径标签.pack(side="right", padx=4)

        self.树样式名 = "项目树.Treeview"
        self.树 = ttk.Treeview(
            self.项目框,
            show="tree",
            selectmode="browse",
            style=self.树样式名,
            padding=(6, 2),
        )
        self.树.pack(fill="both", expand=True)
        self.树.bind("<<TreeviewOpen>>", self._展开节点)
        self.树.bind("<Double-1>", self._双击树)
        self.树.bind("<Return>", self._双击树)
        # 空目录 / 读不了的目录要有一句灰色说明，和 Qt 版保持同一种收尾。
        # Tk 的主题字典里没有 Qt 那个「禁用文本」键，用同一层的「次要文本」。
        self.树.tag_configure("提示", foreground=主题["次要文本"])
        滚动 = tk.Scrollbar(
            self.项目框,
            orient="vertical",
            command=self.树.yview,
            bg=主题["按钮"],
            troughcolor=主题["面板2"],
            activebackground=主题["按钮热"],
            bd=0,
            relief="flat",
            width=12,
        )
        滚动.pack(side="right", fill="y")
        self.树.configure(yscrollcommand=滚动.set)
        self.树滚动 = 滚动

    def 收起项目树(self):
        for 节点 in self.树.get_children(""):
            self.树.item(节点, open=False)
        self.状态("已收起项目树")

    def _建编辑区(self, 父):
        主题 = self.主题
        self.编辑框 = tk.Frame(父, bg=主题["窗口"])
        self.编辑框.grid(row=0, column=1, sticky="nsew")

        self.标签栏 = tk.Frame(self.编辑框, bg=主题["工具条"], height=38)
        self.标签栏.pack(side="top", fill="x")
        self.标签栏.pack_propagate(False)
        # 右侧留一个「新标签」按钮位，让整条底色连贯
        self.新标签钮 = tk.Label(
            self.标签栏,
            text="+",
            bg=主题["工具条"],
            fg=主题["面包屑字"],
            font=("Microsoft YaHei UI", 12),
            padx=8,
            cursor="hand2",
        )
        self.新标签钮.pack(side="right", padx=(0, 4))
        self.新标签钮.bind("<Button-1>", lambda e: self.新建())
        挂提示(self.新标签钮, "新建文件")

        # PyCharm 的编辑器面包屑：项目 › 文件 › 函数
        self.编辑面包屑 = tk.Label(
            self.编辑框,
            text="",
            bg=主题["面包屑"],
            fg=主题["面包屑字"],
            font=("Microsoft YaHei UI", 8),
            anchor="w",
            padx=10,
            pady=2,
        )
        self.编辑面包屑.pack(side="top", fill="x")

        self.编辑器容器 = tk.Frame(self.编辑框, bg=主题["编辑器"])
        self.编辑器容器.pack(fill="both", expand=True)
        self.编辑器容器.grid_rowconfigure(0, weight=1)
        self.编辑器容器.grid_columnconfigure(0, weight=1)

        self.欢迎 = tk.Frame(self.编辑器容器, bg=主题["编辑器"])
        self.欢迎.grid(row=0, column=0, sticky="nsew")
        # 用 grid 居中：place 的相对定位在编辑器被项目树挤窄后会算偏，内容会跑出可视区
        self.欢迎.grid_rowconfigure(0, weight=1)
        self.欢迎.grid_columnconfigure(0, weight=1)
        框 = tk.Frame(self.欢迎, bg=主题["编辑器"])
        框.grid(row=0, column=0)
        self.欢迎图 = 缩放图标(self.根, 72)
        if self.欢迎图 is not None:
            self.欢迎图标 = tk.Label(框, image=self.欢迎图, bg=主题["编辑器"], bd=0)
            self.欢迎图标.pack(pady=(0, 10))
        tk.Label(
            框,
            text="核语言",
            bg=主题["编辑器"],
            fg=主题["文本"],
            font=("Microsoft YaHei UI", 22, "bold"),
        ).pack()
        tk.Label(
            框,
            text="用中文写程序",
            bg=theme_safe(主题, "编辑器"),
            fg=主题["次要文本"],
            font=("Microsoft YaHei UI", 11),
        ).pack(pady=(2, 18))
        提示 = (
            "新建文件（Ctrl+N）开始写第一个核程序\n"
            "核说（“你好，世界！”）\n\n"
            "F5 运行    Ctrl+S 保存    Ctrl+O 打开"
        )
        self.欢迎提示 = tk.Label(
            框,
            text=提示,
            bg=主题["编辑器"],
            fg=主题["次要文本"],
            font=("Microsoft YaHei UI", 9),
            justify="center",
            wraplength=420,
        )
        self.欢迎提示.pack()

    def _建侧栏(self, 父):
        主题 = self.主题
        self.侧框 = tk.Frame(父, bg=主题["面板2"], width=280, height=120)
        self.侧框.grid(row=0, column=2, sticky="nsew")
        self.侧框.grid_propagate(False)
        self.侧框.pack_propagate(False)
        self.侧栏标题 = 标题行 = tk.Frame(self.侧框, bg=主题["面板"])
        标题行.pack(fill="x")
        tk.Label(
            标题行,
            text="语法对照表",
            bg=主题["面板"],
            fg=主题["文本"],
            font=("Microsoft YaHei UI", 9, "bold"),
            anchor="w",
            padx=10,
            pady=6,
        ).pack(side="left")
        self.对照搜索 = tk.Entry(
            self.侧框,
            bg=主题["编辑器"],
            fg=主题["文本"],
            relief="flat",
            bd=0,
            highlightthickness=0,
            insertbackground=主题["光标"],
            font=界面字体,
        )
        self.对照搜索.pack(fill="x", padx=8, pady=(6, 4), ipady=3)
        self.对照搜索.bind("<KeyRelease>", lambda e: self._填对照表())
        self.对照表 = tk.Text(
            self.侧框,
            bg=主题["面板2"],
            fg=主题["文本"],
            relief="flat",
            bd=0,
            highlightthickness=0,
            padx=10,
            pady=6,
            font=self.等宽字体,
            wrap="none",
            cursor="arrow",
        )
        self.对照表.pack(fill="both", expand=True)
        self.对照表.configure(state="disabled")
        self._对照标签()
        self._填对照表()

    def 主窗粗体(self):
        return ("Microsoft YaHei UI", 9, "bold")

    def _对照标签(self):
        主题 = self.主题
        表 = self.对照表
        表.tag_configure("类", foreground=主题["关键字"], font=self.主窗粗体())
        表.tag_configure("中", foreground=主题["文本"])
        表.tag_configure("号", foreground=主题["次要文本"])
        表.tag_configure("英", foreground=主题["内置"])
        表.tag_configure("说", foreground=主题["次要文本"])

    def _建控制台(self):
        主题 = self.主题
        self.下框 = tk.Frame(self.分栏, bg=主题["面板2"], height=210)
        self.下框.pack_propagate(False)

        # 运行窗口顶部：竖排工具条（重跑/停止/清空/未定义清单）+ 标签
        self.运行工具条 = 工具条 = tk.Frame(self.下框, bg=主题["面板"], width=34)
        工具条.pack(side="left", fill="y")
        工具条.pack_propagate(False)
        self.运行钮集 = []
        for 字, 命令, 提示 in (
            ("↻", self.运行, "重新运行（F5）"),
            ("✕", self.清空控制台, "清空输出"),
            ("≡", self.打开未定义清单, "未定义清单"),
        ):
            钮 = tk.Label(
                工具条, text=字, bg=主题["面板"], fg=主题["次要文本"],
                font=("Microsoft YaHei UI", 11), pady=4, cursor="hand2",
            )
            钮.pack(fill="x", pady=1)
            钮.bind("<Button-1>", lambda e, c=命令: c())
            挂提示(钮, 提示)
            self.运行钮集.append(钮)

        右区 = tk.Frame(self.下框, bg=主题["面板2"])
        右区.pack(side="left", fill="both", expand=True)

        self.输出标题行 = 标题行 = tk.Frame(右区, bg=主题["面板"])
        标题行.pack(fill="x")
        self.输出标题 = tk.Label(
            标题行,
            text="运行",
            bg=主题["面板"],
            fg=主题["文本"],
            font=("Microsoft YaHei UI", 9, "bold"),
            padx=10,
            pady=5,
        )
        self.输出标题.pack(side="left")
        间隔 = tk.Frame(标题行, bg=主题["面板"])
        间隔.pack(side="right", expand=True, fill="both")
        self.运行状态 = tk.Label(
            标题行,
            text="就绪",
            bg=主题["面板"],
            fg=主题["次要文本"],
            font=界面字体,
            padx=10,
        )
        self.运行状态.pack(side="right")

        # 输入行先占住底部，再让控制台填满剩余空间；
        # 否则控制台 expand=True 会把输入行挤出可视区域，看起来像「卡住」。
        self.输入行 = 输入行 = tk.Frame(右区, bg=主题["面板"], height=44)
        输入行.pack(side="bottom", fill="x")
        输入行.pack_propagate(False)
        self.输入提示 = tk.Label(
            输入行,
            text="输入",
            bg=主题["面板"],
            fg=主题["次要文本"],
            font=界面字体,
            padx=8,
            pady=2,
        )
        self.输入提示.pack(side="left")
        self.输入框 = tk.Entry(
            输入行,
            bg=主题["面板2"],
            fg=主题["文本"],
            insertbackground=主题["光标"],
            disabledbackground=主题["面板2"],
            disabledforeground=主题["次要文本"],
            relief="flat",
            bd=0,
            state="disabled",
            font=self.等宽字体,
        )
        self.输入框.pack(fill="x", expand=True, padx=(0, 8), pady=5)
        self.输入框.bind("<Return>", self._发送输入)
        发送钮 = tk.Label(
            输入行,
            text="发送",
            bg=主题["面板"],
            fg=主题["次要文本"],
            font=界面字体,
            padx=10,
            cursor="hand2",
        )
        发送钮.pack(side="right")
        发送钮.bind("<Button-1>", lambda e: self._发送输入())
        挂提示(发送钮, "把这一行发给正在运行的程序（回车同效）")

        self.控制台 = tk.Text(
            右区,
            bg=主题["运行条"],
            fg=主题["控制台字"],
            relief="flat",
            bd=0,
            padx=10,
            pady=6,
            font=self.等宽字体,
            wrap="word",
            state="disabled",
            cursor="arrow",
        )
        self.控制台.pack(side="top", fill="both", expand=True)
        self.控制台.tag_configure("错误", foreground=主题["错误"])
        self.控制台.tag_configure("命令", foreground=主题["命令"])
        self.控制台.tag_configure("输入", foreground=主题["输入"])
        self.控制台.tag_configure("提示", foreground=主题["强调"])
        self.控制台.tag_configure("命令", font=self.等宽字体)

        self.分栏.add(self.下框, height=210, minsize=90)

    def _建状态栏(self):
        主题 = self.主题
        条 = tk.Frame(self.根, bg=主题["状态栏"], height=26)
        条.pack(side="bottom", fill="x")
        条.pack_propagate(False)
        self.状态信息 = tk.Label(
            条, text="就绪", bg=主题["状态栏"], fg=主题["次要文本"], font=界面字体, padx=10, anchor="w",
            # 不给自然宽度：长状态文本（保存失败、文件不存在等）会把
            # 右侧「行/列、编码、缩进」整块挤出窗口。固定 1 字符宽 +
            # fill/expand 后，提示只占剩余空间，右侧信息始终保留；
            # 超出部分按 Tk Label 的 anchor="w" 截断。
            width=1,
        )
        self.状态信息.pack(side="left", fill="x", expand=True)
        # 右侧：行列、选中数、编码、缩进、语言（模仿 PyCharm 状态栏的密集信息）
        self.位置信息 = tk.Label(
            条, text="行 1，列 1", bg=主题["状态栏"], fg=主题["次要文本"], font=界面字体, padx=8
        )
        self.位置信息.pack(side="right")
        self.分隔1 = tk.Label(
            条, text="│", bg=主题["状态栏"], fg=主题["边框"], font=界面字体
        )
        self.分隔1.pack(side="right")
        self.编码信息 = tk.Label(
            条, text="UTF-8", bg=主题["状态栏"], fg=主题["次要文本"], font=界面字体, padx=8
        )
        self.编码信息.pack(side="right")
        self.缩进信息 = tk.Label(
            条, text="空格 4", bg=主题["状态栏"], fg=主题["次要文本"], font=界面字体, padx=8
        )
        self.缩进信息.pack(side="right")
        self.语言信息 = tk.Label(
            条, text="核语言", bg=主题["状态栏"], fg=主题["次要文本"], font=界面字体, padx=8
        )
        self.语言信息.pack(side="right")
        self.状态条 = 条

    def _建菜单(self):
        主题 = self.主题
        菜单栏 = tk.Menu(self.根, tearoff=0, bg=主题["面板"], fg=主题["文本"], font=界面字体)
        # 圆角风格：不占用窗口顶部一条系统菜单，改由标题栏的 ≡ 汉堡按钮弹出
        if self.配置.get("隐藏菜单栏", True):
            self.根.configure(menu="")
        else:
            self.根.configure(menu=菜单栏)

        文件 = tk.Menu(菜单栏, tearoff=0, font=界面字体)
        文件.add_command(label="新建", accelerator="Ctrl+N", command=self.新建)
        文件.add_command(label="打开…", accelerator="Ctrl+O", command=self.打开文件)
        文件.add_command(label="打开文件夹…", command=self.打开文件夹)
        文件.add_separator()
        文件.add_command(label="保存", accelerator="Ctrl+S", command=self.保存当前文档)
        文件.add_command(label="另存为…", accelerator="Ctrl+Shift+S", command=self.另存为)
        文件.add_separator()
        self.最近菜单 = tk.Menu(文件, tearoff=0, font=界面字体)
        文件.add_cascade(label="最近打开", menu=self.最近菜单)
        self._填最近菜单()
        文件.add_separator()
        文件.add_command(label="关闭标签", accelerator="Ctrl+W", command=self.关闭当前)
        文件.add_command(label="退出", command=self.退出)
        菜单栏.add_cascade(label="文件", menu=文件)

        编辑 = tk.Menu(菜单栏, tearoff=0, font=界面字体)
        编辑.add_command(label="撤销", accelerator="Ctrl+Z", command=self.撤销)
        编辑.add_command(label="重做", accelerator="Ctrl+Y", command=self.重做)
        编辑.add_separator()
        编辑.add_command(label="剪切", accelerator="Ctrl+X", command=self.剪切)
        编辑.add_command(label="复制", accelerator="Ctrl+C", command=self.复制)
        编辑.add_command(label="粘贴", accelerator="Ctrl+V", command=self.粘贴)
        编辑.add_command(label="全选", accelerator="Ctrl+A", command=self.全选)
        编辑.add_separator()
        编辑.add_command(label="查找 / 替换…", accelerator="Ctrl+F", command=self.查找替换)
        编辑.add_command(label="转到行…", accelerator="Ctrl+G", command=self.转到行)
        编辑.add_command(label="注释 / 取消注释", accelerator="Ctrl+/", command=self.注释切换)
        菜单栏.add_cascade(label="编辑", menu=编辑)

        运行 = tk.Menu(菜单栏, tearoff=0, font=界面字体)
        运行.add_command(label="运行", accelerator="F5", command=self.运行)
        运行.add_command(label="停止", accelerator="Shift+F5", command=self.停止)
        运行.add_separator()
        运行.add_command(label="检查语法", accelerator="F9", command=self.检查语法)
        运行.add_command(label="查看未定义清单", command=self.打开未定义清单)
        菜单栏.add_cascade(label="运行", menu=运行)

        视图 = tk.Menu(菜单栏, tearoff=0, font=界面字体)
        self.主题变量 = tk.StringVar(value=self.主题["名"])
        视图.add_radiobutton(label="深色主题", value="深色", variable=self.主题变量, command=lambda: self.换主题("深色"))
        视图.add_radiobutton(label="浅色主题", value="浅色", variable=self.主题变量, command=lambda: self.换主题("浅色"))
        视图.add_separator()
        视图.add_command(label="增大字号", accelerator="Ctrl+滚轮", command=lambda: self.改字号(1))
        视图.add_command(label="减小字号", command=lambda: self.改字号(-1))
        视图.add_separator()
        self.行号变量 = tk.BooleanVar(value=self.显示行号)
        视图.add_checkbutton(label="显示行号", variable=self.行号变量, command=self.切换行号)
        self.项目变量 = tk.BooleanVar(value=self.显示项目树)
        视图.add_checkbutton(label="项目窗口", variable=self.项目变量, command=self.切换项目树)
        self.对照变量 = tk.BooleanVar(value=self.显示对照表)
        视图.add_checkbutton(label="语法对照表", variable=self.对照变量, command=self.切换对照表)
        self.缩进线变量 = tk.BooleanVar(value=self.显示缩进线)
        视图.add_checkbutton(label="缩进参考线", variable=self.缩进线变量, command=self.切换缩进线)
        菜单栏.add_cascade(label="视图", menu=视图)

        帮助 = tk.Menu(菜单栏, tearoff=0, font=界面字体)
        帮助.add_command(label="语法速查", command=self.显示速查)
        帮助.add_command(label="打开说明文档", command=self.打开说明)
        帮助.add_separator()
        帮助.add_command(label="版本历史", command=self.版本历史)
        帮助.add_separator()
        帮助.add_command(label="关于核工坊", command=self.关于)
        菜单栏.add_cascade(label="帮助", menu=帮助)
        self.主菜单 = 菜单栏
        self.汉堡.bind("<Button-1>", self._弹主菜单)

    def _弹主菜单(self, 事件):
        """点 ≡ 在按钮下方弹出完整菜单（PyCharm 新 UI 的汉堡菜单）。"""
        菜单 = getattr(self, "主菜单", None)
        if 菜单 is None:
            return
        try:
            菜单.tk_popup(事件.x_root, 事件.y_root)
        finally:
            菜单.grab_release()

    def 打开设置(self, _事件=None):
        """打开独立设置弹窗。"""
        try:
            import 设置窗口
        except ImportError as e:
            self.状态("设置窗口不可用：%s" % e)
            return
        窗 = getattr(self, "_设置窗", None)
        if 窗 is not None and 窗.winfo_exists():
            窗.lift()
            窗.focus_force()
            return
        try:
            self._设置窗 = 设置窗口.设置窗口(self)
            self.wait_window(self._设置窗)
        except Exception as e:  # noqa: BLE001
            # 主题/字体初始化或 Tk 控件创建失败时，异常不能从菜单回调
            # 直接甩到控制台（用户只会看到「设置点不开」）。
            self.状态("设置窗口打开失败：%s" % e)
            self._设置窗 = None
            return
        if getattr(self._设置窗, "结果", False):
            self.状态("设置已保存")

    # —— 主题 ——

    def 应用主题(self):
        主题 = self.主题
        根 = self.根
        根.configure(bg=主题["窗口"])
        样式 = ttk.Style()
        try:
            样式.theme_use("clam")
        except tk.TclError:
            pass
        样式.configure(
            ".",
            background=主题["面板"],
            foreground=主题["文本"],
            fieldbackground=主题["编辑器"],
            bordercolor=主题["边框"],
            lightcolor=主题["面板"],
            darkcolor=主题["面板"],
            troughcolor=主题["窗口"],
            font=界面字体,
        )
        样式.configure(
            self.树样式名,
            background=主题["面板2"],
            fieldbackground=主题["面板2"],
            foreground=主题["文本"],
            bordercolor=主题["边框"],
            font=界面字体,
            rowheight=22,
        )
        样式.map(
            self.树样式名,
            background=[("selected", 主题["选中行"])],
            # 不能写死 #ffffff：浅色主题的选中行是 #D5E5FF，白字几乎看不见。
            foreground=[("selected", 主题["选中行字"])],
        )
        样式.configure(
            "TScrollbar",
            background=主题["按钮"],
            troughcolor=主题["窗口"],
            bordercolor=主题["窗口"],
            # clam 主题的滚动条由 lightcolor/darkcolor 决定滑块明暗，
            # 不设这两项，浅色下会出现整条黑色滑块。
            lightcolor=主题["按钮"],
            darkcolor=主题["按钮"],
            arrowcolor=主题["次要文本"],
            relief="flat",
            gripcount=0,
        )
        样式.map(
            "TScrollbar",
            background=[("active", 主题["按钮热"]), ("pressed", 主题["按钮热"])],
            arrowcolor=[("active", 主题["文本"])],
        )
        # clam 主题里滚动条滑块由 Vertical.Scrollbar.thumb 元素绘制，
        # 只设 TScrollbar 的 background 不足以改到它，浅色下会留一条黑滑块。
        样式.configure(
            "Vertical.TScrollbar",
            background=主题["按钮"],
            troughcolor=主题["窗口"],
            bordercolor=主题["窗口"],
            lightcolor=主题["按钮"],
            darkcolor=主题["按钮"],
            arrowcolor=主题["次要文本"],
            relief="flat",
            gripcount=0,
        )
        样式.configure(
            "Horizontal.TScrollbar",
            background=主题["按钮"],
            troughcolor=主题["窗口"],
            bordercolor=主题["窗口"],
            lightcolor=主题["按钮"],
            darkcolor=主题["按钮"],
            arrowcolor=主题["次要文本"],
            relief="flat",
            gripcount=0,
        )
        样式.map(
            "Vertical.TScrollbar",
            background=[("active", 主题["按钮热"]), ("pressed", 主题["按钮热"])],
        )
        样式.map(
            "Horizontal.TScrollbar",
            background=[("active", 主题["按钮热"]), ("pressed", 主题["按钮热"])],
        )
        # 滑块本体的着色：不同 ttk 版本对元素名的写法不同，逐个尝试。
        for 元素 in (
            "Vertical.Scrollbar.thumb",
            "Horizontal.Scrollbar.thumb",
        ):
            try:
                样式.configure(
                    元素,
                    background=主题["按钮"],
                    lightcolor=主题["按钮"],
                    darkcolor=主题["按钮"],
                    bordercolor=主题["窗口"],
                    relief="flat",
                )
            except tk.TclError:
                pass
        样式.configure("TPanedwindow", background=主题["窗口"])
        # 分隔条（Sash）必须给 background，否则 clam 主题会用默认深色，
        # 浅色主题下会在编辑器与对照表之间留一条黑柱。
        样式.configure(
            "Sash",
            sashthickness=5,
            gripcount=0,
            background=主题["窗口"],
            bordercolor=主题["窗口"],
            lightcolor=主题["窗口"],
            darkcolor=主题["窗口"],
        )
        样式.map("Sash", background=[("active", 主题["强调"])])
        self.根.option_add("*Menu.background", 主题["面板"])
        self.根.option_add("*Menu.foreground", 主题["文本"])
        self.根.option_add("*Menu.activeBackground", 主题["强调"])
        self.根.option_add("*Menu.activeForeground", "#ffffff")
        for 框 in (self.项目框, self.侧框, self.下框):
            框.configure(bg=主题["面板2"])
        for 框 in (self.编辑框, self.中部, self.主体, self.编辑器容器):
            框.configure(bg=主题["窗口"])
        for 框 in (self.标签栏, self.主工具条, self.左条):
            框.configure(bg=主题["工具条"])
        for 框 in (self.标题栏,):
            框.configure(bg=主题["标题栏"])
        for 框 in (self.输出标题行, self.输入行, self.项目标题, self.侧栏标题):
            框.configure(bg=主题["面板"])
        self.编辑面包屑.configure(bg=主题["面包屑"], fg=主题["面包屑字"])
        self.面包屑.configure(bg=主题["工具条"], fg=主题["面包屑字"])
        self.品牌图.configure(bg=主题["标题栏"])
        self.汉堡.configure(bg=主题["标题栏"], fg=主题["次要文本"])
        self.搜索框.configure(
            bg=主题["面板2"], fg=主题["文本"], insertbackground=主题["光标"]
        )
        for 钮 in self.左按钮.values():
            钮.configure(bg=主题["工具条"], fg=主题["面包屑字"])
        for 钮 in getattr(self, "运行钮集", []):
            钮.configure(bg=主题["面板"], fg=主题["面包屑字"])
        self.运行工具条.configure(bg=主题["面板"])
        self.标签栏.configure(bg=主题["工具条"])
        if hasattr(self, "新标签钮"):
            self.新标签钮.configure(bg=主题["工具条"], fg=主题["面包屑字"])
        for 分隔 in (getattr(self, "分隔1", None),):
            if 分隔 is not None:
                分隔.configure(bg=主题["状态栏"], fg=主题["边框"])
        self.欢迎.configure(bg=主题["编辑器"])
        for 子 in self.欢迎.winfo_children():
            子.configure(bg=主题["编辑器"])
            for 孙 in 子.winfo_children():
                孙.configure(bg=主题["编辑器"])
        self.控制台.configure(
            bg=主题["运行条"], fg=主题["控制台字"], insertbackground=主题["光标"]
        )
        self.控制台.tag_configure("错误", foreground=主题["错误"])
        self.控制台.tag_configure("命令", foreground=主题["命令"])
        self.控制台.tag_configure("输入", foreground=主题["输入"])
        self.控制台.tag_configure("提示", foreground=主题["强调"])
        self.对照表.configure(bg=主题["面板2"], fg=主题["文本"])
        self._对照标签()
        self.输入框.configure(
            bg=主题["面板2"],
            fg=主题["文本"],
            disabledbackground=主题["面板2"],
            disabledforeground=主题["次要文本"],
            insertbackground=主题["光标"],
        )
        self.对照搜索.configure(
            bg=主题["编辑器"], fg=主题["文本"], insertbackground=主题["光标"]
        )
        for 条 in (self.状态条,):
            条.configure(bg=主题["状态栏"])
            for 子 in 条.winfo_children():
                子.configure(bg=主题["状态栏"], fg=主题["次要文本"])
        for 钮 in self.按钮集:
            钮.换主题(主题)
        for 行框 in (self.项目标题, self.侧栏标题, self.输出标题行, self.输入行):
            for 孙 in 行框.winfo_children():
                try:
                    孙.configure(bg=主题["面板"])
                except tk.TclError:
                    pass
        self.输入框.configure(
            bg=主题["编辑器"], fg=主题["文本"], insertbackground=主题["光标"]
        )
        for 文档 in self.文档集:
            文档.换主题()
            try:
                文档.文本.tag_configure("缩进线", foreground=主题["缩进线"])
            except tk.TclError:
                pass
        刷新滚动条 = getattr(self, "树滚动", None)
        if 刷新滚动条 is not None:
            try:
                刷新滚动条.configure(
                    bg=主题["按钮"],
                    troughcolor=主题["面板2"],
                    activebackground=主题["按钮热"],
                )
            except tk.TclError:
                pass
        self._刷新标签外观()
        self.输出标题.configure(bg=主题["面板"])
        self.运行状态.configure(bg=主题["面板"], fg=主题["次要文本"])
        树 = getattr(self, "树", None)
        if 树 is not None:
            try:
                # 项目树里的「（文件夹读不了）」「（空目录）」提示项用的是
                # Treeview tag 颜色，换主题时不会自动跟着变，浅色主题下会糊成浅灰。
                树.tag_configure("提示", foreground=主题["次要文本"])
            except tk.TclError:
                pass

    def 换主题(self, 名):
        self.主题 = 主题集.get(名, 深色)
        self.应用主题()
        self._填对照表()
        # 窗口圆角与标题栏染色只在启动时做过一次，切主题后必须重做，
        # 否则浅色主题下标题栏仍是深色，看着像「主题没生效」。
        self._应用窗口圆角()
        设窗口图标(self.根)
        self.状态("已切换到%s主题" % self.主题["名"])
        self.存配置()

    # —— 文档管理 ——

    def 新建(self):
        文档 = 编辑器(self, None)
        文档.置文本("")
        self.文档集.append(文档)
        文档.grid(row=0, column=0, sticky="nsew")
        文档.grid_remove()
        self._建标签(文档)
        self.显示文档(文档)
        return 文档

    def _建标签(self, 文档):
        """圆角标签页：Canvas 画圆角底衬，文字与关闭按钮叠在上面。"""
        主题 = self.主题
        片 = tk.Canvas(
            self.标签栏,
            bg=主题["工具条"],
            highlightthickness=0,
            bd=0,
            height=32,
            cursor="hand2",
        )
        片.pack(side="left", padx=(2, 2), pady=(4, 2))

        名 = tk.Label(
            片,
            text=文档.显示名() if hasattr(文档, "显示名") else self._文档名(文档),
            bg=主题["工具条"],
            fg=主题["次要文本"],
            font=界面字体,
            bd=0,
        )
        关 = tk.Label(
            片,
            text="×",
            bg=主题["工具条"],
            fg=主题["次要文本"],
            font=("Microsoft YaHei UI", 10),
            cursor="hand2",
        )
        文档.标签片 = 片
        文档.标签名 = 名
        文档.关闭钮 = 关
        文档.标签底线 = None
        文档.标签画布 = 片
        self._排标签内容(文档, 选中=False)

        名.bind("<Button-1>", lambda e, d=文档: self.显示文档(d))
        片.bind("<Button-1>", lambda e, d=文档: self.显示文档(d))
        关.bind("<Button-1>", lambda e, d=文档: self.关闭文档(d))
        挂提示(关, "关闭")

    def _排标签内容(self, 文档, 选中=False):
        """按当前文件名计算宽度，重画圆角底衬并摆放文字/关闭按钮。"""
        主题 = self.主题
        片 = 文档.标签画布
        名 = 文档.标签名
        关 = 文档.关闭钮
        文本 = self._文档名(文档)
        名.configure(text=文本)
        测 = tkfont.Font(font=界面字体)
        文字宽 = 测.measure(文本)
        宽 = 文字宽 + 46
        高 = 32
        片.configure(width=宽)

        底 = 主题["编辑器"] if 选中 else 主题["工具条"]
        字 = 主题["文本"] if 选中 else 主题["次要文本"]
        片.configure(bg=主题["工具条"])
        名.configure(bg=底, fg=字)
        关.configure(bg=底, fg=字 if 选中 else 主题["面包屑字"])

        片.delete("all")
        if 选中:
            圆角.圆角矩形(
                片, 0, 0, 宽 - 1, 高 - 1, 主题.get("圆角小", 6) + 3,
                fill=底, outline=""
            )
            # 选中标签的底部高亮条
            片.create_rectangle(
                7, 高 - 3, 宽 - 7, 高 - 1,
                fill=主题["标签选中底线"], outline=""
            )
        名.place(x=11, y=6)
        关.place(x=宽 - 24, y=4)

    def _文档名(self, 文档):
        if 文档.文件路径:
            名 = os.path.basename(文档.文件路径)
        else:
            名 = "未命名"
        名 = 名 + ("*" if 文档.已改 else "")
        return 名

    def 刷新标签(self, 文档):
        选中 = 文档 is self.当前
        self._排标签内容(文档, 选中)
        self._刷新标题()

    def _刷新标签外观(self):
        for 文档 in self.文档集:
            self.刷新标签(文档)

    def _刷新标题(self):
        名 = self._文档名(self.当前) if self.当前 else ""
        名 = 名.rstrip("*")
        已改 = " ●" if (self.当前 and self.当前.已改) else ""
        完整 = "%s v%s — %s%s" % (标题, 内核.版本, 名 or "未打开文件", 已改)
        # 原生标题栏已隐藏，这里主要供任务栏与 Alt+Tab 显示
        self.根.title(完整)
        # 自绘标题栏显示「文件名 · 版本」，与 PyCharm 一致（文件名在前）
        标 = getattr(self, "标题文字", None)
        if 标 is not None and 标.winfo_exists():
            try:
                标.configure(text="%s%s" % (名 or "核工坊", 已改))
            except tk.TclError:
                pass

    def 当前编辑器(self):
        return self.当前

    def 显示文档(self, 文档):
        if 文档 not in self.文档集:
            return
        for d in self.文档集:
            d.grid_remove()
        if getattr(self, "欢迎", None) is not None:
            self.欢迎.grid_remove()
        文档.grid()
        文档.lift()
        文档.文本.focus_set()
        self.当前 = 文档
        self._刷新标签外观()
        self.高亮(文档)
        文档._画行号()
        # 高亮关掉时 高亮() 会直接返回，缩进参考线需要在这里单独补一次；
        # 否则「关了自动高亮再切标签」，新标签上一条缩进线都没有。
        self._画缩进线(文档)
        self.更新状态栏()

    def _显示欢迎(self):
        """回到欢迎页。

        Tk 在「多个文档叠在同一格、逐个销毁」之后不会自动把幸存控件重新
        映射，这里显式 remove + grid 并立刻走一次 idle，保证欢迎页可见。
        """
        欢 = getattr(self, "欢迎", None)
        if 欢 is None:
            return
        欢.grid_remove()
        欢.grid(row=0, column=0, sticky="nsew")
        欢.lift()
        try:
            self.根.update_idletasks()
        except tk.TclError:
            return
        if not 欢.winfo_ismapped():
            欢.grid_remove()
            欢.grid(row=0, column=0, sticky="nsew")

    def 关闭文档(self, 文档, 强制=False):
        if 文档.已改 and not 强制:
            答案 = messagebox.askyesnocancel(
                "保存确认", "“%s”已修改，要保存吗？" % (文档.文件路径 or "未命名"), parent=self.根
            )
            if 答案 is None:
                return False
            if 答案:
                # 保存失败（只读目录、盘满、路径失效）时不能继续关 ——
                # 否则刚弹完「保存失败」，标签却照样消失，改动彻底没了。
                # Qt 版一直是这么挡的（关闭文档 → 保存失败 → return False）。
                if not self.保存(文档, 弹窗=True):
                    return False
        # 关掉的正是正在运行的那个文件：先停掉，别留下没人管的子进程
        if (
            self.进程 is not None
            and self.进程.poll() is None
            and 文档.文件路径
            and getattr(self, "当前运行文件", None) == 文档.文件路径
        ):
            self.停止()
        # 该文档若还有待执行的高亮任务，先取消，避免回调打在已销毁的控件上
        if getattr(self, "_高亮文档", None) is 文档 and self._高亮任务 is not None:
            try:
                self.根.after_cancel(self._高亮任务)
            except tk.TclError:
                pass
            self._高亮任务 = None
            self._高亮文档 = None
        索引 = self.文档集.index(文档)
        self.文档集.remove(文档)
        文档.标签片.destroy()
        文档.destroy()
        if self.当前 is 文档:
            self.当前 = None
            if self.文档集:
                下一个 = self.文档集[min(索引, len(self.文档集) - 1)]
                self.显示文档(下一个)
            else:
                self._显示欢迎()
                self._刷新标题()
                self.更新状态栏()
        else:
            self._刷新标签外观()
        return True

    def 关闭当前(self):
        if self.当前:
            self.关闭文档(self.当前)

    # —— 文件操作 ——

    def _初始打开(self):
        for 文档 in list(self.文档集):
            self.关闭文档(文档, 强制=True)
        if not self.显示项目树:
            self._藏项目树()
        if not self.显示对照表:
            self._藏对照表()
        self._装载项目树(self.项目目录)
        参数 = [a for a in sys.argv[1:] if a and os.path.exists(a)]
        打开过 = False
        # 和 Qt 版一样处理「打开方式」传进来的所有路径：多个文件逐个开，
        # 文件夹则切项目。旧版只认第一个文件，其余参数被无声丢掉。
        for 路径 in 参数:
            if os.path.isdir(路径):
                目录 = 规范化路径(路径)
                self.项目目录 = 目录
                self._持久项目目录 = 目录
                self._装载项目树(目录)
            elif os.path.isfile(路径):
                if self.打开(路径) is not None:
                    打开过 = True
        if not 打开过 and not 参数 and self.最近:
            候选 = self.最近[0]
            if os.path.isfile(候选):
                self.打开(候选)

    def 打开(self, 路径):
        路径 = 规范化路径(路径)
        目标规范 = 界面核心.规范路径(路径)
        for 文档 in self.文档集:
            文档规范 = 界面核心.规范路径(文档.文件路径) if 文档.文件路径 else None
            if 文档规范 is not None and 文档规范 == 目标规范:
                # 和 Qt 版一致：标签已经开着，但磁盘文件可能被别的程序改过。
                # 以前这里直接切标签，编辑区还是旧内容，用户以为看到的是最新文件。
                记录 = getattr(文档, "_磁盘签名", None)
                现在 = self._取磁盘签名(文档.文件路径)
                if 记录 is not None and 现在 is None:
                    self.状态("文件已不存在，标签里仍是打开时的内容：%s"
                              % os.path.basename(文档.文件路径))
                elif 记录 is not None and 现在 != 记录:
                    答 = messagebox.askyesnocancel(
                        "磁盘上的文件已修改",
                        "“%s”在打开期间被其他程序改过。\n\n"
                        "是：重新加载磁盘内容（会丢掉编辑器里未保存的修改）\n"
                        "否：保留当前编辑器内容\n取消：不切换"
                        % os.path.basename(文档.文件路径),
                        parent=self.根, default=messagebox.NO,
                    )
                    if 答 is None:
                        return None
                    if 答:
                        try:
                            # 重新加载会把内容替换进编辑器，后续保存按这份内容
                            # 写回；解不出的字节不能被替换符静默吃掉。
                            新内容, 新编码 = 内核.读源码(
                                文档.文件路径, 返回编码=True, 严格=True)
                        except (OSError, UnicodeDecodeError) as e:
                            self.状态("重新加载失败：%s" % 内核.读失败说明(
                                e, 文档.文件路径))
                        else:
                            if "\x00" in 新内容:
                                self.状态("重新加载失败：磁盘上已不是文本文件")
                            else:
                                文档.编码 = 新编码
                                文档.行尾 = 界面核心.认行尾(新内容)
                                文档.置文本(新内容.replace("\r\n", "\n").replace("\r", "\n"))
                                文档.已改 = False
                                文档.文本.edit_modified(False)
                                文档._磁盘签名 = 现在
                                self.刷新标签(文档)
                                self.状态("已重新加载 %s" % os.path.basename(文档.文件路径))
                self.显示文档(文档)
                self._加最近(路径)
                return 文档
        if not os.path.isfile(路径):
            # 文件不存在属于可预期的输入错误，不该弹模态框打断用户
            self.状态("文件不存在：%s" % 路径)
            return None
        try:
            # 严格解码：打开后用户可能直接保存；用 U+FFFD 兜底会把
            # 原始字节永久改坏。认不出编码就拒绝打开，交给下面中文说明。
            内容, 编码 = 内核.读源码(路径, 返回编码=True, 严格=True)
        except (OSError, UnicodeDecodeError) as e:
            self.状态("打不开文件：%s" % 内核.读失败说明(e, 路径))
            return None
        # 严格解码之后 NUL 仍要单独拦：纯 ASCII 控制字节的二进制
        # （.exe/.png 头部）能过 UTF-8，但不是源码。
        if "\x00" in 内容:
            self.状态("这不是文本文件，打不开：%s" % os.path.basename(路径))
            return None
        文档 = 编辑器(self, 路径)
        # 记住原编码与原行尾，保存时按原样写回（Qt 版 0.2.7 已修，这里跟上）。
        # 不记的话：打开 GBK 文件改一个字保存 → 整份被转成 UTF-8，
        # 打开 CRLF 文件改一个字保存 → 整份行尾变 LF，git 里「每行都改了」。
        文档.编码 = 编码
        文档.行尾 = 界面核心.认行尾(内容)
        文档._磁盘签名 = self._取磁盘签名(路径)
        self.文档集.append(文档)
        文档.grid(row=0, column=0, sticky="nsew")
        文档.grid_remove()
        文档.置文本(内容.replace("\r\n", "\n").replace("\r", "\n"))
        self._建标签(文档)
        self.显示文档(文档)
        self._加最近(路径)
        self.状态("已打开 %s" % os.path.basename(路径))
        return 文档

    def 打开文件(self):
        # 项目目录被删/改名时不要把对话框的 initialdir 指向一个不存在的路径。
        初始 = self.项目目录 if os.path.isdir(self.项目目录 or "") else os.path.expanduser("~")
        路径 = filedialog.askopenfilename(
            parent=self.根,
            title="打开核语言文件",
            initialdir=初始,
            # 与 Qt 版、项目树、拖放保持同一份「能打开哪些文件」的口径：
            # 只列 *.xht 时，说明.md / 核.py 在对话框里看不见，
            # 用户只能切「所有文件」才找得到，像是打不开。
            filetypes=[
                ("核语言源文件", "*.xht"),
                ("可编辑的文本", " ".join(
                    "*" + _后 for _后 in 界面核心.可打开后缀 if _后 != ".xht")),
                ("所有文件", "*.*"),
            ],
        )
        if 路径:
            self.打开(路径)

    def 打开文件夹(self):
        起点 = self.项目目录 if os.path.isdir(self.项目目录 or "") else os.path.expanduser("~")
        目录 = filedialog.askdirectory(parent=self.根, title="选择项目文件夹", initialdir=起点)
        if 目录:
            self.项目目录 = 规范化路径(目录)
            self._持久项目目录 = self.项目目录
            self._装载项目树(self.项目目录)
            self.状态("项目：%s" % self.项目目录)
            self.存配置()

    @staticmethod
    def _取磁盘签名(路径):
        """(mtime_ns, size)；不存在/无权限返回 None。口径见 界面核心。"""
        return 界面核心.取磁盘签名(路径)

    def 保存(self, 文档=None, 弹窗=False):
        """保存文档。

        参数 `弹窗` 决定保存失败时是否弹模态错误框：
        只有用户亲手点保存才弹；自动保存、批量操作等场景一律只写状态栏，
        否则一个模态框会把无人值守的流程永久挂住。
        """
        文档 = 文档 or self.当前
        if 文档 is None:
            return False
        if not 文档.文件路径:
            return self.另存为(文档, 弹窗=弹窗)
        路径 = 文档.文件路径
        # 和 Qt 版同一条保护：保存前先看磁盘有没有被别人改过。
        # 以前 Tk 版完全没有这一层，在别的编辑器里改过同一个文件，回来
        # Ctrl+S 就无声覆盖，没有任何提示。
        磁盘记录 = getattr(文档, "_磁盘签名", None)
        现在签名 = self._取磁盘签名(路径)
        if 弹窗 and 磁盘记录 is not None:
            if 现在签名 is None:
                答 = messagebox.askyesnocancel(
                    "原文件已不存在",
                    "“%s”已经被删除、改名或移动。\n\n"
                    "是：在原路径重新创建\n否：另存为别的文件\n取消：不保存"
                    % os.path.basename(路径),
                    parent=self.根, default=messagebox.NO,
                )
                if 答 is None:
                    self.状态("保存已取消（原文件已不存在）")
                    return False
                if 答 is False:
                    return self.另存为(文档, 弹窗=True)
            elif 现在签名 != 磁盘记录:
                答 = messagebox.askyesnocancel(
                    "磁盘上的文件已修改",
                    "“%s”在编辑期间被其他程序改过。\n\n"
                    "是：用当前内容覆盖磁盘\n否：另存为别的文件\n取消：不保存"
                    % os.path.basename(路径),
                    parent=self.根, default=messagebox.NO,
                )
                if 答 is None:
                    self.状态("保存已取消（磁盘上的文件已被外部修改）")
                    return False
                if 答 is False:
                    return self.另存为(文档, 弹窗=True)
        # 写盘统一走 内核.写源码文件（原子写 / 原编码 / 原行尾 /
        # UTF-16·UTF-32 的字节序与 BOM）—— 与 Qt 版同一份实现。
        编码 = getattr(文档, "编码", "utf-8") or "utf-8"
        行尾 = getattr(文档, "行尾", "\n") or "\n"
        成功, 实编码, 换编码, 错误 = 内核.写源码文件(
            路径, 文档.取文本(), 编码=编码, 行尾=行尾
        )
        if not 成功:
            self.状态(错误 or "保存失败")
            self.控制台追加((错误 or "保存失败") + "\n", "错误")
            if 弹窗:
                messagebox.showerror("保存失败", 错误 or "写入失败", parent=self.根)
            return False
        if 换编码:
            # 只有**写成功之后**才把文档编码改成实际写下去的编码。
            # 以前放在失败判断之前：写盘失败（只读、磁盘满、路径变文件夹）
            # 时文档已经悄悄记成 UTF-8，用户重试一次就把原 GBK 文件改成了
            # UTF-8 —— 文件没保存成功，编码却已经变了。Qt 版同样只在这时改。
            文档.编码 = 实编码
        文档.已改 = False
        文档.文本.edit_modified(False)
        文档._磁盘签名 = self._取磁盘签名(路径)
        self.刷新标签(文档)
        if 换编码:
            # 和 Qt 版同一个理由：两条提示落同一个状态栏，后一条会把
            # 「编码已改」盖掉，用户永远看不到编码变了这件事。
            self.状态(
                "已保存 %s（原编码 %s 存不下这些字符，已改写为 UTF-8）"
                % (os.path.basename(文档.文件路径), 换编码)
            )
        else:
            self.状态("已保存 %s" % os.path.basename(文档.文件路径))
        return True

    def 另存为(self, 文档=None, 弹窗=True):
        文档 = 文档 or self.当前
        if 文档 is None:
            return False
        初名 = os.path.basename(文档.文件路径) if 文档.文件路径 else "未命名.xht"
        原后缀 = os.path.splitext(初名)[1] or 内核.扩展名
        # 同 Qt 版：项目目录不存在时退回文档原目录，再退回用户主目录。
        默认目录 = self.项目目录
        if not os.path.isdir(默认目录 or ""):
            原目录 = os.path.dirname(文档.文件路径) if 文档.文件路径 else ""
            默认目录 = 原目录 if 原目录 and os.path.isdir(原目录) else os.path.expanduser("~")
        路径 = filedialog.asksaveasfilename(
            parent=self.根,
            title="另存为",
            initialdir=默认目录,
            initialfile=初名,
            defaultextension=原后缀,
            filetypes=[
                ("核语言源文件", "*.xht"),
                ("可编辑的文本", " ".join(
                    "*" + _后 for _后 in 界面核心.可打开后缀 if _后 != ".xht")),
                ("所有文件", "*.*"),
            ],
        )
        if not 路径:
            return False
        路径 = 规范化路径(路径)
        # 与 Qt 版同一条：文件名结尾的点/空格在 Windows 上会被系统
        # 悄悄吃掉，标签里的路径和磁盘上的实际名字会对不上。
        if 路径.endswith((".", " ")):
            messagebox.showerror(
                "保存失败",
                "文件名结尾不能是点或空格（Windows 会把它悄悄吃掉）。\n"
                "请换一个名字。",
                parent=self.根,
            )
            self.状态("保存失败：文件名结尾是点或空格")
            return False
        # 目标其实是文件夹时先拦掉：继续走会先弹「要覆盖吗」，用户点「是」
        # 之后写盘必然失败，只得到一句含糊的「保存失败」。Qt 版同样先拦。
        if os.path.isdir(路径):
            messagebox.showerror(
                "保存失败", "「%s」是一个文件夹，不能当文件名用。" % 路径,
                parent=self.根,
            )
            self.状态("保存失败：目标是文件夹")
            return False
        # 目标是另一个标签已经打开的文件 → 拒绝（Qt P1-4 同规则）：
        # 覆盖后磁盘是这份内容，另一个标签还显示旧内容，接下来谁保存谁覆盖，
        # 磁盘和标签从此对不上。这里不替用户做选择，直接提示换名/关标签。
        占了 = None
        目标规范 = 界面核心.规范路径(路径)
        for 别的 in self.文档集:
            if 别的 is 文档 or not 别的.文件路径:
                continue
            别的规范 = 界面核心.规范路径(别的.文件路径)
            if 别的规范 is not None and 别的规范 == 目标规范:
                占了 = 别的
                break
        if 占了 is not None:
            messagebox.showwarning(
                "保存失败",
                "「%s」已经在另一个标签里打开了。\n\n"
                "同时写同一个文件会让磁盘和标签对不上 ——\n"
                "请先关掉那个标签，或换一个文件名。" % os.path.basename(路径),
                parent=self.根,
            )
            self.状态("保存失败：目标文件已在另一个标签打开")
            return False
        # 目标已存在时再确认一次 —— 覆盖是破坏性的。
        # asksaveasfilename 一般会自己问，但那是系统对话框的实现细节，
        # 不能只靠它。Qt 版（0.1.4）加了同样的防护，这里跟上。
        #
        # 比较必须走 normcase：Windows 上 "C:/a.XHT" 和 "C:/A.xht" 是
        # 同一个文件，直接 != 会判成「不同」，于是同一个文件重存时
        # 跳过覆盖确认 —— 只是在原地写自己，但用户看到的是「另存为
        # 没问我」；更糟的是磁盘被别处以另一种大小写写过时，判断会偏。
        目标规范 = 界面核心.规范路径(路径)
        同一文件 = (
            bool(文档.文件路径)
            and 目标规范 is not None
            and 目标规范 == 界面核心.规范路径(文档.文件路径)
        )
        if os.path.exists(路径) and not 同一文件:
            if not messagebox.askyesno(
                "确认覆盖", "“%s”已经存在，要覆盖吗？" % os.path.basename(路径),
                parent=self.根,
                # 默认「否」：回车不该等于确认覆盖（与 Qt 版一致）。
                default=messagebox.NO,
            ):
                return False
        # 先把归属记下来：保存失败要**整个还原**。
        # 以前是先改 文档.文件路径 再保存，写失败（目标目录只读、
        # 路径非法、磁盘满）时路径已经指向新位置了 —— 标签、标题、
        # 下一次 Ctrl+S 全都对着那个根本没写成功的文件，
        # 而用户以为「另存为没成功，还在原文件上」。Qt 版已修，这里跟上。
        旧路径 = 文档.文件路径
        旧已改 = 文档.已改
        # 磁盘签名也一起记：换了路径后旧签名不再对应任何文件；若「另存为」
        # 选的就是原路径（只是大小写/写法不同），保留签名，保存前的外部
        # 修改询问才不会被绕过。
        旧签名 = getattr(文档, "_磁盘签名", None)
        # 编码也要一起记：保存里遇到「原编码存不下」会把 文档.编码 改成
        # utf-8，随后如果 os.replace 失败，编码状态就残留成 utf-8 ——
        # 用户以为还在原文件、原编码上，下一次保存却按新编码写。
        旧编码 = getattr(文档, "编码", "utf-8")
        文档.文件路径 = 路径
        文档._磁盘签名 = 旧签名 if 同一文件 else None
        try:
            ok = self.保存(文档, 弹窗=弹窗)
        except Exception:
            # 同 Qt 版：保存过程抛异常也不能把文档留在没写成功的新路径上。
            文档.文件路径 = 旧路径
            文档.已改 = 旧已改
            文档.编码 = 旧编码
            文档._磁盘签名 = 旧签名
            self.刷新标签(文档)
            raise
        if ok:
            self._加最近(文档.文件路径)
        else:
            文档.文件路径 = 旧路径
            文档.已改 = 旧已改
            文档.编码 = 旧编码
            文档._磁盘签名 = 旧签名
            self.刷新标签(文档)
        return ok

    def 保存当前文档(self):
        """用户主动保存（工具条/快捷键）——这种场景才允许弹出错误框。"""
        return self.保存(self.当前, 弹窗=True)

    def _加最近(self, 路径):
        路径 = 规范化路径(路径)
        # Windows 文件系统不区分大小写：D:\a.XHT 与 d:\A.xht 是同一份文件，
        # 只按字符串去重会在「最近打开」里留两条一模一样的记录。
        self.最近 = [
            p for p in self.最近
            if os.path.normcase(p) != os.path.normcase(路径)
        ]
        self.最近.insert(0, 路径)
        self.最近 = self.最近[:12]
        self._填最近菜单()
        self.存配置()

    def _填最近菜单(self):
        菜单 = getattr(self, "最近菜单", None)
        if 菜单 is None:
            return
        菜单.delete(0, "end")
        if not self.最近:
            菜单.add_command(label="（空）", state="disabled")
            return
        for p in self.最近:
            if os.path.isfile(p):
                菜单.add_command(label=p, command=lambda p=p: self.打开(p))
        # index("end") 在空菜单返回 None（某些 Tk 版本是 -1），只有一个
        # 条目时返回 0；用 `not` 判断会把唯一一个真实条目误判成空菜单。
        末 = 菜单.index("end")
        try:
            空菜单 = 末 is None or int(末) < 0
        except (TypeError, ValueError):
            空菜单 = True
        if 空菜单:
            菜单.add_command(label="（空）", state="disabled")

    def 退出(self):
        for 文档 in list(self.文档集):
            if 文档.已改:
                答案 = messagebox.askyesnocancel(
                    "退出确认", "“%s”还没保存，要保存吗？" % (文档.文件路径 or "未命名"), parent=self.根
                )
                if 答案 is None:
                    return
                if 答案 and not self.保存(文档, 弹窗=True):
                    return
        self._终止子进程()
        self.配置.update(
            {
                "主题": self.主题["名"],
                "字号": self.字号,
                "行号": self.显示行号,
                "项目树": self.显示项目树,
                "对照表": self.显示对照表,
                "缩进线": self.显示缩进线,
                "制表宽": self.制表宽,
                "自动高亮": self.自动高亮,
                "运行前清空": self.运行前清空,
                "最近": self.最近,
                "项目目录": self._持久项目目录,
                "窗口尺寸": self._当前尺寸(),
            }
        )
        self._已退出 = True
        存配置(self.配置)
        # 统一走 销毁：取消定时任务、终止子进程、释放拖放引用后再销毁窗口
        self.销毁()

    # —— 项目树 ——

    def _装载项目树(self, 目录):
        self.树.delete(*self.树.get_children())
        self.项目路径标签.configure(text=os.path.basename(目录) or 目录)
        self.树根 = self.树.insert("", "end", text="  " + (os.path.basename(目录) or 目录), open=True, values=[目录])
        self.树.item(self.树根, image=self.图标["文件夹"])
        self._填目录(self.树根, 目录)
        self.项目目录 = 目录
        # **不要在这里把项目树强行显示出来**：启动时先按配置调 _藏项目树()，
        # 紧接着 _装载项目树()，以前这里无条件 grid + 把配置改成 True，
        # 用户明明关掉了项目树，一启动又被撑回来。显隐是独立设置，
        # 装载目录只负责填内容。

    def _填目录(self, 节点, 目录):
        def 目录项键(条):
            # 断掉的符号链接/权限异常的条目，is_dir() 可能抛 OSError。
            # 排序键里抛异常会让整棵目录一个能显示的都不剩，按「文件」排在后面。
            try:
                是目录 = 条.is_dir()
            except OSError:
                是目录 = False
            return (not 是目录, 条.name.lower())

        try:
            # scandir 返回的是**要关闭的迭代器**：sorted(os.scandir(...)) 用完
            # 不关，Windows 上会一直握着这个目录的句柄 —— 用户随后删/改名
            # 这个文件夹会报「正在被占用」，Python 也会在 GC 时抛
            # ResourceWarning。Qt 版已经改成 with，这里跟上。
            with os.scandir(目录) as 迭代:
                项 = sorted(迭代, key=目录项键)
        except OSError as e:
            # 和 Qt 版一样：读不了的目录不能只剩一个空节点，
            # 否则和「空项目」看起来一模一样。
            原因 = getattr(e, "strerror", None) or str(e)
            self.树.insert(
                节点, "end",
                text="  （文件夹不存在或读不了：%s）" % 原因,
                values=[""], tags=("提示",),
            )
            return
        已填 = False
        for 条 in 项:
            if 界面核心.是项目隐藏目录(条.name):
                continue
            # 与 Qt 版一致：目录联接/符号链接不进项目树，避免展开到项目外
            # 或沿自指联接无限嵌套。
            if 界面核心.是链接或目录联接(条.path):
                continue
            try:
                是目录 = 条.is_dir()
            except OSError:
                # 单个损坏条目不能拖垮整个目录树：当普通文件处理，
                 # 后缀不符就自然跳过。
                是目录 = False
            if 是目录:
                子 = self.树.insert(节点, "end", text="  " + 条.name, values=[条.path])
                self.树.item(子, image=self.图标["文件夹"])
                self.树.insert(子, "end", text="…")
                已填 = True
            elif 条.name.lower().endswith(界面核心.可打开后缀):
                子 = self.树.insert(节点, "end", text="  " + 条.name, values=[条.path])
                self.树.item(子, image=self.图标["核"] if 条.name.lower().endswith(".xht") else None)
                已填 = True
        if not 已填:
            self.树.insert(
                节点, "end",
                text="  （这个文件夹里没有可显示的文件）",
                values=[""], tags=("提示",),
            )

    def _展开节点(self, _e=None, 节点=None):
        节点 = 节点 or self.树.focus()
        if not 节点:
            return
        子们 = self.树.get_children(节点)
        if len(子们) == 1 and self.树.item(子们[0], "text") == "…":
            self.树.delete(子们[0])
            值 = self.树.item(节点, "values") or ("",)
            self._填目录(节点, 值[0] if 值 else "")

    def _双击树(self, _e=None):
        节点 = self.树.focus()
        if not 节点:
            return
        # 「…」占位项和提示项没有 values，直接取 [0] 会 IndexError
        # （Tk 回调里的异常只会打到控制台，表现成双击永远没反应）。
        值 = self.树.item(节点, "values") or ("",)
        路径 = 值[0] if 值 else ""
        if os.path.isfile(路径):
            self.打开(路径)
        elif os.path.isdir(路径):
            # 双击文件夹＝展开/收起。Tk 的 Treeview 自己不保证会展开
            # （只有点左边小三角才走 <<TreeviewOpen>>），以前双击一个
            # 没展开过的目录毫无反应，用户只能去点那个很小的三角。
            if self.树.item(节点, "open"):
                self.树.item(节点, open=False)
            else:
                self.树.item(节点, open=True)
                # 不靠 focus()：双击/回车时焦点可能已经换到别的节点，
                # 明确把当前这一项传进去，才展开的是用户点的文件夹。
                self._展开节点(节点=节点)
            return "break"
        elif 路径 and not os.path.exists(路径):
            # 文件夹在展开前被删/改名：把「…」换成「读不了」说明，
            # 别让用户双击一个永远没反应的空节点。
            self._展开节点(节点=节点)
            self.状态("已不存在：%s" % os.path.basename(路径))

    # —— 编辑辅助 ——

    def 撤销(self):
        编 = self.当前编辑器()
        if 编:
            编._撤销()

    def 重做(self):
        编 = self.当前编辑器()
        if 编:
            编._重做()

    def 剪切(self):
        编 = self.当前编辑器()
        if 编:
            编.文本.event_generate("<<Cut>>")

    def 复制(self):
        编 = self.当前编辑器()
        if 编:
            编.文本.event_generate("<<Copy>>")

    def 粘贴(self):
        编 = self.当前编辑器()
        if 编:
            编.文本.event_generate("<<Paste>>")

    def 全选(self):
        # Ctrl+A 用 bind_all 绑在根窗口上，连控制台输入框、查找框这种
        # Entry 里也会触发。以前不管焦点在哪都去全选编辑器：用户在输入框
        # 里按 Ctrl+A，选中的却是代码区。焦点在 Entry 时先服务那个 Entry。
        焦点 = self.根.focus_get()
        if 焦点 is not None:
            try:
                if 焦点.winfo_class() in ("Entry", "TEntry"):
                    焦点.selection_range(0, "end")
                    return "break"
            except (tk.TclError, AttributeError):
                pass
        编 = self.当前编辑器()
        if 编:
            编.文本.tag_add("sel", "1.0", "end-1c")
            return "break"

    def 查找替换(self):
        if self.查找窗 is not None and self.查找窗.winfo_exists():
            self.查找窗.lift()
            self.查找窗.查找框.focus_set()
            return
        self.查找窗 = 查找框(self)

    def 转到行(self):
        编 = self.当前编辑器()
        if not 编:
            return
        行 = simple_prompt(self, "转到行", "行号：", "")
        if not 行:
            return
        try:
            n = max(1, min(编.行数(), int(行)))
        except ValueError:
            return
        编.文本.mark_set("insert", "%d.0" % n)
        编.文本.see("%d.0" % n)
        编.文本.focus_set()

    def 注释切换(self):
        编 = self.当前编辑器()
        if not 编:
            return
        文本 = 编.文本
        首 = int(文本.index("insert").split(".")[0])
        if 文本.tag_ranges("sel"):
            起 = int(文本.index("sel.first").split(".")[0])
            止 = int(文本.index("sel.last").split(".")[0])
            if 文本.index("sel.last").split(".")[1] == "0" and 止 > 起:
                止 -= 1
        else:
            起 = 止 = 首
        行集 = [文本.get("%d.0" % i, "%d.end" % i) for i in range(起, 止 + 1)]
        # 三引号串里的行一个字符都不能动（与 Qt 版同一条规矩）：
        # 只选中串中间几行时，从选区第一行起扫会把它们当成普通代码，
        # 插进去的「核核 」直接改掉程序输出。起点要先从文首扫到选区前，
        # 才知道选区第一行开头是不是已经在串里。
        起始 = None
        for i in range(1, 起):
            _, _, 起始 = 内核.扫描行(
                文本.get("%d.0" % i, "%d.end" % i), 起始)
        受保护 = set()
        for i, s in zip(range(起, 止 + 1), 行集):
            串区, _, 未闭合 = 内核.扫描行(s, 起始)
            if 起始 or 未闭合 or 串区:
                # 保守口径与 Qt 版一致：这一行含有字符串就整行不动。
                受保护.add(i)
            起始 = 未闭合
        有内容 = [
            s for i, s in zip(range(起, 止 + 1), 行集)
            if s.strip() and i not in 受保护
        ]
        if not 有内容:
            return
        # 用内核的判定，而不是只认「核核 + 空格」：`核核这是一条注释`
        # 同样是注释，以前 Tk 版切注释时既不认它、也不会去掉它。
        #
        # **必须先确认真的是「核核」开头**：内核.是核核注释(s, 0) 假定
        # s[0:2] 就是「核核」，随便传一行 `核说(1)` 进去，它看到第三个
        # 字符是 `(` 就回 True。以前这里无条件传，于是任何以「核」开头的
        # 普通代码都被当成注释行：全注释 判定被带偏，选中三行代码切注释
        # 会一行都不动（实测）。
        def 是注释行(s):
            剥 = s.lstrip()
            if 剥.startswith("核核"):
                return 内核.是核核注释(剥, 0)
            return 剥.startswith("#")

        # 整段切换合成一次撤销（与 Qt 版的 beginEditBlock 对齐）：
        # 以前逐行 delete/insert 各成一步，切十行后 Ctrl+Z 只还原最后一行。
        #
        # **只加 edit_separator 不够**：Tk Text 默认 autoseparators=True，
        # 每个 insert/delete 前后都会自动插分隔符，撤销仍然只退最后一步
        # （实测两行切注释后 Ctrl+Z 得到「第一行还是注释、第二行空白」）。
        # 必须临时关掉自动分隔，让整段编辑落进同一个撤销单元。
        全注释 = all(是注释行(s) for s in 有内容)
        自动分隔 = True
        try:
            自动分隔 = bool(int(文本.cget("autoseparators")))
        except (tk.TclError, ValueError):
            pass
        try:
            文本.edit_separator()
            文本.configure(autoseparators=False)
        except tk.TclError:
            pass
        改过 = False
        try:
            for i, s in zip(range(起, 止 + 1), 行集):
                if i in 受保护:
                    continue
                if 全注释:
                    缩进 = len(s) - len(s.lstrip())
                    余下 = s[缩进:]
                    if 余下.startswith("核核"):
                        删 = "核核 " if 余下.startswith("核核 ") else "核核"
                    elif 余下.startswith("#"):
                        # 与 Qt 版一致：`# 注释` 只去掉「# 」，
                        # 光秃秃的 `#` 去掉一个字符。
                        删 = "# " if 余下.startswith("# ") else "#"
                    else:
                        删 = ""
                    新 = s[:缩进] + 余下[len(删):] if 删 else s
                else:
                    if not s.strip():
                        continue
                    # 已经是注释的行不要再套一层（与 Qt 版一致）：
                    # `核核 甲 = 1` 再套一次会变成 `核核 核核 甲 = 1`，
                    # 之后切两次才去得干净，看起来像注释越切越深。
                    if 是注释行(s):
                        continue
                    缩进 = len(s) - len(s.lstrip())
                    新 = s[:缩进] + "核核 " + s[缩进:]
                if 新 == s:
                    continue
                文本.delete("%d.0" % i, "%d.end" % i)
                文本.insert("%d.0" % i, 新)
                改过 = True
        finally:
            try:
                文本.configure(autoseparators=自动分隔)
                文本.edit_separator()
            except tk.TclError:
                pass
        if 改过:
            编.已改 = True
            self.刷新标签(编)

    def 缩进行(self, 方向):
        编 = self.当前编辑器()
        if not 编:
            return
        文本 = 编.文本
        if 文本.tag_ranges("sel"):
            起 = int(文本.index("sel.first").split(".")[0])
            止 = int(文本.index("sel.last").split(".")[0])
            # 和 Qt 版一致：选区停在「下一行行首」时，那一行其实没被选中，
            # 不能跟着一起缩进（Shift+↓ 选两行后 Tab 会多缩一行）。
            if 文本.index("sel.last").split(".")[1] == "0" and 止 > 起:
                止 -= 1
        else:
            起 = 止 = int(文本.index("insert").split(".")[0])
        宽 = " " * self.制表宽
        try:
            文本.edit_separator()
        except tk.TclError:
            pass
        for i in range(起, 止 + 1):
            行文 = 文本.get("%d.0" % i, "%d.end" % i)
            if 方向 > 0:
                文本.insert("%d.0" % i, 宽)
            else:
                if 行文.startswith(宽):
                    文本.delete("%d.0" % i, "%d.0+%dc" % (i, self.制表宽))
                elif 行文.startswith("\t"):
                    文本.delete("%d.0" % i, "%d.0+1c")
                elif 行文.startswith(" "):
                    数 = min(self.制表宽, len(行文) - len(行文.lstrip(" ")))
                    文本.delete("%d.0" % i, "%d.0+%dc" % (i, 数))
        try:
            文本.edit_separator()
        except tk.TclError:
            pass

    # —— 高亮 ——

    def 高亮延时(self, 文档):
        # 自动高亮关掉后，已经排在 after 里的任务不该再跑一次。
        if not getattr(self, "自动高亮", True):
            return
        if self._高亮任务 is not None:
            try:
                self.根.after_cancel(self._高亮任务)
            except Exception:
                pass
        self._高亮文档 = 文档
        self._高亮任务 = self.根.after(35, lambda: self.高亮(文档))

    def 高亮(self, 文档=None):
        文档 = 文档 or self.当前
        if 文档 is None:
            return
        # 自动高亮关着时，改字号/换主题/打开文档这些路径也不该偷偷把颜色
        # 又涂回去 —— 统一在入口挡住，比在每个调用点各判断一次可靠。
        if not getattr(self, "自动高亮", True):
            return
        self._高亮任务 = None
        文本 = 文档.文本
        # 文档可能已被关闭、窗口可能已销毁，而 after 回调仍会到达；
        # 不检查就会把 TclError 抛进 Tkinter 回调层（控制台刷一堆堆栈）。
        try:
            if not 文本.winfo_exists():
                return
            内容 = 文本.get("1.0", "end-1c")
        except tk.TclError:
            return
        文本.tag_remove("关键字", "1.0", "end")
        for 标签 in ("内置", "方法", "字符串", "数字", "注释", "函数名"):
            文本.tag_remove(标签, "1.0", "end")
        try:
            for m in 高亮式.finditer(内容):
                组 = m.lastgroup
                if 组 is None:
                    continue
                if 组 == "方法":
                    self.文本标(文本, "方法", m.start("方法"), m.end("方法"))
                    continue
                self.文本标(文本, 组, m.start(), m.end())
            self._画缩进线(文档)
        except tk.TclError:
            return

    def _画缩进线(self, 文档):
        """在编辑器上叠加一层竖线，模拟 PyCharm 的缩进参考线。"""
        if 文档 is None:
            return
        文档.画缩进参考线(self.显示缩进线, self.制表宽, self.主题)

    @staticmethod
    def 文本标(文本, 标签, 起, 止):
        文本.tag_add(标签, "1.0+%dc" % 起, "1.0+%dc" % 止)

    # —— 运行 ——

    def _内核路径(self):
        return os.path.join(这里, "核.py")

    def _已打包(self):
        return bool(getattr(sys, "frozen", False))

    def _运行命令(self, 文件路径):
        """返回运行某个 .xht 的完整命令列表。

        源码运行时：python 核.py 文件.xht
        打包运行时：核工坊.exe --内核 文件.xht  核核 exe 自带内核，不需要装 Python
        """
        if 宿主EXE and os.path.isfile(宿主EXE):
            return [宿主EXE, "--内核", 文件路径]
        return [self._解释器(), self._内核路径(), 文件路径]

    def _解释器(self):
        """源码运行时返回 Python 路径；打包后若需回退，则在机器上找 Python。"""
        if not self._已打包():
            可执行 = sys.executable or "python"
            if os.path.basename(可执行).lower() == "pythonw.exe":
                候选 = os.path.join(os.path.dirname(可执行), "python.exe")
                if os.path.isfile(候选):
                    return 候选
            return 可执行
        # PATH 里可能装着别的 Python（比如 LibreOffice 自带、没有 tkinter），
        # 所以优先用 py 启动器，其次是 PATH 里的 python，最后再逐个探测安装目录。
        for 名 in ("py.exe", "python.exe"):
            路径 = shutil.which(名)
            if 路径:
                return 路径
        for 盘 in ("PROGRAMFILES", "LOCALAPPDATA", "PROGRAMFILES(X86)"):
            基 = os.environ.get(盘)
            if not 基:
                continue
            根 = os.path.join(基, "Programs", "Python")
            if os.path.isdir(根):
                try:
                    子目录 = sorted(os.listdir(根), reverse=True)
                except OSError:
                    continue
                for 子 in 子目录:
                    候选 = os.path.join(根, 子, "python.exe")
                    if os.path.isfile(候选):
                        return 候选
        for 候选 in (
            r"C:\Python312\python.exe",
            r"C:\Python311\python.exe",
            r"C:\Python310\python.exe",
        ):
            if os.path.isfile(候选):
                return 候选
        return None

    def 运行(self):
        if self.进程:
            if self.进程.poll() is None:
                # 和 Qt 版同一个口径：再按一次运行 = 结束上一轮、马上跑新的。
                # 以前这里只回一句「程序还在运行，先停止它」，同一个 F5
                # 在两个界面里行为不同；用户从 Qt 版切回旧版会觉得按键失灵。
                self.停止()
            else:
                # 进程其实已经退出、只是 60ms 的轮询还没收尸：也要先把
                # 旧管道和读线程收干净，否则下面直接覆盖 self.进程 会把
                # 旧对象连同句柄一起丢掉。
                self._终止子进程()
        编 = self.当前编辑器()
        if 编 is None:
            self.新建()
            编 = self.当前
        路径 = 编.文件路径
        if not 路径:
            if not self.另存为(编):
                return
            路径 = 编.文件路径
        if 编.已改:
            # 保存失败就别运行：磁盘上还是旧内容，跑出来的结果和编辑区
            # 对不上，用户却以为「跑的是我刚改的」。Qt 版走同一条保护
            # （保存未完成 → 取消运行），这里对齐。
            if not self.保存(编, 弹窗=True):
                self.状态("保存未完成，已取消运行")
                return
        # 设置里「运行前清空输出窗口」终于接上了：以前这个勾选框只写
        # 主窗.运行前清空，运行() 照样无条件 清空控制台()，勾了取消也不管用。
        if getattr(self, "运行前清空", True):
            self.清空控制台()
        if 宿主EXE and os.path.isfile(宿主EXE):
            self._执行(self._运行命令(路径), 路径)
            return
        解释器 = self._解释器()
        if 解释器 is None:
            self.控制台追加(
                "找不到 Python 解释器，无法运行程序。"
                "\n核语言目前基于 Python 3.8+，请先安装 Python 并勾选"
                "\n「Add Python to PATH」，然后重开核工坊。"
                "\n下载：https://www.python.org/downloads/windows/\n",
                "错误",
            )
            self.运行状态.configure(text="未就绪", fg=self.主题["错误"])
            self.状态("缺少 Python 解释器")
            return
        self._执行([解释器, self._内核路径(), 路径], 路径)

    def 检查语法(self):
        编 = self.当前编辑器()
        if 编 is None:
            self.状态("没有打开的文档")
            return
        # 和 Qt 版同一个口径：检查的是**编辑区里的当前文本**，不要求先保存。
        # 以前这里强制「先保存文件」，未命名标签按 F9 直接被挡住；
        # 就算保存了，检查的也是磁盘旧内容，用户刚敲的错别字查不出来。
        路径 = 编.文件路径 or os.path.join(self.项目目录, "未命名.xht")
        # 未命名文档 + 项目目录不存在时不要落盘报告：未定义报告.保存
        # 会为了写清单把整个目录 makedirs 出来，把用户刚删掉的项目复活。
        写在哪里 = (
            os.path.dirname(os.path.abspath(编.文件路径))
            if 编.文件路径
            else (self.项目目录 or "")
        )
        有处可写 = os.path.isdir(写在哪里)
        报告 = 内核.取报告(内核.默认报告路径(路径) if 有处可写 else None)
        # 把编译错误也接进缓冲区：GUI 里 sys.stderr 没有去处，
        # 只写状态栏「语法检查未通过」等于什么细节都没告诉用户。
        import io

        缓冲 = io.StringIO()
        try:
            代码, _ = 内核.编译源码(编.取文本(), 路径, 报告, 缓冲)
        finally:
            报告.保存()
        详情 = 缓冲.getvalue()
        self.输出标题.configure(text="运行")
        self.清空控制台()
        if 代码 is None:
            self.控制台追加(
                (详情.rstrip("\n") if 详情 else "语法检查未通过") + "\n", "错误"
            )
            self.状态("语法检查未通过")
        else:
            if 详情.strip():
                self.控制台追加(详情.rstrip("\n") + "\n", "提示")
            self.控制台追加(
                "语法检查通过：%s\n" % (os.path.basename(编.文件路径) if 编.文件路径
                                       else "未命名"), "提示"
            )
            if 报告.条数():
                self.控制台追加(
                    "有 %d 条未定义写法已记入 未定义.txt。\n" % 报告.条数(), "提示"
                )
            self.状态("语法检查通过")

    def _执行(self, 命令, 文件路径):
        环境 = dict(os.environ)
        环境["PYTHONIOENCODING"] = "utf-8"
        环境["PYTHONUNBUFFERED"] = "1"
        环境["PYTHONUTF8"] = "1"
        # 工作目录跟 Qt 版同一个口径：**源文件所在目录**，拿不到才退回程序目录。
        # 以前固定用 项目目录 —— 文件在 项目/子目录/ 里时，用户程序里
        # 写 open("数据.txt") 在 Qt 版能找到（同目录那份），在旧版却找不到，
        # 同一个文件在两个界面里行为不一样，谁也不知道该信哪个。
        工作目录 = os.path.dirname(文件路径) or 这里
        if not os.path.isdir(工作目录):
            工作目录 = self.项目目录 if os.path.isdir(self.项目目录) else 这里
        self.控制台追加(
            "> %s\n" % " ".join('"%s"' % c if " " in c else c for c in 命令[1:]), "命令"
        )
        try:
            self.进程 = subprocess.Popen(
                命令,
                cwd=工作目录,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                env=环境,
                # 不设这个标志，Windows 上每点一次「运行」都会闪一下
                # cmd 黑窗（GUI 程序里起控制台子进程的通病）。
                creationflags=_无窗口标志(),
            )
        except OSError as e:
            self.控制台追加("启动失败：%s\n" % e, "错误")
            # 和 Qt 版对齐：旧一轮已经停掉，新进程没起来时状态不能
            # 永远停在「运行中…」，否则停止按钮按下去只会说「没在运行」。
            self.进程 = None
            self.运行状态.configure(text="就绪", fg=self.主题["次要文本"])
            self.状态("启动失败：%s" % e)
            return
        self.运行状态.configure(text="运行中…", fg=self.主题["强调"])
        self.状态("运行 %s" % os.path.basename(文件路径))
        self.输入框.configure(state="normal", bg=self.主题["编辑器"])
        self.输入框.focus_set()
        if hasattr(self, "输入提示"):
            self.输入提示.configure(text="程序在等输入 →", fg=self.主题["强调"])
        self.当前运行文件 = 文件路径
        self.运行标记 += 1
        标记 = self.运行标记
        # 每轮换一个**增量**解码器：read1 按字节切，一个汉字的 3 个字节
        # 可能被 64KB 边界劈开，逐块 decode("utf-8","replace") 会把那半个字
        # 变成两个替换符（Qt 版实测 12 万字输出丢 4 个词）。这里攒着半截
        # 字节等下一块，跨块的字才拼得回来。
        self._输出解码 = codecs.getincrementaldecoder("utf-8")("replace")

        def 读(进程对象):
            """读子进程输出，做到「有字就立刻显示」。

            不能用 readline / read：提示语（如「请输入：」）常常不带换行，
            阻塞读会一直等到换行或进程结束，界面看起来就像卡死了。
            这里把管道设成非阻塞，小步轮询，读到什么就先送上界面。

            注意：进程刚结束时，输出可能**还留在管道缓冲区里**没被取走。
            若一读到空就退出，这些内容会永久丢失（表现为「控制台只显示
            程序结束，看不到程序打印的结果」）。所以进程退出后要把管道
            读干净，确认连续读到空才收工。
            """
            try:
                os.set_blocking(进程对象.stdout.fileno(), False)
            except (AttributeError, OSError, ValueError):
                pass
            缓冲 = b""
            空读次数 = 0
            try:
                while True:
                    块 = b""
                    try:
                        块 = 进程对象.stdout.read1(65536)
                    except (BlockingIOError, InterruptedError):
                        块 = b""
                    except (OSError, ValueError):
                        break
                    if 块:
                        缓冲 += 块
                        空读次数 = 0
                        continue
                    空读次数 += 1
                    已结束 = 进程对象.poll() is not None
                    # 进程还在跑：有缓冲就先送出去，然后继续等
                    # 进程已结束：把管道读到连续多次为空，确保不丢尾部输出
                    if 缓冲 and (not 已结束 or 空读次数 > 1):
                        self.输出队列.put((标记, 缓冲))
                        缓冲 = b""
                    if 已结束 and 空读次数 >= 3:
                        break
                    if not 已结束:
                        time.sleep(0.03)
            finally:
                if 缓冲:
                    self.输出队列.put((标记, 缓冲))
                self.输出队列.put((标记, None))


        线程 = threading.Thread(target=读, args=(self.进程,), daemon=True)
        线程.start()
        self._读线程 = 线程

    def _轮询输出(self):
        if getattr(self, "_已退出", False):
            return

        def 收队列():
            """把队列里属于本轮的输出全部追加到控制台，返回取到的块数。"""
            数量 = 0
            while True:
                try:
                    标记, 块 = self.输出队列.get_nowait()
                except queue.Empty:
                    break
                if 块 is None:
                    数量 += 1
                    continue
                if 标记 != self.运行标记 or self.进程 is None:
                    # 停止过之后读线程可能还塞进最后一块：进程已经是 None，
                    # 这块属于上一轮，不能再追加到「已停止」后面。
                    continue
                self.控制台追加(self._输出解码.decode(块))
                数量 += 1
            return 数量

        收队列()
        进程 = self.进程
        if 进程 is not None and 进程.poll() is not None:
            # 进程刚结束，读线程可能还差最后一块没放进队列（竞态）。
            # 若在这里直接收尾，那段输出就永远丢了 —— 表现为
            # 「控制台只有『程序结束』，看不到程序打印的内容」。
            # 给读线程一点时间把缓冲与结束标记送进来，再补齐一次队列。
            收 = getattr(self, "_读线程", None)
            if 收 is not None and 收.is_alive():
                收.join(timeout=1.5)
            收队列()
            码 = 进程.returncode
            self._收尾进程(进程)
            self.进程 = None
            self._读线程 = None
            self.输入框.configure(state="disabled")
            if hasattr(self, "输入提示"):
                self.输入提示.configure(text="输入", fg=self.主题["次要文本"])
            if 码 == 0:
                self.控制台追加("\n[程序结束，返回 0]\n", "命令")
            else:
                self.控制台追加("\n[程序结束，返回 %s]\n" % 码, "错误")
            self.运行状态.configure(text="就绪", fg=self.主题["次要文本"])
            self.状态("运行结束（返回 %s）" % 码)
            self._刷新未定义提示()
        try:
            self._轮询任务 = self.根.after(60, self._轮询输出)
        except tk.TclError:
            # 窗口已经销毁，停止轮询
            self._已退出 = True

    def _收尾进程(self, 进程):
        """关闭子进程的管道并收尸，避免句柄泄漏。

        收尸这一步不能省：Popen 的 returncode 只有 poll()/wait() 才会填。
        只关流就把引用置 None 的话，对象被回收时 subprocess 会报
        「subprocess NNNN is still running」的资源警告，Windows 上
        进程句柄也一直挂着。Qt 版（_收尾）已修，这里跟上。
        """
        if 进程 is None:
            return
        for 流名 in ("stdin", "stdout", "stderr"):
            流 = getattr(进程, 流名, None)
            if 流 is None:
                continue
            try:
                流.close()
            except (OSError, ValueError):
                pass
        # 走到这里的进程要么自然结束、要么刚被杀过，正常立刻返回；
        # 给 0.5 秒兜底，等不到就 poll 一下，不强等。
        try:
            进程.wait(timeout=0.5)
        except subprocess.TimeoutExpired:
            try:
                进程.poll()
            except (OSError, ValueError):
                pass
        except (OSError, ValueError):
            pass

    def _未定义路径(self):
        """当前该看哪份 未定义.txt（和 Qt 版同一口径）。

        运行/F9 生成清单时，内核按**源文件所在目录**落盘
        （核.默认报告路径）。以前这里固定读 项目目录：
        文件在 项目/子目录/ 里时，运行完提示「未定义清单里有 N 条」，
        点「查看未定义清单」打开的却是项目根下那份（不存在/是旧的），
        用户找不到刚刚提示的那些记录。先看当前文件目录，没有再退回项目目录。
        """
        文档 = self.当前
        候选 = []
        if 文档 is not None and 文档.文件路径:
            候选.append(os.path.join(
                os.path.dirname(os.path.abspath(文档.文件路径)),
                内核.未定义文件名,
            ))
        候选.append(os.path.join(self.项目目录, 内核.未定义文件名))
        for 路径 in 候选:
            if os.path.exists(路径):
                return 路径
        return 候选[-1] if 候选 else os.path.join(self.项目目录, 内核.未定义文件名)

    def _刷新未定义提示(self):
        路径 = self._未定义路径()
        if os.path.exists(路径):
            try:
                报告 = 内核.未定义报告(路径)
                条数 = 报告.条数()
            except Exception:
                条数 = 0
            if 条数:
                self.状态("未定义清单里现在有 %d 条记录（运行 → 查看未定义清单）" % 条数)

    def 停止(self):
        if self.进程 and self.进程.poll() is None:
            self._终止子进程()
            # 停止后丢弃这一轮还排在队列里的输出，避免「已停止」之后又冒出内容
            self._丢弃队列()
            self.控制台追加("\n[已停止]\n", "错误")
            self.输入框.configure(state="disabled")
            self.运行状态.configure(text="就绪", fg=self.主题["次要文本"])
            self.状态("已停止")
        else:
            self.状态("当前没有在运行的程序")

    def _丢弃队列(self):
        """清空输出队列里属于当前这轮的残留内容。"""
        while True:
            try:
                self.输出队列.get_nowait()
            except queue.Empty:
                return

    def _发送输入(self, _e=None):
        内容 = self.输入框.get()
        if self.进程 is None or self.进程.poll() is not None:
            self.状态("程序没有在等待输入")
            self.控制台追加("（程序已结束，这句不会发给任何程序）\n", "错误")
            # 没发出去就不要清空：用户还要把这行复制出来重跑。
            return
        try:
            self.进程.stdin.write((内容 + "\n").encode("utf-8"))
            self.进程.stdin.flush()
        except Exception as e:  # noqa: BLE001
            self.控制台追加("发送输入失败：%s\n" % e, "错误")
            self.状态("发送失败，程序可能已经结束")
            return
        self.控制台追加(内容 + "\n", "输入")
        self.输入框.delete(0, "end")

    # —— 控制台 ——

    def 控制台追加(self, 文本, 标签=None):
        控制台 = self.控制台
        # 和 Qt 版同一口径：用户已经把输出往上翻着看时，不要每来一行
        # 就把视图拽回底部；只有本来就贴着底部才自动跟随。
        try:
            贴底 = 控制台.yview()[1] >= 0.999
        except tk.TclError:
            贴底 = True
        控制台.configure(state="normal")
        if 标签:
            控制台.insert("end", 文本, 标签)
        else:
            控制台.insert("end", 文本)
        # 和 Qt 版 6000 行上限同一口径：无限打印的程序在 Tk 里会把 Text
        # 撑到几十万行，之后每次插字/滚动都越来越慢，最后卡死整个界面。
        try:
            行数 = int(控制台.index("end-1c").split(".")[0])
        except (tk.TclError, ValueError):
            行数 = 0
        if 行数 > 7000:
            控制台.delete("1.0", "%d.0" % (行数 - 6000 + 1))
        if 贴底:
            控制台.see("end")
        控制台.configure(state="disabled")

    def 清空控制台(self):
        self.控制台.configure(state="normal")
        self.控制台.delete("1.0", "end")
        self.控制台.configure(state="disabled")

    def 打开未定义清单(self):
        路径 = self._未定义路径()
        if os.path.exists(路径):
            self.打开(路径)
        else:
            self.状态("还没有未定义记录：%s" % 路径)

    def 打开说明(self):
        # 打包后 这里 是解包临时目录，说明.md 未必打进去；
        # 用户的 exe 往往放在项目根，文档就在旁边。两个位置都找。
        for 基 in (这里, self.项目目录):
            路径 = os.path.join(基, "说明.md") if 基 else ""
            if 路径 and os.path.exists(路径):
                try:
                    os.startfile(路径)
                except OSError as e:
                    self.状态("打不开说明.md：%s" % e)
                return
        self.状态("找不到说明.md")

    def 显示速查(self):
        if self.显示对照表:
            self.对照变量.set(False)
            self._藏对照表()
        else:
            self.对照变量.set(True)
            self._显示对照表()

    def 版本历史(self):
        """列出 版本/ 下已归档的所有版本。"""
        根目录 = os.path.dirname(os.path.abspath(__file__))
        候选根 = [os.path.join(根目录, "版本")]
        if getattr(self, "项目目录", None):
            候选根.append(os.path.join(self.项目目录, "版本"))
        # 打包成 exe 后 根目录 是解包临时目录，版本/ 通常没打进去；
        # 用户的 exe 放在项目文件夹里时，版本/ 就在旁边。和 Qt 版同样先找再回退。
        # 优先选**真正含 v* 快照**的目录：打包目录里可能有个空的 版本/，
        # 直接按「目录存在」取会把用户项目里真正有记录的 版本/ 盖掉，
        # 版本历史变成「还没有归档任何版本」。两边都没有快照才退回第一个存在的。
        def _有快照(路径):
            try:
                return any(
                    d.startswith("v") and os.path.isdir(os.path.join(路径, d))
                    for d in os.listdir(路径)
                )
            except OSError:
                return False
        版本根 = next(
            (p for p in 候选根 if _有快照(p)),
            next((p for p in 候选根 if os.path.isdir(p)), 候选根[0]),
        )
        if not os.path.isdir(版本根):
            messagebox.showinfo("版本历史", "还没有归档任何版本。", parent=self.根)
            return
        try:
            版本们 = sorted(
                (
                    d for d in os.listdir(版本根)
                    if d.startswith("v") and os.path.isdir(os.path.join(版本根, d))
                ),
                key=lambda x: [int(n) for n in x[1:].split(".") if n.isdigit()],
            )
        except OSError as e:
            messagebox.showinfo("版本历史", "读不了版本目录：%s" % e, parent=self.根)
            return
        if not 版本们:
            messagebox.showinfo("版本历史", "还没有归档任何版本。", parent=self.根)
            return
        行 = ["当前版本：v%s" % 内核.版本, "", "已归档 %d 个版本：" % len(版本们), ""]
        for 名 in 版本们:
            信息 = os.path.join(版本根, 名, "版本信息.txt")
            时间 = ""
            if os.path.exists(信息):
                try:
                    # 同 Qt 版：记事本可能把 版本信息.txt 存成带 BOM 的
                    # UTF-8 或 ANSI(GBK)。严格 utf-8 会抛 UnicodeDecodeError
                    # （这里只 catch OSError），整个版本历史弹窗打不开。
                    # 走内核 读源码 的同一套探测（UTF-8-sig → UTF-8 → GBK）。
                    文本 = 内核.读源码(信息)
                except (OSError, UnicodeDecodeError):
                    pass
                else:
                    for 文 in 文本.splitlines():
                        if 文.startswith("归档时间："):
                            时间 = 文.strip().split("：", 1)[1]
                            break
            标记 = " ← 当前" if 名 == "v%s" % 内核.版本 else ""
            行.append("  %s%s" % (名, 标记))
            if 时间:
                行.append("      %s" % 时间)
        messagebox.showinfo("版本历史", "\n".join(行), parent=self.根)

    def 关于(self):
        messagebox.showinfo(
            "关于核工坊",
            "%s %s\n%s\n\n核语言源文件后缀：.xht\n内核：%s\nPython：%s"
            % (标题, 内核.版本, 副标题, os.path.basename(self._内核路径()), sys.version.split()[0]),
            parent=self.根,
        )

    # —— 视图切换 ——

    def 切换行号(self):
        self.显示行号 = bool(self.行号变量.get())
        for 文档 in self.文档集:
            文档.行号画布.configure(width=56 if self.显示行号 else 0)
            文档._画行号()
            文档._当前行()
        self.存配置()

    def 设自动高亮(self, 开):
        """开关语法高亮：关掉时把已经染上的颜色也洗掉。

        Tk 版的高亮是 tag 涂上去的，只改一个布尔值不会清旧颜色 ——
        用户勾掉「输入时自动语法高亮」后满屏还是彩的，看起来像没生效。
        """
        self.自动高亮 = bool(开)
        for 文档 in self.文档集:
            if self.自动高亮:
                self.高亮(文档)
                continue
            for 标签 in ("关键字", "内置", "方法", "字符串", "数字", "注释", "函数名"):
                try:
                    文档.文本.tag_remove(标签, "1.0", "end")
                except tk.TclError:
                    pass
        self.存配置()

    def 切换项目树(self):
        self.显示项目树 = bool(self.项目变量.get())
        if self.显示项目树:
            self._显示项目树()
        else:
            self._藏项目树()
        self.存配置()

    def _显示项目树(self):
        self.显示项目树 = True
        self.中部.grid_columnconfigure(0, weight=0, minsize=230)
        self.项目框.grid()
        if not hasattr(self, "树根") or not self.树.get_children():
            self._装载项目树(self.项目目录)

    def _藏项目树(self):
        self.显示项目树 = False
        self.项目框.grid_remove()
        self.中部.grid_columnconfigure(0, weight=0, minsize=0)

    def 切换缩进线(self):
        self.显示缩进线 = bool(self.缩进线变量.get())
        if self.当前 is not None:
            self._画缩进线(self.当前)
        self.状态("缩进参考线：%s" % ("开" if self.显示缩进线 else "关"))
        self.存配置()

    def 切换对照表(self):
        self.显示对照表 = bool(self.对照变量.get())
        if self.显示对照表:
            self._显示对照表()
        else:
            self._藏对照表()
        self.存配置()

    def _显示对照表(self):
        self.显示对照表 = True
        self.中部.grid_columnconfigure(2, weight=0, minsize=280)
        self.侧框.grid()

    def _藏对照表(self):
        self.显示对照表 = False
        self.侧框.grid_remove()
        # grid_remove 会保留列宽，必须把 minsize 归零，否则会留下一块空白
        self.中部.grid_columnconfigure(2, weight=0, minsize=0)

    # —— 对照表 ——

    def _填对照表(self):
        表 = getattr(self, "对照表", None)
        if 表 is None:
            return
        关键词 = self.对照搜索.get().strip().lower()
        表.configure(state="normal")
        表.delete("1.0", "end")
        有结果 = False
        for 类别, 映射 in (
            ("关键字", 内核.关键词表),
            ("内置函数", 内核.函数表),
            ("方法", 内核.方法表),
            ("参数名", 内核.参数表),
        ):
            条 = [
                (中, 英)
                for 中, 英 in 映射.items()
                if not 关键词 or 关键词 in 中.lower() or 关键词 in 英.lower()
            ]
            if not 条:
                continue
            有结果 = True
            表.insert("end", 类别 + "（%d）\n" % len(条), "类")
            for 中, 英 in 条:
                宽 = sum(2 if ord(c) > 127 else 1 for c in 中)
                填充 = " " * max(1, 8 - 宽)
                表.insert("end", " " + 中, "中")
                表.insert("end", 填充 + "=  ", "号")
                表.insert("end", 英 + "\n", "英")
            表.insert("end", "\n")
        if not 有结果:
            表.insert("end", "\n没有匹配的写法\n", "说")
        表.configure(state="disabled")

    # —— 状态 ——

    def 状态(self, 文本):
        self.状态信息.configure(text=文本)

    def 更新状态栏(self):
        编 = self.当前编辑器()
        if 编 is None:
            self.位置信息.configure(text="")
            self.面包屑_设("")
            self.编辑面包屑.configure(text="")
            return
        行, 列 = 编.文本.index("insert").split(".")
        try:
            选中 = len(编.文本.get("sel.first", "sel.last"))
        except tk.TclError:
            选中 = 0
        附加 = "  ⧉%d" % 选中 if 选中 else ""
        self.位置信息.configure(text="行 %s，列 %s%s" % (行, int(列) + 1, 附加))
        self.编码信息.configure(
            text="%s %s" % (
                (getattr(编, "编码", "utf-8") or "utf-8")
                .replace("utf-8-sig", "UTF-8 BOM").replace("utf-8", "UTF-8")
                .replace("gbk", "GBK").replace("utf-16", "UTF-16")
                .replace("utf-32", "UTF-32"),
                "CRLF" if getattr(编, "行尾", "\n") == "\r\n" else "LF",
            )
        )
        self.缩进信息.configure(text="空格 %d" % self.制表宽)
        self.语言信息.configure(text="核语言")
        self._更新面包屑(编, 行)

    def 面包屑_设(self, 文本):
        标 = getattr(self, "面包屑", None)
        if 标 is not None:
            标.configure(text=文本)

    def _更新面包屑(self, 编, 行):
        """顶部与编辑器上方各一条面包屑：项目 › 文件 › 所在函数。"""
        项目名 = os.path.basename(self.项目目录.rstrip("\\/")) or self.项目目录
        文件名 = os.path.basename(编.文件路径) if 编.文件路径 else "未命名.xht"
        所在 = self._所在函数(编, int(行))
        路径 = "  ›  ".join(x for x in (项目名, 文件名, 所在) if x)
        self.面包屑_设(路径)
        self.编辑面包屑.configure(text="  " + 路径 if 路径 else "")

    @staticmethod
    def _所在函数(编, 行号):
        """向上找最近的 核定义/def 行，得到光标所在的函数名。"""
        for 行 in range(行号, 0, -1):
            文 = 编.文本.get("%d.0" % 行, "%d.end" % 行)
            去空白 = 文.lstrip()
            for 前缀 in ("核定义", "def ", "核类", "class "):
                if 去空白.startswith(前缀):
                    名 = 去空白[len(前缀):].strip()
                    for 符号 in "（(:： ":
                        名 = 名.split(符号)[0]
                    return "%s()" % 名 if 名 else ""
        return ""

    def 存配置(self):
        配置 = dict(self.配置)
        配置.update(
            {
                "主题": self.主题["名"],
                "字号": self.字号,
                "行号": self.显示行号,
                "项目树": self.显示项目树,
                "对照表": self.显示对照表,
                "缩进线": self.显示缩进线,
                "制表宽": self.制表宽,
                "自动高亮": self.自动高亮,
                "运行前清空": self.运行前清空,
                "最近": self.最近,
                "项目目录": self._持久项目目录,
                "窗口尺寸": self._当前尺寸(),
            }
        )
        self.配置 = 配置
        存配置(配置)

    # —— 快捷键 ——

    def _绑快捷键(self):
        根 = self.根
        绑定 = {
            "<Control-n>": lambda e: self.新建(),
            "<Control-o>": lambda e: self.打开文件(),
            "<Control-s>": lambda e: (self.保存当前文档(), "break")[1],
            "<Control-Shift-S>": lambda e: self.另存为(),
            "<Control-w>": lambda e: self.关闭当前(),
            "<F5>": lambda e: self.运行(),
            "<Shift-F5>": lambda e: self.停止(),
            "<F9>": lambda e: self.检查语法(),
            "<Control-f>": lambda e: self.查找替换(),
            "<Control-g>": lambda e: self.转到行(),
            "<Control-a>": lambda e: self.全选(),
            "<Control-q>": lambda e: self.退出(),
            "<Control-comma>": lambda e: self.打开设置(),
        }
        for 键, 函数 in 绑定.items():
            根.bind_all(键, 函数)

    def 启动(self):
        self.根.mainloop()


def theme_safe(主题, 键):
    return 主题.get(键, 主题.get("编辑器", "#ffffff"))


class 简单输入框(tk.Toplevel):
    def __init__(self, 主窗, 标题文本, 提示, 初始=""):
        super().__init__(主窗.根)
        self.结果 = None
        self.title(标题文本)
        self.transient(主窗.根)
        self.resizable(False, False)
        主题 = 主窗.主题
        self.configure(bg=主题["面板"])
        框 = tk.Frame(self, bg=主题["面板"], padx=14, pady=12)
        框.pack()
        tk.Label(框, text=提示, bg=主题["面板"], fg=主题["文本"], font=界面字体).pack(anchor="w")
        变量 = tk.StringVar(value=初始)
        self.输入 = tk.Entry(
            框,
            textvariable=变量,
            width=24,
            bg=主题["编辑器"],
            fg=主题["文本"],
            insertbackground=主题["光标"],
            relief="flat",
        )
        self.输入.pack(fill="x", pady=(6, 10), ipady=3)

        def 确定():
            self.结果 = 变量.get()
            self.destroy()

        钮行 = tk.Frame(框, bg=主题["面板"])
        钮行.pack(fill="x")
        for 文本, 命令 in (("确定", 确定), ("取消", self.destroy)):
            tk.Button(
                钮行,
                text=文本,
                command=命令,
                bg=主题["按钮"],
                fg=主题["文本"],
                relief="flat",
                padx=12,
                pady=3,
                font=界面字体,
                bd=0,
                activebackground=主题["按钮热"],
            ).pack(side="right", padx=4)
        self.bind("<Return>", lambda e: 确定())
        self.bind("<Escape>", lambda e: self.destroy())
        self.输入.focus_set()
        self.输入.select_range(0, "end")
        self.wait_window(self)


def simple_prompt(主窗, 标题文本, 提示, 初始):
    框 = 简单输入框(主窗, 标题文本, 提示, 初始)
    return 框.结果


def 启动(参数=None):
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    要打开 = [
        a for a in (sys.argv[1:] if 参数 is None else 参数) if os.path.exists(a)
    ]
    # 主窗口启动时会扫描 sys.argv；这里换成显式传入的路径，避免误开别的参数。
    # 文件和文件夹都收：双击文件夹「打开方式 → 核工坊」时 Qt 版会切项目，
    # Tk 版以前在这里就把文件夹过滤掉了，只剩一句什么都没有。
    sys.argv = [sys.argv[0]] + 要打开
    窗口 = 主窗口()
    窗口.启动()
    return 0


if __name__ == "__main__":
    sys.exit(启动())
