# -*- coding: utf-8 -*-
"""编辑器编辑助手：注释切换、查找替换、跳到行、文本存取与编辑资源释放。"""

from PySide6.QtGui import QTextCharFormat, QTextCursor, QTextDocument

import 核


class 编辑助手:
    """编辑器编辑助手：注释切换、查找替换、跳到行、文本存取与编辑资源释放。"""

    @classmethod
    def _取注释前缀(cls, 文):
        """这一行的注释前缀（去掉缩进后看）；不是注释行则返回 None。

        「核核」到底算不算注释，**直接问内核**（核.是核核注释），不再
        自己写一套「后面必须不是标识符字符」的近似判据：
        两套判据必然漂移 —— `核核这是一条注释`（中文注释常不带空格）
        内核按注释处理，编辑器却认不出来，于是切换注释时给它**再套一层**
        `核核 核核这是…`；反过来 `核核甲 = 1` 内核当变量，编辑器早就不该
        当注释。同一个文件两种说法，用户来回切注释就看到越套越深。
        """
        剥 = 文.lstrip()
        if 剥.startswith("核核"):
            if 核.是核核注释(剥, 0):
                return "核核"
        if 剥.startswith("#"):
            return "#"
        return None


    def 切换注释(self):
        """给选中的行加/去注释。

        两条硬规矩 —— 破坏代码的两条路：

        1. **跨行字符串里的内容不能动**。多行三引号串的中间几行在语法上
           是字符串的一部分，在那里插一个「核核 」会直接改掉程序的输出。
           实测：
               核说(\"\"\"第一行
               # 井号行
               第三行\"\"\")
           切一次就变成「核核 第三行\"\"\"」—— 程序输出当场变了。
           所以整行注释只对「不落在跨行串里、也不在行尾留下未闭合引号」
           的行做（见 _标出字符串的块）；单行字符串整行加/去注释不会改动
           字符串本身，照常可用。

        2. **已经是注释的行不要套第二层**。「核核 已有」再加一次会变成
           「核核 核核 已有」，之后再也去不掉。

        注释前缀统一用「核核 」（核语言自己的写法），不再按行混用 # ——
        同一个文件里有的行是 #、有的行是 核核，来回切注释就会漂移。
        """
        光标 = self.textCursor()
        起 = self.document().findBlock(光标.selectionStart()).blockNumber()
        止位 = 光标.selectionEnd()
        止块 = self.document().findBlock(止位)
        止 = 止块.blockNumber()
        # 和 _缩进选中行 同一条规矩：选区正好停在下一行行首时，那一行
        # 一个字都没被选中。Shift+↓ 选中一整行就是这个形状，以前会把
        # 下一行也一起注释掉 —— 用户只选了一行，却看到两行变了。
        if 光标.hasSelection() and 止 > 起 and 止位 == 止块.position():
            止 -= 1
        块们 = [self.document().findBlockByNumber(i) for i in range(起, 止 + 1)]
        有内容 = [b for b in 块们 if b.text().strip()]
        if not 有内容:
            return
        # 先算每一行「哪些字符在字符串里」。
        # 多行三引号串会跨块，所以要按块序号记住「上一块结束时字符串还没闭合」。
        串行 = self._标出字符串的块(块们)
        # 被字符串保护、一个字符都不许动的行，**不参与「是否全是注释」的判定**。
        #
        # 以前这里给它们记了个 None 并算进 all()：
        #   前缀们 = [None if 串行.get(号) else self._取注释前缀(文) ...]
        #   全注释 = all(p is not None for p in 前缀们)
        # 只要有**一行**被保护，全注释就恒为 False —— 永远走「加注释」分支，
        # 而「已经注释的行不再套第二层」那条规矩又把加过的行跳过。
        # 结果就是：能加上注释，却再也去不掉。
        # 实测选区含 `核说("hi")` 这类字符串行时，连切三次内容一动不动。
        受保护 = [b.blockNumber() in 串行 for b in 有内容]
        前缀 = [
            None if 保护 else self._取注释前缀(b.text())
            for b, 保护 in zip(有内容, 受保护)
        ]
        # 全注释 = 每一行**能动**的都已经是注释行。
        #   · 被保护的行不算（它们本来就动不了，算进来会锁死上面那种状态）；
        #   · 全部行都被保护时，可动集合是空的 —— all(空) 为 True，
        #     走「去注释」分支，而那里每一行都会被 continue 跳过，等于什么都没做。
        #     这正好是我们要的：整段都是字符串时，切换注释是个安全的空操作。
        # 另外「以前只判全是同一种前缀」的旧毛病也要保住：
        #   核说(1)          ← 代码
        #   核核 已有         ← 已经是注释
        # 这种混合块会被当成「要加注释」，给已经有注释的那行**再加一层** ——
        # 变成「核核 核核 已有」，第二次切换又只去掉一个，注释再也去不掉。
        可动前缀 = [p for p, 保护 in zip(前缀, 受保护) if not 保护]
        全注释 = all(p is not None for p in 可动前缀)
        游标 = self.textCursor()
        游标.beginEditBlock()
        for 块 in 块们:
            文 = 块.text()
            if not 文.strip():
                continue
            编号 = 块.blockNumber()
            if 编号 in 串行:
                # 这一行在字符串里：一个字符都不能动
                continue
            缩进 = len(文) - len(文.lstrip())
            体 = 文[缩进:]
            游 = QTextCursor(块)
            if 全注释:
                # 去掉注释前缀。原来是「核核 abc」就只去掉「核核 」，
                # 原来是「# abc」就只去掉「#」和它后面那个空格。
                去掉 = 体
                if 去掉.startswith("核核"):
                    去掉 = 去掉[2:]
                    if 去掉.startswith(" "):
                        去掉 = 去掉[1:]
                elif 去掉.startswith("#"):
                    去掉 = 去掉[1:]
                    if 去掉.startswith(" "):
                        去掉 = 去掉[1:]
                新文 = 文[:缩进] + 去掉
                游.movePosition(QTextCursor.StartOfBlock)
                游.movePosition(QTextCursor.EndOfBlock, QTextCursor.KeepAnchor)
                游.insertText(新文)
            else:
                # 已经是注释的行不动 —— 再套一层就再也去不掉了。
                if self._取注释前缀(体) is not None:
                    continue
                游.movePosition(QTextCursor.StartOfBlock)
                游.movePosition(QTextCursor.Right, QTextCursor.MoveAnchor, 缩进)
                游.insertText("核核 ")
        游标.endEditBlock()


    def 查找下一个(self, 词, 区分大小写=False):
        """从当前光标往下找；找不到就绕回文首再找一次。

        绕回时**不能**把光标留在文首 —— 以前是 movePosition(Start) 之后
        接着 find()，find 失败时光标就停在文件开头了。用户在第 500 行
        搜一个不存在的词，会看到文档「嗖」地滚回顶部、当前行高亮跳到第一行，
        像是搜索把编辑器重置了。真正找到才该移动光标。
        """
        if not 词:
            return False
        旗 = QTextDocument.FindFlag(0)
        if 区分大小写:
            旗 = QTextDocument.FindCaseSensitively
        if self.find(词, 旗):
            return True
        # 绕回文首再试：先记下原位置，找不到就还原。
        原位 = self.textCursor().position()
        游 = self.textCursor()
        游.movePosition(QTextCursor.Start)
        self.setTextCursor(游)
        if self.find(词, 旗):
            return True
        # 没找到：把光标挪回原处，别留下「跳到文首」的副作用。
        回 = self.textCursor()
        回.setPosition(原位)
        self.setTextCursor(回)
        return False


    def 替换当前(self, 查找词, 替换词, 区分大小写=False):
        """替换当前选中的匹配项（没有选中就先找一个）。

        区分大小写必须一路传下来：查找用精确旗标定位、替换却按
        不敏感口径认选中项，两边口径不一致，替换会换掉用户没看到的词。
        """
        游 = self.textCursor()
        选中 = 游.selectedText()
        符合 = (选中 == 查找词) if 区分大小写 else (选中.casefold() == 查找词.casefold())
        if not 游.hasSelection() or not 符合:
            if not self.查找下一个(查找词, 区分大小写):
                return False
            游 = self.textCursor()
        游.insertText(替换词)
        self.setTextCursor(游)
        return True


    def 全部替换(self, 查找词, 替换词, 区分大小写=False):
        """替换全部匹配项，返回替换次数。

        实现要点：**循环里不调 setTextCursor**。
        以前每找一个就把游标设给编辑器，于是 500 处替换会触发 500 次
        「当前行变化 → 整行高亮重算 → 光标移动信号 → 状态栏刷新」，
        界面还会一路跟着滚到底 —— 替换期间整个窗口都在抖。
        QPlainTextEdit.find() 是从**自己的 textCursor** 往后找的，
        所以只需要在开始前设一次游标，之后用 find 的返回值自己维护位置。
        """
        if not 查找词:
            return 0
        旗 = QTextDocument.FindFlag(0)
        if 区分大小写:
            旗 = QTextDocument.FindCaseSensitively
        次数 = 0
        # 原位置要存成**整数**。以前存的是 QTextCursor 对象 —— 它跟着
        # 文档一起动，替换完之后读它的 position() 拿到的已经是被推走的
        # 新位置，「放回原处」等于没放（实测光标 4 → 5）。
        原位置 = self.textCursor().position()
        # 整段替换合成一个撤销步骤：用户按一次 Ctrl+Z 就该全部还原，
        # 而不是撤销 N 次。
        编辑 = self.textCursor()
        编辑.beginEditBlock()
        try:
            起点 = QTextCursor(self.document())
            起点.movePosition(QTextCursor.Start)
            self.setTextCursor(起点)
            while self.find(查找词, 旗):
                游 = self.textCursor()
                游.insertText(替换词)
                次数 += 1
        finally:
            编辑.endEditBlock()
        # 替换完把光标放回原处（找不到就放文首，避免停在半个词中间）。
        回收 = self.textCursor()
        try:
            # 文档位置按 UTF-16 代码单元计，不能用 len(toPlainText())（Python
            # 码点数）：有 emoji/扩展区汉字时两者差 1，会把光标夹到前面去。
            最大位置 = max(0, self.document().characterCount() - 1)
            回收.setPosition(min(原位置, 最大位置))
        except (ValueError, TypeError):
            回收.movePosition(QTextCursor.Start)
        self.setTextCursor(回收)
        return 次数


    def 跳到行(self, 行号):
        """跳到指定行（1 起）。行号非法或超出范围返回 False。"""
        try:
            号 = int(行号)
        except (TypeError, ValueError):
            return False
        # 0 和负数不是合法行号。以前 max(0, 号-1) 把它们一律当成第 1 行，
        # 用户输 0 也「跳成功」了，等于悄悄改了用户的要求。
        if 号 < 1:
            return False
        # 先和总行数比：用户粘贴一个几十位的数字时，直接把 号-1 传给
        # QTextDocument.findBlockByNumber 会溢出 C++ 的 int（PySide 抛
        # OverflowError），而调用方只处理 False —— 「转到行」直接崩。
        # 超出末行的行号本来也返回 False，提前挡掉不影响语义。
        总 = self.document().blockCount()
        if 号 > 总:
            return False
        块 = self.document().findBlockByNumber(号 - 1)
        if not 块.isValid():
            return False
        # 跳转把光标搬到了别处，弹在旧位置的候选列表必须收起，
        # 否则回车会拿旧候选替换新行上的前缀。
        self.隐藏补全()
        游 = QTextCursor(块)
        self.setTextCursor(游)
        self.centerCursor()
        self.setFocus()
        return True


    def 当前行列(self):
        """返回 (行, 列)，都从 1 起。"""
        游 = self.textCursor()
        块文 = 游.block().text()
        return 游.blockNumber() + 1, self._码点列(块文, 游.positionInBlock()) + 1


    def 取文本(self):
        # 会话恢复的延迟标签：任何要读全文的路径（保存/运行/查找/补全/大纲）
        # 先确保内容已从磁盘载入，调用方不需要知道延迟装载的存在。
        if getattr(self, "_延迟载入路径", None):
            主窗 = getattr(self, "主窗", None)
            确保 = getattr(主窗, "_确保文档已载入", None)
            if 确保 is not None:
                确保(self)
        return self.toPlainText()


    def 置文本(self, 文本, 标记已改=False):
        """替换全部文本。

        `标记已改` 默认为 False（用于刚从磁盘加载完文件）；
        程序内部改写内容时应传 True，否则会误以为文件没变，
        后续保存/运行就会用磁盘上的旧内容。
        """
        self.隐藏补全()
        self._取消高亮调度()
        self._高亮待刷新 = False
        self.高亮.挂起 = True
        self._载入中 = True
        try:
            self.setPlainText(文本)
        finally:
            # try/finally 而不是顺序执行：setPlainText 万一抛异常
            # （超大文本内存不足之类），_载入中 会永远停在 True ——
            # 之后 _文本变化 被这道闸挡住，用户打字不再被算作「已修改」，
            # 保存按钮一直是灰的、关标签也不提示保存。
            self._载入中 = False
        # 内容版本推进：旧缓存（符号/大纲）整份作废，由版本号自然失效。
        self._内容版本 = getattr(self, "_内容版本", 0) + 1
        self._符号缓存 = None
        self._符号缓存版本 = -1
        self._大纲缓存 = None
        self._大纲缓存版本 = -1
        self._大纲缓存宽 = None
        # 整份文本换了，旧的出错行高亮也不再有意义
        self.清除错误行()
        # 整份文本都换了，旧的折叠状态没有意义（userState 也随旧块一起没了）
        self._折叠数 = 0
        # 同理，**三引号状态缓存必须整份作废**（0.2.7 修）。
        # _串态表 的增量重算是靠 _编辑块 决定「从哪一块往后重扫」的，
        # 而 置文本 期间 _文本变化 被 _载入中 挡住、_编辑块 停在旧值上。
        # 若新文本块数**恰好与旧文本相同**（比如重新加载一份同样行数的
        # 文件、或把整篇换成行数一致的另一篇），增量会从错误的位置开始，
        # 前面那些块继续用旧内容的引号结论 —— 表现为折叠区错乱、
        # 或本该能折的三引号串折不了（反之亦然）。
        self._串态缓存 = None
        # 缓存整份作废：脏起也要一起复位，否则下一趟会拿旧的脏点当起点
        # （水位机制下「脏起=None」表示整表有效，必须先标成全脏）。
        self._串态脏起 = 0
        self._编辑块 = 0
        # 「整份文本从第 0 个字符起被换过」——折叠缓存的失效判定要用它。
        # 不设的话 _编辑位置 停在未定义（-1），_缓存边界 会把每一块都判成
        # 「改动位置不明、不敢复用」，整份文档的折叠区每次调用都重扫一遍。
        self._编辑位置 = 0
        self.应用折叠()
        self.已改 = bool(标记已改)
        # 文档的 modified 位要跟 已改 对齐：_文本变化 靠 isModified()
        # 区分「用户改了内容」和「只是重新高亮/重排」，
        # 如果整份文本换掉之后 modified 还停在 True，后面任何一次
        # 自动高亮都会把这份新载入的文档又标成已改。
        self.document().setModified(bool(标记已改))
        # 全文装好后再安排高亮：小文档同步染完，大文档分批染，
        # 期间文档保持未修改（_高亮刷新中 闸门）。
        self._安排全文高亮()
        if hasattr(self, "主窗") and self.主窗 is not None:
            self.主窗.刷新标签(self)
            # 当前文档无论已改与否都要刷标题：重新加载把已改从 True
            # 置回 False 时，标题里的 ● 得跟着消失。
            if self.主窗.当前 is self:
                self.主窗._刷新标题()


    def 释放资源(self):
        """从标签栏移除时停掉本编辑器所有定时器，避免遗留回调抢事件循环。"""
        定时 = getattr(self, "_高亮定时器", None)
        if 定时 is not None:
            try:
                定时.stop()
            except RuntimeError:
                pass
        for 名 in ("_补全定时器", "_界面刷新任务"):
            器 = getattr(self, 名, None)
            if 器 is not None:
                try:
                    器.stop()
                except RuntimeError:
                    pass


    def _缩进选中行(self, 方向):
        光标 = self.textCursor()
        起 = self.document().findBlock(光标.selectionStart()).blockNumber()
        止位 = 光标.selectionEnd()
        止块 = self.document().findBlock(止位)
        止 = 止块.blockNumber()
        # 选区正好停在某一行**行首**时，那一行其实一个字都没被选中。
        # 而「Shift+↓ 选中一整行」得到的选区恰恰就是这种形状 ——
        # 以前把它也算进去，用户想缩进第 1 行，结果第 1、2 行一起缩了。
        # 只有选区确实跨了行才退让，光标停在行首的单击不算。
        if 光标.hasSelection() and 止 > 起 and 止位 == 止块.position():
            止 -= 1
        游标 = self.textCursor()
        游标.beginEditBlock()
        空格 = " " * self.制表宽
        for 行 in range(起, 止 + 1):
            块 = self.document().findBlockByNumber(行)
            游 = QTextCursor(块)
            if 方向 > 0:
                游.insertText(空格)
                continue
            # 退缩进：按**显示列**退掉最多一级，而不是只认「正好 4 个空格」
            # 或「正好一个制表符」。以前不足一级的缩进（粘来的 2 空格代码、
            # 手打不齐的 1/3 个空格）、全角空格、空格+制表符混排，
            # Shift+Tab 一律没反应，用户只能手工删。
            文 = 块.text()
            删 = 0
            列 = 0
            for 字 in 文:
                if 字 == "\t":
                    宽 = self.制表宽 - (列 % self.制表宽)
                elif 字 == " ":
                    宽 = 1
                elif 字 == "\u3000":
                    宽 = 2
                else:
                    break
                # 已经退掉一些、再退就超过一级了 → 到此为止。
                # 制表符不能只删半个，所以整颗要么退要么留。
                if 删 and 列 + 宽 > self.制表宽:
                    break
                列 += 宽
                删 += 1
                if 列 >= self.制表宽:
                    break
            if 删:
                游.movePosition(QTextCursor.Right, QTextCursor.KeepAnchor, 删)
                游.removeSelectedText()
        游标.endEditBlock()


    def _自动配对(self, 左, 右):
        """插入一对括号；若选中了文字，则把选区包起来。

        包住选区的做法：先在选区起止各插一个符号（从后往前插，
        这样前面的偏移不受影响），再恢复原来的选区。
        """
        游 = self.textCursor()
        if 游.hasSelection():
            起 = 游.selectionStart()
            止 = 游.selectionEnd()
            文档 = self.document()
            # 两个符号算**一次**编辑：不加 edit block 的话，Ctrl+Z 只撤掉
            # 后插的那一个，用户按一次撤销得到的是半个括号。
            游.beginEditBlock()
            # 先插右边，再插左边，位置才不会互相影响
            尾 = QTextCursor(文档)
            尾.setPosition(止)
            尾.insertText(右)
            头 = QTextCursor(文档)
            头.setPosition(起)
            头.insertText(左)
            游.endEditBlock()
            # 恢复选中中间那段
            新 = QTextCursor(文档)
            新.setPosition(起 + 1)
            新.setPosition(止 + 1, QTextCursor.KeepAnchor)
            self.setTextCursor(新)
            return
        # 右半边带上「这是编辑器插的」标记，退格时靠它判断能不能连左半边一起删。
        # 标记只打在**右边**：打左边的话，用户在括号里继续输入时
        # 新字符会从左边继承格式，标记就污染到正常文字上了。
        标记 = QTextCharFormat()
        标记.setProperty(self._配对标记, 1)
        # 一对括号 = 一次撤销。以前两次 insertText 是两个撤销步，
        # 实测 `甲 = ` 按 ( 得到 `甲 = ()`，Ctrl+Z 之后剩 `甲 = (` ——
        # 孤零零半个括号，还得再按一次才干净。
        游.beginEditBlock()
        游.insertText(左)
        游.insertText(右, 标记)
        游.endEditBlock()
        游.movePosition(QTextCursor.Left)
        self.setTextCursor(游)
