# driver/ — build set for the `20c2-hw80` profile (80 GiB)

[Русская версия](README.ru.md)

This is the `cmpunlocker` branch with a separate profile for **hardware-unlocked** CMP 170HX
(`10de:20c2`, 80 GiB). It never writes to the card: it only builds and installs kernel modules.

## Contents

| File | Purpose |
|---|---|
| `VERSION` | driver version (610.57.04) |
| `build.sh` | build: downloads `open-gpu-kernel-modules`, applies patches, sets memory geometry, installs |
| `patches/` | 14 patches (Booter/SEC2, late PMA, BAR0, PCIe, P2P, SKU mask) |
| `patches/pcie-gen3-disable-forced-gen2.patch` | not in the default order; required for Gen3 |
| `patches/a100-20b5-guard.patch` | not in the default order; skips the PCIe block for non-`20c2/2082` IDs so the same build works on converted A100 — see [docs/A100-HYBRID-DRIVER.md](../docs/A100-HYBRID-DRIVER.md) |
| `optional/hbm-page-retirement/` | optional patch that retires one defective 64 KiB page |

Next to this directory: `common/constants.yaml` (profiles and geometry), `tools/read-constants.py`.

## Build and install

```bash
sudo ./scripts/install-80gb-driver.sh          # build + install
sudo ./scripts/install-80gb-driver.sh --build-only
```

Manual:

```bash
sudo env CMPUNLOCKER_DRIVER_VERSION=610.57.04 \
         CMPUNLOCKER_CARD_PROFILE=20C2-HW80 \
         CMPUNLOCKER_IO_POLICY=local-only \
         CMPUNLOCKER_PCIE_POLICY=preserve \
         ./driver/build.sh
```

## Rules

1. Build **from this directory** (`driver/build.sh`); never copy the build tree — Kbuild stores absolute
   paths in `.cmd` files, so a copied tree silently reuses stale objects.
2. After building, verify the expected strings:
   `strings driver/.build/*/kernel-open/nvidia.ko | grep -E "HBM_BLACKLIST|late PMA"`.
3. Install all five modules from the same build.
4. The `8gb` profile is wrong for an 80 GiB card — it returns 64 GiB.

## Links

- [80 GiB driver + P2P](../docs/CMP170HX-80GB-DRIVER-P2P.md)
- [PCIe Gen3/Gen4](../docs/PCIE-GEN4-2026-11-22.md)
- [HBM page retirement](../docs/HBM-PAGE-RETIREMENT.md)
