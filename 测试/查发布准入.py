# -*- coding: utf-8 -*-
"""发布准入检查：依赖钉死、供应链审计接线、打包清单、SBOM、文档、版本与基线。

纯逻辑、离线运行，登记进全量回归与 `--快`；发布前必须全绿。
"""

import json
import os
import re
import sys

这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
for _路 in (根目录, 这里):
    if _路 not in sys.path:
        sys.path.insert(0, _路)

from 测试工具 import 检查器, 临时目录, 清理目录  # noqa: E402

import 文件清单  # noqa: E402
import 核  # noqa: E402
import 生成SBOM  # noqa: E402
import 打包Qt  # noqa: E402

验 = 检查器("查发布准入")


def 检(条件, 说明, 详情=""):
    return 验.检(条件, 说明, 详情)


def _读(相对):
    with open(os.path.join(根目录, 相对), encoding="utf-8") as f:
        return f.read()


print("== 一、依赖钉死与供应链工具 ==")
运行时 = 生成SBOM._解析钉死依赖(os.path.join(根目录, "requirements.txt"))
开发 = 生成SBOM._解析钉死依赖(os.path.join(根目录, "requirements-dev.txt"))
运行名 = dict(运行时)
开发名 = dict(开发)
检("PySide6-Essentials" in 运行名, "运行时依赖含 PySide6-Essentials")
检(all("==" in 行 for 行 in _读("requirements.txt").splitlines()
      if 行.strip() and not 行.strip().startswith("#")),
   "requirements.txt 全部钉死版本")
检(all("==" in 行 or 行.strip().startswith(("#", "-r"))
      for 行 in _读("requirements-dev.txt").splitlines()),
   "requirements-dev.txt 全部钉死版本")
for 必需 in ("pyflakes", "mypy", "coverage", "pyinstaller", "pillow", "pip-audit"):
    检(必需 in 开发名, "开发依赖含 %s（已钉死）" % 必需)
检(_读("requirements-dev.txt").find("-r requirements.txt") >= 0,
   "开发依赖通过 -r requirements.txt 继承运行时依赖")

print("== 二、打包清单从文件清单派生 ==")
期望模块 = [名[:-3] for 名 in 文件清单.核心代码
            if 名.endswith(".py") and 名 not in 打包Qt.打包排除模块()]
检(打包Qt.打包模块清单() == 期望模块,
   "隐藏导入清单与 文件清单.核心代码 逐项一致")
模块集合 = set(打包Qt.打包模块清单())
for 关键 in ("工坊公共", "工坊关闭", "异常边界", "编辑器补全", "核词法",
             "依赖声明", "补语言", "静态检查", "格式化"):
    检(关键 in 模块集合, "打包隐藏导入覆盖新拆分模块 %s" % 关键)
检(len(打包Qt.打包模块清单()) == len(模块集合), "打包隐藏导入无重复")
期望资源 = [名 for 名 in 文件清单.核心代码
            if 名.endswith(".py") and 名 != "_启动Qt.py"]
检(打包Qt.打包资源代码清单() == 期望资源,
   "随包源码资源与 文件清单.核心代码 一致")
缺资源 = [名 for 名 in 打包Qt.打包资源代码清单()
          if not os.path.isfile(os.path.join(根目录, 名))]
检(not 缺资源, "随包源码资源全部存在", 缺资源)
for 相对 in ("_启动Qt.py", "核工坊Qt.manifest", "素材/核图标.ico",
             "素材/关闭_深.svg", "说明.md", "版本记录.md", "对照表.md"):
    检(os.path.isfile(os.path.join(根目录, 相对)), "打包必需文件存在：%s" % 相对)

print("== 三、SBOM 生成器（CycloneDX 1.5） ==")
试清单 = 生成SBOM.构造清单(
    版本="9.9.9", 运行依赖=[("Pkg_Name", "1.2.3")],
    指纹="a" * 64, 时间戳="2026-01-01T00:00:00Z")
检(试清单.get("bomFormat") == "CycloneDX" and 试清单.get("specVersion") == "1.5",
   "SBOM 格式为 CycloneDX 1.5")
检(试清单["metadata"]["component"]["version"] == "9.9.9",
   "SBOM 元数据带应用版本")
检(试清单["metadata"]["timestamp"] == "2026-01-01T00:00:00Z",
   "SBOM 时间戳可用固定值复现")
检(试清单["components"][0]["purl"] == "pkg:pypi/pkg-name@1.2.3",
   "SBOM purl 规范化大小写", 试清单["components"][0])
检(试清单["serialNumber"].startswith("urn:uuid:")
   and 试清单["metadata"]["properties"][0]["value"] == "a" * 64,
   "SBOM 带源码指纹与稳定序列号")
正式清单 = 生成SBOM.构造清单(版本=核.版本, 运行依赖=运行时, 指纹="b" * 64,
                             时间戳="2026-01-01T00:00:00Z")
检([(c["name"], c["version"]) for c in 正式清单["components"]] == 运行时,
   "SBOM 运行时组件与 requirements.txt 一致")
临时SBOM = 临时目录(prefix="核SBOM_")
try:
    写出 = os.path.join(临时SBOM, "子目录", "sbom.json")
    生成SBOM.写SBOM(写出, 版本=核.版本, 运行依赖=运行时, 指纹="c" * 64,
                    时间戳="2026-01-01T00:00:00Z")
    读回 = json.loads(open(写出, encoding="utf-8").read())
    检(读回["bomFormat"] == "CycloneDX", "写SBOM 自动建目录并可读回")
    检(not os.path.exists(写出 + ".tmp"), "写SBOM 原子替换后无临时残留")
