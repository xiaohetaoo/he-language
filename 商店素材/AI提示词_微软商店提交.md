# AI 提示词：把 核工坊 0.6.8 提交到 Microsoft Store

> **给谁看**：另一个 AI 执行者。
> **项目路径**：`D:\dsh\dsh5`
> **目标版本**：0.6.8（GitHub 已于 2026-12-22 发布）
> **生成时间**：2026-12-23（按当前真实状态重写，旧版信息已全部作废）
> **已验证**：本文 A 段全部步骤已在本机实跑通过 —— 产出的
> `dist\核工坊-0.6.8-x64.msix` 为 113.6 MB、已签名、2759 文件 / 41 图标，
> 包内 exe 自报「核语言 0.6.8（提交 446b363）」、界面自检退出码 0。
> **这个包已经在本机做好了**，A 段可以只做核对，不必重跑（除非你要改内容）。

---

## 零、先读这段：现状和你以为的不一样

**核工坊已经在 Microsoft Store 上架了。** 这次不是首次提交，是**更新版本**。

| 事实 | 值 |
| --- | --- |
| 应用名 | 核工坊-核语言 |
| Identity Name | **`0E3B96CF.-`**（点号后就是一个连字符，**这是真实值不是占位符**） |
| Package Family Name | `0E3B96CF.-_7hd8jtxp6zvpr` |
| Publisher | **`CN=0E67E93B-4CC4-43FA-B144-173855F4BBFC`** |
| 签名证书 | Subject 与 Publisher 完全一致，存于 `Cert:\CurrentUser\My` |
| 证书指纹（SHA1） | `4202C7FDA46DC428C5A5FEBB79D1DAD3891580F7` |
| 证书到期 | 2029-12-09 |
| 已上架版本 | 0.3.10（首次）→ **0.6.0（2026-12-22 用户确认已通过认证）** |
| 这次要提交 | **0.6.8.0** |

> ⚠️ **旧提示词里说「IdentityName 是占位值待填」「这是首次提交」，全部作废。**
> 那个「待填.待填」是更早的模板遗留。真实值就是 `0E3B96CF.-`。
> 如果有人（包括别的 AI）把它改回 `待填.待填`，**打包会失败或传上去被拒** —— 发现就改回来并报告。

---

## 一、先搞清楚你能做什么

| 段 | 内容 | 你能做吗 |
| --- | --- | --- |
| **A. 本地准备** | 打 onedir、打 MSIX、验证包、签名 | ✅ **能做，全做完** |
| **B. 网页提交** | 登录 Partner Center、上传包、填列表、提交认证 | ⚠️ **看你的能力** |

**有浏览器操作能力**（能打开网页、点击、填表）→ 阶段 B 也做。
**没有** → 阶段 B 只输出清单给用户，**不要假装做了**。

---

## 二、铁律（违反即失败）

### 🔴 1. 不许改 `identity.json` 的 IdentityName

它现在是正确值 `0E3B96CF.-`。

- **不要**改成 `待填.待填`（旧模板遗留，会让打包被拦）
- **不要**改成 `0E3B96CF.609877AA4824A`（那是「核核工具箱」，**另一个产品**）
- **不要**因为「看着不像正常值」就去"修正"它 —— 点号后一个连字符**就是**微软给这个应用的值，
  0.3.10 和 0.6.0 都是用它上架的

验证：

```powershell
cd D:\dsh\dsh5
py -3 -c "import json;d=json.load(open(r'商店素材/identity.json',encoding='utf-8'));print(repr(d['IdentityName']), repr(d['Publisher']))"
```

**期望**：`'0E3B96CF.-' 'CN=0E67E93B-4CC4-43FA-B144-173855F4BBFC'`

不是这个值 → **停下来报告**，不要自己改。

### 🔴 2. 证书私钥绝对不能上传

不许打包、不许上传、不许提交 git：

```
*.pfx  *.p12  *.cer  *.pvk
商店素材/证书/
```

