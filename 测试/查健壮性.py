# -*- coding: utf-8 -*-
"""引用过期与落点一致性：三处「看着没事、其实会静默出错」的地方。

一、查找框攥着已经销毁的编辑器。
   查找框是**非模态**的，开着的时候用户可以把标签全部关掉。
   之后主窗.当前 为 None，老代码退回 self.编辑器 —— 那是个已经
   deleteLater 掉的 C++ 对象，读任何属性都抛 RuntimeError，而且抛在
   Qt 的槽里：界面什么都不显示，用户只看到「按了没反应」。
   期望：不抛异常，并明确说「没有打开的文档」。

二、diff 视图的底色只盖住有字的字符。
   以前逐块 mergeCharFormat，绿/红底到行尾就断了，看起来像一截短横条。
   现在走 extraSelections + FullWidthSelection，必须真的整行铺满。

三、按 F9 的未定义清单落在「项目根」而不是「源文件所在目录」。
   运行（F5）由内核写到源文件目录，两处口径不一致时同一个文件会有
   两份清单，「打开未定义清单」只看当前文件目录 —— F9 记下的看不到。

用法：python 测试/查健壮性.py
"""

import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from 测试工具 import 临时目录  # noqa: E402
目录 = 临时目录(prefix="核健壮性_")
os.environ["核工坊_配置目录"] = 目录
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtCore import QEvent, Qt  # noqa: E402
from PySide6.QtGui import QTextFormat  # noqa: E402
from PySide6.QtWidgets import QApplication, QPushButton, QWidget  # noqa: E402

应用 = QApplication.instance() or QApplication([])
import 核  # noqa: E402
import 编辑器  # noqa: E402
import 核工坊Qt  # noqa: E402
import 查找对话框  # noqa: E402
import 版本控制窗口  # noqa: E402
import 主题  # noqa: E402
from 测试工具 import 检查器, 等语法检查, 临时目录  # noqa: E402

窗 = 核工坊Qt.主窗()
验 = 检查器("查健壮性")
坏 = []


def 检(条件, 说明, 详情=""):
    return 验.检(条件, 说明, 详情)


def 彻底销毁(对象):
    """把 deleteLater 真正落实（offscreen 下也要手动派发一次）。"""
    for _ in range(3):
        应用.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        应用.processEvents()


print("== 一、查找框不攥着已销毁的编辑器 ==")
p = os.path.join(目录, "甲.xht")
with open(p, "w", encoding="utf-8") as f:
    f.write('核说("甲")\n核说("乙")\n')
编 = 窗.打开(p)
框 = 查找对话框.查找对话框(窗, 编)
框.查找框.setText("甲")
框.查找下一个()
检(框.计数.text() == "已定位", "正常时能定位（实际 %r）" % 框.计数.text())
# 查找框是工具窗口，不该「压在所有程序的窗口之上」：那个标志会让它盖住
# 浏览器/资源管理器，切出去还关不掉。父窗口是主窗，浮在主窗之上就够了。
检(not (框.windowFlags() & Qt.WindowStaysOnTopHint),
   "查找框不设 WindowStaysOnTopHint（不压别的程序）")

# 把**所有**标签关掉：主窗.当前 变成 None，查找框只剩旧引用
for 文档 in list(窗.文档集):
    窗.关闭文档(文档, 强制=True)
彻底销毁(编)
检(not 查找对话框._还活着(编), "关掉的编辑器底层对象确实已销毁")

异常 = None
try:
    框.查找下一个()
except RuntimeError as e:  # noqa: BLE001
    异常 = e
检(异常 is None, "标签全关后按「查找下一个」不抛异常（实际 %r）" % (异常,))
检(框.计数.text() == "没有打开的文档", "并明确说没有打开的文档（实际 %r）" % 框.计数.text())
异常 = None
try:
    框.全部替换()
except RuntimeError as e:  # noqa: BLE001
    异常 = e
检(异常 is None, "标签全关后按「全部替换」也不抛异常（实际 %r）" % (异常,))
框.close()

print("== 二、diff 底色整行铺满 ==")
空 = os.path.join(目录, "空目录")
os.makedirs(空, exist_ok=True)
面板 = 版本控制窗口.版本控制窗口(窗, 空)   # 非仓库：同步降级，不会起 git
面板.差异.setPlainText("+加一行\n-减一行\n@@ 头 @@\n 上下文\n\n")
面板._上色()
选们 = 面板.差异.extraSelections()
检(len(选们) == 3, "增/删/头三种行都上了选择（实际 %d）" % len(选们))
铺满 = [
    选 for 选 in 选们
    if 选.format.hasProperty(QTextFormat.BackgroundBrush)
]
检(len(铺满) == 2, "只有增/删两行带底色（实际 %d）" % len(铺满))
检(
    bool(铺满) and all(选.format.property(QTextFormat.FullWidthSelection) for 选 in 铺满),
    "底色格式都带 FullWidthSelection",
)
检(
    all(选.cursor.hasSelection() is False for 选 in 选们),
    "选择都是从块首长度的零宽光标（配合 FullWidthSelection 才铺满）",
)
面板.close()

print("== 三、F9 的未定义清单落在源文件所在目录 ==")
项目根 = os.path.join(目录, "项目")
子 = os.path.join(项目根, "子")
os.makedirs(子, exist_ok=True)
乙 = os.path.join(子, "乙.xht")
with open(乙, "w", encoding="utf-8") as f:
    # breakpoint 是对照表里没有的英文写法：会被原样保留并记进清单
    f.write("breakpoint\n核说(\"跑了\")\n")
窗.装载项目树(项目根, 记住=False)
编2 = 窗.打开(乙)
检(编2 is not None, "子目录里的文件能打开")
窗.检查语法()
等语法检查(窗)
子清单 = os.path.join(子, 核.未定义文件名)
根清单 = os.path.join(项目根, 核.未定义文件名)
检(os.path.isfile(子清单), "清单写在子目录：%s" % 子清单)
检(not os.path.exists(根清单), "项目根没有再冒出一份清单：%s" % 根清单)
if os.path.isfile(子清单):
    with open(子清单, encoding="utf-8") as f:
        正文 = f.read()
    检("breakpoint" in 正文, "清单里真的记下了 breakpoint", repr(正文[:120]))

print("== 四、带文件参数启动时不留下空白页 ==")
# 主窗构造时总会先建一页「未命名」（单独启动要用）。带文件参数启动时
# 它就成了多余的第二个标签 —— 打开 a.xht 看到「a.xht / 未命名」两页。
窗.新建()
检(any(d.文件路径 is None for d in 窗.文档集), "构造后本来有一页空白")
窗._关掉初始空白()
检(all(d.文件路径 is not None for d in 窗.文档集), "收掉空白页后只剩真文件")
检(len([d for d in 窗.文档集 if d.文件路径 == os.path.abspath(乙)]) == 1,
   "乙.xht 那一页还在")
# 用户已经在那页空白里写了字 → 不许收（会丢内容）
空 = 窗.新建()
空.insertPlainText("核说(\"别收我\")\n")
空.已改 = True
窗._关掉初始空白()
检(空 in 窗.文档集, "改过的空白页不会被收掉")

