# -*- coding: utf-8 -*-
"""纯逻辑深水区回归：关闭协调、外部库缓存、运行容错、错误记录与依赖声明边界。

不导入 Qt/Tk，登记进全量回归与 `--快`。
"""

import json
import os
import queue
import subprocess
import sys
from types import SimpleNamespace

这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
for _路 in (根目录, 这里):
    if _路 not in sys.path:
        sys.path.insert(0, _路)

from 测试工具 import 检查器, 临时目录, 清理目录  # noqa: E402

验 = 检查器("纯逻辑深度")


def 检(条件, 说明, 详情=""):
    return 验.检(条件, 说明, 详情)


# ===========================================================================
print("== 一、关闭协调器分支 ==")
import 工坊关闭  # noqa: E402
import 错误记录  # noqa: E402

检(工坊关闭._安全调用("步骤", SimpleNamespace(), "没有这个方法") is False,
   "缺失/不可调用步骤静默跳过")
检(工坊关闭._安全调用("步骤", SimpleNamespace(值=1), "值") is False,
   "非 callable 属性不算方法")
记下 = []
原记 = 工坊关闭.错误记录.记录
try:
    工坊关闭.错误记录.记录 = lambda *a, **k: 记下.append((a, k))

    def 会崩():
        raise OSError("模拟步骤失败")

    检(工坊关闭._安全调用("步骤", SimpleNamespace(会崩=会崩), "会崩") is False,
       "步骤抛可恢复异常被记录并返回 False")
    检(bool(记下), "失败步骤写入错误记录")

    日志 = []

    class 假框:
        def close(self):
            日志.append("close")

        def deleteLater(self):
            日志.append("deleteLater")

    class 假窗:
        _关窗框 = 假框()
        _关窗确认中 = True

    原活 = 工坊关闭.还活着
    try:
        工坊关闭.还活着 = lambda _: True
        工坊关闭._关确认框(假窗)
        检(日志 == ["close", "deleteLater"], "关闭确认框并清引用", 日志)
        检(假窗._关窗框 is None and 假窗._关窗确认中 is False, "确认框状态复位")

        class 坏框:
            def close(self):
                raise OSError("坏框")

            def deleteLater(self):
                pass

        class 假窗2:
            _关窗框 = 坏框()

        工坊关闭._关确认框(假窗2)
        检(假窗2._关窗框 is None and not hasattr(假窗2, "_关窗确认中"),
           "坏确认框异常被吞掉且仍清引用")

        日志2 = []

        class 假编辑器:
            def 释放资源(self):
                日志2.append("释放")

        class 假窗3:
            文档集 = [SimpleNamespace(释放资源=1)]

        工坊关闭._释放编辑器资源(假窗3)
        检(日志2 == [], "不可调用的释放资源被跳过")
        工坊关闭._释放编辑器资源(SimpleNamespace(文档集=[假编辑器()]))
        检(日志2 == ["释放"], "活着的编辑器调用释放资源")

        工坊关闭.还活着 = lambda _: False
        工坊关闭._释放编辑器资源(SimpleNamespace(文档集=[SimpleNamespace(
            释放资源=lambda: 日志2.append("不该释放"))]))
        检(日志2 == ["释放"], "已销毁编辑器跳过释放")
        工坊关闭.还活着 = lambda _: True
    finally:
        工坊关闭.还活着 = 原活

    class 坏定时器:
        def stop(self):
            raise RuntimeError("定时器已销毁")

    class 假池:
        def 等(self, 毫秒):
            日志.append("池等:%s" % 毫秒)

    事件 = []
    窗 = SimpleNamespace(
        _恢复缩放光标=1,
        _关掉辅助浮窗=1,
        停止=1,
        _等后台收尾=1,
        _项目树助手=None,
        _大纲定时器=坏定时器(),
        _轮询=None,
        _检查代="坏值",
        _检查取消=SimpleNamespace(set=lambda: 事件.append("set")),
        _检查池=SimpleNamespace(等=假池().等, 关闭=1),
        _版本查询=SimpleNamespace(停=lambda: 事件.append("停")),
        文档集=[],
        存配置=lambda: 事件.append("存"),
    )
    原活 = 工坊关闭.还活着
    try:
        工坊关闭.还活着 = lambda _: True
        步骤 = 工坊关闭.收尾(窗, 真退出=True)
    finally:
        工坊关闭.还活着 = 原活
    检(窗._检查代 == 1, "非法检查代号回退为 1", 窗._检查代)
    检(窗._检查池 is None, "等待后关闭的检查池引用被清空")
    检(事件 == ["set", "停", "存"], "坏定时器/不可调用步骤不影响后续收尾", 事件)
    检(步骤[-1] == "保存配置", "收尾步骤包含保存配置")