已由 `.gitignore` 挡住。**要传这些 → 立刻停。**

> 本机实测无法导出 `.pfx`（安全策略拦截 `secret.ext.pfx`）。
> **不需要 pfx** —— 用 `--签名指纹` 从证书存储直接签，更安全。

### 🔴 3. 版本号必须 ≥ 上次提交的

商店要求新提交的版本号**大于**上一次。已上架 **0.6.0.0**，这次 **0.6.8.0** 没问题。

**4 段格式**：`0.6.8.0`（不是 `0.6.8`）。

### 🔴 4. 每一步都要「确认真的做到了」

- `makeappx pack` 返回 0 ≠ 包能用 → 要解包 + 跑里面的 exe
- 上传成功 ≠ 商店接受 → 要看 Partner Center 的验证结果
- 签名命令成功 ≠ 签对了 → 要 `signtool verify`

### 🔴 5. 失败最多重试 2 次

还失败就**停**，写清楚报错原文。

### 🔴 6. 别动 `更新历史.md`，别把它加进 git

那个文件按项目约定**只放本地、不上传**。如果你发现测试或脚本要求它入库，
那是旧问题（已于 2026-12-22 修掉）—— 不要靠「把它加进仓库」来解决。

---

## 三、阶段 A：本地准备（必做）

### A.1 环境检查

```powershell
cd D:\dsh\dsh5

# ① 工作区必须干净
git status --porcelain

# ② 版本号
Select-String -Path 核.py -Pattern '^版本 = '

# ③ 当前提交、tag
git log --oneline -1
git tag --list v0.6.8

# ④ makeappx / signtool 在不在
Test-Path "C:\Program Files (x86)\Windows Kits\10\bin\10.0.26100.0\x64\makeappx.exe"
Test-Path "C:\Program Files (x86)\Windows Kits\10\bin\10.0.26100.0\x64\signtool.exe"

# ⑤ 素材自检
py -3 测试\打包MSIX.py --自检

# ⑥ 证书在不在
Get-ChildItem Cert:\CurrentUser\My | Where-Object { $_.Subject -match '0E67E93B' } |
  Format-List Subject, Thumbprint, NotAfter
```

**期望**：
- 工作区输出为空
- `版本 = "0.6.8"`
- tag `v0.6.8` 存在
- 两个 `True`
- `素材自检：全部齐全 ✅`
- 证书 Subject `CN=0E67E93B-4CC4-43FA-B144-173855F4BBFC`，指纹 `4202C7FD…`

**任一项不符 → 先报告，别硬往下走。**

### A.2 打 onedir 版（MSIX 用它，不用单文件）

> ⚠️ **0.6.8 起有构建清单校验：git 工作区必须干净。**
> 如果你刚改过任何文件（包括只是编辑了文档、或本提示词），打包会直接失败：
>
> ```
> 构建清单校验失败：git 工作区有未提交改动（正式构建请先提交，或显式加 --开发构建）
> EXIT=1
> ```
>
> 两条路，**优先第一条**：
> 1. **先提交改动**（推荐，商店包应该是干净的正式构建）：
>    ```powershell
>    git status --porcelain      # 看清楚改了什么
>    git add -A; git commit -m "提交说明"
>    ```
> 2. 只是本地试打包、不准备上传时，显式加 `--开发构建`：
>    ```powershell
>    py -3 -u 测试\打包Qt.py --目录 --跳过测试 --开发构建
>    ```
>    **加了 `--开发构建` 打出来的包不要提交商店** —— 构建清单里会标成「开发构建」。

```powershell
py -3 -u 测试\打包Qt.py --目录 --跳过测试 *> "$env:TEMP\onedir.txt"
Get-Content "$env:TEMP\onedir.txt" -Encoding UTF8 | Select-String "打包完成|自检通过|EXIT="
```

**期望**：`打包完成：...dist\核工坊Qt\核工坊Qt.exe`、`自检通过`、`EXIT=0`

