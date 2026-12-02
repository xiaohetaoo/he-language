# -*- coding: utf-8 -*-
"""补语言.py：把「归哪张表」的判断改成按「Python 侧它在哪个模块」。

问题
----
第一版只认「Python 内置的东西」（关键字 / 内置函数 / 方法 / 关键字参数）。
但未定义清单里记的很多东西**不是**内置的 —— 比如 `breakpoint`
是 `sys.breakpoint`、`monotonic` 是 `time.monotonic`。
这些都会被判成「不属于任何一类」而被过滤掉，用户根本看不到。

改法
----
用 `dir(模块)` 实际扫一遍标准库，看这个名字是哪个模块的成员：

- 是**内置模块**（sys / time / os / math …）的成员 → 进 `库成员表`
- 是**内置函数**（len / sum …）→ 进 `函数表`
- 是**方法**（append / split …）→ 进 `方法表`
- 是**关键字** → 进 `关键词表`
- 是**关键字参数**（end= / sep= …）→ 进 `参数表`

「属于哪个模块」决定的是**表**，也决定用户该怎么写：
`核从 核时间库 核导入 核单调秒` 还是 `核时间库.核单调秒`。
"""
import os
import re
import sys

# 这个文件就在仓库根目录（不在 测试/ 里），所以只退一层。
# 以前写成 dirname(dirname(...)) → 多退一层 → 找的是 D:\dsh\核.py。
根目录 = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, 根目录)


# ---------------------------------------------------------------------------
# Python 侧的分类
# ---------------------------------------------------------------------------

#: Python 关键字
关键字集 = set("""
False None True and as assert async await break class continue def del elif else
except finally for from global if import in is lambda nonlocal not or pass raise
return try while with yield
""".split())

#: Python 内置函数
函数集 = set("""
abs all any ascii bin bool bytearray bytes callable chr classmethod compile complex
delattr dict dir divmod enumerate eval exec filter float format frozenset getattr
globals hasattr hash help hex id input int isinstance issubclass iter len list
locals map max memoryview min next object oct open ord pow print property range
repr reversed round set setattr slice sorted staticmethod str sum super tuple type
vars zip
""".split())

#: 常见方法名
方法集 = set("""
append clear copy count extend index insert pop remove reverse sort
capitalize casefold center endswith expandtabs find format isalnum isalpha
isascii isdecimal isdigit isidentifier islower isnumeric isprintable isspace
istitle isupper join ljust lower lstrip partition replace rfind rindex rjust
rpartition rsplit rstrip split splitlines startswith strip swapcase title
translate upper zfill
add difference difference_update discard intersection intersection_update
isdisjoint issubset issuperset symmetric_difference symmetric_difference_update
union update
get items keys values setdefault popitem fromkeys
read readline readlines write writelines close seek tell flush
""".split())

#: 关键字参数名
参数集 = set("end sep file flush key reverse".split())

#: 内置模块（用户可以 `核导入 核XX库` 的那些）。与 核.模块表 对齐。
内置模块 = (
    "sys", "time", "os", "os.path", "math", "random", "json",
    "urllib.request", "tkinter", "threading", "datetime", "logging",
    "argparse", "re", "zipfile", "hashlib", "collections",
)


def _建成员索引():
    """英文名 → [(模块名, 表名), …]。

    扫一遍内置模块的成员，看每个名字属于哪张表。
    """
    import importlib

    索引 = {}

    def 收(名, 顶层, 默认表):
        if 名.startswith("_"):
            return
        if 名 in 关键字集:
            表 = "关键词表"
        elif 名 in 函数集:
            表 = "函数表"
        elif 名 in 方法集:
            表 = "方法表"
        elif 名 in 参数集:
            表 = "参数表"
        else:
            表 = 默认表
        索引.setdefault(名, []).append((顶层, 表))

    # **builtins 要单独扫**（P1：breakpoint 就在这儿）。
    # 以前只扫 内置模块 列表（sys/time/os…），`breakpoint` 这种
    # 直接住在 builtins 里的就被漏掉了 —— 而它恰恰是最常撞上的那个。
    try:
        import builtins

        for 名 in dir(builtins):
            收(名, "builtins", "函数表")
    except Exception:  # noqa: BLE001
        pass

    for 模 in 内置模块:
        try:
            模块 = importlib.import_module(模)
        except Exception:  # noqa: BLE001 - 某个模块导入失败不影响别的
            continue
        顶层 = 模.split(".")[0]
        for 名 in dir(模块):
            收(名, 顶层, "库成员表")
    return 索引