print("== 四·五、大写后缀在项目树/快速打开里同样认 ==")
# Windows 上 a.XHT 与 a.xht 是同一个文件。项目树、快速打开、拖放三处
# 必须用同一套小写比较，否则同一个文件「拖得开、树上却看不见」。
大写目录 = os.path.join(目录, "大写后缀")
os.makedirs(大写目录, exist_ok=True)
甲大写 = os.path.join(大写目录, "A.XHT")
with open(甲大写, "w", encoding="utf-8") as f:
    f.write('核说("大写")\n')
窗.装载项目树(大写目录, 记住=False)
根项 = 窗.树.topLevelItem(0)
树名 = [根项.child(i).text(0) for i in range(根项.childCount())] if 根项 else []
检("A.XHT" in 树名, "项目树里能看到大写后缀文件（实际 %r）" % (树名,))
import 快速打开  # noqa: E402

快 = 快速打开.快速打开(窗)
快.等待扫描()
候选名 = [os.path.basename(项[1]) for 项 in 快.全部文件]
检("A.XHT" in 候选名, "快速打开也列出大写后缀文件（实际 %r）" % (候选名,))
快.close()

# 项目目录不存在 / 为空时，快速打开不能连对话框都建不出来。
旧项目 = 窗.项目目录
try:
    窗.项目目录 = os.path.join(目录, "这个项目不存在")
    快坏 = 快速打开.快速打开(窗)
    快坏.等待扫描()
    检(len(快坏.全部文件) == 0, "项目目录不存在时快速打开不崩、候选为空")
    检("不存在" in 快坏.提示.text(), "项目目录不存在时提示里说明了原因")
    快坏.close()
finally:
    窗.项目目录 = 旧项目

print("== 五、Tk 打包入口不再绕过输出/输入编码准备 ==")
启动器源码 = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "启动器.py"
)
with open(启动器源码, encoding="utf-8") as f:
    源 = f.read()
# 判据不是「有没有这个词」，而是「--内核 那条路走的是不是 主入口()」：
# 走 命令行() 会绕过 准备输出()/准备输入()，exe 里中文输入输出变乱码。
检("核.主入口()" in 源, "--内核 走 主入口()", "启动器.py 里找不到 核.主入口()")
检(
    "核.命令行(参数[1:])" not in 源,
    "--内核 不再直接走 命令行()",
    "还留着 核.命令行(参数[1:])",
)

print("== 六、最大化时记的是「还原后」的窗口几何 ==")
# 用户在最大化状态退出，下次启动若直接拿 geometry() 还原，会得到一个
# 几乎铺满屏幕、却没有最大化的普通窗口（位置还可能带负坐标）。
# 应该记 normalGeometry()。
import json  # noqa: E402

import 配置  # noqa: E402

窗.showNormal()
窗.resize(1000, 700)
窗.move(120, 90)
应用.processEvents()
窗.showMaximized()
应用.processEvents()
if 窗.isMaximized():
    窗.存配置(强制=True)
    with open(配置.配置路径(), encoding="utf-8") as f:
        存 = json.load(f)
    检(存.get("窗口尺寸") == "1000x700",
       "最大化时存的是还原尺寸（实际 %r）" % (存.get("窗口尺寸"),))
    检(存.get("窗口位置") == "120,90",
       "最大化时存的是还原位置（实际 %r）" % (存.get("窗口位置"),))
    检(存.get("窗口最大化") is True,
       "最大化状态本身也记下了（实际 %r）" % (存.get("窗口最大化"),))
else:
    检(True, "offscreen 环境不支持最大化，跳过这项")

print("== 七、初始化阶段（窗口还没 show）存配置不能把最大化标记冲掉 ==")
# 主窗构造里会调 装载项目树 → 存配置，那时窗口还没显示。
# 旧写法直接写 bool(isMaximized()) = False，把刚从配置读进来的 True
# 覆盖掉，启动末尾的 showMaximized() 就永远读不到 True。
窗.配置["窗口最大化"] = True
窗.存配置(强制=True)
新窗 = 核工坊Qt.主窗()
检(not 新窗.isVisible(), "新主窗构造完还没显示")
检(
    新窗.配置.get("窗口最大化") is True,
    "初始化阶段的 存配置 沿用配置里的最大化标记（实际 %r）"
    % (新窗.配置.get("窗口最大化"),),
)
新窗.close()
彻底销毁(新窗)

print("== 七·五、启动首屏把项目树扫描延后到事件循环，但不能丢树 ==")
延迟窗 = 核工坊Qt.主窗(延迟项目树=True)
检(延迟窗.树.topLevelItemCount() == 0,
   "构造完还没扫树（实际 %d 项）" % 延迟窗.树.topLevelItemCount())
应用.processEvents()
检(延迟窗.树.topLevelItemCount() >= 1,
   "事件循环起来后项目树补上了（实际 %d 项）" % 延迟窗.树.topLevelItemCount())
延迟窗.close()
彻底销毁(延迟窗)

print("== 八、用户用记事本存成 GBK 的未定义清单也能读 ==")
# 清单是给用户手工编辑的；中文 Windows 记事本「ANSI」= GBK。
# 旧实现写死 utf-8，读这种文件直接 UnicodeDecodeError（只 catch 了 OSError），
# F9 / 运行会在打开清单这一步崩掉。
清单 = os.path.join(目录, "未定义.txt")
with open(清单, "wb") as f:
    f.write(
        "# 核语言 未定义清单\n"
        "核正弦\t内置函数\t2\t甲.xht:1:1\t甲.xht:2:1\n".encode("gbk")
    )
报告 = 核.未定义报告(清单)
检(
    ("核正弦", "内置函数") in 报告.条目,
    "GBK 清单里的条目被读出来（实际 %r）" % (list(报告.条目),),
)
报告.条目[("核余弦", "内置函数")] = {
    "次数": 1, "首次": "甲.xht:3:1", "最近": "甲.xht:3:1",
}
报告.保存()
with open(清单, encoding="utf-8") as f:
    存后 = f.read()
检("核余弦" in 存后 and "核正弦" in 存后,
   "GBK 清单也能被保存回写（不再崩在比较那一步）", 存后[:80])

# 磁盘清单被改写但暂时读不了（独占锁/权限）时，刷新不能先把内存条目清空
报告.条目[("核正切", "内置函数")] = {
    "次数": 1, "首次": "甲.xht:4:1", "最近": "甲.xht:4:1",
}
_原读文本 = 报告._读文本
def _读失败(_路径):
    raise OSError("模拟清单被独占锁定")
报告._读文本 = _读失败
try:
    with open(清单, "ab") as f:
        f.write("\n# 外部改了一笔\n".encode("utf-8"))
    _刷成功 = 报告.刷新()
finally:
    报告._读文本 = _原读文本
检(_刷成功 is False and ("核正切", "内置函数") in 报告.条目,
   "清单暂时读不了时刷新失败但保留内存条目（实际 %r）" % (list(报告.条目),))

# 直接调用 读取() 也必须整体替换旧条目；文件被删后不能留着旧记录
with open(清单, "w", encoding="utf-8") as f:
    f.write("核正弦\t内置函数\t1\t甲.xht:1:1\t甲.xht:1:1\n")
检(报告.读取() is True
   and list(报告.条目) == [("核正弦", "内置函数")],
   "读取() 重读清单时整体替换，旧条目不会残留（实际 %r）" % (list(报告.条目),))
