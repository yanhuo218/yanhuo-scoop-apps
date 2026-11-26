# yanhuo-scoop-apps

个人维护的 Windows Scoop 软件源。每个软件的安装清单位于 `bucket/` 目录，文件名为 `<软件名>.json`。

## 添加软件源

安装 Scoop 和 Git 后，在 PowerShell 中运行以下命令。访问私有仓库需要配置有读取权限的 GitHub 凭据。

```powershell
scoop bucket add yanhuo-scoop-apps https://github.com/yanhuo218/yanhuo-scoop-apps.git
```

## 查找和安装软件

```powershell
scoop search 软件名
scoop install yanhuo-scoop-apps/软件名
```

将 `软件名` 换成清单的文件名，省略 `.json` 后缀。运行 `scoop update` 同步软件源。

## VMware Workstation Pro

在管理员 PowerShell 中安装。默认版本是 `17.6.4`。

```powershell
scoop install yanhuo-scoop-apps/vmware-workstation-pro
```

在软件源仓库目录使用通用安装脚本。传入大版本号会选择该系列中最新的收录版本，传入完整版本号会安装该版本。各软件的版本数据集中保存在 `versions.json`。

```powershell
.\install.ps1 vmware-workstation-pro        # 17.6.4
.\install.ps1 vmware-workstation-pro 16     # 16 系列最新版本
.\install.ps1 vmware-workstation-pro 16.2.3 # 16.2.3
```

同步范围为 9–17 系列，实际收录的版本见 `versions.json`。下载地址来自 [GitHub Releases](https://github.com/201853910/VMwareWorkstation/releases)。首批安装包的校验值来自 GitHub 资产记录和 [VMware 历史校验值目录](https://github.com/gandli/vmware-downloads/blob/main/data/vmware_downloads.json)。

安装使用 VMware 安装向导。切换版本前先卸载当前版本。通过 Scoop 卸载时，在 VMware 向导中选择「移除」。

## 定时同步软件源

GitHub Actions 每天 22:06（新加坡时间）检查上游 Releases，有符合规则的版本变动时提交 `versions.json`。也可以在 Actions 页面手动运行「同步软件版本」。

- `version-rules.json` 保存上游仓库、允许的大版本范围和 `excludedVersions` 排除名单。指定版本安装也会应用这些规则。要排除当前默认版本，先把默认清单改为其他允许的版本。
- 默认安装版本由 `bucket/` 内的清单指定。传入大版本号时，安装脚本从版本目录选取该系列中最新的可用版本。
- 本机运行 `scoop update` 同步软件源。

## 许可证

本仓库的文件采用 [MIT 许可证](LICENSE)。各软件的许可证以其上游项目为准。