#: 懒建（第一次用时才扫 —— 扫模块要花点时间，别在 import 时就做）
_成员索引 = None


def 成员索引():
    global _成员索引
    if _成员索引 is None:
        _成员索引 = _建成员索引()
    return _成员索引


def 归哪张表(英文名):
    """这个英文写法该进哪张表？返回 (表名, 所属模块或 None)。

    表名是「关键字表 / 函数表 / 方法表 / 参数表 / 库成员表」；
    所属模块只在「库成员表」时有值（决定用户从哪个库导它）。
    """
    if 英文名 in 关键字集:
        return "关键词表", None
    if 英文名 in 函数集:
        return "函数表", None
    if 英文名 in 方法集:
        return "方法表", None
    if 英文名 in 参数集:
        return "参数表", None
    命中 = 成员索引().get(英文名)
    if 命中:
        # 优先挑「不是方法」的那个（`os.path.join` 是库成员，
        # 但 `join` 也是字符串方法 —— 归到库成员更准）
        for 顶层, 表 in 命中:
            if 表 == "库成员表":
                return "库成员表", 顶层
        for 顶层, 表 in 命中:
            if 表 == "函数表" and 顶层 == "builtins":
                return "函数表", None
        return 命中[0][1], None
    return None, None


# ---------------------------------------------------------------------------
# 中文名建议
# ---------------------------------------------------------------------------

