# -*- coding: utf-8 -*-
"""结构化诊断与稳定错误码：目录、组装、异常映射、静态/记录转换、CLI --json。"""

import json
import os
import subprocess
import sys

这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
for _路 in (根目录, 这里):
    if _路 not in sys.path:
        sys.path.insert(0, _路)

from 测试工具 import 检查器, 临时目录, 清理目录  # noqa: E402

import 诊断代码  # noqa: E402
import 错误记录  # noqa: E402
import 核诊断  # noqa: E402
from io import StringIO  # noqa: E402

验 = 检查器("诊断代码")


def 检(条件, 说明, 详情=""):
    return 验.检(条件, 说明, 详情)


# ---- 一、错误码目录与组装 ----
for 码, 元 in 诊断代码.代码表.items():
    检(码.startswith("HL-") and 码.count("-") == 2 and 码 == 码.upper(),
       "错误码格式稳定：%s" % 码)
    检(all(键 in 元 and 元[键] for 键 in ("名称", "类别", "说明")),
       "错误码目录字段完整：%s" % 码)
检(len(诊断代码.代码表) >= 20, "错误码目录覆盖主要类别")
检(诊断代码.代码_未知 in 诊断代码.代码表 and 诊断代码.代码_语法 in 诊断代码.代码表,
   "公共错误码常量都已登记")

d = 诊断代码.组装诊断("HL-UNKNOWN", "出错了", "fatal", "a.xht", -1, "x", "提示", "单元",
                     详情={"k": 1})
检(list(d) == ["代码", "级别", "消息", "文件", "行", "列", "提示", "来源", "详情"],
   "诊断字段顺序固定")
检(d["代码"] == "HL-GEN-001" and d["级别"] == "错误" and d["行"] == 0 and d["列"] == 0,
   "未知代码回退且层级非法归零", d)
检(诊断代码.规范级别("warning") == "警告" and 诊断代码.规范级别("info") == "提示"
  and 诊断代码.规范级别(None) == "提示", "级别归一")
检(诊断代码.组装诊断("HL-GEN-001", "x", 详情="坏")["详情"] == {}, "非映射详情回退为空")

# ---- 二、异常映射 ----
映射 = [(ValueError("x"), "HL-RUN-005"), (TypeError("x"), "HL-RUN-003"),
       (NameError("x"), "HL-RUN-002"), (KeyError("x"), "HL-RUN-006"),
       (IndexError("x"), "HL-RUN-006"), (ZeroDivisionError("x"), "HL-RUN-007"),
       (RecursionError("x"), "HL-RUN-008"), (ImportError("x"), "HL-RUN-004"),
       (OSError("x"), "HL-IO-001"), (UnicodeDecodeError("utf-8", b"", 0, 1, "坏"),
                                   "HL-IO-002"), (RuntimeError("x"), "HL-GEN-001"),
       (None, "HL-GEN-001")]
for 异常, 期望 in 映射:
    检(诊断代码.错误码(异常) == 期望, "异常映射正确：%s" % 期望, 诊断代码.错误码(异常))
检(诊断代码.错误码(42) == "HL-GEN-001", "非异常对象映射为未分类")

语法 = 诊断代码.从语法异常(SyntaxError("坏的", ("f.xht", 7, 3, "x")), "f.xht", 提示="改改")
检(语法["代码"] == "HL-SYN-001" and 语法["行"] == 7 and 语法["列"] == 3
  and 语法["文件"] == "f.xht" and 语法["提示"] == "改改", "普通 SyntaxError 转诊断", 语法)
缩进 = 诊断代码.从语法异常(IndentationError("缩进", ("f.xht", 2, 1, "  x")), "f.xht")
检(缩进["代码"] == "HL-SYN-005" and 缩进["行"] == 2, "缩进错误单独错误码")
诊断对象 = type("语法错误", (SyntaxError,), {})("第 3 行第 5 列：括号没闭合")
诊断对象.消息 = "第 3 行第 5 列：括号没闭合"
诊断对象.行 = 3
核语法 = 诊断代码.从语法异常(诊断对象, "f.xht")
检(核语法["代码"] == "HL-SYN-003" and 核语法["行"] == 3 and 核语法["列"] == 5,
   "核语言自定义语法错误转诊断", 核语法)


def _抛错():
    raise ValueError("坏值")