> ⏱ 约 10~15 分钟（`--跳过测试` 时；不加会先跑 81 套回归，更久）。
>
> **为什么用 onedir 不用单文件**：单文件每次启动要把 108 MB 解压到 `%TEMP%`（3~5 秒）。
> MSIX 本身就是安装包，onedir 启动快得多。

检查产物：

```powershell
Test-Path "dist\核工坊Qt\核工坊Qt.exe"
(Get-ChildItem "dist\核工坊Qt" -Recurse -File).Count    # 期望 2700+（实测 2714）

# **关键**：确认它真的是这一版，而不是上次留下的旧产物
& "dist\核工坊Qt\核工坊Qt.exe" --内核 --版本
```

**期望**：`核语言 0.6.8（提交 <本次提交号>）`

> ⚠️ 这一步不能省。2026-12-23 实测踩过：打包脚本因工作区不干净 EXIT=1 退出、
> **没有重建** onedir，而 `dist\核工坊Qt\` 里还留着上一版的旧产物；
> 打 MSIX 的脚本当时只检查「exe 是否存在」，于是把 **0.6.6 的内容装进了
> 版本号 0.6.8 的包** —— 文件名、大小、manifest 版本号全对，只有 exe 自报版本
> 才看得出来。现在打包脚本已加版本护栏（会直接拒绝），但你自己也要看一眼。

### A.3 打 MSIX 并签名

```powershell
py -3 测试\打包MSIX.py --签名指纹 4202C7FDA46DC428C5A5FEBB79D1DAD3891580F7 *> "$env:TEMP\msix.txt"
Get-Content "$env:TEMP\msix.txt" -Encoding UTF8 | Select-String "已生成|签名|失败|EXIT="
```

**期望**：`已生成：D:\dsh\dsh5\dist\核工坊-0.6.8-x64.msix`（实测 **113.6 MB**）
+ `签名完成（证书指纹 4202C7FDA46DC428）` + `EXIT=0`

> ⏱ 约 3~5 分钟（2700 个文件）。
>
> ⚠️ 若报 IdentityName 格式问题 → 走铁律 1，**不要自己改值**。

### A.4 验证包（不能只看返回码）

```powershell
$mk = "C:\Program Files (x86)\Windows Kits\10\bin\10.0.26100.0\x64\makeappx.exe"
$d = "$env:TEMP\msix_verify"
Remove-Item -Recurse -Force $d -ErrorAction SilentlyContinue
& $mk unpack /p "dist\核工坊-0.6.8-x64.msix" /d $d /o
```

**四项必须全过**：

```powershell
# ① 文件数
(Get-ChildItem $d -Recurse -File).Count          # 期望 2700+（实测 2759）

# ② 图标 41 个
(Get-ChildItem "$d\Assets" -File).Count          # 期望 41

# ③ 签名文件存在
Test-Path "$d\AppxSignature.p7x"                 # 期望 True（约 1600 字节）

