# -*- coding: utf-8 -*-
"""代码质量门禁：规模、复杂度棘轮、宽异常白名单、pyflakes、mypy、CI 接线。

用法：
    python 测试/质量门禁.py            # 校验，任一红线不通过返回 1
    python 测试/质量门禁.py --生成基线  # 仅用于首次建立/更新复杂度基线

基线只允许“逐步下降”：旧函数若比基线更长/更绕直接失败，新超标函数也失败。
"""

import ast
import configparser
import json
import os
import subprocess
import sys

这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
for _路 in (根目录, 这里):
    if _路 not in sys.path:
        sys.path.insert(0, _路)

import 文件清单  # noqa: E402
import 异常边界  # noqa: E402
from 质量配置 import (  # noqa: E402
    文件行数上限, 函数行数上限, 圈复杂度上限, 冻结旧版,
    类型检查模块, 界面类型豁免, 纯逻辑模块,
)

基线路径 = os.path.join(这里, "复杂度基线.json")
核心文件 = [名 for 名 in 文件清单.核心代码 if 名 not in 冻结旧版]


def _读(名):
    with open(os.path.join(根目录, 名), encoding="utf-8") as f:
        return f.read()


def _复杂度(函数节点):
    """近似 McCabe：1 + 分支/循环/异常处理/推导式/布尔运算/匹配分支。"""
    值 = 1

    def 走(节点):
        nonlocal 值
        for 子 in ast.iter_child_nodes(节点):
            if isinstance(子, (ast.FunctionDef, ast.AsyncFunctionDef,
                               ast.ClassDef, ast.Lambda)):
                continue
            if isinstance(子, (ast.If, ast.For, ast.AsyncFor, ast.While,
                               ast.ExceptHandler, ast.IfExp)):
                值 += 1
            elif isinstance(子, ast.comprehension):
                值 += 1 + len(子.ifs)
            elif isinstance(子, ast.BoolOp):
                值 += max(0, len(子.values) - 1)
            elif hasattr(ast, "match_case") and isinstance(子, ast.match_case):
                值 += 1
            走(子)

    走(函数节点)
    return 值


def 量函数(文件名, 源码):
    """返回 {限定名: {'行数', '复杂度', '起始行'}}，重复名加 #2 后缀。"""
    树 = ast.parse(源码, filename=文件名)
    结果 = {}

    def 扫(节点, 前缀):
        if isinstance(节点, (ast.FunctionDef, ast.AsyncFunctionDef)):
            qual = ".".join(前缀 + [节点.name])
            键 = "%s::%s" % (文件名, qual)
            序 = 1
            while 键 in 结果:
                序 += 1
                键 = "%s::%s#%d" % (文件名, qual, 序)
            长度 = (节点.end_lineno or 节点.lineno) - 节点.lineno + 1
            结果[键] = {
                "行数": 长度,
                "复杂度": _复杂度(节点),
                "起始行": 节点.lineno,
            }
            for 子 in 节点.body:
                扫(子, 前缀 + [节点.name])
            return
        if isinstance(节点, ast.ClassDef):
            for 子 in 节点.body:
                扫(子, 前缀 + [节点.name])
            return
        for 子 in ast.iter_child_nodes(节点):
            扫(子, 前缀)

    for 子 in 树.body:
        扫(子, [])
    return 结果


def _检查结构():
    问题 = []
    函数基 = {}
    当前超标 = {}
    for 名 in 核心文件:
        源 = _读(名)
        行数 = len(源.splitlines())
        if 行数 > 文件行数上限:
            问题.append("%s 文件行数 %d > %d" % (名, 行数, 文件行数上限))
        for 键, 指标 in 量函数(名, 源).items():
            函数基[键] = 指标
            if 指标["行数"] > 函数行数上限 or 指标["复杂度"] > 圈复杂度上限:
                当前超标[键] = {"行数": 指标["行数"], "复杂度": 指标["复杂度"]}
    return 问题, 函数基, 当前超标