try:
    _抛错()
except ValueError as e:
    运行 = 诊断代码.从运行异常(e, __file__, 提示="检查参数")
    检(运行["代码"] == "HL-RUN-005" and 运行["行"] > 0 and 运行["提示"] == "检查参数",
       "运行异常带当前文件行号", 运行)
    其他 = 诊断代码.从运行异常(e, "别的文件.xht")
    检(其他["行"] > 0, "找不到当前文件帧时退回栈顶行号", 其他)
检(诊断代码.从运行异常(None)["代码"] == "HL-GEN-001", "None 运行异常不崩")


class _假问题:
    行 = 4
    列 = 2
    种类 = "未定义"
    文字 = "名字没有定义"
    级别 = "错误"


静态 = 诊断代码.从静态问题(_假问题(), "a.xht")
检(静态["代码"] == "HL-SEM-001" and 静态["行"] == 4 and 静态["列"] == 2
  and 静态["详情"].get("种类") == "未定义", "静态未定义问题转诊断", 静态)
静态2 = 诊断代码.从静态问题({"种类": "其它", "文字": "提示", "级别": "提示"})
检(静态2["代码"] == "HL-SEM-002" and 静态2["级别"] == "提示", "静态提示转诊断")
静态3 = 诊断代码.从静态问题({"种类": "其它", "文字": "错", "级别": "错误"})
检(静态3["代码"] == "HL-SEM-003", "静态其它错误转诊断")

旧配置 = os.environ.get("核工坊_配置目录")
诊断配置 = 临时目录(prefix="核工坊诊断_")
os.environ["核工坊_配置目录"] = 诊断配置
try:
    记录 = 错误记录.记录("诊断测试", ValueError("坏值"))
    检(记录 and 记录.get("错误码") == "HL-RUN-005", "错误记录自动附稳定错误码", 记录)
    检("[HL-RUN-005]" in 错误记录.格式化(记录), "错误记录格式化显示错误码")
    无码 = 错误记录.记录("无异常", None, 说明="手工")
    检(无码 and 无码.get("错误码") == "", "无异常记录可不带错误码")
finally:
    清理目录(诊断配置)
    if 旧配置 is None:
        os.environ.pop("核工坊_配置目录", None)
    else:
        os.environ["核工坊_配置目录"] = 旧配置
旧记录 = 诊断代码.从记录条目({
    "时间": "t", "来源": "旧", "异常类型": "ValueError", "消息": "旧错",
    "位置": r"C:\x目录\a.py:12:fn", "详情": "d",
})
检(旧记录["代码"] == "HL-RUN-005" and 旧记录["行"] == 12
  and 旧记录["文件"].endswith("a.py"), "旧记录按异常类型推导错误码并解析 Windows 路径", 旧记录)
旧记录2 = 诊断代码.从记录条目({"位置": "onlypos", "异常类型": "SyntaxError"})
检(旧记录2["代码"] == "HL-SYN-001" and 旧记录2["行"] == 0, "旧记录无行号与语法错误兼容")

文本 = 诊断代码.转文本(诊断代码.组装诊断("HL-SYN-001", "错", "错误", "a.xht", 3, 4, "改"))
检("[HL-SYN-001]" in 文本 and "a.xht:3:4" in 文本 and "改" in 文本, "诊断转可读文本", 文本)
检(诊断代码.转文本({}).startswith("[HL-GEN-001]"), "空诊断转文本不崩")
JSON = json.loads(诊断代码.序列化([d]))
检(JSON["schema"] == 1 and JSON["诊断"][0]["代码"] == "HL-GEN-001", "序列化 JSON 结构")
汇总 = 诊断代码.汇总([d, 静态, 静态2])
检(汇总["总数"] == 3 and 汇总["按级别"]["错误"] == 2 and 汇总["按级别"]["提示"] == 1
  and 汇总["按代码"].get("HL-GEN-001") == 1, "诊断汇总", 汇总)

# ---- 三、已有诊断展示带错误码 ----
缓冲 = StringIO()
核诊断.显示语法错误("核说(1)\n", "print(1)\n", SyntaxError("测试用错误"), "测试.xht", 缓冲)
检("错误码：HL-SYN-001" in 缓冲.getvalue(), "显示语法错误输出错误码", 缓冲.getvalue())
try:
    _抛错()