os.remove(清单)
检(报告.读取() is True and 报告.条目 == {},
   "清单被删除后 读取() 清空内存条目（实际 %r）" % (list(报告.条目),))

print("== 九、项目目录不存在时，项目树要说明「读不了」而不是空白 ==")
# windowed 打包 exe 的 sys.stdout 可能是 None；启动提示不能因此崩
_原stdout = sys.stdout
try:
    sys.stdout = None
    核工坊Qt._打印启动提示("测试提示")
    _无标准输出不崩 = True
finally:
    sys.stdout = _原stdout
检(_无标准输出不崩, "sys.stdout 为 None 时启动提示不抛异常")
查窗 = 核工坊Qt.主窗()
查窗.装载项目树(os.path.join(目录, "根本没有这个项目"), 记住=False)
根 = 查窗.树.topLevelItem(0)
子 = 根.child(0) if 根 is not None and 根.childCount() else None
检(子 is not None and "读不了" in 子.text(0),
   "项目树给出了「读不了」的说明（实际 %r）"
   % (子.text(0) if 子 is not None else None,))
检(子 is not None and 子.data(0, Qt.UserRole + 1) == "占位",
   "这条说明不能被双击当文件打开")
# 项目目录不存在时，对未命名文档按 F9 不能为了写 未定义.txt
# 把刚删掉的目录 makedirs 复活。
不存在 = os.path.join(目录, "根本没有这个项目")
查窗.检查语法()
等语法检查(查窗)
检(not os.path.exists(不存在), "F9 不会凭空重建已删掉的项目目录")
查窗.close()
彻底销毁(查窗)

print("== 十、转到行：超大行号不能把程序崩掉 ==")
编 = 编辑器.编辑器(窗)
编.置文本("甲\n乙\n丙")
try:
    结果 = 编.跳到行(10 ** 30)
    检(结果 is False, "几十位的行号返回 False 而不是溢出崩溃")
except (OverflowError, RuntimeError) as e:
    检(False, "几十位的行号把程序崩了：%s: %s" % (type(e).__name__, e))
检(编.跳到行(2) is True, "正常行号仍能跳转")
编.deleteLater()

print("== 十一、快速打开：列表导航与回收 ==")
import 快速打开  # noqa: E402
from PySide6.QtGui import QKeyEvent  # noqa: E402

# 造一个有若干文件的项目目录：项目目录只有一个文件时，导航用例区分不出
# 「跳过第一项」这种错。
_项目 = os.path.join(目录, "快速打开项目")
os.makedirs(_项目, exist_ok=True)
for _名 in ("甲.xht", "乙.xht", "丙.xht"):
    with open(os.path.join(_项目, _名), "w", encoding="utf-8") as _f:
        _f.write("核说（1）\n")
# 项目树不显示的隐藏项，快速打开也不能列出来：工坊配置.json 是界面
# 自己的配置文件，build_v001 是构建目录，打开它们只会让用户困惑。
with open(os.path.join(_项目, "工坊配置.json"), "w", encoding="utf-8") as _f:
    _f.write("{}")
os.makedirs(os.path.join(_项目, "build_v001"), exist_ok=True)
with open(os.path.join(_项目, "build_v001", "内部.xht"), "w", encoding="utf-8") as _f:
    _f.write("核说（2）\n")
原项目 = 窗.项目目录
窗.项目目录 = _项目
框 = 快速打开.快速打开(窗)
框.show()
框.等待扫描()
应用.processEvents()
检(框.列表.count() == 3, "造出来的 3 个文件都在列表里（实际 %d）" % 框.列表.count())

# 输入过滤要防抖：打字时先不立刻重排整张列表；回车前必须强制落地。
框.输入框.setText("甲")
检(框._过滤定时.isActive(), "非空输入启动了防抖")
框._过滤定时.stop()
框._过滤到期()
检(框.候选 and all("甲" in os.path.basename(相对) for 相对, _全 in 框.候选),
  "防抖到期后只留下匹配项", repr(框.候选))
框.输入框.clear()
检(框.列表.count() == 3 and not 框._过滤定时.isActive(),
  "清空输入立即恢复，不需要等防抖",
  "列表=%d 定时器=%r" % (框.列表.count(), 框._过滤定时.isActive()))

# 没有选中项时按 ↓ 应该落在第 0 行（以前 (0 if 行<0) + 1 → 跳过第一项）
框.列表.setCurrentRow(-1)
框.eventFilter(框.输入框, QKeyEvent(QEvent.KeyPress, Qt.Key_Down, Qt.NoModifier))
检(框.列表.currentRow() == 0, "无选中按 ↓ 落到第一项", repr(框.列表.currentRow()))
框.列表.setCurrentRow(-1)
框.eventFilter(框.输入框, QKeyEvent(QEvent.KeyPress, Qt.Key_Up, Qt.NoModifier))
检(框.列表.currentRow() == 框.列表.count() - 1, "无选中按 ↑ 落到最后一项",
   repr(框.列表.currentRow()))
框.列表.setCurrentRow(0)
框.eventFilter(框.输入框, QKeyEvent(QEvent.KeyPress, Qt.Key_Down, Qt.NoModifier))
检(框.列表.currentRow() == 1, "第 0 项按 ↓ 到第 1 项")
# 项目目录不存在时只能说清原因，不能崩
原项目 = 窗.项目目录
窗.项目目录 = os.path.join(目录, "没有这个项目")
框._过滤("")
检("项目目录不存在" in 框.提示.text(), "项目目录不存在时提示原因", 框.提示.text())
窗.项目目录 = 原项目
框.close()
# 只 deleteLater 一次：对话框自己 _打开选中 里也调过的话就是两次删除
框.deleteLater()
应用.processEvents()

# Esc / reject() 不触发 closeEvent，也要取消后台扫描并停掉过滤定时器
框2 = 快速打开.快速打开(窗)
框2.show()
# 先等后台扫描收尾：否则扫描恰好在此刻完成时 _收结果 会按设计停掉过滤定时器，
# 测试再断言 isActive() 就会偶发失败（不是 bug，是时序竞争）。
框2.等待扫描()
框2.输入框.setText("甲")
检(框2._过滤定时.isActive(), "reject 前过滤定时器处于运行态")
框2.reject()
检(not 框2._过滤定时.isActive() and 框2._取消.is_set(),
   "reject() 关闭同样停过滤定时器并取消后台扫描")
框2.deleteLater()
应用.processEvents()

# 快速打开只依赖宿主的三样东西：项目目录、样式表（QWidget 自带）、打开()。
# 用一个只实现这些的最小 QWidget 宿主验证，防止以后又从主窗偷读别的状态，
# 把对话框重新绑回整个主窗口。
class _窄宿主(QWidget):
    def __init__(self, 项目目录):
        super().__init__()
        self.项目目录 = 项目目录
        self.开的 = []

    def 打开(self, 全):
        self.开的.append(全)
        return 0


_窄 = _窄宿主(_项目)
_窄框 = 快速打开.快速打开(_窄, 同步=True)
_窄框.输入框.setText("甲")
_窄框._打开选中()
检(len(_窄.开的) == 1 and os.path.basename(_窄.开的[0]) == "甲.xht",
   "快速打开可在最小宿主接口上完成打开，不依赖整个主窗",
   repr(_窄.开的))
