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

## 许可证

本仓库的文件采用 [MIT 许可证](LICENSE)。各软件的许可证以其上游项目为准。