finally:
    清理目录(临时SBOM)

print("== 四、CI/本地发布门禁接线 ==")
ci文本 = _读(".github/workflows/ci.yml")
for 片段 in ("测试/质量门禁.py", "测试/查覆盖率.py", "测试/查发布准入.py",
             "测试/生成SBOM.py", "pip_audit", "测试/打包Qt.py --跳过测试",
             "测试/验exe内核.py", "测试/验exe界面.py", "--前台",
             "QT_QPA_PLATFORM: offscreen"):
    检(片段 in ci文本, "CI 已接入：%s" % 片段)
jobs区 = ci文本.split("\njobs:\n", 1)[-1]
job名们 = re.findall(r"(?m)^  ([A-Za-z0-9_-]+):\s*$", jobs区)
检(len(job名们) >= 5, "CI 至少包含 5 个 job", job名们)
检(all(j.isascii() for j in job名们), "CI job 键名全为 ASCII", job名们)
for 必需job in ("regression", "regression-real-platform", "quality-gate",
                 "package-smoke", "supply-chain"):
    检(必需job in job名们, "CI 包含 job：%s" % 必需job)
登记文本 = _读("测试/跑全部.py")
检("查发布准入.py" in 登记文本 and "查升级回退.py" in 登记文本,
   "发布准入/升级回退已登记进 全量回归")
检("生成SBOM.py" in 登记文本 and "归档版本.py" in 登记文本,
   "SBOM 工具已登记进 非回归脚本")

print("== 五、版本/文档/界面基线/复杂度基线 ==")
版本 = 核.版本
# 更新历史.md 按约定**只放本地、不上传网络**（.gitignore 排除），
# 所以 CI 与源码包里根本没有它 —— 有就检查，没有就跳过，不能当失败。
# 2026-12-22 用户拍板（第 1 条选 A）：不为此把它加进仓库。
_更新路径 = os.path.join(根目录, "更新历史.md")
if os.path.isfile(_更新路径):
    with open(_更新路径, encoding="utf-8") as _f:
        _更新文本 = _f.read()
    检(re.search(r"^## \d{4}-\d{2}-\d{2}（%s：" % re.escape(版本),
                 _更新文本, re.M) is not None,
       "更新历史.md 最上方记录包含当前版本 %s（本地文件）" % 版本)
else:
    print("  --   更新历史.md 不存在（仅本地文件，CI/源码包没有）→ 跳过")
检(("## %s 发布说明" % 版本) in _读("版本记录.md"),
   "版本记录.md 包含当前版本 %s 的发布说明" % 版本)
检(("当前版本：%s" % 版本) in _读("项目状态.md"),
   "项目状态.md 标注当前版本 %s" % 版本)
检(("| %s |" % 版本) in _读("版本记录.md"),
   "版本记录.md 版本列表包含当前版本 %s" % 版本)
检(("**%s**" % 版本) in _读("README.md"),
   "README.md 更新历史包含当前版本 %s" % 版本)
检(("v%s" % 版本) in _读("版本/说明.md"),
   "版本/说明.md 登记当前快照 v%s" % 版本)
for 文档 in ("说明.md", "README.md", "架构说明.md",
             "版本记录.md", "项目状态.md", "发布检查清单.md",
             "测试/界面基线/说明.md"):
    检(os.path.isfile(os.path.join(根目录, 文档)), "必备文档存在：%s" % 文档)
清单文本 = (_读("发布检查清单.md")
            if os.path.isfile(os.path.join(根目录, "发布检查清单.md")) else "")
for 要点 in ("干净", "安装", "升级", "卸载", "回滚", "pip-audit", "SBOM",
             "覆盖率", "性能", "回退旧版"):
    检(要点 in 清单文本, "发布检查清单覆盖：%s" % 要点)
基线 = json.loads(_读("测试/复杂度基线.json"))
检(基线.get("函数基线") == {}, "复杂度基线归零（无存量超标函数）", 基线.get("函数基线"))
for 名 in ("主窗_深色.png", "主窗_浅色.png", "设置_深色.png", "查找_深色.png"):
    路径 = os.path.join(根目录, "测试", "界面基线", 名)
    检(os.path.isfile(路径) and open(路径, "rb").read(8) == b"\x89PNG\r\n\x1a\n",
       "界面基线 PNG 存在且有效：%s" % 名)
说明文本 = _读("测试/说明.md")
for 脚本 in ("查纯逻辑深度.py", "查故障注入扩容.py", "查静态检查兜底.py",
             "查模糊与变异.py", "查界面截图基线.py", "查长稳.py",
             "查发布准入.py", "查升级回退.py", "生成SBOM.py"):
    检(脚本 in 说明文本, "测试/说明.md 已登记：%s" % 脚本)
检出文本 = _读("测试/查覆盖率.py")
for 阈值名 in ("纯逻辑语句覆盖率下限", "纯逻辑分支覆盖率下限", "整体语句覆盖率下限"):
    检(阈值名 in 检出文本, "覆盖率脚本使用门槛 %s" % 阈值名)

raise SystemExit(验.结束())