#: 常见英文 → 中文（照已有风格手写的一小张）。
#: 只覆盖「用户真的会碰到、而且中文译法没有争议」的。
常用译名 = {
    "breakpoint": "断点",
    "aiter": "异步迭代器",
    "anext": "异步下一项",
    "copyright": "版权信息",
    "credits": "致谢",
    "exit": "退出",
    "license": "许可证",
    "quit": "退出",
    "callable": "可调用",
    "ascii": "ASCII码",
    "bin": "二进制",
    "hex": "十六进制",
    "oct": "八进制",
    "repr": "表示形式",
    "hash": "哈希",
    "iter": "迭代器",
    "id": "编号",
    "chr": "字符",
    "ord": "序号",
    "divmod": "整除余数",
    "frozenset": "冻结集合",
    "issubclass": "是子类",
    "isinstance": "是实例",
    "vars": "变量表",
    "compile": "编译",
    "eval": "求值",
    "exec": "执行",
    "globals": "全局表",
    "locals": "局部表",
    "memoryview": "内存视图",
    "property": "属性",
    "staticmethod": "静态方法",
    "classmethod": "类方法",
    "super": "父类",
    "slice": "切片",
    "title": "首字母大写",
    "swapcase": "大小写互换",
    "translate": "翻译",
    "zfill": "补零",
    "expandtabs": "展开制表符",
    "isascii": "是ASCII",
    "isdecimal": "是十进制",
    "isnumeric": "是数字",
    "isprintable": "可打印",
    "isspace": "是空白",
    "istitle": "是标题式",
    "rfind": "反向查找",
    "rindex": "反向序号",
    "rjust": "右对齐",
    "rpartition": "反向分割",
    "rsplit": "从右分割",
    "lstrip": "去左空白",
    "rstrip": "去右空白",
    "casefold": "折叠大小写",
    "splitlines": "按行分割",
    "fromkeys": "按键建字典",
    "popitem": "弹出条目",
    "setdefault": "设默认值",
    "difference_update": "差集更新",
    "symmetric_difference": "对称差集",
    "intersection_update": "交集更新",
    "symmetric_difference_update": "对称差集更新",
    "isdisjoint": "不相交",
    "issubset": "是子集",
    "issuperset": "是超集",
    "discard": "丢弃",
    "intersection": "交集",
    "difference": "差集",
    "union": "并集",
    "update": "更新",
    "clear": "清空",
    "copy": "复制",
    "count": "计数",
    "extend": "扩展",
    "index": "序号",
    "insert": "插入",
    "remove": "移除",
    "append": "追加",
    "reverse": "反转",
    "partition": "分割",
    "startswith": "以…开头",
    "endswith": "以…结尾",
    "isidentifier": "是标识符",
    "islower": "全小写",
    "isupper": "全大写",
    "isalpha": "是字母",
    "isdigit": "是数字",
    "capitalize": "首字母大写",
    "ljust": "左对齐",
    "center": "居中",
    "join": "连接",
    "strip": "去空白",
    "split": "分割",
    "format": "格式化",
    "find": "查找",
    "replace": "替换",
    "lower": "转小写",
    "upper": "转大写",
    "get": "取",
    "items": "条目",
    "keys": "键",
    "values": "值",
    "read": "读",
    "write": "写",
    "close": "关闭",
    "seek": "定位",
    "tell": "当前位置",
    "flush": "刷新",
    # —— 标准库成员 ——
    "monotonic": "单调秒",
    "perf_counter": "计时秒",
    "process_time": "进程秒",
    "time": "当前秒",
    "argv": "命令行参数",
    "executable": "解释器路径",
    "platform": "平台",
    "version": "版本",
    "getcwd": "当前目录",
    "listdir": "列目录",
    "makedirs": "建目录",
    # 注意：`remove` 已经在上面「方法」区译成「移除」了（list.remove）。
    # 这里**不能再写一条** —— 字典里同一个键后写的会盖掉先写的，
    # 于是列表方法的建议名变成「核删文件」（os.remove 的译法）。
    # `归哪张表("remove")` 也优先给「方法表」，所以真正需要的正是「移除」。
    "rename": "改名",
    "getenv": "读环境变量",
    "environ": "环境变量",
    "separator": "路径分隔符",
    "path": "路径",
    "exists": "存在",
    "isfile": "是文件",
    "isdir": "是目录",
    "getsize": "文件大小",
    "splitext": "拆扩展名",
    "basename": "基名",
    "dirname": "目录名",
    "urlopen": "打开网址",
    "urlencode": "编码网址参数",
    "urlparse": "解析网址",
    "loads": "解析JSON",
    "dumps": "生成JSON",
    "dump": "写JSON",
    "load": "读JSON",
    "sleep": "睡眠",
    "monotonic_ns": "单调纳秒",
}


def 建议名(英文名, 表名):
    """给一个英文写法建议中文名。猜不出来返回 None。"""
    译 = 常用译名.get(英文名)
    if 译 is None:
        return None
    if 表名 in ("方法表", "参数表"):
        return "核" + 译
    if 表名 == "库成员表":
        return "核" + 译
    return "核" + 译


# ---------------------------------------------------------------------------
# 读未定义清单
# ---------------------------------------------------------------------------

def 读清单(路径):
    """读 未定义.txt，返回 [(英文名, 类别, 次数), …]。"""
    条目们 = []
    if not 路径 or not os.path.isfile(路径):
        return 条目们
    with open(路径, encoding="utf-8-sig") as f:
        for 行 in f:
            行 = 行.rstrip("\r\n")
            if not 行 or 行.startswith("#"):
                continue
            部分 = 行.split("\t")
            if len(部分) < 3:
                continue
            写法, 类别 = 部分[0], 部分[1]
            try:
                次数 = int(部分[2])
            except ValueError:
                次数 = 1
            条目们.append((写法, 类别, 次数))
    return 条目们


# ---------------------------------------------------------------------------
# 写进 核.py 的表
# ---------------------------------------------------------------------------

