# yanhuo-scoop-apps

个人维护的 Windows Scoop 软件源。软件名对应 `bucket/` 目录中的清单文件名，使用时省略 `.json` 后缀。

## 添加软件源

安装 Scoop 和 Git 后，在 PowerShell 中运行以下命令。访问私有仓库需要配置有读取权限的 GitHub 凭据。

```powershell
scoop bucket add yanhuo-scoop-apps https://github.com/yanhuo218/yanhuo-scoop-apps.git
```

## 查找、安装和卸载

将命令中的 `软件名` 换成要操作的清单名。直接安装时使用该软件清单中的默认版本。

```powershell
scoop search 软件名
scoop install yanhuo-scoop-apps/软件名
scoop uninstall 软件名
```

## 指定安装版本

在仓库目录运行通用脚本。支持查看可用版本列表、按前缀版本号选取该系列最新可用版本（如 `16` 或 `16.2`），或传入完整版本号精确安装。

```powershell
git clone https://github.com/yanhuo218/yanhuo-scoop-apps.git
Set-Location .\yanhuo-scoop-apps
.\install.ps1 -App 软件名 -List
.\install.ps1 -App 软件名 -Version 16
.\install.ps1 -App 软件名 -Version 16.2.3
```

已经有仓库副本时，进入该目录后先运行 `git pull`，再执行脚本。示例版本号可替换成目标软件实际收录的版本。

## 同步软件源

本机运行 `scoop update` 获取最新清单。GitHub Actions 每天检查上游 Releases，有符合规则的版本变动时自动提交 `versions.json`（若配置了 `autoUpdateDefault: true`，同时更新 `bucket/` 下的默认清单）。维护者也可以在 Actions 页面手动运行「同步软件版本」，并可选填写单个软件名。

## 添加新软件

新增软件只需两步：

1. 在 `bucket/` 下新增 `<软件名>.json` 默认清单。
2. 在 `version-rules.json` 中添加对应同步规则：

**示例 1：标准 GitHub Releases（从 Release Tag 提取版本、按架构区分资产、自动更新默认清单）**

```json
{
  "example-app": {
    "source": "github-releases",
    "repository": "owner/repo",
    "tagPattern": "^v?(?P<version>[0-9]+\\.[0-9]+\\.[0-9]+)$",
    "assets": {
      "64bit": {
        "pattern": "example-.*-x86_64-windows\\.zip",
        "extractDir": "example-$version-x86_64"
      },
      "arm64": "example-.*-arm64-windows\\.zip"
    },
    "autoUpdateDefault": true
  }
}
```

**示例 2：单 Release 多版本（从资产文件名提取版本、重命名安装程序、手动控制默认版本）**

```json
{
  "vmware-workstation-pro": {
    "source": "github-releases",
    "repository": "201853910/VMwareWorkstation",
    "assets": {
      "64bit": {
        "pattern": "VMware-workstation-full-(?P<version>[0-9]+\\.[0-9]+\\.[0-9]+)-[0-9]+\\.exe",
        "rename": "setup.exe"
      }
    },
    "last32BitMajor": 10,
    "majorMin": 9,
    "majorMax": 17,
    "excludedVersions": ["26H1", "26H2"],
    "autoUpdateDefault": false
  }
}
```

**示例 3：固定最新版跳转链接（`http-redirect`，通过 HEAD 重定向解析真实下载地址与版本号）**

```json
{
  "grok-build": {
    "source": "http-redirect",
    "assets": {
      "64bit": {
        "url": "https://api2.cursor.sh/updates/download/golden/win32-x64-user/cursor/latest",
        "pattern": "GrokBuildUserSetup-x64-(?P<version>[0-9]+\\.[0-9]+\\.[0-9]+)\\.exe",
        "rename": "setup.exe"
      }
    },
    "autoUpdateDefault": true
  }
}
```

常用可选规则字段：`majorMin`、`majorMax`、`excludedVersions`、`includePrerelease`、`maxVersions`、`last32BitMajor`、`autoUpdateDefault`。

本地校验和预览同步命令：

```bash
python3 .github/sync_versions.py --check
python3 .github/sync_versions.py --app <软件名> --dry-run
```

## 许可证

本仓库的文件采用 [MIT 许可证](LICENSE)。各软件的许可证以其上游项目为准。