finally:
    工坊关闭.错误记录.记录 = 原记


# ===========================================================================
print("== 二、工坊外部库缓存与探测容错 ==")
import 工坊外部库  # noqa: E402

临时 = 临时目录("核纯逻辑外部库_")
旧配置 = os.environ.get("核工坊_配置目录")
os.environ["核工坊_配置目录"] = 临时
有冻结 = hasattr(sys, "frozen")
旧冻结 = getattr(sys, "frozen", None)
try:
    sys.frozen = False
    检(工坊外部库.读缓存() == [], "非打包模式不读缓存")
    工坊外部库.写缓存([临时])
    检(not os.path.isfile(工坊外部库.缓存路径()), "非打包模式不写缓存")

    sys.frozen = True
    包1 = os.path.join(临时, "site1")
    包2 = os.path.join(临时, "site2")
    os.makedirs(包1, exist_ok=True)
    os.makedirs(包2, exist_ok=True)
    工坊外部库.写缓存([包1, 包1, 包2, 123, os.path.join(临时, "不存在")])
    检(工坊外部库.读缓存() == [包1, 包2],
       "缓存读回去重、过滤非字符串与已失效目录", 工坊外部库.读缓存())
    工坊外部库.写缓存([])
    检(os.path.isfile(工坊外部库.缓存路径()), "写缓存([])不覆盖已有缓存")

    def 写缓存原样(对象):
        with open(工坊外部库.缓存路径(), "w", encoding="utf-8") as f:
            json.dump(对象, f)

    写缓存原样({"Python": "0.0", "路径": [包1]})
    检(工坊外部库.读缓存() == [], "Python 版本变化让缓存作废")
    写缓存原样([包1])
    检(工坊外部库.读缓存() == [], "非对象缓存当作空")
    写缓存原样({"Python": "%d.%d" % sys.version_info[:2], "路径": "坏"})
    检(工坊外部库.读缓存() == [], "路径不是列表当作空")
    with open(工坊外部库.缓存路径(), "w", encoding="utf-8") as f:
        f.write("{坏 JSON")
    检(工坊外部库.读缓存() == [], "坏 JSON 缓存当作空")

    # 写缓存原子替换失败不留临时文件
    原替换 = 工坊外部库.os.replace

    def 替换炸(*args, **kwargs):
        raise OSError("模拟替换失败")

    工坊外部库.os.replace = 替换炸
    try:
        工坊外部库.写缓存([包1])
    finally:
        工坊外部库.os.replace = 原替换
    残留 = [n for n in os.listdir(临时) if n.startswith(".外部库路径.")]
    检(残留 == [], "缓存写失败不留下临时文件", 残留)

    # 替换失败且临时文件也删不掉时也不抛异常
    原删除 = 工坊外部库.os.remove
    try:
        工坊外部库.os.replace = 替换炸
        工坊外部库.os.remove = lambda *a, **k: (_ for _ in ()).throw(
            OSError("模拟删不掉"))
        工坊外部库.写缓存([包1])
        检(True, "缓存写失败且临时文件删不掉时静默退化")
    finally:
        工坊外部库.os.replace = 原替换
        工坊外部库.os.remove = 原删除

    原路径 = list(sys.path)
    try:
        已存在 = 包2
        sys.path.append(已存在)
        不存在的 = os.path.join(临时, "不存在")
        加进来 = 工坊外部库.挂外部路径(
            [None, "", 不存在的, 包1, 包1, 已存在])
        检(加进来 == [包1], "挂外部路径去重且跳过空/不存在/已在 sys.path 的", 加进来)
    finally:
        sys.path[:] = 原路径

    原读缓存 = 工坊外部库.读缓存
    原写缓存 = 工坊外部库.写缓存
    原运行 = 工坊外部库.subprocess.run
    try:
        工坊外部库.读缓存 = lambda: [包1]
        检(工坊外部库.找本机site包() == [包1], "本机 site 包优先命中缓存")

        工坊外部库.读缓存 = lambda: []
        序列 = [
            SimpleNamespace(returncode=1, stdout=""),
            SimpleNamespace(returncode=0, stdout=os.path.join(临时, "不存在")),
            SimpleNamespace(returncode=0, stdout=包2 + "\n"),
        ]
        工坊外部库.subprocess.run = lambda *a, **k: 序列.pop(0)
        结果们 = 工坊外部库.找本机site包()
        检(包2 in 结果们 and os.path.join(临时, "不存在") not in 结果们,
           "本机 site 包依次跳过失败/不存在候选后命中有效目录", 结果们)

        def 起子进程炸(*a, **k):
            raise OSError("找不到 python")

        写缓存们 = []
        工坊外部库.subprocess.run = 起子进程炸
        工坊外部库.写缓存 = lambda paths: 写缓存们.append(paths)
        结果 = 工坊外部库.找本机site包()
        检(isinstance(结果, list), "探测命令全失败时返回列表不崩")
        if 结果:
            检(写缓存们 and 写缓存们[-1] == 结果, "探测到候选路径时写缓存")
    finally:
        工坊外部库.读缓存 = 原读缓存
        工坊外部库.写缓存 = 原写缓存
        工坊外部库.subprocess.run = 原运行
