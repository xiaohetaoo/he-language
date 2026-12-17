# -*- coding: utf-8 -*-
"""静态检查.py 重写：收窄到「宁可漏报，不可误报」。

第一版误报太多（拿 `例子/` 一试：04 报 15 个、07 报 29 个）：
- 函数参数没认（`核定义 f(名字)` → 名字 报「未定义」）
- `核异常 ... 核作为 甲`（except as）没认
- 循环变量重名被报成「重名遮蔽」（`核用 i 遍历` 两次是正常写法）
- 方法里的 `自己`（self）没认

误报比漏报更糟 —— 用户看到满屏假警报就不看了。
所以这一版：
1. **只报「未定义的名字」**（最有价值的一条）
2. 正确认：函数参数、except as、for 目标、with as、推导式变量
3. **不报「未使用」「重名」** —— 那两条误报率太高
   （未使用：函数参数/循环变量/临时变量都可能是有意的；
    重名：两个 for 循环都用 i 是完全正常的写法）

改完之后拿 `例子/` 全跑一遍，误报必须是 0。
"""
import os
import re
import sys

根目录 = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, 根目录)

import 核  # noqa: E402


class 问题:
    """一条检查结果。"""

    def __init__(self, 行, 列, 种类, 文字, 级别="错误"):
        self.行 = 行
        self.列 = 列
        self.种类 = 种类
        self.文字 = 文字
        self.级别 = 级别

    def __repr__(self):
        return "%s:%d:%d  [%s] %s" % (
            self.级别, self.行, self.列, self.种类, self.文字)

    def 排序键(self):
        return (self.行, self.列)


#: Python 层面真正常量的名字 —— 内核原样保留，不该报未定义
内置常量 = set("""
True False None NotImplemented Ellipsis __debug__
__name__ __file__ __doc__ __package__ __spec__ __loader__ __builtins__
self cls
""".split())

#: 常见英文名（用户可以直接写英文的）
常用英文 = set("""
print input len range int str float list dict set tuple bool type
sum max min abs sorted reversed enumerate zip map filter open round round
any all getattr setattr hasattr delattr isinstance issubclass callable
chr ord bin hex oct repr format hash iter next slice vars globals locals
compile eval exec dir id pow divmod frozenset bytes bytearray memoryview
property staticmethod classmethod super object
breakpoint exit quit help license copyright credits
monotonic perf_counter sleep time argv executable platform version
""".split())


def _去注释与串(行, 起始引号=None):
    """去掉注释和字符串内容，返回 (干净文本, 本行末尾未闭合的三引号)。

    `起始引号` 是**上一行**留下的未闭合三引号：跨行字符串的中间行
    整行都是字符串内容，不带上这个状态的话，中间行会被当成代码 ——
    实测 `核说(\"\"\"甲\\n乙\"\"\")` 会把第二行的「乙」报成未定义。

    处理不了就返回 (None, 起始引号)（调用方保持原状态继续往下走）。
    """
    try:
        串区, 注释起, 未闭合 = 核.扫描行(行, 起始引号)
    except Exception:  # noqa: BLE001
        return None, 起始引号
    出 = []
    i = 0
    n = len(行)
    while i < n:
        if 注释起 is not None and 注释起 >= 0 and i >= 注释起:
            break
        在串 = False
        for 起, 止 in 串区:
            if 起 <= i < 止:
                在串 = True
                break
        if 在串:
            出.append(" ")
            i += 1
            continue
        出.append(行[i])
        i += 1
    return "".join(出), 未闭合


def _括号深度(片段):
    """数一段文本里还没闭合的括号层数（([{ 中式全角也算）。"""
    深 = 0
    for 字 in 片段:
        if 字 in "([{（［｛【":
            深 += 1
        elif 字 in ")]}）］｝】":
            深 = max(0, 深 - 1)
    return 深


def _归一源码(源码):
    """按内核口径把代码区全角标点归一（不动字符串/注释内容）。

    静态检查里的定义/使用规则都是按半角 `=`、`:`、`核定义` 等写的；
    用户用中文输入法打出 `甲：整数 ＝ 1` 时，转译器会先归一，静态检查
    不归一就会把 `甲` 和注解里的 `整数` 都报成未定义（误报）。
    """
    try:
        return 核.规范化源码(源码)
    except Exception:  # noqa: BLE001 - 半截源码规范化失败时保持原样
        return 源码


#: 定义的性质 —— 决定这个名字能不能报「未使用」。
#: **只有 赋值 有机会被报**；其余一律豁免。理由见 检查未使用。
性质_赋值 = "赋值"
性质_参数 = "参数"
性质_函数 = "函数"
性质_类 = "类"
性质_导入 = "导入"
性质_循环 = "循环"
性质_解包 = "解包"
性质_其他 = "其他"


class 定义表(dict):
    """{名字: [行号, …]}，另带 `.性质`：{名字: 性质}。

    做成 dict 子类是为了**不破坏现有调用点** ——
    `名 in 定义` / `定义.get(名)` / `定义.keys()` 全都照旧能用。
    """

    def __init__(self):
        dict.__init__(self)
        self.性质 = {}


