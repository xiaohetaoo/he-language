# -*- coding: utf-8 -*-
"""保存时的行尾保真：CRLF 文件不能被悄悄改成 LF。

编辑器内部一律 LF（QPlainTextEdit 只认 \n），但写回磁盘必须按
文件原本的行尾。以前固定 newline="\n"：在 Windows 上打开 CRLF 的
.xht，改一个字保存，整个文件行尾全变 —— git diff 显示「每行都改了」。
本仓库 .gitattributes 明确容忍 CRLF（cr-at-eol），这种改写是实打实的噪声。

用法：python 测试/查行尾.py
"""
import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
目录 = tempfile.mkdtemp(prefix="核行尾_")
os.environ["核工坊_配置目录"] = 目录
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtWidgets import QApplication

应用 = QApplication.instance() or QApplication([])
import 核工坊Qt

窗 = 核工坊Qt.主窗()
坏 = []


def 检(条件, 说明):
    print(("  ok   " if 条件 else "  !!   ") + 说明)
    if not 条件:
        坏.append(说明)


def 字节(路径):
    with open(路径, "rb") as f:
        return f.read()


print("== 一、CRLF 文件改一个字再保存，行尾不许变 ==")
p = os.path.join(目录, "甲.xht")
with open(p, "wb") as f:
    f.write('核说("甲")\r\n核说("乙")\r\n'.encode("utf-8"))
前 = 字节(p)
编 = 窗.打开(p)
检(getattr(编, "行尾", None) == "\r\n", "打开时认出 CRLF")
编.置文本('核说("甲甲")\n核说("乙")\n')
编.已改 = True
检(窗.保存(编, 弹窗=False), "保存成功")
后 = 字节(p)
检(后 == '核说("甲甲")\r\n核说("乙")\r\n'.encode("utf-8"),
   "写回去仍是 CRLF（实际 %r）" % 后)
检(b"\r\r\n" not in 后, "没有变成 CRCRLF")

print("== 二、LF 文件保持 LF ==")
q = os.path.join(目录, "乙.xht")
with open(q, "wb") as f:
    f.write('核说("丙")\n核说("丁")\n'.encode("utf-8"))
编2 = 窗.打开(q)
检(getattr(编2, "行尾", None) == "\n", "打开时认出 LF")
编2.置文本('核说("丙丙")\n核说("丁")\n')
编2.已改 = True
窗.保存(编2, 弹窗=False)
检(字节(q) == '核说("丙丙")\n核说("丁")\n'.encode("utf-8"), "写回去仍是 LF")

print("== 三、状态栏把行尾说出来 ==")
窗._显示文档(编)
窗.更新状态栏()
检("CRLF" in 窗.状态右.text(), "CRLF 文档状态栏显示 CRLF（实际 %r）" % 窗.状态右.text())
窗._显示文档(编2)
窗.更新状态栏()
检("LF" in 窗.状态右.text() and "CRLF" not in 窗.状态右.text(),
   "LF 文档状态栏显示 LF（实际 %r）" % 窗.状态右.text())

print("== 四、外部改成 CRLF 后重新加载，行尾跟着更新 ==")
# 先让当前文档处于已改状态：窗口标题带 ●；重新加载把已改清掉后
# 标题里的 ● 也必须跟着消失（以前只有 已改=True 才刷标题）。
编2.置文本('核说("未保存的改动")\n', 标记已改=True)
检("●" in 窗.windowTitle(), "已改文档窗口标题带 ●（实际 %r）" % 窗.windowTitle())
with open(q, "wb") as f:
    f.write('核说("戊")\r\n'.encode("utf-8"))
窗._重新加载(编2, q)
检(getattr(编2, "行尾", None) == "\r\n", "重新加载后认出新行尾")
检("●" not in 窗.windowTitle(),
   "重新加载后窗口标题的 ● 已消失（实际 %r）" % 窗.windowTitle())

print("== 五、GBK + CRLF 一起保住 ==")
r = os.path.join(目录, "丙.xht")
with open(r, "wb") as f:
    f.write('核说("中文")\r\n'.encode("gbk"))
