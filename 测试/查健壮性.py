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
目录 = tempfile.mkdtemp(prefix="核健壮性_")
os.environ["核工坊_配置目录"] = 目录
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QEvent, Qt  # noqa: E402
from PySide6.QtGui import QTextFormat  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

应用 = QApplication.instance() or QApplication([])
import 核  # noqa: E402
import 编辑器  # noqa: E402
import 核工坊Qt  # noqa: E402
import 查找对话框  # noqa: E402
import 版本控制窗口  # noqa: E402

窗 = 核工坊Qt.主窗()
坏 = []


def 检(条件, 说明, 详情=""):
    print(("  ok   " if 条件 else "  !!   ") + 说明)
    if not 条件:
        坏.append(说明)
        if 详情:
            print("       " + 详情)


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
候选名 = [os.path.basename(项[1]) for 项 in 快.全部文件]
检("A.XHT" in 候选名, "快速打开也列出大写后缀文件（实际 %r）" % (候选名,))
快.close()

# 项目目录不存在 / 为空时，快速打开不能连对话框都建不出来。
旧项目 = 窗.项目目录
try:
    窗.项目目录 = os.path.join(目录, "这个项目不存在")
    快坏 = 快速打开.快速打开(窗)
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

print("== 九、项目目录不存在时，项目树要说明「读不了」而不是空白 ==")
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

print()
print("健壮性：%d 处问题" % len(坏))
sys.exit(1 if 坏 else 0)