def 收集定义(源码):
    """收集源码里定义过的名字 → 定义表（dict，另带 .性质）。"""
    源码 = _归一源码(源码)
    行集 = 源码.split("\n")
    定义 = 定义表()

    def 记(名, 行号, 性质=性质_其他):
        if 名 and 名.isidentifier():
            定义.setdefault(名, []).append(行号)
            # 同一个名字可能有多处定义。取**最宽松**的性质：
            # 只要有一处「不能报」（参数/循环/导入…），整个名字就不报。
            # 宁可漏报。
            旧 = 定义.性质.get(名)
            # **解包优先于赋值**：`甲, 乙 = 1, 2` 会被「普通赋值」和
            # 「元组解包」两条正则**同时命中**，后者才是真实性质。
            # 只用一个解包值太常见，报了就是噪音。
            if (旧 is None or 旧 == 性质_其他
                    or 性质 in (性质_解包, 性质_参数)):
                定义.性质[名] = 性质

    # 跨行字符串（三引号）的状态要一行一行带下去：中间行整行都是字符串，
    # 不带状态会被当成代码，里面的中文词全被当成「用到的名字」。
    起始引号 = None
    干净行们 = []
    for 号, 行 in enumerate(行集, 1):
        干净, 起始引号 = _去注释与串(行, 起始引号)
        if 干净 is None:
            干净行们.append(行)
            continue
        干净行们.append(干净)

        # 核定义 名(参数1, 参数2) / 核类 名／英文 def / class（中英文混写）
        for m in re.finditer(
                r"(?:^|[\s（(])(?:核(?:定义|类)|def|class)\s+([^\s:：（(]+)\s*[（(]?",
                干净):
            记(m.group(1), 号, 性质_函数)
        # 核定义 名（无括号）／英文 def / class 无括号
        for m in re.finditer(
                r"(?:^|[\s（(])(?:核(?:定义|类)|def|class)\s+([^\s:：（(]+)\s*$",
                干净):
            记(m.group(1), 号, 性质_函数)

        # 函数参数：`核定义 f(甲, 乙=1, *丙, **丁)` / `def f(甲, 乙)`
        for m in re.finditer(
                r"(?:^|[\s（(])(?:核定义|def)\s+[^\s（(]*\s*[（(]([^）)]*)[）)]",
                干净):
            for 段 in m.group(1).split(","):
                段 = 段.strip()
                段 = 段.split("=")[0].split(":")[0].strip()
                段 = 段.lstrip("*").strip()
                if 段:
                    记(段, 号, 性质_参数)

        # 导入：`核导入 包` / `核导入 包 核作为 别名` /
        # `核从 包 核导入 甲, 乙` —— 被导入的名字都是「已定义」。
        #
        # 漏了这几条会误报两类**正常写法**：
        #     核导入 numpy              → 「numpy」未定义
        #     核导入 工具                → 本地 .xht 包名未定义
        # 前者是这张表的本职（让核语言用 pip 生态），后者是包管理器的主路径，
        # 两种都会让用户第一次试就撞上假警报。
        # 中文/英文 import 可能由分号隔开写在同一行，先按分号拆成语句，
        # 免得 `import os; import sys` 把 `os` 吞掉、把 `import` 当绑定名。
        for 语句 in re.split(r"[;；]", 干净):
            _导入段 = 语句
            if "核从" in _导入段:
                # `核从 工具 核导入 甲` —— `工具` 是模块名，也是「已知」的，
                # 不然会误报「工具没有定义过」。
                _从 = re.search(r"核从\s+([^\s,，]+)\s+核导入", _导入段)
                if _从:
                    记(_从.group(1), 号, 性质_导入)
                _位 = _导入段.find("核导入")
                if _位 >= 0:
                    _导入段 = "核导入" + _导入段[_位 + len("核导入"):]
            for m in re.finditer(r"核导入\s+([^\n]+)$", _导入段):
                for 段 in re.split(r"[,，]", m.group(1)):
                    # 单行括号导入 `核从 工具 核导入 (甲, 乙)` 与英文 import
                    # 一样要去掉包裹成员的括号；否则 `(甲` / `乙)` 不是标识符，
                    # 会把正常导入的名字报成「未定义」。
                    段 = 段.strip().strip("()（）").strip()
                    # `X 核作为 Y` / `X as Y` —— 绑定别名；原名也记成导入，
                    # 否则 `收集使用` 会把导入行里的原名报成「未定义」。
                    _别 = re.split(r"核作为|\bas\b", 段)
                    if len(_别) > 1:
                        for 部 in _别:
                            词们 = 部.strip().split()
                            if 词们 and 词们[0].isidentifier():
                                记(词们[0], 号, 性质_导入)
                    else:
                        段 = 段.split()[0] if 段.split() else ""
                        if 段 and 段.isidentifier():
                            记(段, 号, 性质_导入)

            # 英文 from ... import / import（与中文导入同一口径）：
            # 模块名和原名也要记，否则 `收集使用` 会把 import 行里的名字报未定义。
            _英从 = re.search(
                r"(?:^|[;\s])from\s+([^\s,，]+)\s+import\s+(.+)$", _导入段)
            if _英从:
                _模 = _英从.group(1).split(".")[0]
                if _模 and _模.isidentifier():
                    记(_模, 号, 性质_导入)
                for 段 in re.split(r"[,，]", _英从.group(2).strip().strip("()（）")):
                    段 = 段.strip()
                    if not 段 or 段 == "*":
                        continue
                    名们 = []
                    for 部 in re.split(r"\bas\b|核作为", 段):
                        for 词 in 部.split():
                            if 词.isidentifier():
                                名们.append(词)
                    for 名 in 名们:
                        记(名, 号, 性质_导入)
            else:
                for m in re.finditer(r"(?:^|[;\s])import\s+([^\n]+)$", _导入段):
                    for 段 in re.split(r"[,，]", m.group(1)):
                        段 = 段.strip().strip("()（）")
                        if not 段:
                            continue
                        for 部序, 部 in enumerate(re.split(r"\bas\b|核作为", 段)):
                            for 词 in 部.split():
                                名 = 词.split(".")[0] if 部序 == 0 else 词
                                if 名.isidentifier():
                                    记(名, 号, 性质_导入)

        # 函数签名里的 `参数=默认值` 不是「赋值」：
        # `核定义 f(甲: int = 1, 乙: str = "x")` 里，原来的「名 =」正则
        # 会把 `int = 1` 的 int、`str = "x"` 的 str 当成被赋值的名字，
        # 于是报「int 赋了值但没读过」—— 用户根本没写过这两个变量。
        # 把本行 `核定义/def` 的括号段抹成空格再扫赋值。
        扫 = 干净
        if "核定义" in 扫 or re.search(r"(?:^|[\s(])def\s", 扫):
            起 = 扫.find("(")
            if 起 >= 0:
                层 = 0
                for 位 in range(起, len(扫)):
                    if 扫[位] == "(":
                        层 += 1
                    elif 扫[位] == ")":
                        层 -= 1
                        if 层 == 0:
                            扫 = 扫[:起] + " " * (位 - 起 + 1) + 扫[位 + 1:]
                            break

        # 带类型标注的赋值：`丙: int = 2`。
        # 原来的「名 =」正则碰到冒号就断了，于是 丙 进不了定义表
        # （下面用一次报一次「没有定义过」），而标注里的 int 反被当成
        # 目标（「int 赋了值但没读过」）。这里先单独认一遍。
        for m in re.finditer(
                r"(?:^|[^\w.])([^\s:，,=]+)\s*:\s*[^=\n]+=(?!=)", 扫):
            名 = m.group(1).strip()
            # 切片赋值 `甲[0:1] = …` 会被这条正则误当成「甲[0」——
            # 只认真正的标识符，别往定义表里塞垃圾键。
            if 名.isidentifier():
                记(名, 号, 性质_赋值)

        # 赋值：`名 = ...`（排除 ==、!=、<=、>=）
        for m in re.finditer(
                r"(?:^|[^\w.])([^\s=!<>+\-*/%:\[\]{},()]+)\s*=(?![=])", 扫):
            名 = m.group(1).strip()
            # 两种「看着像赋值、其实不是」的位置：
            #   ① 前一个非空字符是冒号 —— `丙: int = 2` 里的 int
            #      （真正的目标 丙 已由上面那条规则认掉）；
            #   ② 在没闭合的括号里 —— `核说(甲=1)` / 默认参数这类
            #      关键字参数名，不是变量定义。
            # 不跳过的话会凭空多出 int/str 这种「赋了值没读过」的假警报。
            if 扫[:m.start(1)].rstrip().endswith(":"):
                continue
            if _括号深度(扫[:m.start(1)]) > 0:
                continue
            记(名, 号, 性质_赋值)

        # **元组解包**：`a, b = 0, 1` 左边每个名字都是定义。
        # 漏了它 `a`/`b` 会被报「未定义」——
        # 第一版拿 例子/04_函数.xht 一试就误报了 4 个。
        for m in re.finditer(
                r"(?:^|[^\w.])([^=\n]+?)\s*=(?![=])", 扫):
            左边 = m.group(1).strip()
            if not 左边:
                continue
            # `=` 在圆括号里时是调用关键字实参或函数默认值，不是元组解包；
            # 以前用 `"核" in 左边` 一刀切，会把 `核甲, 核乙 = 1, 2`
            # 以及 `甲, 核乙 = …` 的目标漏掉（合法的中文名恰好含「核」）。
            if _括号深度(扫[:m.end()]) > 0:
                continue
            if "," in 左边 or "，" in 左边:
                for 段 in re.split(r"[,，]", 左边):
                    段 = 段.strip().strip("()（）").strip()
                    # 解包里的星号（`甲, *乙 = …`）不是名字的一部分
                    段 = 段.lstrip("*").strip()
                    if (段 and 段.isidentifier()
                            and 段 not in 核.关键词表):
                        记(段, 号, 性质_解包)

        # for 目标：`核用 X 遍历 列表` / `for X in …`，以及中英文混写
        # `for X 核在 …`、`核用 X in …`、`for X 遍历 …`（X 可以是
        # `甲, 乙` 这种并列/解包目标）。
        #
        # 以前只抓第一个名字（`([^\s，,]+)`），于是
        #     核用 甲, 乙 遍历 一对对:
        # 里 甲 和 乙 **都被报「未定义」** —— 每个循环都刷两行假警报。
        #
        # `核在` 也是 in（本轮补）：`核用 i 核在 [1, 2]` 是完全合法的写法
        # （关键词表里 核在 → in），但以前只认 遍历，于是 i 被报未定义 ——
        # 一条假警报出现在一个能正常跑的程序上，最伤信任。
        for m in re.finditer(
                r"(?:^|[^\w.])(?:核用|for)\s+(.+?)\s+(?:遍历|核在|in\b)",
                干净):
            for 段 in re.split(r"[,，]", m.group(1)):
                段 = 段.strip().strip("()（）[]［］").strip()
                # **星号目标是解包**（本轮补）：`核用 *甲, 乙 核在 对:` 是
                # 合法写法（Python 的 `for *a, b in ...`），星号不是名字。
                # 不剥掉的话 `*甲` 不是标识符，甲 一直进不了定义表 ——
                # 实测这一个循环体就刷出两行「甲没有定义过」的假警报。
                段 = 段.lstrip("*").strip()
                if 段 and 段.isidentifier():
                    记(段, 号, 性质_循环)

        # 海象 `(甲 := 3)` —— 左边的名字是**新绑定**。
        # 不认它的话 `核若 (甲 := 输入()) > 0:` 里 甲 用一次报一次。
        for m in re.finditer(r"(?:^|[^\w])([^\s(),\[\]{},:=+\-*/%<>!]+)\s*:=",
                             干净):
            段 = m.group(1).strip()
            if 段 and 段.isidentifier():
                记(段, 号, 性质_赋值)

        # match/case 的捕获模式：`核情况 甲:` / `case 甲:` / `[甲, 乙]` /
        # `点(甲)` / `{"名": 甲}` 里的 甲 都是**新绑定**（Python 的 case 捕获）。
        # 不认它们的话，一段完全合法的 match 会被 查错 报成
        # 「甲 没有定义过」两次（模式行一次、使用行一次）。
        #
        # 只取冒号前的模式段、去掉守卫；`点(` 这种类名、`x=` 这种
        # 关键字模式名、以及带点的值模式都不算绑定。
        # 注意用**贪婪到行尾最后一个冒号**：字典模式 `{"名": 甲}` 里
        # 也有冒号，按「第一个冒号」切会把模式截成 `{`，甲 就丢了。
        for m in re.finditer(
                r"(?:核情况|(?<![0-9A-Za-z_])case)\s+(.+)[:：]\s*$", 干净):
            模式 = re.split(r"\s*(?:核若|如果|if)\s+", m.group(1))[0]
            for 名m in re.finditer(r"[^\W\d]\w*", 模式, re.UNICODE):
                名 = 名m.group(0)
                if 名 in 核.关键词表:
                    continue
                # `_` 是通配符：虽然不绑定任何名字，但它在使用扫描里
                # 是个标识符 —— 不记下来的话 `核情况 _:` 会被报
                # 「_ 没有定义过」。记成 性质_其他 既消警报、也不会
                # 冒出「赋了值但没读过」。
                if 名 == "_":
                    记(名, 号, 性质_其他)
                    continue
                前 = 模式[名m.start() - 1] if 名m.start() > 0 else ""
                后 = 模式[名m.end()] if 名m.end() < len(模式) else ""
                # 类模式名（后面紧跟括号）、关键字模式名（后面接 =）、
                # 值模式（前后带点）都不是绑定
                if 后 in ("(", "（", "=") or 前 == "." or 后 == ".":
                    continue
                记(名, 号, 性质_其他)

        # 匿名函数参数：`核匿名 甲, 乙: 甲 + 乙` / `lambda 甲, 乙: …`
        for m in re.finditer(r"(?<![\w.])(?:核匿名|lambda)\s+([^:：]+)[:：]", 干净):
            for 段 in re.split(r"[,，]", m.group(1)):
                段 = 段.strip().split("=")[0].strip()
                if 段 and 段.isidentifier():
                    记(段, 号, 性质_参数)

        # global / nonlocal 声明中的名字不是「未定义」
        for m in re.finditer(
                r"(?:^|;)\s*(?:核全局|global|核非局部|nonlocal)\s+([^;\n]+)",
                干净):
            for 段 in re.split(r"[,，]", m.group(1)):
                段 = 段.strip()
                if 段 and 段.isidentifier():
                    记(段, 号, 性质_其他)

        # 别名绑定：`except X as 甲` / `with X 核作为 甲` / `from x import y as 甲`
        # —— 中英文引导词与中英文 `as` 可以任意混写，统一按 `核作为|as`
        # 收集，不再分别依赖 `核异常` / `核带` 这类前置引导词。
        # 先处理 `with ... as (甲, 乙)` 这种带括号的元组目标。
        for m in re.finditer(
                r"(?:核作为|\bas\b)\s*[（(]([^）)\n]*)[）)]", 干净):
            for 段 in re.split(r"[,，]", m.group(1)):
                名 = 段.strip().strip("()（）").lstrip("*").strip()
                if 名 and 名.isidentifier():
                    记(名, 号, 性质_其他)
        for m in re.finditer(
                r"(?:核作为|\bas\b)\s+([^\s，,：:]+)", 干净):
            名 = m.group(1).strip("()（）").lstrip("*")
            if 名 and 名.isidentifier():
                记(名, 号, 性质_其他)

        # 推导式 / 列表推导里的循环变量已由上面的 for 目标统一规则覆盖。

    # **签名跨行的参数**（0.3.2 补）：逐行扫的规则一条都碰不到它们。
    #     核定义 f(
    #         甲,
    #         乙,
    #     ):
    # 不认的话，甲/乙 在定义处和每一处使用都被报「未定义」——
    # 一个多行签名能刷出四行假警报，而「误报必须为 0」是这张表的前提。
    # 传给 _跨行签名参数 的是已经抹掉注释/字符串内容的干净源码：
    # 否则字符串里恰好写着「核定义 假(…」也会被当成真的参数表。
    for 名, 行号 in _跨行签名参数("\n".join(干净行们)).items():
        记(名, 行号, 性质_参数)

    # 跨行括号导入：`from 工具 import (\n 甲,\n 乙,\n)` /
    # `核从 工具 核导入 (\n 甲,\n 乙,\n)`。逐行正则只能看到第一行的
    # 左括号，续行里的甲/乙既没被记成导入、又会被 `收集使用` 当成
    # 未定义变量，整段合法导入刷出一排假警报。
    for 名, 行号 in _跨行括号导入("\n".join(干净行们)):
        记(名, 行号, 性质_导入)

    # f-string 字段里的海象赋值 `核"{（甲 := 1）}"` 也是定义：
    # 主循环把整个字符串抹成空格了，不单独扫一遍的话后面用到 甲 会报未定义。
    起始引号 = None
    起始是f = False
    for 号, 行 in enumerate(行集, 1):
        try:
            串区, _, 下一起始引号 = 核.扫描行(行, 起始引号)
            区段, 下一是f = _f串区段_带状态(
                行, 串区, 下一起始引号, 起始引号, 起始是f)
        except Exception:  # noqa: BLE001
            区段, 下一是f = [], False
            下一起始引号 = 起始引号
        for 段起, 段止 in 区段:
            for 字段, _偏 in _f字段段(行[段起:段止]):
                for 名 in _f字段里的海象名字(字段):
                    记(名, 号, 性质_赋值)
        起始引号 = 下一起始引号
        起始是f = 下一是f
    return 定义