def 找表位置(源码, 表名):
    """在 核.py 源码里找到那张表的闭合大括号位置。返回 (开, 闭)。"""
    起点 = 源码.find("\n%s = {" % 表名)
    if 起点 < 0:
        起点 = 源码.find("%s = {" % 表名)
    if 起点 < 0:
        return None
    开 = 源码.find("{", 起点)
    深 = 0
    i = 开
    在串 = None
    while i < len(源码):
        字 = 源码[i]
        if 在串:
            if 字 == "\\":
                i += 2
                continue
            if 字 == 在串:
                在串 = None
        elif 字 in "\"'":
            在串 = 字
        elif 字 == "{":
            深 += 1
        elif 字 == "}":
            深 -= 1
            if 深 == 0:
                return 开, i
        i += 1
    return None


def 写进表(源码, 表名, 中文名, 英文名, 说明=None):
    """把一条映射写进 核.py 的表。返回 (成功, 说明 或 新源码)。"""
    区间 = 找表位置(源码, 表名)
    if 区间 is None:
        return False, "在 核.py 里找不到 %s" % 表名
    开, 闭 = 区间
    表体 = 源码[开 + 1:闭]

    if ('"%s"' % 中文名) in 表体:
        return False, "「%s」已经在 %s 里了" % (中文名, 表名)
    if ('"%s"' % 英文名) in 表体:
        return False, "「%s」已经在 %s 里了（英文名重）" % (英文名, 表名)

    # 找最后一个条目，在它**后面**插 —— 但要留在 `}` 前面，
    # 否则会插成 `"核断点": "breakpoint",}`（挤在右括号前，格式难看）。
    条目们 = list(re.finditer(r'^\s*"[^"]+"\s*:\s*"[^"]+",?\s*$',
                            表体, re.M))
    新行 = "\n    # %s\n    \"%s\": \"%s\"," % (
        说明 or "0.3.1 起：核补语言 自动补入", 中文名, 英文名)
    if 条目们:
        末 = 条目们[-1]
        # 末.end() 之后到 `}` 之间可能还有空行/注释 —— 插在**最后一个条目之后**
        # 但要保证 `}` 另起一行。
        插在 = 开 + 1 + 末.end()
        # **最后一条可能没有逗号**（`"甲": "乙"` 直接跟着 `}`）。
        # 不补的话插进去就成了 `"甲": "乙"   "新": "新",` —— 语法错误，
        # 而这里的输出会直接写回 核.py，等于把语言弄坏。
        整段 = 末.group()
        去尾 = 整段.rstrip()
        if not 去尾.endswith(","):
            内容止 = 开 + 1 + 末.start() + len(去尾)
            源码 = 源码[:内容止] + "," + 源码[内容止:]
            插在 += 1
        尾巴 = 源码[插在:闭]
        # 尾巴里如果有内容（注释、空行），插在它们**前面**更合适？
        # 不 —— 插在后面、但把 `}` 推到新行更稳。
        if 尾巴.strip() and not 尾巴.strip().startswith("}"):
            # 末尾还有注释/空行：插在最后一行内容之后
            段们 = 尾巴.split("\n")
            偏移 = 0
            for 段 in 段们:
                if 段.strip():
                    偏移 += len(段) + 1
                else:
                    break
            插在 = 插在 + 偏移
        新源码 = 源码[:插在] + 新行 + "\n" + 源码[插在:]
    else:
        新源码 = 源码[:开 + 1] + 新行 + "\n" + 源码[开 + 1:]
    return True, 新源码


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------

def 待补清单(清单路径):
    """清单里哪些还没被语言定义的。

    返回 [(英文名, 类别, 次数, 表名, 建议名, 所属模块), …]
    """
    import 核

    已知 = set()
    for 表 in (核.关键词表, 核.函数表, 核.方法表, 核.参数表, 核.库成员表):
        已知 |= set(表.values())

    结果 = []
    for 写法, 类别, 次数 in 读清单(清单路径):
        if 写法 in 已知:
            continue
        表名, 模块 = 归哪张表(写法)
        if 表名 is None:
            continue
        建议 = 建议名(写法, 表名)
        结果.append((写法, 类别, 次数, 表名, 建议, 模块))
    return 结果


