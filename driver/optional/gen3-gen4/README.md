# Gen3/Gen4 поверх драйвера 80 ГиБ

[Русская версия](README.ru.md)

Optional patch that adds the Gen3 GSP block, the `cmp_fuse_gen4` selector, the runtime E1 step and a
single safe root-port retrain to the `610.57.04` driver.

| File | Purpose |
|---|---|
| `20c2-hw80-gen3-gen4-610.57.04.patch` | applies on top of the standard 14-patch set (files: `kernel_gsp.c`, `kernel_gsp_tu102.c`, `nv-pci.c`) |
| [`scripts/cmp-gen3-20c2`](../../scripts/cmp-gen3-20c2) | raise the link to Gen3 (8 GT/s) |
| [`scripts/cmp-gen4-e1-20c2`](../../scripts/cmp-gen4-e1-20c2) | read-only check / `--apply` E1 PHY init |
| [`scripts/cmp-gen4-20c2`](../../scripts/cmp-gen4-20c2) | one root-port retrain to Gen4 (16 GT/s) |
| [`scripts/cmp170-gen4-all-20c2.sh`](../../scripts/cmp170-gen4-all-20c2.sh) | boot-time automation (systemd unit in [`systemd/`](../../systemd)) |

## Install

```bash
sudo ./scripts/install-80gb-driver.sh --gen34          # build + patch + install
sudo ./scripts/install-80gb-driver.sh --gen34 --build-only
```

Then, once per card per boot:

```bash
BDF=0000:81:00.0
sudo ./scripts/cmp-gen3-20c2 "$BDF"
sudo ./scripts/cmp-gen4-e1-20c2 "$BDF" --apply
sudo ./scripts/cmp-gen4-20c2 "$BDF"
```

## Risks

E1 writes to `LINK_CONFIG_0` hung a dual-socket EPYC host in 5 of 15 attempts (BMC power cycle required).
Do not run it on a busy host, do not loop retries, do not change several cards at once. Keep Gen3 working
until Gen4 is proven. Details: [PCIe Gen3 status](../../docs/PCIE-GEN3-STATUS.ru.md) ·
[PCIe Gen4](../../docs/PCIE-GEN4-2026-11-22.ru.md).