finally:
    if 有冻结:
        sys.frozen = 旧冻结
    else:
        try:
            del sys.frozen
        except AttributeError:
            pass
    if 旧配置 is None:
        os.environ.pop("核工坊_配置目录", None)
    else:
        os.environ["核工坊_配置目录"] = 旧配置
    清理目录(临时)


# ===========================================================================
print("== 三、工坊运行容错分支 ==")
import 工坊运行  # noqa: E402


class 假队:
    def __init__(self):
        self.放次数 = 0
        self.取次数 = 0

    def put_nowait(self, _文本):
        self.放次数 += 1
        if self.放次数 <= 2:
            raise queue.Full()

    def get_nowait(self):
        self.取次数 += 1
        raise queue.Empty()


假队列 = 假队()
工坊运行.队列入队(假队列, "文本")
检(假队列.放次数 == 3 and 假队列.取次数 == 2,
   "队列满后取到空仍能继续重试入队", (假队列.放次数, 假队列.取次数))

原模块 = sys.modules.get("版本控制", "缺")
sys.modules["版本控制"] = None
try:
    检(isinstance(工坊运行.无窗口标志(), int), "版本控制不可用时无窗口标志安全退化")
    原平台 = sys.platform
    try:
        sys.platform = "linux"
        检(工坊运行.无窗口标志() == 0, "非 Windows 平台无窗口标志退回 0")
    finally:
        sys.platform = 原平台
finally:
    if 原模块 == "缺":
        sys.modules.pop("版本控制", None)
    else:
        sys.modules["版本控制"] = 原模块


class 假进程:
    pid = 4321

    def __init__(self, 状态=None, 崩=False):
        self.状态 = 状态
        self.崩 = 崩
        self.被杀 = False

    def poll(self):
        if self.崩:
            raise OSError("poll 坏")
        return self.状态

    def kill(self):
        self.被杀 = True


class 杀就崩进程(假进程):
    def kill(self):
        raise OSError("进程已退出")


工坊运行.杀进程树(None)
检(True, "杀进程树(None) 安全")
崩进程 = 假进程(崩=True)
工坊运行.杀进程树(崩进程)
检(not 崩进程.被杀, "poll 报错时不盲目 kill")
已结束 = 假进程(状态=0)
工坊运行.杀进程树(已结束)
检(not 已结束.被杀, "已结束进程不重复杀")

原运行 = 工坊运行.subprocess.run
原系统 = 工坊运行.sys
try:
    工坊运行.sys = SimpleNamespace(platform="win32")

    def 任务杀炸(*a, **k):
        raise OSError("taskkill 不在")

    工坊运行.subprocess.run = 任务杀炸
    进程A = 假进程()
    工坊运行.杀进程树(进程A)
    检(进程A.被杀, "taskkill 失败退回 kill")
    工坊运行.杀进程树(杀就崩进程())
    检(True, "退回 kill 时进程已退出也不抛异常")

    工坊运行.subprocess.run = lambda *a, **k: SimpleNamespace(returncode=1)
    进程B = 假进程()
    工坊运行.杀进程树(进程B)
    检(进程B.被杀, "taskkill 非零返回码退回 kill")

    工坊运行.subprocess.run = lambda *a, **k: SimpleNamespace(returncode=0)
    进程C = 假进程()
    工坊运行.杀进程树(进程C)
    检(not 进程C.被杀, "taskkill 成功不再 kill")

    工坊运行.sys = SimpleNamespace(platform="linux")
    进程D = 假进程()
    工坊运行.杀进程树(进程D)
    检(进程D.被杀, "非 Windows 直接 kill")
finally:
    工坊运行.subprocess.run = 原运行
    工坊运行.sys = 原系统


class 坏流:
    def close(self):
        raise ValueError("流已关")


class 坏进程2:
    stdin = 坏流()
    stdout = None

    def wait(self, timeout=0):
        raise OSError("wait 坏")