# ④ 解包后的 exe 真的能跑（**这条最重要**）
$env:QT_QPA_PLATFORM = "offscreen"
$p = Start-Process -FilePath "$d\核工坊Qt.exe" -ArgumentList "--自检界面","$env:TEMP\msix_selfcheck" -PassThru -NoNewWindow -Wait
"退出码: $($p.ExitCode)"                          # 期望 0
Get-Content "$env:TEMP\msix_selfcheck\自检进度.txt" -Encoding UTF8   # 期望「已完成，退出中」
Remove-Item Env:\QT_QPA_PLATFORM
```

> 第 ④ 条是「确认真的做到了」的核心：包里的文件完整、exe 能启动、自检能跑完。
> **只数文件不够** —— 缺一个模块也会静默退出。

### A.5 检查 manifest 关键字段

```powershell
Get-Content "$d\AppxManifest.xml" -Encoding UTF8 | Select-String "Name=|Publisher=|Version=|Executable=|EntryPoint=|Resource Language"
```

**逐项核对**：

| 字段 | 应该是 |
| --- | --- |
| `Name` | **`0E3B96CF.-`** |
| `Publisher` | **`CN=0E67E93B-4CC4-43FA-B144-173855F4BBFC`** |
| `Version` | **`0.6.8.0`**（4 段） |
| `Executable` | `核工坊Qt.exe` |
| `EntryPoint` | `Windows.FullTrustApplication` |
| `Resource Language` | `zh-CN`（界面只有中文，**不要加 en-US**） |

### A.6 验证签名

```powershell
$signtool = "C:\Program Files (x86)\Windows Kits\10\bin\10.0.26100.0\x64\signtool.exe"
& $signtool verify /pa /v "dist\核工坊-0.6.8-x64.msix"
```

- `Successfully verified` → 通过
- `certificate chain terminated in a root` 之类 → 报告（可能证书链问题）

**注意**：这里的证书 Subject **已经**等于 Publisher，不用像旧提示词说的那样"两边不一致要选路线"。
如果发现 Subject 不是 `CN=0E67E93B-…`，**停下来报告**。

---

## 四、阶段 B：网页提交（看你的能力）

### B.1 你要提交的东西

| 项 | 在哪 |
| --- | --- |
| MSIX 包 | `dist\核工坊-0.6.8-x64.msix` |
| 商店文案 | `商店素材\商店文案.md`（逐栏复制） |
| 截图 6 张 | `商店素材\截图\*.png`（1920×1080） |
| 隐私政策 URL | `https://xiaohetaoo.github.io/he-language/privacy.html`（**已实测 200**） |

### B.2 Partner Center 流程（更新版本，不是新建）

```
1. 打开 https://partner.microsoft.com/dashboard
2. 用**组织账号**登录（xxx@xxx.onmicrosoft.com）
   ⚠️ 个人 MSA（@qq.com 这类）会陷入登录循环 —— 已知问题
3. 应用 → 核工坊-核语言 → 「开始更新」/「更新应用」
4. 程序包 → 上传 dist\核工坊-0.6.8-x64.msix
5. 等「程序包验证」通过（几分钟）
6. 其余页面（属性 / 商店一览 / 定价和可用性 / 提交选项）
   通常**沿用上一版**，除非用户要求改
7. 「提交进行认证」
8. 预处理（几分钟）→ 认证（数小时~1 天）→ 发布
```

### B.3 如果你做不了网页操作

**输出这份清单给用户**：

```markdown
## 需要你在 Partner Center 手动做的事（更新到 0.6.8）

1. 登录（组织账号）
2. 应用 → 核工坊-核语言 → 开始更新
3. 程序包 → 上传 `D:\dsh\dsh5\dist\核工坊-0.6.8-x64.msix`
4. 其余页面沿用上一版
5. 提交进行认证
```

---

## 四·五、本机已做过的验证（2026-12-23，0.6.8 实打）

**`dist\核工坊-0.6.8-x64.msix` 我已经打好、签好、验好了**，就在工作区里。
下表是逐项实测结果，你可以先核对，**一致就直接进 B 段上传，不必重打**：

| 项 | 实测结果 |
| --- | --- |
| MSIX 文件 | `dist\核工坊-0.6.8-x64.msix`，**113.7 MB** |
| 签名 | 已完成，证书指纹 `4202C7FDA46DC428`，包内含 `AppxSignature.p7x` |
| 包结构 | **2759** 个文件、**41** 个图标 |
| Manifest | Name `0E3B96CF.-` / Publisher `CN=0E67E93B-…` / Version **`0.6.8.0`** / zh-CN / Windows.FullTrustApplication |
| onedir exe 自报 | `核语言 0.6.8（提交 cc5ac55）` |
| 包内 exe 自检 | 退出码 **0**，进度「已完成，退出中」，报告界面版本 **0.6.8** |
| 资源检查 | 图标存在 ✅ / 素材齐全 ✅ / 主题 SVG 2 处 ✅ |

**核对命令**（30 秒就能确认这个包还是不是我验的那个）：

