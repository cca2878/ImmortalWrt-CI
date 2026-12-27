"""Validate the effective .config after dependency resolution."""


AP = {
    "TARGET_qualcommax": 'y',
    "TARGET_qualcommax_ipq60xx": 'y',
    "TARGET_qualcommax_ipq60xx_DEVICE_jdcloud_re-cs-02": 'y',
    "TOOLCHAINOPTS": 'y',
    "GCC_USE_VERSION_15": 'y',
    "GCC_VERSION": '"15.3.0"',
    "BINUTILS_USE_VERSION_2_46": 'y',
    "BINUTILS_VERSION": '"2.46.1"',
    "CCACHE": 'y',
    "INCLUDE_CONFIG": 'y',
    "TARGET_OPTIMIZATION": '"-O2 -pipe -mcpu=cortex-a53"',
    "KERNEL_CC_OPTIMIZE_FOR_PERFORMANCE": 'y',
    "TARGET_ROOTFS_EROFS": 'y',
    "TARGET_ROOTFS_SQUASHFS": 'n',
    "TARGET_ROOTFS_EXT4FS": 'n',
    "TARGET_EROFS_PCLUSTER_SIZE": '256',
    "KERNEL_EROFS_FS": 'y',
    "TARGET_ROOTFS_INITRAMFS": 'y',
    "TARGET_INITRAMFS_COMPRESSION_ZSTD": 'y',
    "TARGET_ROOTFS_PERSIST_VAR": 'n',
    "ATH11K_NSS_SUPPORT": 'y',
    "ATH11K_THERMAL": 'y',
    "WPA_MBO_SUPPORT": 'y',
    "KERNEL_SKB_RECYCLER": 'y',
    "KERNEL_SKB_RECYCLER_MULTI_CPU": 'y',
    "KERNEL_SKB_RECYCLER_PREALLOC": 'n',
    "LUCI_LANG_zh_Hans": 'y',
    "PKG_ASLR_PIE_REGULAR": 'y',
    "PKG_CC_STACKPROTECTOR_REGULAR": 'y',
    "KERNEL_CC_STACKPROTECTOR_REGULAR": 'y',
    "PKG_FORTIFY_SOURCE_1": 'y',
    "PKG_RELRO_FULL": 'y',
    "PKG_DT_RELR": 'y',
    "USE_LTO": 'n',
    "USE_GC_SECTIONS": 'n',
    "USE_MOLD": 'n',
    "GCC_USE_GRAPHITE": 'n',
}
AP.update(dict.fromkeys(("PACKAGE_" + p for p in """
ca-bundle fstools block-mount kmod-fs-f2fs f2fs-tools losetup uboot-envtools
ath11k-firmware-ipq6018-ddwrt ath11k-firmware-qcn9074-ddwrt ipq-wifi-jdcloud_re-cs-02
kmod-ath11k-ahb kmod-ath11k-pci wpad-openssl kmod-qca-nss-drv kmod-qca-nss-dp
kmod-qca-nss-ecm kmod-qca-ssdk kmod-qca-nss-drv-bridge-mgr kmod-qca-nss-drv-vlan-mgr
kmod-qca-nss-drv-wifi-meshmgr luci-mod-admin-full luci-theme-argon
luci-i18n-base-zh-cn uhttpd uhttpd-mod-ubus libustream-openssl openssl-util dropbear
luci-app-athena-led ethtool ip-bridge ip-full map odhcp6c luci-proto-ipv6
kmod-ip6-tunnel kmod-iptunnel6 kmod-nat46 firewall4 nftables-json iptables-nft
iptables-mod-conntrack-extra luci-app-firewall luci-i18n-firewall-zh-cn iperf3
tcpdump-mini usteer luci-app-usteer luci-i18n-usteer-zh-cn lldpd luci-app-lldpd
luci-i18n-lldpd-zh-cn
""".split()), "y"))
AP.update(dict.fromkeys(("PACKAGE_" + p for p in """
dnsmasq dnsmasq-full odhcpd odhcpd-ipv6only ppp ppp-mod-pppoe luci luci-light
luci-theme-bootstrap luci-app-package-manager default-settings default-settings-chn
docker dockerd containerd mosdns nikki dawn irqbalance sqm-scripts miniupnpd-nftables
fullconenat-sonic luci-app-fullconenat-sonic luci-i18n-fullconenat-sonic-zh-cn
""".split()), "n"))

X86 = {
    "TARGET_x86_64": 'y',
    "TARGET_x86_64_DEVICE_generic": 'y',
    "IPV6": 'y',
    "TARGET_ROOTFS_EROFS": 'y',
    "TARGET_KERNEL_PARTSIZE": '128',
    "TARGET_ROOTFS_PARTSIZE": '1024',
    "GRUB_EFI_IMAGES": 'y',
    "GRUB_TIMEOUT": '"3"',
    "INCLUDE_CONFIG": 'y',
    "PKG_CC_STACKPROTECTOR_STRONG": 'y',
    "KERNEL_CC_STACKPROTECTOR_STRONG": 'y',
    "GCC_USE_VERSION_15": 'y',
    "BINUTILS_USE_VERSION_2_45": 'y',
    "DOCKER_STO_BTRFS": 'y',
    "KERNEL_BTRFS_FS_POSIX_ACL": 'y',
    "KERNEL_PROC_STRIPPED": 'n',
    "KERNEL_CGROUP_BPF": 'y',
    "KERNEL_SECCOMP": 'y',
    "KERNEL_SECCOMP_FILTER": 'y',
}
X86.update(dict.fromkeys(("PACKAGE_" + p for p in """
kmod-mlx4-core kmod-e1000e intel-microcode map kmod-fs-f2fs kmod-fs-btrfs dockerd
adguardhome tailscale zerotier cloudflared luci-ssl-openssl uhttpd uhttpd-mod-ubus
irqbalance luci-app-adguardhome luci-app-tailscale-community luci-app-zerotier
luci-app-cloudflared iperf3
""".split()), "y"))
X86.update(dict.fromkeys(("PACKAGE_" + p for p in """
nginx nginx-ssl nginx-util uwsgi luci-app-nikki mihomo-meta mosdns luci-app-mosdns
sqm-scripts luci-app-sqm filebrowser luci-app-filebrowser-go
luci-i18n-filebrowser-go-zh-cn
""".split()), "n"))


def check_config(profile, text):
    expected = {"re_cs_02_ap": AP, "x86_jp_skylake": X86}[profile]
    actual = dict(line[7:].split("=", 1) for line in text.splitlines()
                  if line.startswith("CONFIG_") and "=" in line)
    errors = [f"CONFIG_{k}: expected {v}, got {actual.get(k, 'n')}"
              for k, v in expected.items() if actual.get(k, "n") != v]
    if profile == "re_cs_02_ap":
        errors.extend(f"CONFIG_{k}: unexpected module" for k, v in actual.items()
                      if k.startswith("PACKAGE_") and v == "m")
    if errors:
        raise ValueError("\n".join(errors))
    return len(expected)