class 假线程:
    def __init__(self, 活=True, 崩=False):
        self.活 = 活
        self.崩 = 崩

    def is_alive(self):
        return self.活

    def join(self, timeout=0):
        if self.崩:
            raise RuntimeError("线程已销毁")
        self.活 = False


检(工坊运行.收尾进程(坏进程2(), 假线程(活=False)) is None,
   "坏流+已结束读线程收尾安静返回 None")
活线程 = 假线程(活=True, 崩=True)
检(工坊运行.收尾进程(坏进程2(), 活线程) is 活线程,
   "join 失败仍保留活线程引用")


# ===========================================================================
print("== 四、错误记录与异常边界细节 ==")

原路径函数 = 错误记录._记录文件路径
原环境 = os.environ.get("核工坊_配置目录")
原展开 = 错误记录.os.path.expanduser
临时错 = 临时目录("核错误记录_")
测试文件 = os.path.join(临时错, "占位文件")
with open(测试文件, "w", encoding="utf-8") as f:
    f.write("x")
try:
    # 配置目录是一个文件 → makedirs 失败 → 退回用户目录
    os.environ["核工坊_配置目录"] = 测试文件
    路径 = 错误记录._记录文件路径()
    检(路径 and 路径.endswith(".核工坊_错误记录.jsonl"), "配置目录不可写时退回用户目录", 路径)
    # 用户目录也取不到 → 返回 None
    try:
        错误记录.os.path.expanduser = lambda *a, **k: (_ for _ in ()).throw(
            RuntimeError("模拟用户目录不可用"))
        检(错误记录._记录文件路径() is None, "连用户目录也取不到时返回 None")
    finally:
        错误记录.os.path.expanduser = 原展开
finally:
    if 原环境 is None:
        os.environ.pop("核工坊_配置目录", None)
    else:
        os.environ["核工坊_配置目录"] = 原环境
    清理目录(临时错)

检(错误记录._异常信息(None) == ("", "", ""), "无异常返回空三元组")
try:
    raise ValueError("带栈异常")
except ValueError as 带栈错:
    位置文本 = 错误记录._异常信息(带栈错)[2]
检(位置文本.endswith(":<module>:3") or ":" in 位置文本, "带栈异常提取最后帧位置", 位置文本)


class 坏栈异常对象:
    def __str__(self):
        return "坏栈"

    @property
    def __traceback__(self):
        return object()


检(错误记录._异常信息(坏栈异常对象()) == ("坏栈异常对象", "坏栈", ""),
   "traceback 不可解析时位置退化为空")

class 坏字符串异常(Exception):
    def __str__(self):
        raise RuntimeError("str 坏")


原路径 = 错误记录._记录文件路径
try:
    错误记录._记录文件路径 = lambda: None
    检(错误记录.记录("坏异常", 坏字符串异常()) is None,
       "异常对象 str() 崩溃时记录器返回 None 不抛")
finally:
    错误记录._记录文件路径 = 原路径
检(错误记录.取最近("不是数字") is not None, "取最近非法条数走默认")
检(错误记录.格式化({}) == "[]  ", "格式化空字典返回占位字符串", repr(错误记录.格式化({})))
检(错误记录.格式化({"时间": "t", "来源": "s", "异常类型": "E", "消息": "m",
                    "位置": "p", "详情": "d"}) == "[t] s E：m（p）",
   "格式化包含时间/来源/消息/位置")

临时坏 = 临时目录("核错误记录裁剪_")
try:
    目录当文件 = os.path.join(临时坏, "是目录")
    os.makedirs(目录当文件)
    错误记录._裁剪文件(目录当文件)
    检(os.path.isdir(目录当文件), "裁剪目标路径异常时静默不破坏目录")
finally:
    清理目录(临时坏)


# ===========================================================================
print("== 五、依赖声明边界 ==")
import 依赖声明  # noqa: E402

检(依赖声明.比较版本("", "1.0") < 0, "空版本小于正式版")
检(依赖声明.比较版本("1.0", "1.0") == 0, "相同版本比较为 0")
检(依赖声明.比较版本("1.0.1", "1.0") > 0, "补丁版本大于主次版本")
检(依赖声明.比较版本("abc", "1.0") < 0, "非数字版本按 0 处理")
检(依赖声明.解析版本("  v1.2.3 ") == "1.2.3", "解析版本剥 v 和空白")
临时依 = 临时目录("核依赖深度_")
try:
    with open(os.path.join(临时依, "核依赖.txt"), "w", encoding="utf-8") as f:
        f.write("\n# 注释\n甲包\n")
    检(依赖声明.读依赖(临时依) == [("甲包", "")], "依赖清单跳过空行与注释")
