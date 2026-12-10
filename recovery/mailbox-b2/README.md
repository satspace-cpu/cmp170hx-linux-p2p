# CMP 170HX Mailbox P2P — working B2 build

[Русская версия](README.ru.md)

> 🇷🇺 **Buy modified CMP 170HX cards in Russia:** [Avito listing](https://www.avito.ru/voronezh/tovary_dlya_kompyutera/nvidia_cmp170_hx_x16_anlok_80_gb_110_sm_gen4_8492880790)
>
> 🛠️ **CMP 170HX modification service in Russia:** [Avito service listing](https://www.avito.ru/voronezh/nastolnye_kompyutery/nvidia_cmp_170hx_anlok_80_gig_gen4_sm_do_128_8437550194)

Verified configuration: 2× CMP 170HX, NVIDIA 610.43.03, kernel
`7.0.12-cmp170bar1test`, 64 GiB VRAM and BAR1 per card, PCIe Gen2 x16,
IOMMU off and ACS redirect disabled.

## Result

- P2P one-way: 6.69–6.70 GB/s
- P2P bidirectional: 13.37–13.40 GB/s
- GPU latency: 1.54–1.62 us
- HBM: userspace NDIV 70 / 1890 MHz, stock timings

## What turned out to work

The old patch-stack build `aikitoria 452cec62..9fb65044` under the new kernel
enabled P2P but lost Gen2, the large BAR1 and the FBPA unlock. The working B2 uses
a coherent Bayley base for memory/Gen2/BAR1/FBPA, but changes the P2P protocol choice:

```c
pKernelBif->p2pOverride = bCmp170hx ? 0x11 : BIF_P2P_NOT_OVERRIDEN;
pKernelBif->pcieP2PType = NV_REG_STR_RM_PCIEP2P_TYPE_DEFAULT;
```

`CMPUNLOCK_ENABLE_P2P` is enabled as well. The
`RMForceStaticBar1=1;RMPcieP2PType=1` parameters required by Bayley BAR1 P2P are
not used for Mailbox.

## Source layout

The `source/` directory is the complete cmpunlocker tree that was used, without the
temporary `.build`. NVIDIA open modules 610.43.03 are downloaded by the builder from the
official tag. The additional patch lives in:

```text
source/driver/patches/0012-mailbox-default.patch
```

The builder in the recovery copy stops after producing the `.ko` files and installs
nothing automatically.

## Build

```bash
cd recovery/mailbox-b2/source
sudo env \
  CMPUNLOCKER_DRIVER_VERSION=610.43.03 \
  CMPUNLOCKER_ENABLE_P2P=1 \
  CMPUNLOCKER_MCLK_NDIV= \
  CMPUNLOCKER_MCLK_TIMINGS= \
  ./driver/build.sh
```

Result:

```text
source/driver/.build/open-gpu-kernel-modules-610.43.03/kernel-open/nvidia*.ko
```

Before installing, always check `version`, `vermagic` and keep all five current
modules together with the initrd.

## Switching BAR1 → Mailbox

1. Save the current `nvidia*.ko` and `/boot/initrd.img-$(uname -r)`.
2. Remove `/etc/modprobe.d/cmp170-bayley-p2p.conf` if it sets
   `RMPcieP2PType=1`.
3. Install all five new modules at the same time.
4. Run `depmod` and `update-initramfs`.
5. Reboot the server.

Ready-made script: `install-built-mailbox.sh --yes`. It creates the backup itself and
does not reboot the server.

## Post-boot verification

```bash
nvidia-smi --query-gpu=index,memory.total,persistence_mode,power.limit,pcie.link.gen.current,pcie.link.width.current --format=csv
nvidia-smi -q -d MEMORY | grep -A3 'BAR1 Memory Usage'
sudo 170tune preflight
nvidia-smi topo -p2p r
nvidia-smi topo -p2p w
./p2pBandwidthLatencyTest
```

Expected: 65536 MiB VRAM/BAR1, Gen2 x16, NDIV 70, FBPA masks open and P2P OK.

## Ready-made emergency snapshots on HDD

```text
A Bayley BAR1: A-bayley-current/
B2 Mailbox:    B2-working-mailbox/
```

Each contains five modules, initrd, modinfo, SHA256 and control diagnostics.