_窄框.deleteLater()
应用.processEvents()

# 查找 / 跳转对话框只依赖 styleSheet / 当前 / 状态 这几项，窄宿主也能跑。
class _对话窄宿主(QWidget):
    def __init__(self):
        super().__init__()
        self.当前 = None
        self.状态们 = []

    def 状态(self, 文本):
        self.状态们.append(文本)


_窄对话 = _对话窄宿主()
_查找框 = 查找对话框.查找对话框(_窄对话, None)
_查找框.查找下一个()
检(_查找框.计数.text() == "没有打开的文档",
   "查找对话框可在窄宿主上工作（无文档提示）", _查找框.计数.text())
_跳转框 = 查找对话框.跳转对话框(_窄对话, None)
_跳转框.框.setText("１２")
_跳转框.跳()
检(bool(_窄对话.状态们) and "先打开一个文件" in _窄对话.状态们[-1],
   "跳转对话框可在窄宿主上工作（全角数字转半角后校验）",
   repr(_窄对话.状态们))
_查找框.deleteLater()
_跳转框.deleteLater()
应用.processEvents()

print("== 十二、「打开」对话框的过滤器与可打开后缀一致 ==")
# 项目树双击/拖放/快速打开都按 可打开后缀 放行，对话框却曾写死 *.xht ——
# 用户在「打开」框里看不到 说明.md、核.py，只能切「所有文件」。
_过滤 = 核工坊Qt.主窗.打开文件过滤器()
检(_过滤.startswith("核语言源文件 (*.xht)"), "首选过滤器仍是核语言源文件", _过滤)
检(_过滤.endswith("所有文件 (*.*)"), "末项留了「所有文件」兜底", _过滤)
for _后 in 核工坊Qt.可打开后缀:
    检(("*%s" % _后) in _过滤, "过滤器里有 %s（与拖放/树双击同口径）" % _后, _过滤)
检(";;" in _过滤 and "|" not in _过滤, "过滤器分隔符是 Qt 的 ;;（不是 |）", _过滤)
# 四处「能打开哪些文件」的判断（树双击 / 拖放 / 打开对话框 / 快速打开）
# 必须同一份后缀表。两张表各写一份，加后缀时漏一处就会出现
# 「项目树里看得见、快速打开搜不到」这种说不通的差别。
检(set(核工坊Qt.可打开后缀) == set(快速打开.可打开后缀),
   "快速打开与主窗的后缀表一致",
   "%r vs %r" % (核工坊Qt.可打开后缀, 快速打开.可打开后缀))

print("== 十三、F9 内部异常不能变成「按了没反应」==")
# 以前 检查语法 里 `代码` 只在 try 里赋值：编译源码抛出意料之外的异常时，
# 走到 `if 代码 is None` 直接 UnboundLocalError，异常落在 Qt 槽里只打
# stderr —— GUI 上什么也不显示，用户以为文件没问题。
_原编译 = 窗.内核.编译源码


def _坏编译(*_a, **_k):
    raise RuntimeError("模拟内核内部故障")


窗.内核.编译源码 = _坏编译
try:
    if 窗.当前 is None:
        窗.新建()
    窗.检查语法()
    等语法检查(窗)
    _状态文 = 窗.状态左.text()
    检("内部出错" in _状态文, "F9 内部异常会说出来（实际 %r）" % _状态文)
    检("模拟内核内部故障" in 窗.控制台.toPlainText(),
       "控制台里有具体错因", 窗.控制台.toPlainText()[-120:])
finally:
    窗.内核.编译源码 = _原编译

print("== 十四、导出为 Python：选了 .xht 要拦住，不能悄悄变成 .xht.py ==")
# 以前「补 .py 后缀」写在「拒绝 .xht」之前：用户选 甲.xht，得到 甲.xht.py，
# 那条防线永远不触发（死代码），还多出一个名字很迷惑的文件。
from PySide6.QtWidgets import QFileDialog, QMessageBox  # noqa: E402

_源 = os.path.join(目录, "导出源.xht")
with open(_源, "w", encoding="utf-8") as _f:
    _f.write("核说(1)\n")
_编 = 窗.打开(_源)
_原保存框 = QFileDialog.getSaveFileName
_原警告 = QMessageBox.warning
_警告们 = []


def _假保存框(*_a, **_k):
    return (os.path.join(目录, "导出源.xht"), "")


def _假警告(*a, **_k):
    _警告们.append(a[2] if len(a) > 2 else "")
    return QMessageBox.Ok


QFileDialog.getSaveFileName = staticmethod(_假保存框)
QMessageBox.warning = staticmethod(_假警告)
try:
    _好 = 窗.导出为Python()
finally:
    QFileDialog.getSaveFileName = _原保存框
    QMessageBox.warning = _原警告
检(_好 is False, "选 .xht 当输出时导出被拒绝（返回 %r）" % (_好,))
检("不能是 .xht" in 窗.状态左.text(), "状态栏说明了原因（实际 %r）" % 窗.状态左.text())
检(not os.path.exists(_源 + ".py"), "没有生成 导出源.xht.py 这种迷惑文件")
检(_警告们, "并且弹了提示（弹窗内容 %r）" % (_警告们[:1],))

print("== 十五、保存失败要说人话：只读 / 占用 / 磁盘满 ==")
# 以前只读文件保存失败会把 `[WinError 5] 拒绝访问。: '…tmp' -> '…xht'`
# 原样塞给用户：临时文件名 + 英文 Errno，对「我该怎么办」毫无帮助。
只读 = os.path.join(目录, "只读.xht")
with open(只读, "w", encoding="utf-8") as _f:
    _f.write("核说(1)\n")
os.chmod(只读, 0o444)
try:
    _好, _实, _换, _错 = 核.写源码文件(只读, "核说(2)\n")
finally:
    os.chmod(只读, 0o644)
检(_好 is False, "只读文件写不进去（返回 %r）" % (_好,))
检("只读" in _错 and "占用" in _错, "错误里点明只读/被占用（实际 %r）" % _错[:120])
检("WinError" not in _错 and ".tmp" not in _错,
   "不再把 WinError/临时文件名甩给用户", _错[:160])
_好, _实, _换, _错 = 核.写源码文件(目录, "x")
检(_好 is False and "文件夹" in _错, "目标是文件夹时说清楚", _错[:80])
# 尾随点/空格：界面层已经拦，内核这一层也要兜住。
_尾保存 = os.path.join(目录, "保存结尾有点.")
_好, _实, _换, _错 = 核.写源码文件(_尾保存, "核说(1)\n")
检(_好 is False and "结尾" in _错, "写源码文件拒绝尾随点", _错[:80])
检(not os.path.exists(_尾保存), "尾随点没有真的落成文件")
# 固定临时名不能覆盖用户同名文件：以前的 `路径 + ".核工坊.tmp"`
# 会把这个用户文件截断，然后才做原子替换。
_撞名 = os.path.join(目录, "临时名撞车.xht")
_撞临时 = _撞名 + ".核工坊.tmp"
with open(_撞名, "w", encoding="utf-8") as _f:
    _f.write("旧内容\n")