def _检查宽异常():
    问题 = []
    # 宽异常基线：只有「任何异常都不能拖垮流程」的极少数边界才允许出现在这里。
    # 新增条目必须同步 异常边界.宽异常白名单 并写明理由（两处一起改，防止偷偷放宽）。
    允许 = {
        "错误记录.py": 1,
        "核运行.py": 1,
        "核命令行.py": 1,
        # 打包版 --自检界面 的总兜底：异常若抛给 PyInstaller 无窗口引导器会弹
        # 模态框，无人点击时进程永久卡死（2026-12-22 CI 实测卡 180 秒）。
        "_启动Qt.py": 1,
    }
    白名单 = getattr(异常边界, "宽异常白名单", {})
    if set(白名单) != set(允许):
        问题.append("异常边界.宽异常白名单=%r 与基线 %r 不一致（改动需同步审批）"
                    % (sorted(白名单), sorted(允许)))
    计数 = {}
    for 名 in 核心文件:
        树 = ast.parse(_读(名), filename=名)
        for 节点 in ast.walk(树):
            if not isinstance(节点, ast.ExceptHandler):
                continue
            类型节点 = 节点.type
            名称们 = []
            if 类型节点 is None:
                名称们 = ["<裸 except>"]
            elif isinstance(类型节点, ast.Name):
                名称们 = [类型节点.id]
            elif isinstance(类型节点, (ast.Tuple, ast.List)):
                名称们 = [e.id for e in 类型节点.elts if isinstance(e, ast.Name)]
            elif isinstance(类型节点, ast.Attribute):
                名称们 = [类型节点.attr]
            宽 = [x for x in 名称们 if x in ("Exception", "BaseException", "<裸 except>")]
            if not 宽:
                continue
            计数[名] = 计数.get(名, 0) + 1
            if 名 not in 允许:
                问题.append("%s:%d 出现未登记宽异常捕获 %s"
                            % (名, 节点.lineno, "/".join(宽)))
    for 名, 允许数 in 允许.items():
        实际 = 计数.get(名, 0)
        if 实际 > 允许数:
            问题.append("%s 宽异常捕获 %d 处，超过白名单上限 %d"
                        % (名, 实际, 允许数))
    return 问题, 计数


