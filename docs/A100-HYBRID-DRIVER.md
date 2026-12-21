# Hybrid 610.57.04 driver: one build for CMP 170HX (20c2) and A100 (20b5)

[Русская версия](A100-HYBRID-DRIVER.ru.md)

## What it is

A NVIDIA Open Kernel Modules `610.57.04` build on top of the `20c2-hw80` profile
(80 GiB — see [CMP170HX-80GB-DRIVER-P2P.md](CMP170HX-80GB-DRIVER-P2P.md)) plus **one guard**:
the PCIe block (Gen2/Gen3/Gen4 training) in `kernel_gsp.c` runs only when
`pcieDevId == 0x20C2 || 0x2082`.

For A100 (`0x20b5`) the block is skipped — otherwise the same driver hangs on A100
(`Booter failed ... 0x65`). For CMP (`20c2`) behaviour is unchanged.

Patch: [`driver/patches/a100-20b5-guard.patch`](../driver/patches/a100-20b5-guard.patch)

## Verified builds

| SHA256 (`nvidia.ko`, 12 chars) | Kernel | Where used |
|---|---|---|
| `0f2e8656fd75` | `7.0.0-42-generic` | bench `.4`/`.44` — both CMP and A100 |
| `526eea479b1b` | `7.0.12-cmp170bar128test` | server `.19` |

## Build

1. Build the regular 80 GiB driver:

```bash
sudo ./scripts/install-80gb-driver.sh --build-only
```

2. Apply the guard to the source tree and rebuild the modules:

```bash
SRC=driver/.build/open-gpu-kernel-modules-610.57.04
cd "$SRC"
patch -p1 < "$OLDPWD/driver/patches/a100-20b5-guard.patch"
make -j"$(nproc)" modules SYSSRC=/lib/modules/$(uname -r)/build
```

3. Install the five modules, depmod, initramfs:

```bash
K=$(uname -r); D=/lib/modules/$K/updates/cmpunlocker
sudo mkdir -p "$D"
sudo install -m 0644 kernel-open/nvidia.ko kernel-open/nvidia-modeset.ko \
  kernel-open/nvidia-drm.ko kernel-open/nvidia-uvm.ko kernel-open/nvidia-peermem.ko "$D/"
sudo depmod -a "$K"; sudo update-initramfs -u -k "$K"
```

## Configuration

`/etc/modprobe.d/cmp-gen3.conf`:

```text
options nvidia NVreg_EnablePCIeGen3=1 NVreg_RegistryDwords="RmForceEnableGen2=1;RMPcieLinkSpeed=0x5;CmpGen3=1;CmpReconfig=1"
```

`/etc/modprobe.d/nvlink.conf`:

```text
options nvidia NVreg_NvLinkDisable=1
```

If the system contains CMP cards — `gpu_unlock` (see [CMP170HX-80GB-DRIVER-P2P.md](CMP170HX-80GB-DRIVER-P2P.md)),
GRUB: `gpu_unlock.targets=all gpu_unlock.hbm_governor=0 gpu_unlock.resume=0`.

### SM RECONFIG for CMP cards

`CmpReconfig=1` in the configuration above enables the driver SM RECONFIG
override for the CMP 170HX (`20c2`) cards in a mixed build; it has no effect
on A100 (`20b5`). It can re-enable up to **+4 SMs** on a hardware-unlocked
80 GiB card. Requirements, dmesg verification (`SM-RECONFIG`) and rollback
(`CmpReconfig=0` + cold boot) are described in the
[CMP 170HX 80 GiB driver guide](CMP170HX-80GB-DRIVER-P2P.md) (section 7b).

## Verify

```bash
sha256sum /lib/modules/$(uname -r)/updates/cmpunlocker/nvidia.ko | cut -c1-12
nvidia-smi --query-gpu=index,name,serial,memory.total --format=csv
```

Expected in the same boot: CMP — `CMP 170HX` 81920 MiB, A100 — `A100 80GB PCIe` 81920 MiB.

## Limits

- Build is kernel-specific — rebuild for your `uname -r`.
- Verified on 610.57.04 only.
- The hybrid does not replace the **stock A100 driver**: if there are no CMP cards,
  use stock NVIDIA (see [A100-80GB-DRIVER.md](A100-80GB-DRIVER.md)).