def _跨行括号导入(源码):
    """收集跨行括号导入 (`from 工具 import (` / `核从 工具 核导入 (`)。

    返回 [(名字, 行号), …]；只处理括号跨行的情形，单行导入由逐行规则负责。
    原名与别名都记进来，避免 `收集使用` 把导入行里的原名报成未定义。
    """
    出 = []
    for m in re.finditer(
            r"(?m)^[ \t\u3000]*(?:(?:核从[ \t\u3000]+([^\s,，()（）]+)"
            r"[ \t\u3000]+核导入)|(?:from[ \t\u3000]+([^\s,，()（）]+)"
            r"[ \t\u3000]+import))[ \t\u3000]*[（(]",
            源码):
        模块 = m.group(1) or m.group(2) or ""
        起始行 = 源码.count("\n", 0, m.start()) + 1
        if 模块:
            顶 = 模块.split(".")[0]
            if 顶.isidentifier():
                出.append((顶, 起始行))
        开 = m.end() - 1
        深 = 0
        j = 开
        while j < len(源码):
            c = 源码[j]
            if c in "([{（［｛":
                深 += 1
            elif c in ")]}）］｝":
                深 -= 1
                if 深 == 0:
                    j += 1
                    break
            j += 1
        if "\n" not in 源码[开:j]:
            continue
        段 = 源码[开 + 1:j - 1] if 深 == 0 else 源码[开 + 1:j]
        for 条 in re.finditer(r"[^,，\n]+", 段):
            文 = 条.group(0).strip().strip("()（）").strip()
            if not 文 or 文 == "*":
                continue
            for 部 in re.split(r"\bas\b|核作为", 文):
                词们 = 部.strip().strip("()（）").split()
                if not 词们:
                    continue
                名 = 词们[0].strip("()（）")
                if 名 and 名.isidentifier():
                    行 = 起始行 + 源码.count("\n", 0, 开 + 1 + 条.start())
                    出.append((名, 行))
    return 出