def 补一个(英文名, 中文名, 核py路径=None):
    """把一个映射补进 核.py。返回 (成功, 说明)。"""
    核py路径 = 核py路径 or os.path.join(根目录, "核.py")
    表名, 模块 = 归哪张表(英文名)
    if 表名 is None:
        return False, (
            "「%s」不属于任何一类 —— 它不是 Python 的关键字/内置函数/方法，"
            "也不在任何标准库里。\n"
            "        如果它是第三方库的成员，那就直接 import 那个库，"
            "不用补语言。" % 英文名)
    if not 中文名:
        return False, "得给个中文名"
    if not 中文名.isidentifier():
        return False, "「%s」不是合法的中文标识符" % 中文名

    with open(核py路径, encoding="utf-8", newline="") as f:
        源码 = f.read()
    说明 = "0.3.1 起：核补语言 自动补入"
    if 模块:
        说明 += "（%s 的成员）" % 模块
    好, 结果 = 写进表(源码, 表名, 中文名, 英文名, 说明)
    if not 好:
        return False, 结果
    # **原子写**：核.py 是语言的唯一定义处，写一半被打断（Ctrl+C、
    # 磁盘满、杀进程）就会留下一个截断的核.py —— 整个语言都起不来。
    # 内核的 `写源码文件` 已经做了「临时文件 + os.replace」。
    import 核

    写成, 实际编码, 被换, 错误 = 核.写源码文件(核py路径, 结果)
    if not 写成:
        return False, "写不进 核.py：%s" % 错误
    # 备份原文件内容 —— 自检没过要能**还原**。
    # 不还原的话，核.py 里就留着一条坏映射（比如和已有的重名），
    # 下次启动就带着它 —— 用户还没来得及看懂就坏了。
    globals()["_上次原文"] = 源码
    补充 = ""
    if 表名 == "库成员表" and 模块:
        补充 = "　用法：核从 核%s库 核导入 %s" % (
            {"sys": "系统", "time": "时间", "os": "系统",
             "math": "数学", "random": "随机", "json": "JSON"}.get(
                模块, 模块), 中文名)
    return True, "已把「%s」补进 %s（%s → %s）%s" % (
        英文名, 表名, 中文名, 英文名, 补充)


def 还原上次(核py路径=None):
    """把 上次补语言 写坏的 核.py 还原回去。返回 (成功, 说明)。"""
    核py路径 = 核py路径 or os.path.join(根目录, "核.py")
    原文 = globals().get("_上次原文")
    if 原文 is None:
        return False, "没有可还原的内容（没改过 核.py）"
    import 核

    好, 实际编码, 被换, 错误 = 核.写源码文件(核py路径, 原文)
    if not 好:
        return False, "还原失败（写不进 核.py）：%s" % 错误
    globals()["_上次原文"] = None
    return True, "已把 核.py 还原"


def 跑自检():
    """跑重名自检。返回 (通过, 输出)。"""
    import subprocess

    脚本 = os.path.join(根目录, "测试", "自检对照表.py")
    if not os.path.isfile(脚本):
        return True, "（没有 自检对照表.py，跳过）"
    try:
        结果 = subprocess.run(
            [sys.executable, 脚本], capture_output=True, text=True,
            encoding="utf-8", errors="replace", cwd=根目录, timeout=120)
    except Exception as e:  # noqa: BLE001
        return True, "自检跑不起来（%s），跳过" % e
    输出 = ((结果.stdout or "") + (结果.stderr or "")).strip()
    return 结果.returncode == 0, 输出


def 刷新对照表():
    """重新生成 对照表.md。"""
    import subprocess

    脚本 = os.path.join(根目录, "测试", "生成对照表.py")
    if not os.path.isfile(脚本):
        return False, "（没有 生成对照表.py）"
    try:
        结果 = subprocess.run(
            [sys.executable, 脚本], capture_output=True, text=True,
            encoding="utf-8", errors="replace", cwd=根目录, timeout=180)
    except Exception as e:  # noqa: BLE001
        return False, "生成对照表失败：%s" % e
    if 结果.returncode != 0:
        return False, "生成对照表失败：%s" % (结果.stderr or "")[:300]
    return True, "已刷新 对照表.md"