```powershell
cd D:\dsh\dsh5
(Get-Item "dist\核工坊-0.6.8-x64.msix").Length / 1MB      # 期望 ≈ 113.7
Test-Path "dist\核工坊-0.6.8-x64.msix"
```

> **注意版本关系**：GitHub Release v0.6.8 的 exe 与这个商店包**同源同版本**
> （都从提交 `cc5ac55` 的代码打出），所以商店版和 GitHub 版内容一致。

**如果 `dist/` 里的 msix 不见了或大小不符**，再走 A 段重打 —— 记住 A.2 的
「工作区必须干净」和「用 exe 自报版本确认 onedir 是新的」两条。

## 五、必须停下来报告的 6 种情况

| 情况 | 报告什么 |
| --- | --- |
| `IdentityName` 不是 `0E3B96CF.-` | 当前值 + 别自己改 |
| `Publisher` 与证书 Subject 不一致 | 两边的实际值 |
| 证书不存在或已过期 | 证书查询结果 |
| `makeappx pack` 失败 | 完整报错 + 尝试次数 |
| 解包后 exe 退出码 ≠ 0 | 完整 stdout/stderr + `自检进度.txt` 内容 |
| Partner Center 报错 | 完整错误文本 |

**不要**自己编 Identity、**不要**用别的产品的标识、**不要**跳过验证直接传。

---

## 六、最终汇报格式

```markdown
# 微软商店 0.6.8 提交报告

## ✅ 本地准备

| 项 | 结果 | 证据 |
| --- | --- | --- |
| IdentityName / Publisher | 0E3B96CF.- / CN=0E67E93B-… | identity.json |
| onedir 打包 | 完成 | dist\核工坊Qt\ 共 <N> 文件 |
| MSIX 打包 + 签名 | 完成 | 核工坊-0.6.8-x64.msix（<X> MB） |
| 包结构 | <N> 文件 / 41 图标 / 有 p7x | makeappx unpack |
| 包内 exe 自检 | 退出码 0，进度到「已完成」 | --自检界面 |
| Manifest | Name 0E3B96CF.- / Version 0.6.8.0 / zh-CN | 逐项核对 |
| 签名验证 | Successfully verified | signtool verify |

## ⚠️ 商店提交

<做了什么 / 为什么没做 / 需要用户做什么>

## 🔴 阻塞项

<必须用户提供的东西>
```

---

## 七、命令速查

```powershell
cd D:\dsh\dsh5

# 检查
git status --porcelain
Select-String -Path 核.py -Pattern '^版本 = '
py -3 测试\打包MSIX.py --自检
py -3 -c "import json;d=json.load(open(r'商店素材/identity.json',encoding='utf-8'));print(repr(d['IdentityName']))"

# 打包
py -3 -u 测试\打包Qt.py --目录 --跳过测试                  # onedir，10~15 分钟
py -3 测试\打包MSIX.py --签名指纹 4202C7FDA46DC428C5A5FEBB79D1DAD3891580F7

# 验证
$mk = "C:\Program Files (x86)\Windows Kits\10\bin\10.0.26100.0\x64\makeappx.exe"
$st = "C:\Program Files (x86)\Windows Kits\10\bin\10.0.26100.0\x64\signtool.exe"
& $mk unpack /p "dist\核工坊-0.6.8-x64.msix" /d "$env:TEMP\v" /o
(Get-ChildItem "$env:TEMP\v" -Recurse -File).Count
(Get-ChildItem "$env:TEMP\v\Assets" -File).Count
& $st verify /pa /v "dist\核工坊-0.6.8-x64.msix"

# 商店
https://partner.microsoft.com/dashboard
```

---

## 八、最后三句

1. **Identity `0E3B96CF.-` 就是真实值**，看着怪但因为那是微软给的 —— 别改。
2. **证书 Subject 已经匹配 Publisher**，直接 `--签名指纹` 签，不用导出 pfx。
3. **做完 A 段全流程**，B 段缺什么就报什么，别编。0.6.8 必须大于已上架的 0.6.0.0。
