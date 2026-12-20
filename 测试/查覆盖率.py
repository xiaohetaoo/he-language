# -*- coding: utf-8 -*-
"""覆盖率质量门禁：跑完整回归，检查纯逻辑与整体有效代码覆盖率。

实现方式：临时目录放 sitecustomize.py + COVERAGE_PROCESS_START，
让 跑全部.py 拉起的每个子进程都自动写并行覆盖率数据；跑完后合并、
按 质量配置 的口径汇总，不往仓库里留任何覆盖率文件。
"""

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
import 质量配置  # noqa: E402
from 测试工具 import 临时目录, 清理目录  # noqa: E402


def _收集覆盖率():
    try:
        import coverage  # noqa: F401
    except ImportError:
        print("缺少 coverage，请先执行：py -3 -m pip install -r requirements-dev.txt")
        raise SystemExit(2)
    配置 = os.path.join(根目录, ".coveragerc")
    if not os.path.isfile(配置):
        print("缺少 .coveragerc")
        raise SystemExit(2)
    临时 = 临时目录(prefix="核覆盖率_")
    try:
        站点 = os.path.join(临时, "站点")
        os.makedirs(站点)
        with open(os.path.join(站点, "sitecustomize.py"), "w",
                  encoding="utf-8") as f:
            f.write("import coverage\ncoverage.process_startup()\n")
        env = dict(os.environ)
        旧路径 = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = 站点 + (os.pathsep + 旧路径 if 旧路径 else "")
        env["COVERAGE_PROCESS_START"] = 配置
        env["COVERAGE_FILE"] = os.path.join(临时, "cov")
        env["QT_QPA_PLATFORM"] = "offscreen"
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUTF8"] = "1"
        print("运行完整回归并收集分支覆盖率（临时数据在系统临时目录）…")
        完成 = subprocess.run(
            [sys.executable, "-u", os.path.join(根目录, "测试", "跑全部.py")],
            cwd=根目录, env=env, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, encoding="utf-8",
            errors="replace")
        if 完成.returncode != 0:
            print("完整回归未通过，无法评定覆盖率。输出末尾：")
            print("\n".join((完成.stdout or "").splitlines()[-40:]))
            raise SystemExit(1)
        cov = coverage.Coverage(config_file=配置,
                                data_file=os.path.join(临时, "cov"))
        cov.combine()
        json路径 = os.path.join(临时, "cov.json")
        cov.json_report(outfile=json路径)
        with open(json路径, encoding="utf-8") as f:
            文件数据 = json.load(f).get("files", {})
        return 文件数据
    finally:
        清理目录(临时)


def _汇总(索引, 名们):
    统计 = {
        "num_statements": 0,
        "covered_lines": 0,
        "num_branches": 0,
        "covered_branches": 0,
    }
    缺 = []
    未满 = []
    for 名 in 名们:
        s = 索引.get(名)
        if s is None:
            缺.append(名)
            continue
        for 键 in 统计:
            统计[键] += int(s.get(键, 0) or 0)
        语句 = s.get("percent_covered")
        if 语句 is not None and 语句 <= 0:
            未满.append(名)
    语句率 = (100.0 * 统计["covered_lines"] / 统计["num_statements"]
              if 统计["num_statements"] else 0.0)
    分支率 = (100.0 * 统计["covered_branches"] / 统计["num_branches"]
              if 统计["num_branches"] else 100.0)
    return 统计, 语句率, 分支率, 缺, 未满


def 主程序(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    文件数据 = _收集覆盖率()
    索引 = {}
    明细表 = {}
    for 路径, 内容 in 文件数据.items():
        名 = os.path.basename(路径.replace("\\", "/"))
        索引[名] = 内容.get("summary", {})
        明细表[名] = 内容

    纯名 = list(质量配置.纯逻辑模块)
    核心名 = [名 for 名 in 文件清单.核心代码
              if 名 not in 质量配置.冻结旧版]

    纯统计, 纯语句, 纯分支, 纯缺, 纯零 = _汇总(索引, 纯名)
    总统计, 总语句, _, 总缺, 总零 = _汇总(索引, 核心名)

    print("纯逻辑模块（%d 个）：语句 %.1f%%（%d/%d），分支 %.1f%%（%d/%d）"
          % (len(纯名), 纯语句, 纯统计["covered_lines"],
             纯统计["num_statements"], 纯分支, 纯统计["covered_branches"],
             纯统计["num_branches"]))
    print("整体有效代码（%d 个）：语句 %.1f%%（%d/%d）"
          % (len(核心名), 总语句, 总统计["covered_lines"],
             总统计["num_statements"]))

    if "--明细" in argv:
        print("\n== 覆盖率明细（未覆盖行号；分支缺口只列行号）==")
        for 名 in 纯名 + [n for n in 核心名 if n not in 纯名]:
            内容 = 明细表.get(名)
            if not 内容:
                print("  %-24s 无数据" % 名)
                continue
            摘要 = 内容.get("summary", {})
            缺行 = 内容.get("missing_lines", [])
            print("  %-24s 语句 %5.1f%%  分支 %5.1f%%  缺行 %d %s"
                  % (名, 摘要.get("percent_covered", 0.0),
                     摘要.get("percent_covered_branches", 0.0),
                     len(缺行), 缺行[:80]))

    问题 = []
    if 纯缺:
        问题.append("未收集到覆盖率数据的纯逻辑模块：%s" % "、".join(纯缺))
    if 纯零:
        问题.append("语句覆盖为 0 的纯逻辑模块：%s" % "、".join(纯零))
    if 总缺:
        问题.append("未收集到覆盖率数据的核心模块：%s" % "、".join(总缺))
    if 纯语句 < 质量配置.纯逻辑语句覆盖率下限:
        问题.append("纯逻辑语句覆盖率 %.1f%% < %.1f%%"
                    % (纯语句, 质量配置.纯逻辑语句覆盖率下限))
    if 纯分支 < 质量配置.纯逻辑分支覆盖率下限:
        问题.append("纯逻辑分支覆盖率 %.1f%% < %.1f%%"
                    % (纯分支, 质量配置.纯逻辑分支覆盖率下限))
    if 总语句 < 质量配置.整体语句覆盖率下限:
        问题.append("整体语句覆盖率 %.1f%% < %.1f%%"
                    % (总语句, 质量配置.整体语句覆盖率下限))

    if 问题:
        print("\n覆盖率门禁未通过：")
        for 项 in 问题:
            print("  - " + 项)
        return 1
    print("覆盖率门禁通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(主程序())