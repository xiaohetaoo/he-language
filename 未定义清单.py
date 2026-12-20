# -*- coding: utf-8 -*-
"""未定义清单：跨运行累积「核语言还没定义、已按 Python 原样执行」的写法。

从 ``核.py`` 的第三节抽出来，让内核文件只保留转译器和命令行入口。
这里不导入 Qt/Tk，也不导入 ``核``；读文件直接复用独立的
``核文件.读源码``，依赖方向是「未定义清单 → 核文件」，不会形成循环。
"""

import functools
import os
import tempfile
import threading
import time

from 核文件 import 读源码


def _加锁(方法):
    """给 未定义报告 的公开方法加实例级可重入锁。

    F9 在后台线程里编译并保存共享报告，主线程/别处也可能通过同一实例
    读取或记录；没有这把锁时并发改字典或边改边序列化会丢条目甚至抛
    RuntimeError: dictionary changed size during iteration。
    """
    @functools.wraps(方法)
    def 包装(self, *参数, **关键字):
        with self._锁:
            return 方法(self, *参数, **关键字)

    return 包装


未定义文件名 = "未定义.txt"

报告头 = [
    "# 核语言 未定义清单",
    "# 说明：下面这些写法出现在源码里，但核语言对照表还没有定义，",
    "#       已按原样交给 Python 执行。把它们补进对照表，就能用中文写。",
    "# 格式：写法 <TAB> 类别 <TAB> 出现次数 <TAB> 首次位置 <TAB> 最近位置",
]

类别序 = {"关键字": 0, "内置函数": 1, "方法": 2, "参数名": 3}