def _跨行签名参数(源码):
    """`核定义 名(` 的参数表跨行时，把参数名找出来 → {名字: 行号}。

    为什么单独一遍：上面的规则都是**逐行**正则，参数在下一行就碰不到。
    这里按「先找到定义行，再从那个 `(` 开始数括号配对」来切，
    所以换多少行都行；括号里的默认值 `(1, 2)` 也不会把逗号切错。

    只认**行首**的 `核定义`（前面可以有缩进）：调用方传入的是去掉
    注释与字符串内容后的干净源码，写在字符串或注释里的「核定义」
    已被抹成空格，不会把字符串内容当成参数名 —— 那样会漏报（把错
    名字当成已定义），比误报还难查。
    """
    出 = {}
    for m in re.finditer(
            r"(?m)^[ \t]*(?:(?:核异步|async)[ \t]+)?"
            r"(?:核定义|def)[ \t]+[^\s（(\n]+[ \t]*[（(]",
            源码):
        起 = m.end()          # 参数表第一个字符
        深 = 1
        j = 起
        while j < len(源码) and 深:
            c = 源码[j]
            if c in "([{（［｛":
                深 += 1
            elif c in ")]}）］｝":
                深 -= 1
            j += 1
        段起 = 起
        段们 = []
        深 = 1
        for k in range(起, j):
            c = 源码[k]
            if c in "([{（［｛":
                深 += 1
            elif c in ")]}）］｝":
                深 -= 1
                if 深 == 0:
                    段们.append(源码[段起:k])
                    break
            elif c in ",，" and 深 == 1:
                段们.append(源码[段起:k])
                段起 = k + 1
        for 段 in 段们:
            段 = 段.strip()
            段 = 段.split("=")[0].split(":")[0].strip()
            段 = 段.lstrip("*").strip()
            if 段 and 段.isidentifier():
                出.setdefault(段, 源码.count("\n", 0, m.start()) + 1)
    return 出