with open(_撞临时, "w", encoding="utf-8") as _f:
    _f.write("这是用户自己的文件，不许被截断\n")
_好, _实, _换, _错 = 核.写源码文件(_撞名, "核说(3)\n")
检(_好, "临时名撞车时仍然保存成功（%r）" % (_错,))
with open(_撞名, encoding="utf-8") as _f:
    检("核说(3)" in _f.read(), "目标文件已写入")
with open(_撞临时, encoding="utf-8") as _f:
    检(_f.read().startswith("这是用户自己的文件"),
       "用户同名临时文件没有被截断")
# 符号链接保存：写到真实目标，不能把链接本身替换成普通文件。
# （Windows 默认策略下建文件符号链接要额外权限，建不了就跳过。）
_链目标 = os.path.join(目录, "链接目标.xht")
with open(_链目标, "w", encoding="utf-8") as _f:
    _f.write("旧内容\n")
_链 = os.path.join(目录, "链接.xht")
try:
    os.symlink(_链目标, _链)
except OSError:
    print("  -- 当前系统建不了文件符号链接，跳过链接保存用例")
else:
    _好, _实, _换, _错 = 核.写源码文件(_链, "核说(链接)\n")
    检(_好, "通过符号链接保存成功（%r）" % (_错,))
    检(os.path.islink(_链), "符号链接本身还在（没有被替换成普通文件）")
    with open(_链目标, encoding="utf-8") as _f:
        检("核说(链接)" in _f.read(), "内容写进了链接指向的真实文件")
# 空路径：open("") 抛的是 ValueError，调用方都按 OSError 兜，会整段漏出去。
_好, _实, _换, _错 = 核.写源码文件("", "x")
检(_好 is False and "没有给文件名" in _错, "空路径保存给一句中文", _错)
try:
    核.读源码("")
except OSError as _e:
    _空读 = 核.读失败说明(_e, "")
else:
    _空读 = "没抛 OSError"
检("OSError" not in _空读 and ("没有给文件路径" in _空读 or "不存在" in _空读),
   "空路径读取抛 OSError 且能翻成人话（实际 %r）" % _空读)
# 打开文件失败同理：PermissionError / 编码认不出来都要翻成人话。
_话 = 核.读失败说明(PermissionError(13, "denied"), "a.xht")
检("权限" in _话 and "Errno" not in _话, "读取权限错误说人话（实际 %r）" % _话)
_话 = 核.读失败说明(
    UnicodeDecodeError("utf-8", b"\xd6", 0, 1, "bad"), "a.xht")
检("编码" in _话 and "utf-8" not in _话.replace("UTF-8", ""),
   "编码认不出来时说人话（实际 %r）" % _话)

print("== 十六、打包 exe：找不到解释器要说人话，不能炸 TypeError ==")
# subprocess.run([None, …]) 抛的是 TypeError，原来的 OSError 分支抓不到，
# 命令行会看到一段 traceback。
import 编译exe  # noqa: E402

_原解释器 = 编译exe.找解释器
_临时源 = os.path.join(目录, "要打包.xht")
with open(_临时源, "w", encoding="utf-8") as _f:
    _f.write("核说(1)\n")
编译exe.找解释器 = lambda: None
try:
    _好, _说明 = 编译exe.编译(_临时源)
finally:
    编译exe.找解释器 = _原解释器
检(_好 is False and "找不到可用的 Python" in _说明,
   "没有解释器时返回中文说明（实际 %r）" % _说明[:60])

print("== 十七、Qt 自带文案也是中文（右键菜单不该是英文）==")
# 核工坊自己的字都是中文，但 Qt 内置控件的文案靠翻译文件：
# 不装 QTranslator，编辑器右键就是 Undo / Redo / Cut / Copy / Paste。
_装了 = 核工坊Qt.装中文翻译(应用)
if _装了:
    _撤销 = 应用.translate("QWidgetTextControl", "&Undo")
    检(any(c in _撤销 for c in "撤消销"),
       "编辑器右键「&Undo」译成了中文（实际 %r）" % _撤销)
    _全选 = 应用.translate("QWidgetTextControl", "Select All")
    检("全选" in _全选, "「Select All」译成了全选（实际 %r）" % _全选)
    检(len(getattr(核工坊Qt.装中文翻译, "_保持", [])) == 1,
       "只安装一份中文翻译，不叠装两份同文目录")
else:
    # 某些裁剪版 PySide6 不带 translations/ —— 这时**允许**退化成英文，
    # 但不能实现成「加载失败就崩」。
    print("  -- 这台机器没有 Qt 中文翻译文件，按设计退化为英文（不算失败）")

print("== 十八、Ctrl+A 跟着焦点走（控制台/输入框不该选走源码）==")
_窗 = 核工坊Qt.主窗()
_窗.resize(1000, 700)
_窗.show()
for _ in range(3):
    应用.processEvents()
_编 = _窗.新建()
_编.置文本("甲乙丙")
_窗.控制台.setPlainText("输出一行\n输出二行")
_窗.控制台.show()
_窗.控制台.setFocus()
应用.processEvents()
_窗.全选()
应用.processEvents()
检("输出" in _窗.控制台.textCursor().selectedText(),
   "焦点在控制台时 Ctrl+A 选中的是控制台（实际 %r）"
   % _窗.控制台.textCursor().selectedText()[:20])
_编.setFocus()
应用.processEvents()
_窗.全选()
检(_编.textCursor().selectedText() == "甲乙丙",
   "焦点回编辑器时 Ctrl+A 选中的是代码（实际 %r）"
   % _编.textCursor().selectedText())

# 复制同理：菜单「复制」挂的是 WindowShortcut，会抢在控制台之前接住 Ctrl+C。
from PySide6.QtGui import QTextCursor  # noqa: E402

_游 = _窗.控制台.textCursor()
_游.select(QTextCursor.Document)
_窗.控制台.setTextCursor(_游)
_窗.控制台.setFocus()
应用.processEvents()
_窗.复制()
应用.processEvents()
检(应用.clipboard().text() == "输出一行\n输出二行",
   "焦点在控制台时「复制」复制的是控制台（实际 %r）"
   % 应用.clipboard().text()[:20])
_游 = _编.textCursor()
_游.select(QTextCursor.Document)
_编.setTextCursor(_游)
_编.setFocus()
应用.processEvents()
_窗.复制()
应用.processEvents()
检(应用.clipboard().text() == "甲乙丙",
   "焦点回编辑器时「复制」复制的是代码（实际 %r）"
   % 应用.clipboard().text()[:20])

print("== 十九、无边框窗口在子控件上方也有缩放光标 ==")
# 中央区被编辑器盖住，窗口自己收不到 mouseMove；不补这一手，
# 用户把鼠标移到窗口边缘时看不到「可以拖」的提示。
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QMouseEvent  # noqa: E402


def _鼠标(类型, 全局x, 全局y):
    return QMouseEvent(
        类型, QPointF(0, 0), QPointF(全局x, 全局y),
        Qt.LeftButton, Qt.NoButton, Qt.NoModifier)


_角 = _窗.mapToGlobal(QPoint(0, 0))
_窗.eventFilter(_编, _鼠标(QEvent.MouseMove, _角.x() + 2, _角.y() + 2))
_光 = 应用.overrideCursor()
检(_光 is not None and _光.shape() in (Qt.SizeFDiagCursor, Qt.SizeBDiagCursor),
   "贴到左上角时出现对角缩放光标（实际 %r）"
   % (None if _光 is None else _光.shape()))
