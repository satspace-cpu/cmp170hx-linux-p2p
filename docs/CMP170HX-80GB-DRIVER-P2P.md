# CMP 170HX 80 GiB: NVIDIA 610.57.04 driver, P2P and HBM sensors

> 🇷🇺 **Buy modified CMP 170HX cards in Russia:** [Avito listing](https://www.avito.ru/voronezh/tovary_dlya_kompyutera/nvidia_cmp170_hx_x16_anlok_80_gb_110_sm_gen4_8492880790)
>
> 🛠️ **CMP 170HX modification service in Russia:** [Avito service listing](https://www.avito.ru/voronezh/nastolnye_kompyutery/nvidia_cmp_170hx_anlok_80_gig_gen4_sm_do_128_8437550194)

[Русская версия](CMP170HX-80GB-DRIVER-P2P.ru.md)

This guide documents a configuration **verified on a real server** for CMP 170HX `10de:20c2` cards hardware-unlocked with GA100VFI to 80 GiB. It is not intended for ordinary 8 GiB cards software-unlocked to 64 GiB.

The design deliberately separates responsibilities:

- A dedicated NVIDIA Open Kernel Modules `610.57.04` build owns the 80 GiB geometry and CUDA operation.
- A minimal companion module based on `gpu-unlock 3.0.0-beta` enables P2P permissions and exports HBM temperatures, but **does not change memory geometry, BAR1, PCIe policy, ECC, InfoROM or clocks**.

> Do not install the standard `8gb` profile over a hardware-unlocked 80 GiB card: the public cmpunlocker profile targets 64 GiB. Do not enable the old 64 GiB Static BAR1 path either; with an 80 GiB framebuffer it caused the driver and `nvidia-smi` to hang. A separate early-kernel **128 GiB BAR1** path was validated later and is documented in the [new BAR128 guide](BAR1-128GB-80GB.md).

> **November 26, 2026 update:** the same separated 80 GiB/P2P architecture has now been validated at PCIe Gen4 x16 on four `20c2` cards. The P2P companion was not changed. See the [full Gen4 driver path, boot automation, measurements and graphs](PCIE-GEN4-2026-11-22.md).

> **November 30, 2026 update:** all four cards now expose a `131072 MiB` BAR1 each. All 12 P2P pairs remain functional, measuring 25.36–25.96 GB/s one-way and 47.59–48.88 GB/s bidirectional. See the [encodings, kernel changes, build, verification and rollback procedure](BAR1-128GB-80GB.md).

## Verified result

Current server 19 state, rechecked on December 7, 2026:

- Ubuntu, kernel `7.0.12-cmp170bar128test`;
- NVIDIA Open Kernel Modules `610.57.04`, `20c2-hw80` profile;
- 4× hardware-unlocked CMP 170HX `10de:20c2`, each reporting `81920 MiB`;
- PCIe Gen4 x16: `LnkSta: Speed 16GT/s, Width x16` on every card;
- `131072 MiB` BAR1 per card;
- P2P read/write across all 12 directed pairs;
- HBM stack sensors A–E and `Hottest`.

Measured P2P result:

```text
nvidia-smi topo -p2p r/w: OK across all 12 directed pairs
cudaMemcpyPeer:           PASS
SM remote read/write:     PASS
One-way bandwidth:        25.36–25.96 GB/s
Bidirectional bandwidth:  47.59–48.88 GB/s
GPU latency:              2.19–2.26 us
```

[Full matrix from the latest CUDA P2P test](../results/gen4-bar128-80gb-4gpu-2026-11-30.txt).

The initial two-GPU Gen2 x16 validation measured 5.28–5.30 GB/s one-way and
10.27 GB/s bidirectional and remains a historical baseline. For the current
state, verify physical speed with `lspci`: patched RM can display Gen3 in
`nvidia-smi` while the endpoint is actually trained at Gen4 x16.

## Quick start

```bash
git clone https://github.com/satspace-cpu/cmp170hx-linux-p2p.git
cd cmp170hx-linux-p2p
sudo ./scripts/install-80gb-driver.sh
sudo reboot

# after boot
nvidia-smi --query-gpu=memory.total,pci.link.gen.current,pci.link.width.current --format=csv
nvcc -O2 -o smcount scripts/smcount.c && ./smcount
dmesg -T | grep -E 'late PMA|Booter|Xid' | tail -20
```

## 1. Prerequisites and backup

You need a hardware-unlocked card, KVM or physical recovery access, Secure Boot disabled, matching kernel headers, and the NVIDIA `610.57.04` userspace stack already installed.

Back up all five NVIDIA modules, initramfs and configuration before changing anything:

```bash
KVER="$(uname -r)"
BACKUP="$HOME/cmp170-backup-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$BACKUP/modules" "$BACKUP/config"

for m in nvidia nvidia-modeset nvidia-drm nvidia-uvm nvidia-peermem; do
    p="$(modinfo -n "$m" 2>/dev/null || true)"
    [ -n "$p" ] && cp -a "$p" "$BACKUP/modules/"
done

cp -a /etc/default/grub "$BACKUP/config/" 2>/dev/null || true
cp -a /etc/modprobe.d "$BACKUP/config/" 2>/dev/null || true
cp -a "/boot/initrd.img-$KVER" "$BACKUP/" 2>/dev/null || true
uname -a > "$BACKUP/uname.txt"
nvidia-smi -q > "$BACKUP/nvidia-smi-q.txt"
lspci -nnvv > "$BACKUP/lspci-nnvv.txt"
```

## 2. How `20c2-hw80` differs from the standard `8gb` profile

Our hardware-unlocked `20c2` profile uses:

```text
FBPA CFG1:       0x02779000
MMU/LMR:         0x0000028B
GSP FB length:   0x0000001400000000  (80 GiB)
PCI device ID:   10de:20c2
```

The standard 64 GiB `20c2/8gb` profile uses LMR `0x0000020B` and FB length `0x0000001000000000`. CFG1 remains unchanged because the hardware unlock changes the accessible total, not the size of one FBPA.

A separate profile must keep all of these consistent:

1. CFG1/LMR programmed through SEC2/GSP;
2. `GspStaticConfigInfo.fb_length` and the final FB region;
3. WPR/GSP reserved regions;
4. heap and PMA ranges;
5. absence of 32-bit overflow and overlapping ranges;
6. removal of Static BAR1 and other 64 GiB assumptions.

Changing only the number displayed by `nvidia-smi` is not a memory unlock.

## 3. Build the main 610.57.04 driver

> **Patch set and install script:** [`driver/`](../driver) in this repository is the `20c2-hw80` branch
> (build.sh, VERSION, 14 patches, `common/constants.yaml`, `tools/read-constants.py`).
>
> ```bash
> git clone https://github.com/satspace-cpu/cmp170hx-linux-p2p.git
> cd cmp170hx-linux-p2p
> sudo ./scripts/install-80gb-driver.sh
> sudo reboot
> ```
>
> All five modules must come from the same build.


Use a separate cmpunlocker source tree so the working 64 GiB profile remains untouched. The verified tree provided dedicated `20c2-hw80`, `local-only`, `preserve` and build-only policies:

```bash
cd /path/to/cmpunlocker-61057-20c2-hw80

sudo env \
  CMPUNLOCKER_CARD_PROFILE=20c2-hw80 \
  CMPUNLOCKER_IO_POLICY=local-only \
  CMPUNLOCKER_PCIE_POLICY=preserve \
  CMPUNLOCKER_DRIVER_VERSION=610.57.04 \
  CMPUNLOCKER_BUILD_ONLY=1 \
  ./driver/build.sh
```

These extra profiles and variables belong to the prepared `20c2-hw80` tree;
they may not exist in stock upstream cmpunlocker. Check with
`grep -R "20c2-hw80\|CMPUNLOCKER_IO_POLICY" driver common` before building. If
there is no match, do not substitute the `8gb` profile: that restores 64 GiB
assumptions.

`local-only` keeps Static BAR1 and separate P2P patches out of the main NVIDIA module. `preserve` keeps PCIe experiments out of the first 80 GiB boot.

Verify that all five modules were built:

```bash
find driver -type f \( \
  -name 'nvidia.ko' -o -name 'nvidia-modeset.ko' -o \
  -name 'nvidia-drm.ko' -o -name 'nvidia-uvm.ko' -o \
  -name 'nvidia-peermem.ko' \) -print
```

Install them under `/lib/modules/$(uname -r)/updates/cmpunlocker/`, then run:

```bash
sudo depmod -a
sudo update-initramfs -u -k "$(uname -r)"
sudo reboot
```

If the host actually generates initramfs with dracut, also run:

```bash
sudo dracut --force --kver "$(uname -r)"
```

Verify after boot:

```bash
modinfo -n nvidia
modinfo -F version nvidia
nvidia-smi --query-gpu=pci.bus_id,name,memory.total,uuid,serial --format=csv
dmesg -T | grep -iE 'SEC2_DEBUG|NVRM|Xid|AER' | tail -200
```

`81920 MiB` is expected, but it is only the first check.

## 3a. What the driver contains: patch list

[`driver/patches/`](../driver/patches) holds 14 patches; the order is fixed in
[`driver/build.sh`](../driver/build.sh).

| Patch | Purpose |
|---|---|
| `sec2-postbl-plm-ss-cfg.patch` | SEC2/PLM and speed-select after Booter (includes the `CmpReconfig`-gated SM RECONFIG override) |
| `booter-verify.patch` | Booter load verification (required for 80 GiB) |
| `late-pma.patch` | late PMA extension for 80 GiB |
| `bar0-pramin-clamp.patch` | BAR0 clamp protection |
| `ce-scrub-workarounds.patch` | CE-scrub workarounds |
| `persistent-sw-state.patch` | state policy (`restart-on-close`) |
| `pcie-gen2.patch` | force Gen2 (not used by `20c2-hw80`) |
| `pcie-gen2-probe-retrain.patch` | probe retrain (same) |
| `p2p-bar1-610.patch` | Static BAR1 for the 64 GiB path (skipped in `local-only`) |
| `p2p-cmp170-mailbox-fix.patch` | mailbox P2P fix |
| `name-string.patch` | device name shown by lspci/nvidia-smi |
| `bar1-resize-unlock.patch` | BAR1 resize (skipped in `local-only`) |
| `cmp-sku-mask.patch` | SKU mask |
| `pcie-gen3-disable-forced-gen2.patch` | **not in the default order**: removes forced Gen2, required for Gen3 |

The `20c2-hw80` profile builds with `PCIE_POLICY=preserve` and `IO_POLICY=local-only`:
Gen2 is not forced, Static BAR1 and mailbox are not added to the main module (dangerous for 80 GiB).

Optional: [`driver/optional/hbm-page-retirement/`](../driver/optional/hbm-page-retirement) retires one
defective 64 KiB HBM page (see [HBM page retirement](HBM-PAGE-RETIREMENT.md)).

## 4. Mandatory 80 GiB validation

Memory alone is not the criterion: the SM count must match the fuse dump (110/122/126/128).

```bash
nvcc -O2 -o smcount scripts/smcount.c && ./smcount
```


Before enabling P2P, test one card in isolation:

1. allocate CUDA memory beyond 64 GiB;
2. write different patterns below and above the 40/64/72/79 GiB boundaries;
3. read back and compare;
4. check for aliasing — writing a high address must not change a low address;
5. perform a full-range HBM read/write test;
6. check for Xid/AER after the test.

If the card merely reports `81920 MiB` but the upper range aliases, corrupts data or cannot be allocated, the profile is not working.

## 5. P2P without Static BAR1

The 80 GiB P2P companion is based on `gpu-unlock 3.0.0-beta` at exact upstream commit `50c30a31f92f37d590bc0047c841cb42c22654c4` and this minimal patch:

- [`gpu-unlock-3.0.0-beta-20c2-hw80-p2p.patch`](../patches/gpu-unlock-3.0.0-beta-20c2-hw80-p2p.patch)

The patch creates a separate `GA100 CMP 170HX hw80 P2P companion` family. For `20c2`, it opens only the protected permissions required for P2P. It intentionally omits the stock 64 GiB `cmp170hx_8gb_geometry`, BAR1 resize, PCIe relink, ECC and ROM overrides.

Build it as follows:

```bash
git clone --branch 3.0.0-beta https://github.com/Zagitta/gpu-unlock.git
cd gpu-unlock
git checkout 50c30a31f92f37d590bc0047c841cb42c22654c4
git apply --check --unidiff-zero /path/to/cmp170hx-linux-p2p/patches/gpu-unlock-3.0.0-beta-20c2-hw80-p2p.patch
git apply --unidiff-zero /path/to/cmp170hx-linux-p2p/patches/gpu-unlock-3.0.0-beta-20c2-hw80-p2p.patch

make assets
make -C kernel/gpu_unlock -j"$(nproc)"
```

Upstream gpu-unlock uses the `610.43.03` package only as the source of signed
firmware assets for its companion module. The primary NVIDIA driver on the
verified host remained `610.57.04`.

Install firmware, overrides and the integration for the initramfs generator actually used by the host. Our verified server used dracut:

```bash
sudo make ASSETS="$HOME/.cache/gpu-unlock/assets" \
  install-firmware install-overrides install-dracut

sudo install -D -m 0644 kernel/gpu_unlock/gpu_unlock.ko \
  "/lib/modules/$(uname -r)/updates/gpu-unlock-monitor/gpu_unlock.ko"
sudo depmod -a
```

Use `install-initramfs-tools` instead of `install-dracut` on an initramfs-tools host.

## 6. Boot parameters and target selection

Find each card's PCI address:

```bash
nvidia-smi --query-gpu=pci.bus_id,uuid,serial --format=csv
```

Append the following to the existing `GRUB_CMDLINE_LINUX_DEFAULT` value:

```text
gpu_unlock.targets=0000:81:00.0,0000:82:00.0 gpu_unlock.hbm_governor=0 gpu_unlock.resume=0
```

Replace the BDFs with your own. Moving a card to another slot requires updating this target list.

`hbm_governor=0` leaves HBM clock control to `170tune`. `resume=0` disables the unverified re-unlock-after-suspend path. Temperature sensors remain available.

Apply the boot configuration:

```bash
sudo update-grub
sudo update-initramfs -u -k "$(uname -r)"
# If dracut generates the initramfs:
sudo dracut --force --kver "$(uname -r)"
sudo reboot
```

Do not add:

```text
RMForceStaticBar1=1;RMPcieP2PType=1
```

Those keys belong to the separate verified [64 GiB Static BAR1](STATIC-BAR1-P2P.md) configuration, not the 80 GiB profile.

## 7. Verify P2P and HBM temperatures

Check that the companion ran early enough:

```bash
cat /proc/cmdline
lsmod | grep gpu_unlock
dmesg -T | grep -i gpu_unlock
```

Then inspect P2P capability:

```bash
nvidia-smi topo -m
nvidia-smi topo -p2p r
nvidia-smi topo -p2p w
```

`OK` is necessary but not sufficient. Run a content test that validates `cudaMemcpyPeer`, SM remote read and SM remote write in both directions. Only after those checks pass should `p2pBandwidthLatencyTest` be treated as meaningful.

Check the kernel log after the test:

```bash
dmesg -T | grep -iE 'NVRM|Xid|AER|pcie.*error' | tail -200
```

Install the included HBM sensor helper:

```bash
sudo install -m 0755 scripts/cmp-hbm-temp.sh /usr/local/bin/cmp-hbm-temp
cmp-hbm-temp
```

`Hottest` is the maximum of the real HBM stack sensors, not a separate physical sensor.

## 7a. Gen3 and Gen4 — a later step, not part of the installation

The published `20c2-hw80` driver provides 80 GiB + P2P. Gen3/Gen4 are **not** included:

| Item | Where |
|---|---|
| Gen2 not forced (`preserve`) | driver profile |
| Gen3 | `pcie-gen3-disable-forced-gen2.patch` + [`scripts/cmp-gen3-20c2`](../scripts/cmp-gen3-20c2) |
| Gen4 | optional patch [`driver/optional/gen3-gen4/`](../driver/optional/gen3-gen4) + [`scripts/cmp-gen4-e1-20c2`](../scripts/cmp-gen4-e1-20c2) and [`scripts/cmp-gen4-20c2`](../scripts/cmp-gen4-20c2) |
| Boot automation | [`scripts/cmp170-gen4-all-20c2.sh`](../scripts/cmp170-gen4-all-20c2.sh) + [`systemd/cmp170-gen4.service`](../systemd/cmp170-gen4.service) |

One attempt per card per boot:

```bash
# build and install with Gen3/Gen4
sudo ./scripts/install-80gb-driver.sh --gen34

BDF=0000:81:00.0
sudo ./scripts/cmp-gen3-20c2 "$BDF"
sudo ./scripts/cmp-gen4-e1-20c2 "$BDF" --apply
sudo ./scripts/cmp-gen4-20c2 "$BDF"
```

Details and measurements:

- [PCIe Gen3 status](PCIE-GEN3-STATUS.md)
- [PCIe Gen4 x16: patches, fuses, risks, results](PCIE-GEN4-2026-11-22.md)

**Gen4 risks:** on a dual-socket EPYC, E1 writes to `LINK_CONFIG_0` hung the host in 5 of 15 attempts
(BMC power cycle required); no hangs on the Intel bench. Never run E1/retrain on a busy CUDA/vLLM host,
never loop retries, never touch several cards at once. Keep Gen3 working until Gen4 is proven.

## 7b. SM RECONFIG: up to +4 SMs with `CmpReconfig=1` (optional)

The `20c2-hw80` driver already contains the SM RECONFIG block from
`sec2-postbl-plm-ss-cfg.patch`. During GSP boot the driver can override the
per-GPC TPC mask and re-enable SMs that the fuse floorsweep leaves disabled.
The option is **off by default** and is controlled by a registry DWORD:
`CmpReconfig=1`.

- Only for hardware-unlocked 80 GiB **CMP 170HX `10de:20c2`** cards. A100
  (`20b5`) and 8 GiB cards are not affected.
- Expect up to **+4 SM** (for example 114 -> 118 or 108 -> 112); the result
  depends on the card's defect masks.
- This is a driver-side override: no fuse is burned, the VBIOS is unchanged,
  and it is switched off with `CmpReconfig=0` and a cold boot.
- If your module was built before December 21, 2026, rebuild it with the
  current `sec2-postbl-plm-ss-cfg.patch` (the gated block). Check the module:

```bash
strings /lib/modules/$(uname -r)/updates/cmpunlocker/nvidia.ko | grep -E 'CmpReconfig|SM-RECONFIG'
```

Enable:

```text
# /etc/modprobe.d/cmp-gen3.conf
options nvidia NVreg_EnablePCIeGen3=1 NVreg_RegistryDwords="RmForceEnableGen2=1;RMPcieLinkSpeed=0x5;CmpGen3=1;CmpReconfig=1"
```

```bash
sudo update-initramfs -u -k "$(uname -r)"
sudo reboot
```

Verify:

```bash
sudo dmesg | grep -E 'SM-RECONFIG|OPT_GPC_DISABLE'
nvidia-smi -q | grep -iE 'SM|Xid'
```

Expected: one `SEC2_DEBUG: SM-RECONFIG start OPT_GPC_DISABLE=0x...` line and
8 lines `SEC2_DEBUG: SM-RECONFIG GPCn OVR<-0xff STATUS 0x...->0x...`.
Compare the new SM count with the fuse-plan value (must not exceed +4) and
check that there are no Xid messages.

Rollback: set `CmpReconfig=0` (or remove it) and cold-boot. Fuses and VBIOS
are not changed.

**Warning:** if `nvidia-smi` hangs or an Xid appears after enabling, revert
`CmpReconfig=0` immediately and cold-boot. Do not retry.

## 8. Rollback

If `nvidia-smi` hangs, an Xid appears, or the upper memory aliases/corrupts data:

1. boot through KVM or recovery;
2. remove `gpu_unlock.targets=...` from the kernel command line;
3. restore the five saved NVIDIA modules;
4. remove or replace `gpu_unlock.ko`;
5. run `depmod`, rebuild GRUB/initramfs and reboot.

Do not respond to a hang by adding more register writes, Static BAR1, VBIOS flashing or InfoROM changes.

## Important limits

- This was verified on specific hardware-unlocked `10de:20c2` cards. It does not turn a normal 64 GiB card into an 80 GiB card.
- P2P depends on PCIe topology, root complex, ACS and IOMMU. Validate every directed pair.
- The secure permission path in `gpu-unlock 3.0` is not the historical Mailbox B2 path from this repository. The old path produced a false-positive benchmark; the new path passed content validation.
- Do not enable ECC/InfoROM merely to obtain P2P.
- Both out-of-tree modules must be rebuilt after a kernel update.
- `gpu-unlock 3.0.0-beta` is beta software. Pin the exact commit and preserve a working rollback.

## Related documents

- [HBM page retirement](HBM-PAGE-RETIREMENT.md) — for cards with a defective cell.
- [PCIe Gen3/Gen4](PCIE-GEN4-2026-11-22.md) — next step after a working 80 GiB setup.
- [Troubleshooting](TROUBLESHOOTING.md).

## Sources

- [cmpunlocker](https://github.com/amoghmunikote/cmpunlocker)
- [gpu-unlock 3.0.0-beta](https://github.com/Zagitta/gpu-unlock/tree/3.0.0-beta)
- [Verified Static BAR1 for 64 GiB](STATIC-BAR1-P2P.md)
- [HBM page diagnosis and retirement](HBM-PAGE-RETIREMENT.md)