def _f串区段_带状态(行, 串区, 未闭合, 起始引号=None, 起始是f=False):
    """根据 `核.扫描行` 的结果抽取这一行的 f-string 内容区间，并给出下一行是否仍在 f-string 里。

    不能只看 `核.扫描行` 的区间列表：多行三引号字符串在续行上只是一个
    从 0 开始的区间，`核._查串头(行, 0)` 看不到上一行的 `核`+三引号 / `f`+三引号。
    所以续行要带着 `起始引号`/`起始是f` 状态；收尾位置也用
    `核._找f串结束` 再算一次，避免把续行的最后三个字符当成收尾引号扣掉。
    """
    区段 = []
    n = len(行)
    for 序, (起, 止) in enumerate(串区):
        if 止 <= 起:
            continue
        if 起始引号 and 序 == 0 and 起 == 0:
            if not 起始是f:
                continue
            try:
                结束 = 核._找f串结束(行, 0, 起始引号)
            except Exception:  # noqa: BLE001 - 切不开就按整行算，别让检查崩
                结束 = n
            if 结束 >= n:
                区段.append((0, n))
            else:
                区段.append((0, max(0, 结束)))
            continue
        try:
            头 = 核._查串头(行, 起)
        except Exception:  # noqa: BLE001
            头 = None
        if not 头:
            continue
        前缀, 引号, 内容起 = 头
        if "f" not in (前缀 or "").lower():
            continue
        if 内容起 >= 止:
            continue
        try:
            结束 = 核._找f串结束(行, 内容起, 引号)
        except Exception:  # noqa: BLE001
            结束 = n
        if 结束 >= n:
            # 未闭合（包括跨行三引号的这一行）：保留到行尾，不能按引号长度扣。
            区段.append((内容起, n))
        else:
            区段.append((内容起, max(内容起, 结束)))
    下一是f = False
    if 未闭合:
        if (起始引号 and 起始是f and 串区
                and 串区[0][0] == 0 and 串区[0][1] == n):
            下一是f = True
        else:
            起 = 串区[-1][0] if 串区 else 0
            try:
                头 = 核._查串头(行, 起)
            except Exception:  # noqa: BLE001
                头 = None
            下一是f = bool(头 and "f" in (头[0] or "").lower())
    return 区段, 下一是f


def _f串区段(行):
    """找出这一行里**所有单行 f-string** 的内容区间 [起, 止)。"""
    try:
        串区, _, 未闭合 = 核.扫描行(行)
    except Exception:  # noqa: BLE001 - 文本怪到内核都切不了就不猜
        return []
    区段, _ = _f串区段_带状态(行, 串区, 未闭合)
    return 区段


def _f字段段(内容):
    """在 f-string 内容里按花括号配对切出 `{表达式}` 字段。

    返回 [(字段文本, 字段内容在 内容 里的起始下标)]。
    处理 `{{`/`}}` 转义、表达式内嵌引号与嵌套花括号；找不到配对的
    半截字段直接放弃（宁可漏报，也不能切出错位让后面的文本被误当字段）。
    """
    出 = []
    i = 0
    n = len(内容)
    while i < n:
        字 = 内容[i]
        if 字 == "{" and i + 1 < n and 内容[i + 1] == "{":
            i += 2
            continue
        if 字 == "}" and i + 1 < n and 内容[i + 1] == "}":
            i += 2
            continue
        if 字 != "{":
            i += 1
            continue
        j = i + 1
        深 = 1
        while j < n and 深:
            c = 内容[j]
            # 字符串按内核扫描器整段跳过：普通串、三引号串（含中文三引号）
            # 与嵌套 f-string 里的花括号、引号都不参与字段配对。
            头 = (核._查串头(内容, j)
                  if c in "'\"“”‘’「」『』" or c in "rRbBuUfF核" else None)
            if 头 is not None:
                前缀, 引号, 内容起 = 头
                if "f" in 前缀.lower():
                    结束 = 核._找f串结束(内容, 内容起, 引号)
                else:
                    结束 = 核._找引号结束(内容, 内容起, 引号)
                j = 结束 + len(引号) if 结束 < n else n
                continue
            if c == "{":
                深 += 1
            elif c == "}":
                深 -= 1
                if 深 == 0:
                    break
            j += 1
        if 深 == 0:
            出.append((内容[i + 1:j], i + 1))
            i = j + 1
        else:
            break
    return 出