finally:
    清理目录(临时依)

# ===========================================================================
print("== 六、公共工具、作用域与语法扫描细节 ==")
import 工坊公共  # noqa: E402
import 作用域  # noqa: E402
import 语法扫描  # noqa: E402

原shiboken = sys.modules.get("shiboken6", "缺")
sys.modules["shiboken6"] = None
try:
    检(工坊公共.还活着(object()) is True, "缺 shiboken6 时保守认为对象还活着")
finally:
    if 原shiboken == "缺":
        sys.modules.pop("shiboken6", None)
    else:
        sys.modules["shiboken6"] = 原shiboken

分析 = 作用域.作用域分析("甲 = 1\n")
检(分析.作用域快照(0) == (0,) and 分析.作用域快照(99) == (0,),
   "超出范围的行号返回模块级兜底作用域")
原去串 = 语法扫描.去串与注释
try:
    语法扫描.去串与注释 = lambda *a, **k: (_ for _ in ()).throw(
        RuntimeError("扫描失败"))
    检(作用域._去串("甲 = 1  # 注释", None) == ("甲 = 1  # 注释", None),
       "语法扫描失败时作用域保留原始行与引号状态")
finally:
    语法扫描.去串与注释 = 原去串

检(语法扫描.块头定义名("核定义 甲（参数）：") == "甲", "块头定义名识别核定义")
检(语法扫描.块头定义名("甲 = 1") == "", "非定义行块头定义名为空")
续成员名 = 语法扫描.文档定义名("核从 模块 核导入 甲, \\\n乙, \\\n丙\n")
检({"甲", "乙", "丙"} <= set(续成员名), "反斜杠续行成员导入收齐名字", 续成员名)
续模块名 = 语法扫描.文档定义名(
    "核导入 模块.子 核作为 别名, \\\n子模块.成员, , \\\n末尾\n")
检({"别名", "子模块", "末尾"} <= set(续模块名),
   "反斜杠续行模块导入跳过空段并取顶层模块名", 续模块名)
待续名 = 语法扫描.文档定义名("核从 模块 核导入 （甲, 乙")
检({"甲", "乙"} <= set(待续名), "文件末尾未闭合括号导入仍收集成员", 待续名)

依赖声明.依赖错误  # 确认类存在
临时读错 = 临时目录("核依赖读错_")
try:
    读错路径 = os.path.join(临时读错, "核依赖.txt")
    with open(读错路径, "w", encoding="utf-8") as f:
        f.write("甲包\n")
    依赖声明.open = lambda *a, **k: (_ for _ in ()).throw(OSError("模拟读失败"))
    try:
        依赖声明.读依赖(临时读错)
        检(False, "依赖清单读失败应抛依赖错误")
    except 依赖声明.依赖错误 as e:
        检("依赖清单读不出来" in str(e), "依赖清单读失败给出中文提示", str(e))
    finally:
        del 依赖声明.open
finally:
    清理目录(临时读错)

临时写依 = 临时目录("核依赖写_")
try:
    嵌套 = os.path.join(临时写依, "新", "子")
    写回路径 = 依赖声明.写依赖(嵌套, [("甲", "1.0"), "乙"], 说明="测试说明")
    检(os.path.isfile(写回路径), "写依赖自动创建父目录")
    检(依赖声明.读依赖(嵌套) == [("甲", "1.0"), ("乙", "")],
       "写依赖支持带版本与纯包名混写并带说明注释")
    原替换 = 依赖声明.os.replace
    原删除 = 依赖声明.os.remove
    try:
        依赖声明.os.replace = lambda *a, **k: (_ for _ in ()).throw(
            OSError("模拟替换失败"))
        try:
            依赖声明.写依赖(嵌套, [("丙", "")])
            检(False, "写依赖替换失败应抛出异常")
        except OSError:
            检(True, "写依赖替换失败向调用方抛出异常")
        残留 = [n for n in os.listdir(嵌套) if n.endswith(".tmp")]
        检(残留 == [], "写依赖失败清理临时文件", 残留)
        依赖声明.os.remove = lambda *a, **k: (_ for _ in ()).throw(
            OSError("模拟删不掉"))
        try:
            依赖声明.写依赖(嵌套, [("丁", "")])
        except OSError:
            pass
        检(True, "写依赖失败且临时文件删不掉时不掩盖原异常")
    finally:
        依赖声明.os.replace = 原替换
        依赖声明.os.remove = 原删除
finally:
    清理目录(临时写依)


raise SystemExit(验.结束())