class 未定义报告:
    """跨运行累积的未定义写法记录。"""

    def __init__(self, 路径):
        # 存绝对路径：取报告 的缓存键是 realpath，但若把相对路径原样存进
        # 实例，之后进程 chdir（测试/批量操作）会让 保存/相对路径 跑到别的目录。
        self.路径 = os.path.abspath(路径) if 路径 else 路径
        self.条目 = {}
        self._已见签名 = None
        self._锁 = threading.RLock()
        self.读取()

    def _读文本(self, 路径):
        """读清单文本；保留这一层薄封装，测试可替换它模拟读失败。"""
        return 读源码(路径)

    @_加锁
    def 读取(self):
        if not self.路径 or not os.path.exists(self.路径):
            # 清单被删掉后再调用 读取：内存里不能留着旧条目，
            # 否则下一次保存会把用户删掉的记录又写回去。
            self.条目 = {}
            self._已见签名 = self._磁盘签名()
            return True
        try:
            # 这份清单是**给用户手工编辑**的。记事本在中文 Windows 上
            # 另存为「ANSI」时就是 GBK；以前写死 encoding="utf-8"，
            # 一读就抛 UnicodeDecodeError（外面只 catch OSError），
            # 用户按 F9/运行都会崩在打开清单这一步。
            # 走内核自己的 读源码：UTF-8-sig → UTF-8 → GBK → gb18030
            # 与打开 .xht 是同一套探测口径。
            文本 = self._读文本(self.路径)
        except (OSError, UnicodeDecodeError):
            return False
        新条目 = {}
        行集 = 文本.splitlines()
        for 行 in 行集:
            行 = 行.rstrip("\r\n")
            if not 行 or 行.startswith("#"):
                continue
            部分 = 行.split("\t")
            if len(部分) < 5:
                continue
            写法, 类别, 次数, 首次, 最近 = 部分[:5]
            try:
                次数 = int(次数)
            except ValueError:
                次数 = 1
            新条目[(写法, 类别)] = {"次数": 次数, "首次": 首次, "最近": 最近}
        # 解析成功后再整体替换：直接 读取() 时旧条目不会残留在内存里。
        self.条目 = 新条目
        self._已见签名 = self._磁盘签名()
        return True

    def _磁盘签名(self):
        """磁盘上这份清单的「版本指纹」：mtime + 大小。不存在返回 None。"""
        if not self.路径:
            return None
        try:
            信息 = os.stat(self.路径)
        except OSError:
            return None
        return (信息.st_mtime_ns, 信息.st_size)

    @_加锁
    def 刷新(self):
        """磁盘被外部改过就重读，返回是否真的重读了。

        为什么要这个：取报告 给所有人发同一个实例，而这份清单是
        用户会**手工编辑**的 —— 删掉一行就表示「这条已经处理了」。
        以前实例只在构造时读一次，之后整份写回时内存里那条还在，
        于是用户删掉的行在下次保存时**复活**（实测：删掉的 ascii 行
        下一次运行又回来了）。磁盘才是唯一真相，内存只是它的缓存。

        只在签名真的变了才重读：这样连续两次取报告（中间没人动文件）
        不会平白丢掉已经记在内存、但还没落盘的条目。
        """
        签名 = self._磁盘签名()
        if 签名 == getattr(self, "_已见签名", None):
            return False
        if 签名 is None:
            # 读不到文件（被删了）时也别留着旧内容 —— 那就是「用户清空了清单」。
            self.条目 = {}
            self._已见签名 = None
            return True
        # 文件被改坏/暂时读不了时**不能先清空内存**：否则本次会话刚记下的
        # 条目会一起丢，而且旧签名没更新，下一次刷新还会再清一遍。
        旧条目 = self.条目
        self.条目 = {}
        if not self.读取():
            self.条目 = 旧条目
            return False
        return True

    @_加锁
    def 记录(self, 写法, 类别, 文件, 行, 列):
        位置 = "%s:%d:%d" % (self._相对(文件), 行, 列)
        key = (写法, 类别)
        e = self.条目.get(key)
        if e is None:
            self.条目[key] = {"次数": 1, "首次": 位置, "最近": 位置}
        else:
            e["次数"] += 1
            e["最近"] = 位置

    def _相对(self, 文件):
        """位置尽量写成相对清单所在目录的路径，清单更好读。"""
        if not self.路径 or not 文件:
            return 文件
        基准 = os.path.dirname(os.path.abspath(self.路径))
        try:
            相对 = os.path.relpath(os.path.abspath(文件), 基准)
        except (ValueError, OSError):
            return 文件
        return 相对.replace("\\", "/")

    @_加锁
    def 条数(self):
        return len(self.条目)

    @_加锁
    def 并入快照(self, 快照, 已计):
        """把一次「整份重译」的结果并进来，返回新的已计表。

        交互模式每追加一行就把**整个缓冲**重译一遍。如果一直用同一个
        报告实例，同一处写法会被重复计数 —— 实测缓冲里 ascii 出现 2 次
        被记成 3 次，跨行块膨胀得更多。
        这里按「这次快照的计数 − 上次快照已经计入的计数」补差，
        所以重译多少次，最终次数都等于源码里真实出现的次数。
        """
        新计 = {}
        for key, e in 快照.条目.items():
            次 = e["次数"]
            新计[key] = 次
            差 = 次 - 已计.get(key, 0)
            if 差 <= 0:
                continue
            现 = self.条目.get(key)
            if 现 is None:
                self.条目[key] = {"次数": 差, "首次": e["首次"], "最近": e["最近"]}
            else:
                现["次数"] += 差
                现["最近"] = e["最近"]
        return 新计

    @_加锁
    def 保存(self):
        if not self.路径:
            return
        # 一条记录都没有、磁盘上也还没有这份清单时，**不要凭空建一个空文件**。
        # 运行/检查/F9 每次都会在 finally 里调保存，以前哪怕程序完全正常，
        # 也会在用户每个项目目录里留下一个只有表头的 未定义.txt。
        if not self.条目 and not os.path.exists(self.路径):
            return
        数据行 = [
            "%s\t%s\t%d\t%s\t%s"
            % (key[0], key[1], self.条目[key]["次数"],
               self.条目[key]["首次"], self.条目[key]["最近"])
            for key in sorted(self.条目, key=lambda k: (类别序.get(k[1], 9), k[0]))
        ]
        # 内容没变就别重写：表头里带「最近更新」时间戳，每跑一次都写一遍的话
        # 文件 mtime 一直在动 —— 版本控制里看着像「这份清单又改了」，
        # 实际上一个字的记录都没变。
        try:
            # 与 读取 同口径：这份文件可能是 GBK（记事本 ANSI）。
            # 这里以前写死 utf-8，读取 能容忍 GBK 之后，保存 反而会
            # 在「内容有没有变」的比较这一步抛 UnicodeDecodeError。
            旧文本 = self._读文本(self.路径)
        except (OSError, UnicodeDecodeError):
            旧数据行 = None
        else:
            旧数据行 = [
                行.rstrip("\r\n") for 行 in 旧文本.splitlines()
                if 行.strip() and not 行.startswith("#")
            ]
        if 旧数据行 == 数据行:
            self._已见签名 = self._磁盘签名()
            return
        行集 = list(报告头)
        行集.append("# 最近更新：%s" % time.strftime("%Y-%m-%d %H:%M:%S"))
        行集.append("")
        行集.extend(数据行)
        临时 = None
        try:
            目录 = os.path.dirname(os.path.abspath(self.路径))
            if 目录 and not os.path.isdir(目录):
                os.makedirs(目录, exist_ok=True)
            # 原子写：先写临时文件再 os.replace。
            # 这份清单是用户「核语言还缺什么」的长期积累，写到一半崩了
            # 就全没了 —— 而清单的价值恰恰在积累。
            # 临时名不能用固定的 `清单.tmp`：用户恰好有同名文件时，
            # open("w") 会先把它截断，后面的替换失败也救不回来。
            文件号, 临时 = tempfile.mkstemp(
                prefix="." + os.path.basename(self.路径) + ".",
                suffix=".tmp", dir=目录 or ".",
            )
            with os.fdopen(文件号, "w", encoding="utf-8", newline="\n") as f:
                f.write("\n".join(行集) + "\n")
                f.flush()
                os.fsync(f.fileno())
            os.replace(临时, self.路径)
            临时 = None
            self._已见签名 = self._磁盘签名()
        except OSError:
            if 临时 is not None:
                try:
                    os.remove(临时)
                except OSError:
                    pass