def _拆字段表达式与格式(字段):
    """把 `表达式!转换:格式说明` 拆成 (表达式, 格式说明, 格式说明起点)。

    字段里的全角标点（`：` `！` `［］` 等）先按单字规范成半角；映射是
    一字符对一字符，列偏移不受影响。核语言转译器对 f-string 字段就是
    这个口径，不归一的话 `{甲：.2f}` 会把 `.2f` 当成表达式里的未定义名。
    """
    字段 = "".join(核.规范化单字(c) for c in 字段)
    深 = 0
    止 = len(字段)
    冒 = -1
    i = 0
    while i < len(字段):
        c = 字段[i]
        # 字符串按内核同一个扫描器整段跳过：三引号串内容里的引号、冒号
        # （尤其带 ASCII 英文引号的中文三引号折叠后）不能被当成格式分隔符。
        头 = (核._查串头(字段, i)
              if c in "'\"“”‘’「」『』" or c in "rRbBuUfF核" else None)
        if 头 is not None:
            前缀, 引号, 内容起 = 头
            if "f" in 前缀.lower():
                结束 = 核._找f串结束(字段, 内容起, 引号)
            else:
                结束 = 核._找引号结束(字段, 内容起, 引号)
            if 结束 >= len(字段):
                break
            i = 结束 + len(引号)
            continue
        if c in "([{":
            深 += 1
        elif c in ")]}":
            深 = max(0, 深 - 1)
        elif 深 == 0:
            if c == "!" and 字段[i:i + 2] != "!=":
                止 = min(止, i)
            elif c == ":" and 字段[i:i + 2] != ":=":
                止 = min(止, i)
                冒 = i
                break
        i += 1
    表达式 = 字段[:止]
    if 冒 >= 0:
        return 表达式, 字段[冒 + 1:], 冒 + 1
    return 表达式, "", 0


def _字段表达式净化(表达式):
    """抹掉字段表达式里的字符串字面量与注释，只留下需要查名字的代码。

    返回 (净化文本, 嵌套 f-string 内容区间列表)。普通字符串里的词不是变量
    （`核"{'甲'}"` 里的 甲 不该被报未定义），但嵌套 f-string 的 `{字段}`
    仍是表达式，要把内容区间交回给调用方递归处理。
    """
    掩 = list(表达式)
    try:
        串区, 注释起, _ = 核.扫描行(表达式)
    except Exception:  # noqa: BLE001
        return 表达式, []
    for 起, 止 in 串区:
        for k in range(max(0, 起), min(len(掩), 止)):
            掩[k] = " "
    if 注释起 is not None and 注释起 >= 0:
        for k in range(max(0, 注释起), len(掩)):
            掩[k] = " "
    try:
        f区段 = _f串区段(表达式)
    except Exception:  # noqa: BLE001
        f区段 = []
    return "".join(掩), f区段


def _f字段里的海象名字(字段, 层=0):
    """f-string 字段表达式里 `：=`/`:=` 绑定的名字（递归格式说明里的嵌套字段）。"""
    if 层 > 5:
        return []
    出 = []
    表达式, 规格, _ = _拆字段表达式与格式(字段)
    净, f区段 = _字段表达式净化(表达式)
    for m in re.finditer(r"(?<![\w.])([^\W\d]\w*)\s*:=", 净, re.UNICODE):
        名 = m.group(1)
        if 名.isidentifier():
            出.append(名)
    for 起, 止 in f区段:
        for 子, _偏 in _f字段段(表达式[起:止]):
            出.extend(_f字段里的海象名字(子, 层 + 1))
    if 规格:
        for 子, _偏 in _f字段段(规格):
            出.extend(_f字段里的海象名字(子, 层 + 1))
    return 出


def _收字段名(字段, 绝对起, 出, 层=0):
    if 层 > 5:
        return
    表达式, 规格, 规格起 = _拆字段表达式与格式(字段)
    净, f区段 = _字段表达式净化(表达式)
    for mm in re.finditer(r"[^\W\d]\w*", 净, re.UNICODE):
        出.append((mm.group(0), 绝对起 + mm.start()))
    for 起, 止 in f区段:
        for 子, 偏 in _f字段段(表达式[起:止]):
            _收字段名(子, 绝对起 + 起 + 偏, 出, 层 + 1)
    if 规格:
        for 子, 偏 in _f字段段(规格):
            _收字段名(子, 绝对起 + 规格起 + 偏, 出, 层 + 1)


def _f串字段里的名字(行):
    """找出 f-string `{…}` 里的标识符 → [(名字, 列偏移), …]。

    为什么要单独做：`收集使用` 会跳过整个字符串（对「未定义」是对的 ——
    字符串里的词不是变量），但 **f-string 的 `{…}` 里是表达式**：

        平均 = (成绩["语文"] + 成绩["数学"]) / 2
        核说(核"平均分是 {平均:.1f} 分")     ← 平均 在这里被读了

    不认它，「未使用」就会把 `平均` 报成「赋了值没读过」——
    例子/03 就是这么撞上的。

    **只在真正的 f-string 里找**（见 _f串区段）—— 普通字符串里的
    `{名字}` 是 `.format` 的占位符，不是表达式。
    转义 `{{甲}}` 是字面大括号，不算读；格式说明里嵌套的 `{宽}`
    也是表达式（如 `{值:{宽}}`），一起算读。
    """
    出 = []
    for 起, 止 in _f串区段(行):
        内容 = 行[起:止]
        for 字段, 偏 in _f字段段(内容):
            _收字段名(字段, 起 + 偏, 出)
    return 出


def 收集使用(源码):
    """收集源码里用到的名字 → [(名字, 行, 列), …]。"""
    源码 = _归一源码(源码)
    行集 = 源码.split("\n")
    用到 = []
    # 跨行字符串状态（同 收集定义）：三引号中间行整行都是内容，不是代码。
    起始引号 = None
    起始是f = False
    for 号, 行 in enumerate(行集, 1):
        串区, 注释起, 下一起始引号 = 核.扫描行(行, 起始引号)
        i = 0
        n = len(行)
        while i < n:
            if 注释起 is not None and 注释起 >= 0 and i >= 注释起:
                break
            跳过 = False
            for 起, 止 in 串区:
                if 起 <= i < 止:
                    跳过 = True
                    break
            if 跳过:
                i += 1
                continue
            字 = 行[i]
            if 核.是标识符字符(字):
                j = i
                while j < n and 核.是标识符字符(行[j]):
                    j += 1
                名 = 行[i:j]
                # **数字字面量不是名字**（本轮补）。以前只跳过纯数字 `123`，
                # 于是 `0x1F`、`0o17`、`1_000`、`3j`、`1e-3`（切成 `1e`）
                # 全被当成「用到的名字」报未定义 —— 一片假警报。
                # 判据取「首字符是数字」：Python 的标识符不可能以数字开头，
                # 反过来凡是数字开头的串都是数字字面量的一部分。
                if not 名[0].isdigit():
                    用到.append((名, 号, i + 1))
                i = j
                continue
            i += 1
        # **f-string 字段里的引用**：字符串整体被跳过了，但 `{…}` 里是表达式。
        # 复用本行 `串区` 和跨行状态，三引号 f-string 的续行字段也算得到。
        try:
            字段区段, 下一是f = _f串区段_带状态(
                行, 串区, 下一起始引号, 起始引号, 起始是f)
        except Exception:  # noqa: BLE001 - 切不开就跳过字段，别让检查崩
            字段区段, 下一是f = [], False
        字段名们 = []
        for 段起, 段止 in 字段区段:
            for 字段, 偏 in _f字段段(行[段起:段止]):
                _收字段名(字段, 段起 + 偏, 字段名们)
        for 名, 列偏 in 字段名们:
            用到.append((名, 号, 列偏 + 1))
        起始引号 = 下一起始引号
        起始是f = 下一是f
    return 用到