_窗.eventFilter(_编, _鼠标(QEvent.MouseMove, _角.x() + 400, _角.y() + 300))
检(应用.overrideCursor() is None and not getattr(_窗, "_缩放光标已设", False),
   "离开边缘后光标复原（不留 overrider）")

# 从角（对角光标）移到上边（垂直光标）：光标形状变了，override 栈不能叠两层
_窗.eventFilter(_编, _鼠标(QEvent.MouseMove, _角.x() + 2, _角.y() + 2))
_顶中 = _窗.mapToGlobal(QPoint(max(40, _窗.width() // 2), 0))
_窗.eventFilter(_编, _鼠标(QEvent.MouseMove, _顶中.x(), _顶中.y() + 2))
_光2 = 应用.overrideCursor()
检(_光2 is not None and _光2.shape() == Qt.SizeVerCursor,
   "从角移到上边时切换成垂直缩放光标（实际 %r）"
   % (None if _光2 is None else _光2.shape()))
_窗.eventFilter(_编, _鼠标(QEvent.MouseMove, _角.x() + 400, _角.y() + 300))
检(应用.overrideCursor() is None and not getattr(_窗, "_缩放光标已设", False),
   "光标形状切换后离开边缘只撤一层，不留残余 override（实际 %r）"
   % (None if 应用.overrideCursor() is None else 应用.overrideCursor().shape()))

# 指针移到别的顶层窗口（对话框/菜单）上时，缩放光标必须复原，不能全局残留
from PySide6.QtWidgets import QWidget as _别窗类  # noqa: E402
_别窗 = _别窗类()
_窗.eventFilter(_编, _鼠标(QEvent.MouseMove, _角.x() + 2, _角.y() + 2))
_窗.eventFilter(_别窗, _鼠标(QEvent.MouseMove, _角.x() + 400, _角.y() + 300))
检(应用.overrideCursor() is None and not getattr(_窗, "_缩放光标已设", False),
   "指针移到别的顶层窗口后缩放光标复原（实际 %r）"
   % (None if 应用.overrideCursor() is None else 应用.overrideCursor().shape()))
_别窗.deleteLater()
while 应用.overrideCursor() is not None:
    应用.restoreOverrideCursor()  # 防前面的断言失败时污染后面的用例

print()
print("== 另存为新文件后，项目树里当场就能看见 ==")
from PySide6.QtWidgets import QFileDialog as _文件框  # noqa: E402

_项目 = 临时目录()
_窗.装载项目树(_项目)
_新编 = _窗.新建()
_新编.置文本("核说(1)\n")
应用.processEvents()
_目标 = os.path.join(_项目, "刚存的.xht")
_文件框.getSaveFileName = staticmethod(lambda *a, **k: (_目标, ""))
_成 = _窗.另存为(_新编)


def _树里有(节点):
    for _i in range(节点.childCount()):
        _子 = 节点.child(_i)
        if _子.text(0) == "刚存的.xht" or _树里有(_子):
            return True
    return False


检(_成 and os.path.isfile(_目标), "另存为写到了磁盘")
检(_树里有(_窗.树.invisibleRootItem()), "项目树里出现了新文件（不用手动刷新）")

print("== 九、控制台历史与 Tab 补全 ==")
# 备注：**不用 QTest.keyClicks** —— 中文输入在离屏下会崩。
# 全部走直接调方法（这也是用户明确要求的测试方式）。
窗.输入框.clear()
窗._控制台历史 = []
窗._历史位置 = -1
窗._历史草稿 = ""

# --- 历史：记录规则 ---
窗._记控制台历史("第一条")
窗._记控制台历史("第二条")
窗._记控制台历史("第二条")          # 连续重复不记
窗._记控制台历史("   ")             # 空白不记
检(窗._控制台历史 == ["第一条", "第二条"],
   "历史：连续重复与空白不记", repr(窗._控制台历史))

# --- 历史：↑ 往上翻 ---
_得 = 窗.历史上一条()
检(_得 == "第二条" and 窗.输入框.text() == "第二条",
   "↑ 第一次翻到最新一条", repr(_得))
_得 = 窗.历史上一条()
检(_得 == "第一条", "↑ 再翻到更早一条", repr(_得))
_得 = 窗.历史上一条()
检(_得 == "第一条", "↑ 到最老的停住（不越界）", repr(_得))

# --- 历史：↓ 往下翻，翻过头回到草稿 ---
_得 = 窗.历史下一条()
检(_得 == "第二条", "↓ 翻到更新一条", repr(_得))
_得 = 窗.历史下一条()
检(_得 == "" and 窗.输入框.text() == "",
   "↓ 翻过最新回到草稿（草稿是空）", repr(_得))

# --- 历史：草稿保护 ---
窗.输入框.setText("我还没发出去的草稿")
窗._历史位置 = -1
窗.历史上一条()
检(窗.输入框.text() == "第二条", "翻历史时显示历史条目")
窗.历史下一条()
窗.历史下一条()
检(窗.输入框.text() == "我还没发出去的草稿",
   "翻回底部时草稿还在（没被冲掉）", repr(窗.输入框.text()))

# --- 历史：空历史不崩 ---
窗._控制台历史 = []
窗._历史位置 = -1
检(窗.历史上一条() == 窗.输入框.text(), "空历史时 ↑ 不崩")
检(窗.历史下一条() == 窗.输入框.text(), "空历史时 ↓ 不崩")

# --- 补全：候选来源三项都在 ---
窗._控制台历史 = []
窗.输入框.clear()
_全 = 窗.补全候选("核正")          # 关键词/库成员里应该有「核正则库」「核正弦」
检("核正则库" in _全, "补全候选含 模块表 的键（核正则库）", repr(_全[:8]))
_全2 = 窗.补全候选("核")            # 关键词一大把
检(len(_全2) > 20, "补全候选含关键词（核 开头一大把）", "%d 个" % len(_全2))
# 当前文件顶层名：开一个临时文件，里面定义个独特名字
_临时 = os.path.join(tempfile.gettempdir(), "补全_临时.xht")
with open(_临时, "w", encoding="utf-8") as _f:
    _f.write("核定义 独一无二的函数名():\n    核返回 1\n")
try:
    窗.打开(_临时)          # 带路径的是 打开()，打开文件() 是菜单动作（无参）
    _全3 = 窗.补全候选("独一无二")
    检("独一无二的函数名" in _全3,
       "补全候选含当前文件顶层名", repr(_全3[:5]))
finally:
    窗.新建()
    try:
        os.remove(_临时)
    except OSError:
        pass

# --- 补全：唯一候选直接补上 ---
窗.输入框.setText("核导入 核正则")
窗.输入框.setCursorPosition(len("核导入 核正则"))
_前缀 = 窗._当前词()
检(_前缀 == "核正则", "取到光标前那个词", repr(_前缀))
_候选 = 窗.补全候选(_前缀)
检(_候选 == ["核正则库"], "前缀 核正则 只有唯一候选", repr(_候选))
_, _已补 = 窗.补全()
检(_已补 and 窗.输入框.text() == "核导入 核正则库",
   "唯一候选直接补上", repr(窗.输入框.text()))

# 输入框里光标前有 emoji：QLineEdit.cursorPosition 是 UTF-16 列，
# 不能直接当 Python 下标取前缀、算替换位置
窗.输入框.setText("😀 核正则 后")
窗.输入框.setCursorPosition(编辑器.编辑器._UTF16宽("😀 核正则"))
检(窗._当前词() == "核正则", "emoji 后面取当前词不把后一个字算进来",
   repr(窗._当前词()))
_, _已补 = 窗.补全()
检(_已补 and 窗.输入框.text() == "😀 核正则库 后",
   "emoji 后面唯一候选补全只替换前缀",
   repr(窗.输入框.text()))
检(窗.输入框.cursorPosition() == 编辑器.编辑器._UTF16宽("😀 核正则库"),
   "补全后光标仍留在补上的词后面（%d）" % 窗.输入框.cursorPosition())
窗._控制台历史 = []
窗._记控制台历史("😀 历史")
窗.历史上一条()
检(窗.输入框.cursorPosition() == 编辑器.编辑器._UTF16宽("😀 历史"),
   "历史上一条的 emoji 文本光标放在末尾",
   repr(窗.输入框.cursorPosition()))
窗._历史位置 = -1
窗._控制台历史 = []

# --- 补全：多候选只列出，输入框不动 ---
窗.输入框.setText("核")
窗.输入框.setCursorPosition(1)
_原 = 窗.输入框.text()
_候选, _已补 = 窗.补全()
检(len(_候选) > 1, "多候选（核 开头一堆）", "%d 个" % len(_候选))
检(not _已补 and 窗.输入框.text() == _原,
   "多候选时输入框内容不动", repr(窗.输入框.text()))

# --- 补全：没候选不崩 ---
窗.输入框.setText("完全不存在的词xyz")
窗.输入框.setCursorPosition(len("完全不存在的词xyz"))
_候选, _已补 = 窗.补全()
检(_候选 == [] and not _已补, "没候选时安静地什么都不做", repr(_候选))

# --- 补全：候选去重、有序 ---
_全 = 窗.补全候选("核若")
检(_全 == sorted(_全), "候选是有序的")
检(len(_全) == len(set(_全)), "候选去重了")

# 收尾：把输入框清干净，别影响后面的断言
窗.输入框.clear()
窗.新建()

print()
print("--- 对话框尺寸：默认大小装得下内容 ---")
# 回归（第七轮）：「关于」页那条下载链接不换行，页面 sizeHint 宽 702，
# 加上左栏 160 + 边距 = 886，而设置窗口只开 720 —— 右侧统计和链接
# 会被压到最小宽度以下裁掉。修法是给链接 setWordWrap(True)。
import 设置窗口Qt  # noqa: E402

_设 = 设置窗口Qt.设置对话框(窗)
_设.show()
应用.processEvents()
检(_设.sizeHint().width() <= _设.width(),
   "设置窗口：内容宽度装得下（hint %d ≤ %d）"
   % (_设.sizeHint().width(), _设.width()))
检(_设.sizeHint().height() <= _设.height(),
   "设置窗口：内容高度装得下（hint %d ≤ %d）"
   % (_设.sizeHint().height(), _设.height()))
# 「关于」页的更新历史：只读文本框、最新版本在最前、随版本记录.md 更新
_设.左栏.setCurrentRow(3)
应用.processEvents()
_盒 = getattr(_设, "更新历史框", None)
检(_盒 is not None and _盒.isReadOnly(), "设置关于页有只读的更新历史框")
if _盒 is not None:
    _文 = _盒.toPlainText()
    检(_文.startswith("v" + 核.版本),
       "更新历史框最新一条在最前、是当前版本", _文[:60])
    检("v0.0.1" in _文, "更新历史框含最早版本 v0.0.1")
    检(_盒.height() >= 140, "更新历史框有可见高度（%d）" % _盒.height())
_设.取消()
_设.deleteLater()

import 帮助窗口  # noqa: E402
_关 = 帮助窗口.关于对话框(窗, 核.版本)
_关.show()
应用.processEvents()
检(_关.sizeHint().height() <= _关.height(),
   "关于窗口：内容高度装得下（hint %d ≤ %d）"
   % (_关.sizeHint().height(), _关.height()))
检(_关.height() <= 260, "关于窗口不再在链接下面留一大块空白（%d）"
   % _关.height())
_关.close()
_关.deleteLater()

_查 = 查找对话框.查找对话框(窗, 窗.当前)
_查.show()
应用.processEvents()
检(_查.sizeHint().width() <= _查.width(),
   "查找窗口：内容宽度装得下（hint %d ≤ %d）"
   % (_查.sizeHint().width(), _查.width()))
_查.close()
_查.deleteLater()

# 面板头两个 toolBtn 以前固定 20px，而 QSS 的上下 padding 共 12px、
# 13px 字形本身就要 13px —— sizeHint 是 25px，文字被上下裁掉。
_矮钮 = [b for b in 窗.findChildren(QPushButton)
         if b.objectName() == "toolBtn" and b.height() < b.sizeHint().height()]
检(not _矮钮, "面板头按钮高度装得下文字（%r）"
   % [(b.text(), b.height(), b.sizeHint().height()) for b in _矮钮])

print()
print("--- 最近打开：本次会话里新存的文件当场出现在菜单里 ---")
# 回归（第七轮）：加最近() 以前只改 self.最近，菜单是启动时建的一次性
# 快照 —— 打开/保存三个文件后去看「最近打开」，还是老样子，得重启。
_近 = os.path.join(tempfile.gettempdir(), "最近菜单_临时.xht")
with open(_近, "w", encoding="utf-8") as _f:
    _f.write("核说(1)\n")
窗._建主菜单()
窗.加最近(_近)
应用.processEvents()
_近文 = [a.text() for a in 窗._最近菜单.actions()]
检("最近菜单_临时.xht" in _近文, "加最近后菜单立刻更新", repr(_近文[:5]))

print()
print("--- 控制台 ↑/↓/Tab：唯一的 eventFilter 里还生效 ---")
# 回归（第七轮）：主窗里曾有两个同名 eventFilter，后一个（无边框拖边）
# 悄悄盖掉了前一个（控制台历史/补全），↑ 按下去纹丝不动、Tab 还会
# 把焦点切走。现在合并成一个，这里从按键层面验一遍。
from PySide6.QtCore import Qt as _Qt  # noqa: E402
from PySide6.QtTest import QTest as _QTest  # noqa: E402

窗._记控制台历史("核说(1)")
窗.输入框.setText("草稿")
窗.输入框.setFocus()
_QTest.keyClick(窗.输入框, _Qt.Key_Up)
检(窗.输入框.text() == "核说(1)", "↑ 取到上一条历史")
_QTest.keyClick(窗.输入框, _Qt.Key_Down)
检(窗.输入框.text() == "草稿", "↓ 翻回原来的草稿")
窗.输入框.setText("核ASCI")
_QTest.keyClick(窗.输入框, _Qt.Key_Tab)
检(窗.输入框.text() == "核ASCII", "Tab 补全唯一候选")
# 空行按 Tab：不列四百多个候选，只提示先打字
窗.输入框.clear()
_空候选, _空补 = 窗.补全()
检(_空候选 == [] and not _空补, "空行 Tab 不刷候选")
窗.输入框.clear()

print()
print("--- 换主题：项目树文件图标跟着重画 ---")
# 回归：文件图标是按主题色画的位图。只改缓存不遍历已建项的话，
# 深色切浅色后图标仍是浅灰，留在白底上几乎看不见。
def _首个不透明色(_图):
    for _y in range(_图.height()):
        for _x in range(_图.width()):
            _色 = _图.pixelColor(_x, _y)
            if _色.alpha() > 100:
                return _色.name()
    return None

_原主题 = 窗.主题名
_树项 = None
_根 = 窗.树.topLevelItem(0) if 窗.树.topLevelItemCount() else None
if _根 is not None:
    for _i in range(_根.childCount()):
        _项 = _根.child(_i)
        _路径 = _项.data(0, Qt.UserRole)
        if _路径 and not os.path.isdir(_路径):
            _树项 = _项
            break
窗.换主题("深色")
应用.processEvents()
_深图 = 窗._取文件图标().pixmap(16, 16).toImage()
_深色 = _首个不透明色(_深图)
_根深色 = _首个不透明色(_根.icon(0).pixmap(16, 16).toImage()) if _根 is not None else None
窗.换主题("浅色")
应用.processEvents()
_浅图 = 窗._取文件图标().pixmap(16, 16).toImage()
_浅色 = _首个不透明色(_浅图)
检(_深色 != _浅色, "深/浅主题的文件图标颜色不同", "%r / %r" % (_深色, _浅色))
if _根 is not None:
    _根浅色 = _首个不透明色(_根.icon(0).pixmap(16, 16).toImage())
    检(_根深色 != _根浅色, "文件夹图标也跟着换主题色", "%r / %r" % (_根深色, _根浅色))
if _树项 is not None:
    _树浅色 = _首个不透明色(_树项.icon(0).pixmap(16, 16).toImage())
    检(_树浅色 == _浅色, "已建树项也跟着换成浅色图标", repr(_树浅色))
if _根 is not None:
    _根路径 = _根.data(0, Qt.UserRole)
    检(_根.data(0, Qt.UserRole + 2) == "目录",
       "项目树根节点记住自己是目录")
    # 项目目录被删/改名后 isdir() 变 False；此时换主题不能把根节点的
    # 文件夹图标误刷成文件图标（浅色下会像“图标丢了”）。
    _根.setData(0, Qt.UserRole, _根路径 + "\\__失联目录__")
    窗._刷新项目树图标()
    _失联色 = _首个不透明色(_根.icon(0).pixmap(16, 16).toImage())
    _夹色 = _首个不透明色(窗._取文件夹图标().pixmap(16, 16).toImage())
    检(_失联色 == _夹色, "目录失联时仍保留文件夹图标",
       "%r / %r" % (_失联色, _夹色))
    _根.setData(0, Qt.UserRole, _根路径)
    窗._刷新项目树图标()
窗.换主题(_原主题)

print()
print("--- 标签栏关闭按钮：素材在、按钮真存在 ---")
# 回归：QSS 的 data: URI 在 Qt 里根本画不出图片，关闭按钮几何存在却完全透明；
# 改成 素材/关闭_*.svg 的本地文件后才可见。这里守住素材和样式引用。
for _色系 in ("深", "浅"):
    for _后缀 in ("", "_悬停"):
        _图标 = os.path.join(主题.这里, "素材", "关闭_%s%s.svg" % (_色系, _后缀))
        检(os.path.isfile(_图标), "关闭图标素材存在：%s" % os.path.basename(_图标))
_样式深 = 主题.生成样式(主题.深色, 12, "Consolas")
_样式浅 = 主题.生成样式(主题.浅色, 12, "Consolas")
检("关闭_深.svg" in _样式深 and "关闭_深_悬停.svg" in _样式深,
   "深色样式引用本地关闭图标")
检("关闭_浅.svg" in _样式浅 and "关闭_浅_悬停.svg" in _样式浅,
   "浅色样式引用本地关闭图标")
if 窗.标签栏.count():
    _关钮 = 窗.标签栏.tabButton(0, 窗.标签栏.ButtonPosition.RightSide)
    检(_关钮 is not None and _关钮.width() > 0 and _关钮.height() > 0,
       "标签关闭按钮有实际可点区域", repr(_关钮))

print()
print("--- 编辑器原生占位透明：只留自定义覆盖层 ---")
# 回归：QPlainTextEdit 会自己画 placeholderText；40px 正文下它折成两行大字，
# 和 13px 的自定义占位叠成两套提示。样式只让 #editor 的原生占位透明。
_编辑 = 窗.当前 if getattr(窗, "当前", None) is not None else 编辑器.编辑器(窗)
检(_编辑.objectName() == "editor", "编辑器对象名是 editor")
检("QPlainTextEdit#editor" in _样式深
   and "placeholder-text-color: transparent" in _样式深,
   "深色样式关闭编辑器原生占位")
检("QPlainTextEdit#editor" in _样式浅
   and "placeholder-text-color: transparent" in _样式浅,
   "浅色样式关闭编辑器原生占位")

print()
print("--- 项目树不跟随目录联接 ---")
# 回归：Windows 的 junction 在 os.scandir 里仍像普通目录，项目树如果
# 只看 is_dir()，点开就会展开到项目外；指向项目自己的联接还会无限嵌套。
import subprocess  # noqa: E402
import shutil  # noqa: E402

_链接根 = 临时目录(prefix="树链接_")
_链接目标 = os.path.join(_链接根, "目标")
_链接项目 = os.path.join(_链接根, "项目")
os.makedirs(_链接目标, exist_ok=True)
os.makedirs(_链接项目, exist_ok=True)
with open(os.path.join(_链接目标, "外部.xht"), "w", encoding="utf-8") as _f:
    _f.write("核说(1)\n")
with open(os.path.join(_链接项目, "真文件.xht"), "w", encoding="utf-8") as _f:
    _f.write("核说(1)\n")
_链接 = os.path.join(_链接项目, "链接")
if sys.platform == "win32":
    _r = subprocess.run(
        ["cmd", "/c", "mklink", "/J", _链接, _链接目标],
        capture_output=True, text=True)
    _建成 = _r.returncode == 0
else:
    try:
        os.symlink(_链接目标, _链接, target_is_directory=True)
        _建成 = True
    except OSError:
        _建成 = False
if _建成:
    _链接窗 = 核工坊Qt.主窗()
    try:
        _链接窗.装载项目树(_链接项目, 记住=False)
        _顶 = _链接窗.树.topLevelItem(0)
        _名们 = [_顶.child(i).text(0) for i in range(_顶.childCount())] if _顶 else []
        检("链接" not in _名们, "项目树不显示目录联接", repr(_名们))
        检("真文件.xht" in _名们, "真实文件仍显示", repr(_名们))
    finally:
        _链接窗.close()
        彻底销毁(_链接窗)
    try:
        os.rmdir(_链接)
    except OSError:
        pass
else:
    print("  -- 当前系统建不了目录联接，跳过")
shutil.rmtree(_链接根, ignore_errors=True)

sys.exit(验.结束())