except ValueError as e:
    缓冲2 = StringIO()
    核诊断.显示运行错误(e, "x = 1\n", __file__, 缓冲2)
    检("错误码：HL-RUN-005" in 缓冲2.getvalue(), "显示运行错误输出错误码", 缓冲2.getvalue())
    诊断 = 核诊断.语法诊断("核说(1)\n", "print(1)\n", SyntaxError("坏", ("t.xht", 1, 2, "x")), "t.xht")
    检(诊断["代码"] == "HL-SYN-001" and 诊断["行"] == 1, "核诊断.语法诊断接口")
    诊断2 = 核诊断.运行诊断(e, "x = 1\n", __file__)
    检(诊断2["代码"] == "HL-RUN-005" and 诊断2["行"] > 0, "核诊断.运行诊断接口", 诊断2)

# ---- 四、命令行 --json ----
临时 = 临时目录("核诊断代码_")
try:
    好文件 = os.path.join(临时, "好.xht")
    with open(好文件, "w", encoding="utf-8", newline="\n") as f:
        f.write("核说(1)\n")
    环境 = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1",
              核工坊_配置目录=os.path.join(临时, "配置"))
    p = subprocess.run([sys.executable, os.path.join(根目录, "核.py"), "检查", 好文件, "--json"],
                       capture_output=True, text=True, encoding="utf-8", env=环境, timeout=60)
    数据 = json.loads(p.stdout)
    检(p.returncode == 0 and 数据 == {"schema": 1, "诊断": []}, "核 检查 --json 通过输出空诊断", p.stdout)

    坏文件 = os.path.join(临时, "坏.xht")
    with open(坏文件, "w", encoding="utf-8", newline="\n") as f:
        f.write("核说(1\n")
    p = subprocess.run([sys.executable, os.path.join(根目录, "核.py"), "检查", 坏文件, "--json"],
                       capture_output=True, text=True, encoding="utf-8", env=环境, timeout=60)
    数据 = json.loads(p.stdout)
    检(p.returncode == 1 and len(数据["诊断"]) >= 1
      and 数据["诊断"][0]["代码"].startswith("HL-SYN-"), "核 检查 --json 语法错误输出诊断", p.stdout)
    检(数据["诊断"][0]["文件"] == 坏文件 and 数据["诊断"][0]["行"] >= 1,
       "检查诊断带文件与行号", 数据["诊断"][0])

    不存在 = os.path.join(临时, "没有.xht")
    p = subprocess.run([sys.executable, os.path.join(根目录, "核.py"), "检查", 不存在, "--json"],
                       capture_output=True, text=True, encoding="utf-8", env=环境, timeout=60)
    数据 = json.loads(p.stdout)
    检(p.returncode == 2 and 数据["诊断"][0]["代码"] == "HL-IO-004", "检查不存在文件输出 IO 诊断", p.stdout)

    静态坏 = os.path.join(临时, "静态坏.xht")
    with open(静态坏, "w", encoding="utf-8", newline="\n") as f:
        f.write("核说(根本没定义过的名字)\n")
    p = subprocess.run([sys.executable, os.path.join(根目录, "核.py"), "查错", 静态坏, "--json"],
                       capture_output=True, text=True, encoding="utf-8", env=环境, timeout=60)
    数据 = json.loads(p.stdout)
    检(p.returncode == 1 and any(x["代码"] == "HL-SEM-001" for x in 数据["诊断"]),
       "核查错 --json 输出未定义诊断", p.stdout)

    p = subprocess.run([sys.executable, os.path.join(根目录, "核.py"), "查错", 不存在, "--json"],
                       capture_output=True, text=True, encoding="utf-8", env=环境, timeout=60)
    数据 = json.loads(p.stdout)
    检(p.returncode == 2 and 数据["诊断"][0]["代码"] == "HL-IO-001",
       "核查错不存在文件输出诊断", p.stdout)

    p = subprocess.run([sys.executable, os.path.join(根目录, "核.py"), "检查", 好文件, "--未知"],
                       capture_output=True, text=True, encoding="utf-8", env=环境, timeout=60)
    检(p.returncode == 2 and "不认识的选项" in p.stderr, "检查未知选项被拦", p.stderr)
finally:
    清理目录(临时)

raise SystemExit(验.结束())