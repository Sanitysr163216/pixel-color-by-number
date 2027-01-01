# 用 GitHub 同步手机和电脑

[English](SYNC.md)

设置一次，以后在手机和电脑上就能接着填同一幅作品。你需要一个 GitHub 账号（免费）。

## 1. 建一个私密仓库

登录 GitHub，打开 [新建仓库](https://github.com/new?name=color-number-sync&visibility=private)：

- **Repository name** 填 `color-number-sync`（名字必须一样）
- 一定要选 **Private**（私密），不然别人能看到你的作品
- 点 **Create repository**

## 2. 创建密钥（token）

打开 [创建密钥](https://github.com/settings/personal-access-tokens/new?name=Color+Number+sync&description=Sync+Color+Number+works&expires_in=366&contents=write)，名字、有效期和权限应该已经填好了，你只要：

1. **Repository access** 选 **Only select repositories**，再选 `color-number-sync`
2. 检查 **Permissions** 里 **Contents** 是 **Read and write**，别的都不用加
3. 点 **Generate token**，复制以 `github_pat_` 开头的密钥。它只显示这一次

这个密钥只能读写这一个仓库。它就像密码，**不要发给别人**，也不要放进截图里。

## 3. 在每台设备上连接

打开 Color Number 的 **设置 → 用 GitHub 同步**，粘贴密钥，点 **连接**。手机和电脑各做一次，用同一个密钥。

## 平时怎么用

- **什么时候同步**：打开软件、回到首页、切回软件时，以及每隔一分钟。电脑版退出时也会同步。想马上同步就点 **立即同步**。
- **换设备之前**：在手机上先回到首页，等几秒再切走，这样最后填的格子一定传上去了。
- **没有网络**：照常填色，联网后自动补上。
- **两边都填过同一幅**：一边已经包含另一边的进度时，留下多的那份；否则留下最近填的，另一份存成"副本"。
- **删除作品**：另一台设备上也会删除。如果那边在删除之后又填过，就会留下。
- **不会同步**：设置、隐藏的图片、自己导入的音乐。

## 常见问题

- **密钥过期了**：大约一年后要重新做第 2 步，然后在每台设备上点 **断开**，再用新密钥连接。作品不会丢。
- **设备丢了**：在 GitHub 的 [密钥页面](https://github.com/settings/personal-access-tokens) 删除这个密钥，那台设备就不能再同步了。
- **密钥存在哪里**：只存在你自己的设备上（电脑版在存档文件夹的 `sync.json`，手机版在浏览器里），只会发给 GitHub。
- **彻底删除**：仓库会保留以前的版本，软件里删除的作品在历史记录里还找得到。想彻底删除，就在 GitHub 上删掉整个仓库。
