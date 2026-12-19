# A100 80GB PCIe after conversion: driver and bring-up

[Русская версия](A100-80GB-DRIVER.ru.md)

> For CMP 170HX cards converted to the **NVIDIA A100 80GB PCIe** identity
> (`10de:20b5`, VBIOS `92.00.A0.00.03`, Subsystem `10de:1533`).
> See also: [hybrid driver](A100-HYBRID-DRIVER.md) · [A100 P2P](P2P-A100.md) · [CMP 80 GiB driver](CMP170HX-80GB-DRIVER-P2P.md)

After conversion (DEVIDA/B = `0x20b5` + A100 VBIOS `92.00.A0.00.03`) the card is a
regular **NVIDIA A100 80GB PCIe** for Linux: the stock NVIDIA driver works without patches.
A custom driver is only needed for the `20c2` Gen3/Gen4 fixes or for HBM overclocking.

## Prerequisites

| Check | Expected |
|---|---|
| `lspci -Dn \| grep 10de` | `10de:20b5` |
| VBIOS (`nvflashk --version`) | `92.00.A0.00.03` |
| `SS_FFMA / FMLA16 / FMLA32 / IMLA0..4` | `0` (SS0/SS1 burned) |
| `FEAT_READOUT_1` (`0x823818`) | `0x40` |
| BIOS | Above 4G on, ReBAR on, CSM off, Secure Boot off |

Without SS0/SS1 the A100 VBIOS throttles CUDA cores.

## Which driver to use

| Path | When |
|---|---|
| **Stock NVIDIA** `610.57.04` / `615.71.09` | A100 card in a normal system — recommended |
| **Hybrid** `0f2e8656` (7.0.0-42) / `526eea479b1b` (7.0.12) | the same system also has CMP 170HX (`20c2`) or needs Gen3 on `20c2` — see [A100-HYBRID-DRIVER.md](A100-HYBRID-DRIVER.md) |
| `615.71.09 a100pro` (NDIV=72) | HBM overclock to 1944 MHz (2233–2234 GB/s) |

## Install the stock driver (Ubuntu)

1. Make sure old patched modules are not loaded (or remove them from
   `/lib/modules/$(uname -r)/updates/`); Secure Boot must be off.
2. Download the official `.run` for the desired version (e.g. `NVIDIA-Linux-x86_64-610.57.04.run`).
3. Install:

```bash
chmod +x NVIDIA-Linux-x86_64-610.57.04.run
sudo ./NVIDIA-Linux-x86_64-610.57.04.run
```

4. `sudo reboot`
5. `nvidia-smi` → **NVIDIA A100 80GB PCIe**, 81920 MiB.

## `/etc/modprobe.d/a100.conf`

```text
options nvidia NVreg_NvLinkDisable=1
options nvidia NVreg_RegistryDwords="ForceP2P=0x11"
```

- `NVreg_NvLinkDisable=1` — required on A100 (removes the `knvlinkCoreShutdown` loop).
- `ForceP2P=0x11` — community-reported; see [P2P-A100.md](P2P-A100.md).

## Verify

```bash
nvidia-smi --query-gpu=name,memory.total,pci.link.gen.current,pci.link.width.current --format=csv
nvidia-smi -q -d MEMORY | grep -A1 "BAR1 Memory"        # expect 131072 MiB
nvcc -O2 -o smcount scripts/smcount.c && ./smcount      # SM per defects
sudo dmesg | grep -cE "NVRM.*Xid"                       # 0
sudo lspci -vv -s <bdf> | grep LnkSta                   # Gen3/Gen4 x16
```

## Notes and limits

- **HBM 1512 MHz** — stock A100 VBIOS clock; 1944 MHz requires `615.71.09 a100pro` with NDIV=72.
- **FP64** — 1/32 (`SS_DP=1`, column fuse untouched).
- **ECC** — not enabled; column fuses untouched, NVML may show `N/A`.
- **Gen3/Gen4** — depends on the board and driver; our 4-card server ran at Gen4 x16.
- **x16** — only after the x16 AC-capacitor mod (see [PCIE-X16-HARDWARE-MOD.md](PCIE-X16-HARDWARE-MOD.md)).
- **Driver version change**: update kernel modules, GSP firmware, userspace and initramfs together —
  otherwise `NVRM: API mismatch` / `Failed to initialize NVML: Driver/library version mismatch`.