编3 = 窗.打开(r)
检(编3.编码.lower().startswith("gbk") and 编3.行尾 == "\r\n", "认出 GBK + CRLF")
编3.置文本('核说("中文文")\n')
编3.已改 = True
窗.保存(编3, 弹窗=False)
检(字节(r) == '核说("中文文")\r\n'.encode("gbk"), "GBK 与 CRLF 都没变")

print("== 六、原编码存不下新字符：改 UTF-8，并且要在状态栏说出来 ==")
s = os.path.join(目录, "丁.xht")
with open(s, "wb") as f:
    f.write('核说("中文")\n'.encode("gbk"))
编4 = 窗.打开(s)
检(编4.编码.lower().startswith("gbk"), "开头认出 GBK")
编4.置文本('核说("中文🎉")\n')   # emoji 在 GBK 里没有对应字节
编4.已改 = True
检(窗.保存(编4, 弹窗=False), "存不下时改 UTF-8 也保存成功")
检(编4.编码 == "utf-8", "编辑器记下了新编码（实际 %r）" % 编4.编码)
with open(s, "rb") as f:
    新字节 = f.read()
检("🎉".encode("utf-8") in 新字节, "文件真的按 UTF-8 写下了 emoji")
提示 = 窗.状态左.全文() if hasattr(窗.状态左, "全文") else 窗.状态左.text()
检("UTF-8" in 提示 and "GBK" in 提示.upper(), "状态栏说明了编码变化（实际 %r）" % 提示)

print("== 七、UTF-16 两种字节序都要原样写回 ==")
# 「Unicode big endian」是记事本给的选择之一。以前读的时候返回裸 "utf-16"，
# 保存时 open(encoding="utf-16") 永远写 LE + LE BOM —— 一个 BE 文件存一次
# 字节序就被翻转，别的工具再读就是乱码。
for 名, 编码, BOM in (
    ("le.xht", "utf-16-le", b"\xff\xfe"),
    ("be.xht", "utf-16-be", b"\xfe\xff"),
):
    路 = os.path.join(目录, 名)
    with open(路, "wb") as f:
        f.write(BOM + '核说("甲")\n'.encode(编码))
    编5 = 窗.打开(路)
    检(编5.编码 == 编码, "认出 %s（实际 %r）" % (编码, 编5.编码))
    编5.置文本('核说("乙")\n')
    编5.已改 = True
    检(窗.保存(编5, 弹窗=False), "保存 %s 成功" % 编码)
    with open(路, "rb") as f:
        新 = f.read()
    检(新.startswith(BOM), "%s 的 BOM 没变（实际 %r）" % (编码, 新[:4]))
    检("乙" in 新[len(BOM):].decode(编码), "%s 内容按原字节序写回" % 编码)

print("== 八、写源码文件的编码回退（GBK 装不下 emoji）==")
import 核  # noqa: E402

p8 = os.path.join(目录, "回退.xht")
ok, 实, 换, 错 = 核.写源码文件(p8, '核说("🎉")\n', 编码="gbk")
检(ok, "回退写盘成功（错误=%r）" % 错)
检(实 == "utf-8" and 换 == "gbk", "实际编码 utf-8、并报告换掉了 gbk（实际 %r/%r）" % (实, 换))
with open(p8, "rb") as f:
    检("🎉".encode("utf-8") in f.read(), "emoji 真的写下去了")

# 目标被外部换成文件夹时，要给人话，而不是 IsADirectoryError/PermissionError
p8目录 = os.path.join(目录, "目标是文件夹")
os.makedirs(p8目录, exist_ok=True)
ok, 实, 换, 错 = 核.写源码文件(p8目录, "核说(1)\n")
检(not ok and "文件夹" in 错, "目标是文件夹时给中文提示（实际 %r）" % (错,))
检(not os.path.exists(p8目录 + ".核工坊.tmp"), "失败后不留临时文件")

print()
print("-- 转译产物恒为 LF（不把 \\r 带进译文）--")
_源 = "核若 核对:\r\n    核说(1)\r\n核否则:\r\n    核略过\r\n"
_译 = 核.转译(_源)
检("\r" not in _译, "译文里没有 CR（%r）" % _译[:40])
检(len(_译.splitlines()) == len(_源.splitlines()), "行数不变")
compile(_译, "<测>", "exec")

print()
print("行尾保真：%d 处问题" % len(坏))
sys.exit(1 if 坏 else 0)