#: 同一个清单文件只留一个实例，见 取报告
_报告集: dict[str, 未定义报告] = {}
_报告锁 = threading.Lock()


def 取报告(路径):
    """按路径取一个**共享的** 未定义报告。

    为什么必须共享：`核 运行` 和核工坊的「检查语法」(F9) 会各自 new 一个
    实例，而每个实例都是「构造时读一次文件、保存时整份写回」。同一文件
    先后落盘时，后写的那份会把先写的新增记录整段冲掉 —— 实测按 F9 记下
    的写法，紧接着运行一次就没了。共享同一个实例后，两边都只是往同一份
    字典里加条目，谁先谁后都不会互相覆盖。
    """
    if not 路径:
        return 未定义报告(None)
    # 用 realpath 而不是 abspath：符号链接/目录联接打开的同一个文件
    # 必须共享同一份报告，否则两条路径各存一份，后写覆盖前写。
    键 = os.path.normcase(os.path.realpath(路径))
    with _报告锁:
        报 = _报告集.get(键)
        if 报 is None:
            报 = 未定义报告(路径)
            _报告集[键] = 报
        else:
            # 磁盘被用户手工改过（删行/加行）就重读 —— 否则内存里那条
            # 已删掉的记录会在下次保存时复活。见 未定义报告.刷新。
            报.刷新()
        return 报


def 默认报告路径(源文件=None):
    """未定义清单放在哪儿。

    规则：**源文件所在目录**，一个项目一份。
    以前这个函数收了「源文件」参数却完全没用，永远写到 os.getcwd() ——
    于是从别的目录运行 `核 运行 D:\\项目\\a.xht` 时，清单会掉到
    进程当前目录，而不是项目目录；而且「核 报告 D:\\项目\\a.xht」
    查的是源文件目录下的清单，和实际写出的位置对不上。
    """
    if 源文件:
        目录 = os.path.dirname(os.path.abspath(源文件))
        if 目录:
            return os.path.join(目录, 未定义文件名)
    return os.path.abspath(os.path.join(os.getcwd(), 未定义文件名))
