# 常用固件的安全更新

在 WRT-CONTAINER 中选择 `x86_jp_skylake` 或 `re_cs_02_ap`。首次验证时关闭
`WRT_CACHE` 和 `WRT_TEST`，仓库、分支和提交覆盖项留空。配置只保留目标和必要选项。
`maintenance/check_config.py` 在 `make defconfig` 后检查实际选包、驱动、文件系统与安全设置。

两套固件都要求 [uhttpd 93b05e0b 或更新版本](https://github.com/openwrt/uhttpd/security/advisories/GHSA-788h-w5m4-j5xv)
和 [iperf3 3.22.2 或更新版本](https://github.com/esnet/iperf/releases/tag/3.22.2)。
升级前限制 LuCI、SSH 和测速服务的访问范围。构建流程不改管理地址、防火墙、SSID 或隧道。

## x86 主路由

核心配方跟随 ImmortalWrt `openwrt-25.12`，保留稳定版的 ubus ABI。
如自行给非 root 进程授予 rpcd 对象访问权限，需重新审查
[ubus ACL](https://github.com/openwrt/rpcd/commit/469d7852316ef692805396d8af744ec43604b842)。
移除已归档且有[未修复漏洞](https://github.com/filebrowser/filebrowser/security/advisories/GHSA-c4fr-5f24-4wrj)的 File Browser 及 LuCI 入口。

`maintenance/packages.py` 只在旧配方版本和 SHA-256 匹配时更新文件。保留较新的上游版本。
当前目标包括 [curl 8.24.0](https://curl.se/docs/CVE-2026-111952.html)、
[libseccomp 2.6.2](https://github.com/seccomp/libseccomp/security/advisories/GHSA-q75f-27j4-2h7j)、
[Docker 29.10.2](https://github.com/moby/moby/releases/tag/docker-v29.10.2)、
containerd 2.4.4 和 runc 1.6.1。Dockerfile 的两处运行时更新来自补丁头列出的 Moby 提交。
保留 CLI 与守护进程的一致性检查、运行时依赖校验及 seccomp。独立运行时版本与
Moby 内部打包的 Go 模块版本分开管理。feed 完成配套升级后即可移除相应回移。

## 京东云 RE-CS-02

保留 VIKINGYFY `f9b0ce7`、五个固定 feed、NSS、双频、EROFS、F2FS 和可选 MAP-E。
`re_cs_02_ap.packages` 控制参与依赖解析的配方，实际内置项由 YAML 和依赖关系决定。

1. 在临时源码树中，`security_updates.py` 从 [ImmortalWrt b84931d5](https://github.com/immortalwrt/immortalwrt/tree/b84931d5b1951dbbf320bb0f5d0c0e8dfbba4948)
   取 12 个用户态组件的配方和补丁。使用 Git 校验固定提交和文件集。保留原版 procd 辅助脚本及 Dropbear 初始化与配置，兼容原系统函数和网桥重建。
   包括 CA 20261130、OpenSSL 3.5.10、mbedTLS 3.6.8、Dropbear 2026.95、libevent 2.1.13、
   uhttpd、ubus、rpcd、procd、libubox、ustream-ssl 和 iwinfo。
2. `maintenance/wireless.py` 给 6.18.55 回移 [TCP 修复](https://git.kernel.org/stable/c/a47406c769f72c070386985488f1c4d057df86b2)，
   保留原 NSS 接口并补 [nat46 长度检查](https://github.com/openwrt/openwrt/security/advisories/GHSA-hrc2-34cc-g8m5)。
   移除 [hostapd 跨频断连回退补丁](https://github.com/openwrt/openwrt/commit/514ed9c98ec03a4ff41d36714aee542d47fc136d)，
   补入 RADIUS 2026-5。内核仍显示 6.18.55，后续仍需验证新版内核及 NSS。
3. `maintenance/ap-feed.patch` 更新 [usteer](https://github.com/openwrt/openwrt/security/advisories/GHSA-3367-p84m-h68p)
   和 Go 1.27.5 配方。更新固定提交时应同时审查这些补丁、文件校验值和测试。
   Go 工具链配方可用不代表 AP 镜像内含 Go 程序。

## 验证

本地运行 `python3 -m unittest discover -s tests -v`。完整构建后，核对 diagnostics 的
`build-inputs.txt`、`security-updates.json`、`full.config` 和固件的 `.manifest`。
缓存键覆盖 YAML、可选包清单和维护目录。升级前备份配置并准备恢复途径。
分台升级后检查网络、DNS、容器、双频漫游、VLAN 隔离及重启持久化。
