# Benchmarks

> 🇷🇺 **Buy modified CMP 170HX cards in Russia:** [Avito listing](https://www.avito.ru/voronezh/tovary_dlya_kompyutera/nvidia_cmp170_hx_x16_anlok_80_gb_110_sm_gen4_8492880790)
>
> 🛠️ **CMP 170HX modification service in Russia:** [Avito service listing](https://www.avito.ru/voronezh/nastolnye_kompyutery/nvidia_cmp_170hx_anlok_80_gig_gen4_sm_do_128_8437550194)

All numbers below are from the same dual-CMP 170HX system unless otherwise noted.

> **P2P correction, 2026-09-11:** older Mailbox B2 P2P figures in this file
> are historical and invalid as proof of P2P. A later content test showed that
> the mailbox path did not update peer VRAM. The current verified result is
> documented in [Static BAR1 P2P](STATIC-BAR1-P2P.md).

## Current verified Static BAR1 P2P (GPU1 `82:00.0` ↔ GPU2 `83:00.0`)

| Metric | Before Static BAR1 | Enabled Static BAR1 |
|---|---:|---:|
| CUDA P2P status | `GNS` | `OK` |
| One-way | 5.77–5.88 GB/s fallback | **5.30 GB/s direct P2P** |
| Bidirectional | 8.07–8.23 GB/s fallback | **10.27 GB/s direct P2P** |
| GPU latency | 15.7–18.9 µs | **1.69–1.71 µs** |
| `cuMemcpyPeer`, both directions | unavailable | **PASS** |
| SM remote read/write, both directions | unavailable | **PASS** |

Tested with NVIDIA Open Kernel Modules 610.57.04 on
`7.0.12-cmp170bar1test`, Gen2 x16, 64 GiB BAR1 per GPU, IOMMU off and
NDIV 70. Raw outputs: [correctness](../results/static-bar1-610.57.04-7.0.12-correctness.txt)
and [CUDA sample](../results/static-bar1-610.57.04-7.0.12-p2pBandwidthLatencyTest.txt).

## Hardware and software

```text
GPU0: NVIDIA CMP 170HX 64 GB
GPU1: NVIDIA CMP 170HX 64 GB
PCIe: Gen2 x16 per GPU
Driver: 610.43.03
CUDA UMD: 13.3
Kernel: 7.0.0-29-generic
```

## MMA / Tensor Core unlock verification

A 64 GB memory unlock alone does not prove that the CMP compute throttle is gone. We therefore verified the Tensor Core path independently using both throughput measurements and direct `mma.sync` latency microbenchmarks.

Direct test guide:

- [English — MMA/Tensor unlock verification](MMA-UNLOCK.md)
- [Русский — проверка полного MMA/Tensor unlock](MMA-UNLOCK.ru.md)

### Tensor throughput

| Compute test | GPU0 | GPU1 |
|---|---:|---:|
| TF32 Tensor | 99.82 TFLOPS | 98.06 TFLOPS |
| BF16 Tensor | 201.55 TFLOPS | 198.00 TFLOPS |
| INT8 Tensor | 409.77 TOPS | 403.00 TOPS |

### Direct MMA latency

Measured with `arabel1a/gpu-micro-bench` using:

```bash
~/gpu-micro-bench/bin/tensor_bench 0 10000 1000 20
~/gpu-micro-bench/bin/tensor_bench 1 10000 1000 20
```

| MMA latency test | GPU0 | GPU1 |
|---|---:|---:|
| F16 `mma.sync` | 26.0 cycles | 26.5 cycles |
| BF16 `mma.sync` | 26.0 cycles | 26.5 cycles |
| TF32 `mma.sync` | 26.0 cycles | 26.5 cycles |
| INT8 `mma.sync` | 26.8 cycles | 27.3 cycles |

A throttled CMP 170HX is expected to be around the ~256-cycle regime; our ~26-cycle results directly confirm the full MMA/Tensor compute unlock on both cards.

## HBM clock A/B

We also verified that userspace HBM tuning changes real bandwidth rather than merely changing the NDIV register.

| HBM setting | Global read | Global triad | cudaMemcpy D2D |
|---|---:|---:|---:|
| NDIV 64 / 1728 MHz | 1669.19 GB/s | 1605.24 GB/s | 1584.58 GB/s |
| NDIV 70 / 1890 MHz | 1818.99 GB/s | 1767.93 GB/s | 1756.65 GB/s |

The NDIV 70 run therefore produced roughly a 9–11% real memory-bandwidth increase over stock on this card.

## llama.cpp compute / multi-GPU A/B

Using the same Qwen 3.8 27B BF16 model (50.89 GiB) and the same `llama-bench` build:

```text
1x CMP 170HX:
pp512 = 1141.23 t/s
tg128 =   24.72 t/s

2x CMP 170HX, layer split 50/50:
pp512 = 1842.04 t/s
tg128 =   26.97 t/s
```

The second CMP improved prompt processing by about 61% and single-stream token generation by about 9% on this workload. For `llama-bench`, the correct two-GPU tensor-split syntax is `-ts 50/50`; `50,50` requests two separate benchmark parameter values.

## Historical Mailbox measurements — invalidated by content testing

| Stage | P2P state | 0→1 GB/s | 1→0 GB/s | Bidirectional 0→1 | Bidirectional 1→0 | GPU latency 0→1 | GPU latency 1→0 |
|---|---|---:|---:|---:|---:|---:|---:|
| Early test | Disabled | 5.87 | 5.97 | 8.15 | 8.38 | 21.57 µs | 23.20 µs |
| Early test | Enabled, broken | 0.29 | 0.29 | 0.55 | 0.53 | 1.78 µs | 1.90 µs |
| Mailbox fixed, IOMMU active | Disabled | 5.89 | 5.98 | 8.13 | 8.41 | 62.59 µs | 19.97 µs |
| Mailbox fixed, IOMMU active | Enabled | 0.47 | 0.49 | 0.89 | 0.89 | 1.62 µs | 1.94 µs |
| Final config, IOMMU off | Disabled | 5.88 | 5.94 | 8.06 | 8.32 | 62.67 µs | 17.57 µs |
| Final config, IOMMU off | **Enabled** | **6.46** | **6.69** | **12.90** | **13.18** | **1.65 µs** | **1.59 µs** |

## Historical Bayley BAR1 vs restored Mailbox B2 comparison — Mailbox B2 invalidated

After the original system disk was lost, the driver and the custom
`7.0.12-cmp170bar1test` kernel were rebuilt. The kernel preserves a full 64 GB
BAR1 on both cards; without its BAR/MMIO fix the second card received only
32 GB.

We first validated the current Bayley static-BAR1 implementation, then rebuilt
the faster mailbox path on the same Bayley unlock/Gen2/BAR1/FBPA base. Both
tests used 2× CMP 170HX at Gen2 x16, 64 GB VRAM/BAR1, IOMMU off, ACS redirect
disabled, 300 W and userspace HBM NDIV 70 (1890 MHz).

| P2P implementation | One-way | Bidirectional | GPU latency |
|---|---:|---:|---:|
| Bayley static BAR1 | 5.30 GB/s | 10.28 GB/s | 1.68–1.73 µs |
| Restored Mailbox B2 | **6.69–6.70 GB/s** | **13.37–13.40 GB/s** | **1.54–1.62 µs** |

The restored mailbox path is about 26% faster one-way and about 30% faster
bidirectionally than static BAR1 on this Gen2 x16 host. Four consecutive
mailbox runs were stable. The saved recovery source and procedure are in
[`recovery/mailbox-b2/`](../recovery/mailbox-b2/).

The successful B2 design keeps Bayley's unified memory, Gen2, BAR1 and FBPA
unlock code, enables the P2P capability override, but selects NVIDIA's default
GA100 mailbox protocol instead of forcing `RMPcieP2PType=1`:

```c
pKernelBif->p2pOverride = bCmp170hx ? 0x11 : BIF_P2P_NOT_OVERRIDEN;
pKernelBif->pcieP2PType = NV_REG_STR_RM_PCIEP2P_TYPE_DEFAULT;
```

## Final working P2P result

```text
Unidirectional P2P=Enabled Bandwidth (P2P Writes) Matrix (GB/s)
   D\D     0      1
     0 1671.12   6.46
     1   6.69 1718.92

Bidirectional P2P=Enabled Bandwidth Matrix (GB/s)
   D\D     0      1
     0 1703.93  12.90
     1  13.18 1747.76

P2P=Enabled Latency (P2P Writes) Matrix (us)
   GPU     0      1
     0   2.51   1.65
     1   1.59   2.37
```

## P2P before vs after

Using the final P2P-disabled and P2P-enabled measurements:

| Metric | P2P disabled | Working P2P | Change |
|---|---:|---:|---:|
| 0→1 bandwidth | 5.88 GB/s | 6.46 GB/s | +9.9% |
| 1→0 bandwidth | 5.94 GB/s | 6.69 GB/s | +12.6% |
| Bidirectional 0→1 | 8.06 GB/s | 12.90 GB/s | +60.0% |
| Bidirectional 1→0 | 8.32 GB/s | 13.18 GB/s | +58.4% |
| GPU latency 0→1 | 62.67 µs | 1.65 µs | ~38× lower |
| GPU latency 1→0 | 17.57 µs | 1.59 µs | ~11× lower |

P2P-disabled latency varied considerably between runs, so bandwidth is the more reproducible comparison.

## Important observation

The most misleading state was the early broken P2P setup:

```text
CAN Access Peer: YES
P2P latency: ~1.8 us
P2P bandwidth: ~0.29 GB/s
```

That combination proves why capability and latency alone are not enough to validate P2P. Always check throughput.

## LLM observation

After the final P2P fix, tensor-split inference showed noticeably smoother utilization across both GPUs, with much less oscillation in load. LLM token-per-second measurements remain workload-dependent, so CUDA transport benchmarks and LLM throughput should be treated as complementary measurements rather than interchangeable proof.

## Four-GPU PCIe Gen4 x16 and P2P — 2026-11-26

The project server trained four hardware-unlocked 80 GiB CMP 170HX `10de:20c2` cards at 16 GT/s x16. Pinned 256 MiB host transfers reached **24.17–24.38 GiB/s H2D** and **22.02–22.82 GiB/s D2H**. CUDA P2P was available across all 12 directed pairs: **25.32–26.00 GB/s one-way**, **46.84–48.50 GB/s bidirectional**, and typically **2.20–2.30 µs** GPU peer latency.

After reboot, `cmp170-gen4.service` restored all four Gen4 x16 links and bidirectional P2P measured **47.18–49.11 GB/s**. No new NVRM Xid, uncorrectable AER or PCIe Bus Error was observed.

See the [full bilingual Gen4 report](PCIE-GEN4-2026-11-22.md), [host-transfer graph](images/gen4-host-bandwidth-80gb-2026-11-26.svg), [P2P graph](images/gen4-p2p-80gb-2026-11-26.svg), and [raw output](../results/gen4-80gb-4gpu-2026-11-26.txt).

## Four-GPU Gen4 x16, 80 GiB driver and 128 GiB BAR1 — 2026-11-30

After deploying kernel `7.0.12-cmp170bar128test`, NVIDIA `610.57.04`, the
dedicated `20c2-hw80` profile, and a 128 GiB BAR1 per GPU, all 12 directed P2P
pairs remained available:

```text
one-way P2P:          25.36–25.96 GB/s
bidirectional P2P:    47.59–48.88 GB/s
GPU peer latency:     2.19–2.26 us
```

The read-only state was rechecked on December 7: four `81920 MiB` GPUs, four
`131072 MiB` BAR1 windows, `LnkSta: Speed 16GT/s, Width x16` on every endpoint,
and `nvidia-smi topo -p2p r` returned `OK` for all 12 pairs. The patched RM may
display Gen3 in `nvidia-smi`; physical link state is taken from `lspci`.

See the [BAR128 implementation guide](BAR1-128GB-80GB.md) and
[raw CUDA P2P output](../results/gen4-bar128-80gb-4gpu-2026-11-30.txt).

