# -*- coding: utf-8 -*-
"""后台任务：完成/失败/取消都只回调一次，且不留下永久信号。

以前每个任务都新建一个 `任务信号(self)`，任务完成后不删除；
版本面板反复刷新时，信号对象会一直挂在后台池上。现在一个池只持有一个
信号，任务号关联回调，完成/失败/取消后回调表必须清空。

用法：python 测试/查后台任务.py
"""

import os
import sys
import threading
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import 后台任务  # noqa: E402

应用 = QApplication.instance() or QApplication(sys.argv)
问题 = []


def 检(说明, 条件, 详情=""):
    if 条件:
        print("  OK  %s" % 说明)
    else:
        问题.append((说明, 详情))
        print("  !! %s" % 说明)
        if 详情:
            print("       %s" % 详情)


print("== 一、完成回调只来一次，回调表清空 ==")
池 = 后台任务.后台池()
结果 = []
池.跑(lambda: 6 * 7, lambda 值: 结果.append(值))
截止 = time.time() + 3.0
while not 结果 and time.time() < 截止:
    应用.processEvents()
    time.sleep(0.01)
检("结果正确", 结果 == [42], repr(结果))
检("完成后没有残留完成回调", not 池._完成回调, repr(池._完成回调))
检("完成后没有残留失败回调", not 池._失败回调, repr(池._失败回调))

print("== 二、异常转成失败，不吞掉 ==")
失败 = []
池.跑(lambda: (_ for _ in ()).throw(ValueError("模拟失败")),
      lambda 值: 结果.append(("不该成功", 值)),
      lambda 说明: 失败.append(说明))
截止 = time.time() + 3.0
while not 失败 and time.time() < 截止:
    应用.processEvents()
    time.sleep(0.01)
检("失败回调回来了", bool(失败), repr(失败))
检("失败说明包含异常文本", 失败 and "模拟失败" in 失败[0], repr(失败))
检("失败后没有残留回调", not 池._完成回调 and not 池._失败回调)

print("== 三、取消的任务不执行回调，也不留下回调 ==")
取消 = threading.Event()
取消.set()
取消结果 = []
池.跑(lambda: 取消结果.append("函数不该跑") or 1,
      lambda 值: 取消结果.append(("完成", 值)),
      lambda 说明: 取消结果.append(("失败", 说明)),
      取消)
截止 = time.time() + 3.0
while 池._完成回调 and time.time() < 截止:
    应用.processEvents()
    time.sleep(0.01)
检("取消后业务函数没有执行", not 取消结果, repr(取消结果))
检("取消后回调表清空", not 池._完成回调 and not 池._失败回调)

print("== 三之二、运行中被取消并抛异常的任务不报失败 ==")
中途取消 = threading.Event()
中途结果 = []
def 中途停():
    中途取消.set()
    raise RuntimeError("模拟扫描中断")
池.跑(中途停,
      lambda 值: 中途结果.append(("完成", 值)),
      lambda 说明: 中途结果.append(("失败", 说明)),
      中途取消.is_set)
截止 = time.time() + 3.0
while (not 中途取消.is_set() or 池._完成回调) and time.time() < 截止:
    应用.processEvents()
    time.sleep(0.01)
for _ in range(20):
    应用.processEvents()
    time.sleep(0.01)
检("运行中取消抛出的异常不走失败回调", not 中途结果, repr(中途结果))
检("运行中取消后回调表同样清空", not 池._完成回调 and not 池._失败回调)

print("== 三之三、运行中被取消且正常返回的任务不报完成 ==")
返回取消 = threading.Event()
返回结果 = []
def 正常返回但已取消():
    返回取消.set()
    return "不该送回"
池.跑(正常返回但已取消,
      lambda 值: 返回结果.append(("完成", 值)),
      lambda 说明: 返回结果.append(("失败", 说明)),
      返回取消.is_set)
截止 = time.time() + 3.0
while (not 返回取消.is_set() or 池._完成回调) and time.time() < 截止:
    应用.processEvents()
    time.sleep(0.01)
for _ in range(20):
    应用.processEvents()
    time.sleep(0.01)
检("运行中取消后的正常结果不走完成回调", not 返回结果, repr(返回结果))
检("正常返回被取消后回调表也清空", not 池._完成回调 and not 池._失败回调)

print("== 四、一个池只有一个信号，不随任务增长 ==")
信号们 = 池.findChildren(后台任务.任务信号)
检("池里只有一个任务信号", len(信号们) == 1, "实际 %d 个" % len(信号们))

print("== 五、池的等()能等到队列收尾 ==")
完成 = []
池.跑(lambda: 完成.append("ok") or 1, lambda 值: None)
检("等()返回 True", 池.等(3000) is True)
检("排队任务确实执行了", 完成 == ["ok"], repr(完成))

print("== 五之二、最大线程=2 允许新任务不等旧任务 ==")
池2 = 后台任务.后台池(最大线程=2)
闸 = threading.Barrier(2)
并行结果 = []


def 同时跑():
    闸.wait(timeout=3)
    return "并行"


池2.跑(同时跑, lambda 值: 并行结果.append(值))
池2.跑(同时跑, lambda 值: 并行结果.append(值))
截止 = time.time() + 4.0
while len(并行结果) < 2 and time.time() < 截止:
    应用.processEvents()
    time.sleep(0.01)
检("两任务能同时开跑，不被单线程队列卡住", len(并行结果) == 2,
   repr(并行结果))
池2.等(3000)
池2.deleteLater()
应用.processEvents()

print("== 六、版本查询器停()后不再补跑排队查询 ==")
import 版本查询  # noqa: E402

查 = 版本查询.版本查询器()
补跑 = []
查._池.start = lambda task: 补跑.append(task)
查._飞行中 = True
查._待查 = "乙"

def 停掉查询(*_参数):
    查.停()

查.好了.connect(停掉查询, Qt.DirectConnection)
查._完成("甲", {})
for _ in range(5):
    应用.processEvents()
检("停后不再把排队的查询丢进线程池", not 补跑, "补跑 %d 个" % len(补跑))
检("停后飞行标志复位", not 查._飞行中, repr(查._飞行中))
检("停后待查清空", 查._待查 is None, repr(查._待查))
查.deleteLater()
应用.processEvents()

池.deleteLater()
应用.processEvents()
if 问题:
    print("\n后台任务：%d 处问题" % len(问题))
    for 项 in 问题:
        print("  - %s %s" % 项)
    sys.exit(1)
print("\n后台任务全部正常")