def 已知名字():
    """语言层面已知的名字（不算「未定义」）。"""
    已知 = set(常用英文) | set(内置常量)
    for 表 in (核.关键词表, 核.函数表, 核.方法表, 核.参数表,
               核.模块表, 核.库成员表, 核.异常表):
        已知 |= set(表.keys())
        已知 |= set(表.values())
    try:
        import pypi映射

        已知 |= set(pypi映射.pypi映射.keys())
    except Exception:  # noqa: BLE001
        pass
    return 已知


def _关键字池():
    """「给出拼写建议」时只拿中文词来比。

    别拿整个 已知名字() 去比：那个集合里有 `print`/`super` 这些英文值，
    一个 `核数据` 被建议成某个英文单词纯属添乱。
    只收**用户可能想写的**中文词：关键字、函数、方法、模块、异常。
    """
    池 = set()
    for 表 in (核.关键词表, 核.函数表, 核.方法表, 核.模块表, 核.异常表):
        池 |= set(表.keys())
    池.add("遍历")  # 核用 的 in 写法，表里没有它（在 关键词表 之外单独认）
    return sorted(池)


def 建议(名, 池=None):
    """给写错的「核某某」找一条最像的关键字；找不到返回空串。

    **只认「少写了尾巴」这一种错法**：关键字比它长、且以它开头
    （`核循环` → `核循环若`）。这条规则是确切的，不会乱指。

    试过、但**放弃了**的做法：按 difflib 相似度或「同长度错一个字」挑候选。
    中文关键字池只有一百来个词、彼此都只差一两个字，实测
    `核跳出` 会被指到 `核产出`、`核对于` 被指到 `核对象`、`核定义`
    被指到 `核定位` —— 给错的建议比不给建议更糟。
    """
    if not 名.startswith("核"):
        return ""
    池 = 池 if 池 is not None else _关键字池()
    更长的 = [词 for 词 in 池 if len(词) > len(名) and 词.startswith(名)]
    if not 更长的:
        return ""
    return min(更长的, key=lambda 词: (len(词), 词))


def 检查(源码, 文件名="<检查>"):
    """检查一段核语言源码，返回 [问题, …]。

    现在只报「未定义的名字」—— 误报率必须低，宁可漏报。
    """
    源码 = _归一源码(源码)
    结果 = []
    定义 = 收集定义(源码)
    用到 = 收集使用(源码)
    已知 = 已知名字()
    行集 = 源码.split("\n")

    for 名, 行, 列 in 用到:
        if 名 in 已知 or 名 in 定义:
            continue
        # 属性段（`.` 后面）跳过 —— 那是对象的方法，不是变量
        if _前面是点(行集, 行, 列):
            continue
        # 赋值左边不算「使用」
        if _是赋值左边(行集, 行, 列):
            continue
        # 定义关键字后面（核定义 名）不算
        if _在定义位置(行集, 行, 列):
            continue
        # 关键字本身（核说、核若…）不算
        if 名.startswith("核") and 名 in 已知:
            continue
        # dunder 名字（`__import__`、`__name__`…）是 Python 的内建/约定，
        # 用户不可能把它们当变量名用 —— 报「未定义」只会是假警报。
        # 例子/05 里就有一条 `__import__（"math"）`，正好被这条挡住。
        if 名.startswith("__") and 名.endswith("__"):
            continue
        # 「核」开头的词最容易被当成关键字猜着写（核对于 / 核情形 / 核匹配），
        # 这些词不认识时，转译器会原样留在 Python 里，用户最后看到的是一条
        # 指着中文的 `SyntaxError: invalid syntax` —— 完全看不出错在哪儿。
        # 这里顺手指出「它既不是关键字、也没定义过」，能对上号就给个候选。
        if 名.startswith("核"):
            近 = 建议(名)
            if 近:
                文字 = ("「%s」没有定义过 —— 以「核」开头的词要么是关键字，"
                        "要么得先 核定义；是不是想写「%s」？" % (名, 近))
            else:
                文字 = ("「%s」没有定义过 —— 以「核」开头的词要么是关键字，"
                        "要么得先 核定义（关键字全表见 对照表.md）" % 名)
        elif ("核" + 名) in 已知:
            # 忘写「核」前缀（本轮补）。`核用 i 在 列表` 里 `在` 会被原样
            # 留给 Python → 用户看到一条指着中文的 invalid syntax，
            # 完全看不出「关键字少打了个核」。这里直接点出来。
            文字 = ("「%s」没有定义过 —— 核语言的关键字都带「核」前缀，"
                    "是不是想写「核%s」？" % (名, 名))
        else:
            文字 = "「%s」没有定义过 —— 是不是拼错了？" % 名
        结果.append(问题(行, 列, "未定义", 文字))

    # 「未使用的变量」—— 级别是「提示」，不影响退出码。
    # 单独一个函数，方便测试直接调（也给以后「只查未定义」留个开关）。
    结果.extend(检查未使用(源码, 定义, 用到))

    结果.sort(key=lambda x: x.排序键())
    return 结果


