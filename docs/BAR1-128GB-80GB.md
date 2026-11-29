# 128 GiB BAR1 on 4× hardware-unlocked 80 GiB CMP 170HX

> 🇷🇺 **Buy modified CMP 170HX cards in Russia:** [Avito listing](https://www.avito.ru/voronezh/tovary_dlya_kompyutera/nvidia_cmp170_hx_x16_anlok_80_gb_110_sm_gen4_8492880790)
>
> 🛠️ **CMP 170HX modification service in Russia:** [Avito service listing](https://www.avito.ru/voronezh/nastolnye_kompyutery/nvidia_cmp_170hx_anlok_80_gig_gen4_sm_do_128_8437550194)

[Русская версия](BAR1-128GB-80GB.ru.md)

On November 30, 2026, the project server was upgraded from a 64 MiB BAR1 to a
**128 GiB BAR1 on each of four CMP 170HX cards**. The cards are hardware-unlocked
to 80 GiB with GA100VFI, use PCI ID `10de:20c2`, and run at PCIe Gen4 x16.

This is a separate experimental path. It is not the older `RMForceStaticBar1`
recipe for 64 GiB cards and is not intended for stock CMP 170HX cards.

## Verified result

```text
GPU:                 4× NVIDIA CMP 170HX, 81920 MiB
PCIe:                16 GT/s x16 (Gen4 x16), all four cards
BAR1:                131072 MiB per card
P2P read/write:      OK across all 12 directed pairs
P2P one-way:         25.36–25.96 GB/s
P2P bidirectional:   47.59–48.88 GB/s
P2P GPU latency:     2.19–2.26 us
NVIDIA driver:       610.57.04
Kernel:              7.0.12-cmp170bar128test
```

Check the physical link with `lspci`, not only `nvidia-smi`. The custom RM build
reported Gen3 while PCI configuration space on all four cards confirmed:

```text
LnkSta: Speed 16GT/s, Width x16
```

The measured P2P bandwidth also matches Gen4 x16.

## Why a driver parameter is not enough

PCI BAR sizing happens before NVIDIA RM loads, during PCI enumeration. If the
card advertises only 64 MiB at boot, changing a late NVIDIA parameter does not
give Linux a chance to reserve a new 128 GiB MMIO window.

The working implementation therefore combines:

1. an early PCI quirk for `10de:20c2`, before resource assignment;
2. correct large bridge-window alignment in the PCI allocator;
3. NVIDIA and `gpu_unlock` modules rebuilt for the exact new kernel.

## GA100 encodings used

```text
NV_XVE_CYA_RESIZE_BAR1:  0x31
NV_XVE_BAR1_CONFIG:      0x8000000B
ReBAR BAR1 size code:    17
```

The quirk reads capability/control back after programming. The verified host
reported:

```text
cap  = 0x003ffc00
ctrl = 0x00001101
```

The implementation retains an automatic fallback to the proven 64 GiB value
if size code 17 is rejected. Do not copy these values to another PCI ID or a
card without the hardware unlock.

## Kernel changes

Two Linux `7.0.12` files were modified:

```text
drivers/pci/quirks.c
drivers/pci/setup-bus.c
```

The quirk is restricted to NVIDIA device `0x20c2`, runs before normal BAR
assignment, programs the 128 GiB capability/control values, and validates the
readback. The large bridge-window calculation was changed from adding the
maximum of size/alignment to aligning the real size:

```diff
- size += max(r_size, align);
+ size += ALIGN(r_size, align);
```

Without this part, the allocator could initially report `BAR 1 ... failed to
assign` even when the platform had sufficient 64-bit MMIO space.

## Build and install

Back up the working kernel, initramfs, GRUB configuration, and all five NVIDIA
modules first. Give the new kernel a distinct release name so rollback remains
available:

```text
old: 7.0.12-cmp170bar1test
new: 7.0.12-cmp170bar128test
```

Example kernel build sequence:

```bash
make olddefconfig
make -j"$(nproc)" modules
make -j"$(nproc)" bzImage
sudo make modules_install
sudo make install
```

Use an NVMe build directory when possible: the populated tree occupied about
31 GiB and linking on a slow HDD added substantial delay.

Rebuild all five NVIDIA Open Kernel Modules `610.57.04` against the new tree:

```bash
make -j"$(nproc)" modules \
  KERNEL_UNAME=7.0.12-cmp170bar128test \
  SYSSRC=/path/to/linux-7.0.12-cmp170bar128test \
  SYSOUT=/path/to/linux-7.0.12-cmp170bar128test
```

Install `nvidia.ko`, `nvidia-modeset.ko`, `nvidia-drm.ko`, `nvidia-uvm.ko`, and
`nvidia-peermem.ko` under the new kernel. Rebuild the companion too:

```bash
make -C kernel/gpu_unlock \
  KDIR=/path/to/linux-7.0.12-cmp170bar128test -j"$(nproc)"
```

Then:

```bash
sudo depmod -a 7.0.12-cmp170bar128test
sudo update-initramfs -u -k 7.0.12-cmp170bar128test
sudo update-grub
```

Boot the new kernel once through GRUB/KVM before making it the permanent
`GRUB_DEFAULT`. The verified host retains the previous kernel and a full backup.

## Post-boot verification

```bash
uname -r
modinfo -n nvidia
modinfo -F vermagic nvidia
nvidia-smi --query-gpu=index,name,memory.total,pci.bus_id --format=csv
nvidia-smi -q | grep -A4 'BAR1 Memory Usage'

for bdf in 01:00.0 41:00.0 81:00.0 c6:00.0; do
  sudo lspci -vv -s "$bdf" | grep -E 'Region 1:|LnkSta:'
done

nvidia-smi topo -p2p r
nvidia-smi topo -p2p w
./p2pBandwidthLatencyTest
```

Final BAR windows on the verified server:

```text
01:00.0 Region 1: Memory at 2a000000000 [size=128G]
41:00.0 Region 1: Memory at 22000000000 [size=128G]
81:00.0 Region 1: Memory at 1a000000000 [size=128G]
c6:00.0 Region 1: Memory at 12000000000 [size=128G]
```

NVML reported on every card:

```text
BAR1 Memory Usage
    Total : 131072 MiB
```

Early `failed to assign` messages are not necessarily the final result. On this
host they occurred during an intermediate PCI pass, after which final resource
assignment produced all four 128 GiB windows. Judge the final `lspci`, NVML,
and CUDA state after boot.

## Limits and rollback

- The platform needs sufficient 64-bit MMIO space and suitable root-port windows.
- A displayed size is not proof of correctness: run CUDA/P2P and aliasing tests.
- Do not mix this quirk with the 64 GiB Static BAR1 path or copy it to `2082`.
- On failure, boot the old kernel in GRUB, restore the old NVIDIA modules and
  initramfs, and run `depmod`.
- This BAR128 implementation did not flash VBIOS/EEPROM or write eFuses.

Related: [80 GiB driver and P2P](CMP170HX-80GB-DRIVER-P2P.md),
[PCIe Gen4](PCIE-GEN4-2026-11-22.md), and
[64 GiB Static BAR1](STATIC-BAR1-P2P.md).

