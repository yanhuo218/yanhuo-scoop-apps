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

先在 `versions.json` 中查看目标软件收录的版本。在仓库目录运行通用脚本。传入大版本号会选取该系列中最新的可用版本，传入完整版本号会选取对应版本。

```powershell
git clone https://github.com/yanhuo218/yanhuo-scoop-apps.git
Set-Location .\yanhuo-scoop-apps
.\install.ps1 -App 软件名 -Version 16
.\install.ps1 -App 软件名 -Version 16.2.3
```

已经有仓库副本时，进入该目录后先运行 `git pull`，再执行脚本。示例版本号可替换成目标软件实际收录的版本。

## 同步软件源

本机运行 `scoop update` 获取最新清单。GitHub Actions 每天检查上游 Releases，有符合规则的版本变动时提交 `versions.json`。维护者也可以在 Actions 页面手动运行「同步软件版本」。

`version-rules.json` 保存上游仓库、允许的大版本范围和 `excludedVersions` 排除名单。定时同步和指定版本安装都应用这些规则。要排除某个软件的当前默认版本，先更新它在 `bucket/` 中的默认清单。

## 许可证

本仓库的文件采用 [MIT 许可证](LICENSE)。各软件的许可证以其上游项目为准。