def _跑命令(命令, 环境=None):
    env = dict(os.environ)
    env.setdefault("PYTHONIOENCODING", "utf-8")
    env.setdefault("PYTHONUTF8", "1")
    if 环境:
        env.update(环境)
    完成 = subprocess.run(
        命令, cwd=根目录, env=env, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    return 完成.returncode, 完成.stdout or ""


def _检查mypy配置(配置路径):
    """mypy.ini 的检查清单与按模块豁免必须与质量配置逐项一致。"""
    问题 = []
    解析 = configparser.ConfigParser()
    try:
        解析.read(配置路径, encoding="utf-8")
    except (OSError, configparser.Error) as e:
        return ["读取 mypy.ini 失败：%s" % e]
    if "mypy" not in 解析:
        return ["mypy.ini 缺少 [mypy] 主节"]
    主节 = 解析["mypy"]
    配置清单 = tuple(
        项.strip() for 项 in 主节.get("files", "").replace(",", "\n").splitlines()
        if 项.strip()
    )
    期望清单 = tuple(类型检查模块)
    if set(配置清单) != set(期望清单) or len(配置清单) != len(期望清单):
        缺 = sorted(set(期望清单) - set(配置清单))
        多 = sorted(set(配置清单) - set(期望清单))
        问题.append("mypy.ini 的 files 与质量配置.类型检查模块 不一致（缺 %r，多 %r）"
                    % (缺, 多))
    实际豁免 = {}
    for 节名 in 解析.sections():
        if not 节名.startswith("mypy-"):
            continue
        模块 = 节名[len("mypy-"):]
        错误码 = tuple(
            x.strip() for x in 解析[节名].get("disable_error_code", "").split(",")
            if x.strip()
        )
        if 错误码:
            实际豁免[模块 + ".py"] = 错误码
    期望豁免 = {k: tuple(v) for k, v in 界面类型豁免.items()}
    if 实际豁免 != 期望豁免:
        问题.append("mypy.ini 的按模块错误码豁免与 质量配置.界面类型豁免 不一致")
    for 名 in 期望豁免:
        if 名 not in 类型检查模块:
            问题.append("mypy 豁免表包含非检查目标：%s" % 名)
        elif 名 in 冻结旧版:
            问题.append("mypy 豁免表包含已冻结旧版模块：%s" % 名)
        elif 名 in 纯逻辑模块:
            问题.append("纯逻辑模块不得加入 mypy 豁免：%s" % 名)
    return 问题


def _检查工具():
    问题 = []
    pyflakes = [sys.executable, "-m", "pyflakes"] + 核心文件
    码, 出 = _跑命令(pyflakes)
    if 码 != 0 or 出.strip():
        问题.append("pyflakes 未通过：\n" + 出.strip()[-2000:])

    mypy_配置 = os.path.join(根目录, "mypy.ini")
    if not os.path.isfile(mypy_配置):
        问题.append("缺少 mypy.ini（纯逻辑模块类型检查配置）")
    else:
        问题.extend(_检查mypy配置(mypy_配置))
        码, 出 = _跑命令([sys.executable, "-m", "mypy", "--config-file", mypy_配置])
        if 码 != 0:
            问题.append("mypy 未通过：\n" + 出.strip()[-2000:])

    ci = os.path.join(根目录, ".github", "workflows", "ci.yml")
    if not os.path.isfile(ci):
        问题.append("缺少 .github/workflows/ci.yml")
    else:
        文本 = open(ci, encoding="utf-8").read()
        if "测试/质量门禁.py" not in 文本:
            问题.append("CI 未接入 测试/质量门禁.py")
        if "测试/查覆盖率.py" not in 文本:
            问题.append("CI 未接入 测试/查覆盖率.py")
        if "测试/查发布准入.py" not in 文本:
            问题.append("CI 未接入 测试/查发布准入.py")
        if "测试/生成SBOM.py" not in 文本:
            问题.append("CI 未接入 测试/生成SBOM.py")
        if "pip_audit" not in 文本:
            问题.append("CI 未接入依赖漏洞审计（pip_audit）")
        if "--前台" not in 文本:
            问题.append("CI 真实平台回归未显式传 --前台")
    return 问题


def _读基线():
    if not os.path.isfile(基线路径):
        return None
    with open(基线路径, encoding="utf-8") as f:
        return json.load(f)


def _写基线(当前超标):
    数据 = {
        "schema": 1,
        "说明": "存量超标函数棘轮基线：只许下降；新函数超标门禁会拒绝。",
        "阈值": {
            "文件行数": 文件行数上限,
            "函数行数": 函数行数上限,
            "圈复杂度": 圈复杂度上限,
        },
        "函数基线": dict(sorted(当前超标.items())),
    }
    with open(基线路径, "w", encoding="utf-8", newline="\n") as f:
        json.dump(数据, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print("已写入复杂度基线：%s（%d 个存量超标函数）" % (基线路径, len(当前超标)))


def 主程序(argv):
    结构问题, _, 当前超标 = _检查结构()
    if "--生成基线" in argv:
        _写基线(当前超标)
        return 0

    问题们 = list(结构问题)
    基线 = _读基线()
    if 基线 is None:
        问题们.append("缺少 测试/复杂度基线.json，请先运行 --生成基线")
    else:
        阈值 = 基线.get("阈值", {})
        期望阈值 = {
            "文件行数": 文件行数上限,
            "函数行数": 函数行数上限,
            "圈复杂度": 圈复杂度上限,
        }
        if 阈值 != 期望阈值:
            问题们.append("复杂度基线的阈值 %r 与当前配置 %r 不一致" % (阈值, 期望阈值))
        旧 = 基线.get("函数基线", {})
        新增 = sorted(set(当前超标) - set(旧))
        恶化 = []
        for 键, 指标 in sorted(当前超标.items()):
            旧指标 = 旧.get(键)
            if 旧指标 is None:
                continue
            if (指标["行数"] > 旧指标.get("行数", 0)
                    or 指标["复杂度"] > 旧指标.get("复杂度", 0)):
                恶化.append("%s：行数 %s→%s，复杂度 %s→%s" % (
                    键, 旧指标.get("行数"), 指标["行数"],
                    旧指标.get("复杂度"), 指标["复杂度"]))
        if 新增:
            问题们.append("新增超标函数（必须拆分/简化，或改用 --生成基线 需评审）：\n  "
                          + "\n  ".join(新增))
        if 恶化:
            问题们.append("存量超标函数恶化（只许下降）：\n  " + "\n  ".join(恶化))
        改善 = sorted(set(旧) - set(当前超标))
        print("复杂度基线：%d 个存量超标函数，当前超标 %d 个，已收敛 %d 个"
              % (len(旧), len(当前超标), len(改善)))

    异常问题, 异常计数 = _检查宽异常()
    问题们.extend(异常问题)
    问题们.extend(_检查工具())

    print("结构：%d 个核心模块，文件行数上限 %d，函数行数上限 %d，圈复杂度上限 %d"
          % (len(核心文件), 文件行数上限, 函数行数上限, 圈复杂度上限))
    print("宽异常：%s" % (异常计数 or "无"))
    if 问题们:
        print("\n质量门禁未通过（%d 项）：" % len(问题们))
        for 项 in 问题们:
            print("  - " + 项)
        return 1
    print("质量门禁全部通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(主程序(sys.argv[1:]))