def 检查未使用(源码, 定义=None, 用到=None):
    """找出「模块级赋了值、但全文件从没被读过」的名字 → [问题, …]。

    **为什么现在才做**：0.3.1 之前没有作用域栈，「未使用」必然误报满天飞
    （函数参数、循环变量、两个 for 都用 i 都属正常写法）。
    现在能分清「模块级赋了值从没被读」这种大概率真没用的情况。

    **仍然严格保守** —— 宁可漏报。只报同时满足下面**全部**条件的：

    1. 性质是**普通赋值**（`名 = …`）。以下一律豁免：
       - 函数参数（可能给调用方看，也可能故意不用）
       - 循环变量（`核用 _ 遍历` 就是故意的）
       - `核定义` / `核类`（可能是给外部用的 API）
       - 导入（`核导入 numpy` 但没用，可能只是备用）
       - 解包出来的（`甲, 乙 = f()` 只用一个很常见）
    2. **模块级**（缩进 0）。函数体里的局部变量不报 ——
       中间结果、调试残留太常见，报了就是噪音。
    3. 全文件里**一次都没被「读」过**。
    4. 不在**最后一行**（最后一行赋值常给交互式/外部看）。
    5. 不以下划线开头（Python 的「我故意不用」约定）。

    级别是「提示」不是「错误」—— 未使用不影响运行，只是可疑。
    """
    源码 = _归一源码(源码)
    定义 = 定义 if 定义 is not None else 收集定义(源码)
    用到 = 用到 if 用到 is not None else 收集使用(源码)
    行集 = 源码.split("\n")
    # **末尾的换行会多切出一个空行** —— 用 len(行集) 当「最后一行」，
    # 判的是那个空行，真正最后一行代码永远躲得过去。
    # 所以取「最后一个非空行」的行号。
    总行数 = len(行集)
    while 总行数 > 0 and not 行集[总行数 - 1].strip():
        总行数 -= 1

    # 「被读过」= 出现在任何非赋值左边、非属性段、非定义位的位置
    读过 = set()
    for 名, 行, 列 in 用到:
        if _是赋值左边(行集, 行, 列):
            continue
        if _前面是点(行集, 行, 列):
            continue
        if _在定义位置(行集, 行, 列):
            continue
        # 关键字实参名（`f(名字=…)`）不是读那个变量
        if _是关键字实参名(行集, 行, 列):
            continue
        读过.add(名)

    结果 = []
    for 名, 行号们 in 定义.items():
        if 名 in 读过:
            continue
        # 只报普通赋值
        if 定义.性质.get(名) != 性质_赋值:
            continue
        # 下划线开头 = 故意的
        if 名.startswith("_"):
            continue
        for 行号 in 行号们:
            # 模块级才算（缩进 0）
            if 1 <= 行号 <= 总行数:
                行文 = 行集[行号 - 1]
                if 行文[:1] in (" ", "\t", "　"):
                    continue
            # 最后一行不报
            if 行号 == 总行数:
                continue
            结果.append(问题(
                行号, 1, "未使用",
                "「%s」赋了值但没读过 —— 是不是写完了忘了用？" % 名,
                "提示"))
            break       # 同一个名字只报一次

    结果.sort(key=lambda x: x.排序键())
    return 结果


def _前面是点(行集, 行, 列):
    """这个位置前面是不是点（属性段）。"""
    if 行 - 1 >= len(行集):
        return False
    文 = 行集[行 - 1]
    k = 列 - 2
    while k >= 0 and 文[k] in " \t　":
        k -= 1
    return k >= 0 and 文[k] == "."


def _是关键字实参名(行集, 行, 列):
    """这个位置是不是 `f(名字=…)` 里的**参数名**？

    参数名不是读那个变量：

        核说("写到标准输出", 核文件=核空)
                            ↑ 这是参数名，不是读模块级的 核文件

    判据：名字后面紧跟 `=`（不是 `==`），且往前最近的非空白字符
    是 `(` 或 `,` —— 那就是在调用括号里当关键字实参。
    """
    if not (1 <= 行 <= len(行集)):
        return False
    文 = 行集[行 - 1]
    j = 列 - 1
    while j < len(文) and 核是标识符(文[j]):
        j += 1
    # 名字后面必须是 `=`（不是 `==`）
    k = j
    while k < len(文) and 文[k] in " \t　":
        k += 1
    if k >= len(文) or 文[k] != "=":
        return False
    if k + 1 < len(文) and 文[k + 1] == "=":
        return False
    # 往前找最近的非空白字符
    m = 列 - 2
    while m >= 0 and 文[m] in " \t　":
        m -= 1
    return m >= 0 and 文[m] in "(（,，"


def 核是标识符(字):
    """是不是标识符字符（跟 核.py 同一套口径）。"""
    return 字 == "_" or 字.isalnum() or 字.isidentifier()


def _是赋值左边(行集, 行, 列):
    """这个位置是不是在赋值左边。"""
    if 行 - 1 >= len(行集):
        return False
    文 = 行集[行 - 1]
    j = 列 - 1
    while j < len(文) and 核.是标识符字符(文[j]):
        j += 1
    k = j
    while k < len(文) and 文[k] in " \t　":
        k += 1
    if not (k < len(文) and 文[k] == "=" and (
            k + 1 >= len(文) or 文[k + 1] != "=")):
        return False
    # f-string 的调试等号 `{甲=}` / `{甲=!r}` / `{甲=:.2f}`：这是读 甲
    # 并打印 `甲=值`，不是把 甲 当赋值目标。等号后最近的非空白字符是
    # `}` / `!` / `:` 时按调试等号处理（普通赋值 `甲 = 1` 后面是值）。
    后 = k + 1
    while 后 < len(文) and 文[后] in " \t　":
        后 += 1
    if 后 < len(文) and 文[后] in "}!:":
        return False
    return True


def _在定义位置(行集, 行, 列):
    """这个位置是不是在 `核定义 名` / `核类 名` / `def 名` / `class 名` 后面。"""
    if 行 - 1 >= len(行集):
        return False
    文 = 行集[行 - 1][:列 - 1]
    for 引导 in ("核定义", "核类", "def", "class"):
        位 = 文.rfind(引导)
        if 位 >= 0 and not 文[位 + len(引导):].strip():
            return True
    return False


def 报告(问题们, 文件名="<检查>"):
    """把问题们格式化成给人看的文字。"""
    if not 问题们:
        return "%s：没发现问题。" % 文件名
    错误数 = sum(1 for p in 问题们 if p.级别 == "错误")
    提示数 = len(问题们) - 错误数
    行们 = ["%s：%d 个问题（%d 个错误，%d 个提示）"
            % (文件名, len(问题们), 错误数, 提示数)]
    for p in 问题们:
        行们.append("%s:%d:%d  %s  %s"
                    % (文件名, p.行, p.列, p.级别, p.文字))
    return "\n".join(行们)
