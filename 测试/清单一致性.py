# -*- coding: utf-8 -*-
"""测试/清单一致性.py：清单漏文件会在**打包之前**就报出来。

两个防呆（对应两条维护性建议）

**① 手写清单会漏 → 加自动检查**
    以前 `打包Zip.py` / `归档版本.py` / `打包启动器.py` 各写一份清单，
    加模块就会漏。实测漏了 `静态检查.py`（`核工坊Qt.py` 现在 import 它），
    启动器在 pythonw（无控制台）里静默退出。
    现在三处都从 `测试/文件清单.py` 派生，这个测试**双向**检查：
      · 清单里的文件磁盘上必须存在（写错名字 / 删了文件）
      · 磁盘上的模块必须在清单里（加了模块忘了登记）

**② 「退出码 0」不等于「成功」→ 验证真的做到了**
    启动器那次是退出码 0 但界面没起来。所以这里不只看返回码：
    每个模块**真的 import 一遍**，确认它能加载（缺依赖会在这一步炸）。

用法：python 测试/清单一致性.py
"""
import io
import os
import sys

这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
sys.path.insert(0, 根目录)
sys.path.insert(0, 这里)

import 文件清单 as 清  # noqa: E402

问题 = []


def 检(条件, 说明, 详情=""):
    if 条件:
        print("  ok   %s" % 说明)
    else:
        问题.append(说明)
        print("  !!   %s%s" % (说明, ("  " + 详情) if 详情 else ""))


print("--- 一、清单里的文件磁盘上都在吗 ---")
缺 = []
for 名 in 清.全部py() + 清.文档:
    if not os.path.isfile(os.path.join(根目录, 名)):
        缺.append(名)
检(not 缺, "清单里 %d 个文件都在磁盘上" % len(清.全部py() + 清.文档),
   "缺：%s" % "、".join(缺))

print("--- 二、磁盘上的模块都登记了吗 ---")
# 根目录的 .py（不含测试/ 目录）
磁盘上 = sorted(f for f in os.listdir(根目录)
                if f.endswith(".py") and os.path.isfile(
                    os.path.join(根目录, f)))
清单里 = set(清.全部py())
漏登 = [f for f in 磁盘上 if f not in 清单里]
检(not 漏登, "根目录 %d 个 .py 全都登记了" % len(磁盘上),
   "没登记：%s（加进 测试/文件清单.py）" % "、".join(漏登))

print("--- 二点五、非 .py 的必需文件也登记了吗 ---")
# **只扫「打包/运行真的需要」的扩展名**，不扫 .md（文档太多，
# 而且清单里有专门的 文档 组管着）。
#
# 这条是补上一个漏检：`核工坊Qt.manifest` 加进来时没登记，
# 原来的「磁盘上的模块都登记了吗」只扫 .py，抓不到。
必需扩展 = (".manifest", ".cmd", ".ico", ".ico.bak")
根目录非py = sorted(
    f for f in os.listdir(根目录)
    if os.path.isfile(os.path.join(根目录, f))
    and any(f.endswith(尾) for 尾 in 必需扩展))
清单全 = set(清.源码包清单()) | set(清.归档清单()) | set(清.文档)
漏登非py = [f for f in 根目录非py if f not in 清单全]
检(not 漏登非py,
   "根目录 %d 个非 .py 必需文件都登记了" % len(根目录非py),
   "没登记：%s（加进 测试/文件清单.py 的 打包资源 组）"
   % "、".join(漏登非py))

print("--- 三、每个模块真的能 import（不只看文件存在）---")
# 这一条防的是「退出码 0 但实际没成功」：
# 文件在不代表能加载 —— 缺依赖、语法错、循环 import 都会在这一步炸。
加载失败 = []
for 名 in 清.核心代码:
    模块名 = 名[:-3]
    if 模块名.startswith("_"):
        continue        # _启动Qt.py 是启动脚本，不是模块
    try:
        __import__(模块名)
    except Exception as e:  # noqa: BLE001
        加载失败.append("%s → %s: %s" % (名, type(e).__name__, str(e)[:60]))
检(not 加载失败, "核心模块 %d 个全部能 import" % len(清.核心代码),
   "\n       ".join(加载失败))

print("--- 四、三处派生一致 ---")
import importlib.util  # noqa: E402


def 读(路径, 变量):
    spec = importlib.util.spec_from_file_location(
        "chk_" + os.path.basename(路径) + 变量, 路径)
    m = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = m
    spec.loader.exec_module(m)
    v = getattr(m, 变量, None)
    return list(v() if callable(v) else (v or ()))


zip清单 = 读(os.path.join(这里, "打包Zip.py"), "文件清单")
归代码 = 读(os.path.join(这里, "归档版本.py"), "代码文件")
归文档 = 读(os.path.join(这里, "归档版本.py"), "文档文件")
启清单 = 读(os.path.join(这里, "打包启动器.py"), "_zip清单里的py")

# zip = 核心 + 启动器模板 + 打包资源 + 文档
期望zip = set(清.核心代码 + 清.启动器模板 + 清.打包资源 + 清.文档)
检(set(zip清单) == 期望zip,
   "打包Zip = 核心 + 启动器模板 + 打包资源 + 文档（%d 项）" % len(zip清单),
   "多：%s 少：%s" % (sorted(set(zip清单) - 期望zip),
                    sorted(期望zip - set(zip清单))))
# 归档的 代码文件 = 核心 + tkinter 旧版
期望归代码 = set(清.归档代码())
检(set(归代码) == 期望归代码,
   "归档.代码文件 = 核心 + tkinter 旧版（%d 项）" % len(归代码),
   "多：%s 少：%s" % (sorted(set(归代码) - 期望归代码),
                    sorted(期望归代码 - set(归代码))))
检(set(归文档) == set(清.文档 + 清.启动器模板 + 清.打包资源),
   "归档.文档文件 = 文档 + 启动器模板 + 打包资源（%d 项）" % len(归文档),
   "多：%s 少：%s" % (sorted(set(归文档) - set(清.文档 + 清.启动器模板)),
                    sorted(set(清.文档 + 清.启动器模板 + 清.打包资源) - set(归文档))))
检(set(启清单) == set(清.核心代码),
   "启动器验证清单 = 核心代码（%d 项）" % len(启清单))
# 打包资源必须同时进源码包和归档（否则源码包打不了包、归档不完整）
_缺打包资源 = [f for f in 清.打包资源
              if f not in set(zip清单) or f not in set(归文档) | set(归代码)]
检(not _缺打包资源, "打包资源在源码包和归档里都有",
   "缺：%s" % _缺打包资源)

print("--- 五、归档比 zip 多的必须是 tkinter 旧版 ---")
# 归档 = 归档代码 + 文档；zip = 核心 + 启动器模板 + 文档
# 两者相减应该正好是 tkinter 旧版（归档留历史，源码包不装）
归档全 = set(归代码) | set(归文档)
zip全 = set(zip清单)
多出 = 归档全 - zip全
检(多出 == set(清.tkinter旧版),
   "归档比 zip 多的 %d 个都是 tkinter 旧版" % len(多出),
   "多出：%s" % sorted(多出))
# 反过来也要对：zip 里的启动器模板归档也得有（不然归档的快照不完整）
缺模板 = set(清.启动器模板) - 归档全
检(not 缺模板, "启动器模板在归档里也有（快照要完整）",
   "归档缺：%s" % sorted(缺模板))

print()
if 问题:
    print("清单一致性：%d 处问题" % len(问题))
    for 一 in 问题:
        print("   -", 一)
    sys.exit(1)
print("清单一致性全部正常")
