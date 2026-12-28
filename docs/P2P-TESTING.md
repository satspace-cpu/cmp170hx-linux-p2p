# How to test P2P (GPU peer-to-peer) properly

[Русская версия](P2P-TESTING.ru.md)

> "P2P is enabled" is not a result. The result is when data actually arrives from one GPU to another and back,
> and this was verified by content, not just by the `nvidia-smi topo -p2p` flag.

## 1. What counts as "P2P works" (PASS)

The test passes only if all of the following hold:

1. `cudaDeviceCanAccessPeer` = 1 both ways, `cudaDeviceEnablePeerAccess` succeeds both ways.
2. `cudaMemcpyPeer` both ways **with content verification** (fill → copy → sync → memcmp): 0 mismatches.
3. **SM remote read**: a CUDA kernel reads the other GPU's memory and returns correct data.
4. **SM remote write**: a CUDA kernel writes to the other GPU's memory and readback is correct.
5. `p2pBandwidthLatencyTest` (NVIDIA CUDA Samples) — bandwidth close to the link; bidirectional ≈ 2 × one-way.
6. Performance with P2P is clearly higher than with P2P off (otherwise it is host-staged copy, not P2P).
7. No `NVRM: Xid` in `dmesg` after the test.

Items 1–2 and 5 without 3–4 and without memcmp are **not proof**: APIs may return success while data is not delivered.

## 2. Why "topo says OK" proves nothing

- `nvidia-smi topo -m` shows link class (`NV#`, `PIX`, `PXB`, `PHB`, `NODE`, `SYS`); `nvidia-smi topo -p2p r/w/p` shows **capability** (the driver allows it). This is not a data test.
- Known traps:
  - mailbox paths: topology and `p2p` say OK, peer VRAM is not updated (only memcmp catches it);
  - "P2P" actually goes through host memory (D2D) — works, but far slower than the link;
  - ACS/IOMMU on bridges: capability present, peer access fails or is slow;
  - small BAR1 (64M): large allocations cannot be mapped;
  - mixed GPU models (CMP/A100/RTX) need their own drivers/patches;
  - NVLink and PCIe are different paths with different bandwidth.
- Any P2P report without a content check is a report about a flag, not about operation.

## 3. Test order

**0. Inventory.** Record `uname -r`, driver, `nvidia-smi -L`; make sure cards are healthy (no Xid).

**1. Topology and link** (shallow but needed):
```bash
nvidia-smi topo -m
nvidia-smi topo -p2p r ; nvidia-smi topo -p2p w ; nvidia-smi topo -p2p p
lspci -t
lspci -vv -s <BDF> | grep -E 'LnkCap:|LnkSta:'
```
Check IOMMU/ACS and BAR1:
```bash
ls /sys/kernel/iommu_groups | wc -l
lspci -vv | grep -E 'ACSCap:|ACSCtl:'
lspci -vv -s <BDF> | grep 'Region 1'
nvidia-smi -q | grep -A4 'BAR1 Memory Usage'
```
`scripts/check-p2p.sh` does this read-only.

**2. API.** In your own program: `cudaDeviceCanAccessPeer(&ok, A, B)` and `cudaDeviceEnablePeerAccess(B, 0)` both ways; check return codes.

**3. Content check (`cudaMemcpyPeer`).** Fill the source with a pattern (4 KB, 1 MB, 64 MB, 256 MB), `cudaMemcpyPeer`, `cudaDeviceSynchronize`, compare on the destination; repeat the other direction.

**4. SM remote read/write.** Read/write the peer's memory directly from a kernel (not via `cudaMemcpyPeer`): catches PTE/BAR1/route issues.

**5. Speed and latency.** NVIDIA CUDA Samples `p2pBandwidthLatencyTest` (mandatory) + your own pinned-buffer runs (e.g. 256 MiB, 20 iterations). Compare with `cudaDeviceDisablePeerAccess()` (P2P-off): P2P must be much faster.

**6. Logs.** `dmesg | grep -i NVRM`, Xid — 0.

**7. Results** — table per pair (see template below).

## 4. PASS checklist

| Check | PASS |
|---|---|
| `cudaDeviceCanAccessPeer` both ways | 1 |
| `cudaDeviceEnablePeerAccess` both ways | success |
| `cudaMemcpyPeer` A→B, memcmp | 0 mismatches |
| `cudaMemcpyPeer` B→A, memcmp | 0 mismatches |
| SM remote read | correct data |
| SM remote write | value updated correctly |
| `p2pBandwidthLatencyTest` | one-way ≈ link; bidir ≈ 2×one-way |
| P2P-on vs P2P-off | clear win |
| Xid | 0 |

## 5. Reference speeds (from our bench and common sense)

| Link | One-way | Bidirectional | Latency |
|---|---|---|---|
| PCIe Gen4 x16 (16 GT/s) | ~25–26 GB/s | ~47–50 GB/s | ~2.2 µs |
| PCIe Gen3 x16 (8 GT/s) | ~10–13 GB/s | ~19–21 GB/s | ~2–6 µs |
| PCIe Gen2 x16 (5 GT/s) | ~5.3–6.7 GB/s | ~10–13 GB/s | ~1.6–1.7 µs |
| PCIe x8 / x4 | ~½ / ~¼ | ~½ / ~¼ | higher |

Bidirectional is not "2× link": it is the sum of two directions sharing the link. If "bidir" ≈ one-way or everything looks like host-staged D2D (few GB/s on Gen4) — something is wrong with the path.

## 6. Common mistakes

- Checking only `nvidia-smi topo -p2p` and trusting "OK".
- Missing `cudaDeviceSynchronize()` before comparing; comparing not all bytes; forgetting to fill with a pattern.
- Calling `cudaDeviceEnablePeerAccess` on one device only or ignoring return codes.
- Only tiny sizes (miss large-page issues) or a single size (use 4 KB…256 MB range).
- Not testing P2P-off for comparison.
- ACS/IOMMU on PCIe bridges; GPUs behind different root complexes (PXB/SYS).
- BAR1 too small — large `cudaMalloc` cannot be mapped, P2P "fails" with capability OK.
- Mixed cards without required patches: CMP 170HX → A100 needs `gpu_unlock` + patches, otherwise GNS/errors (see below).

## 7. Tools in this repository

- [`scripts/check-p2p.sh`](../scripts/check-p2p.sh) — read-only pre-check (driver, topology, LnkSta, IOMMU, ACS, BAR1, `topo -p2p`).
- [`P2P-A100.md`](P2P-A100.md) — A100↔A100 and A100↔CMP: requirements, results, commands.
- [`P2P-EXPLAINED.md`](P2P-EXPLAINED.md) — why the mailbox path and the flag are insufficient.
- [`P2P-ALTERNATIVE-PATHS.md`](P2P-ALTERNATIVE-PATHS.md) — path comparison (mailbox / Static BAR1 / BAR1-128G / hybrid).
- [`STATIC-BAR1-P2P.md`](STATIC-BAR1-P2P.md) and [`BAR1-128GB-80GB.md`](BAR1-128GB-80GB.md) — BAR1 requirements and measurements.
- [`BENCHMARKS.md`](BENCHMARKS.md) — measurement summary; raw logs in [`results/`](../results/).
- [`INSTALL.md`](INSTALL.md) — build and run CUDA Samples `p2pBandwidthLatencyTest`.
- CMP 170HX: [`CMP170HX-80GB-DRIVER-P2P.md`](CMP170HX-80GB-DRIVER-P2P.md); A100 conversion: [`A100-HYBRID-DRIVER.md`](A100-HYBRID-DRIVER.md), [`A100-80GB-DRIVER.md`](A100-80GB-DRIVER.md).

## 8. Minimal own test (CUDA example)

```cuda
// p2p_content.cu: content check of cudaMemcpyPeer both ways (host check)
#include <cuda_runtime.h>
#include <cstdio>
#include <cstring>
#define CK(x) do { cudaError_t e = (x); if (e != cudaSuccess) { \
    printf("%s: %s
", #x, cudaGetErrorString(e)); return 1; } } while (0)

static int one_way(int src, int dst, size_t n) {
    void *a, *b, *h; int ok = 0;
    CK(cudaSetDevice(src)); CK(cudaMalloc(&a, n));
    CK(cudaSetDevice(dst)); CK(cudaMalloc(&b, n));
    CK(cudaDeviceCanAccessPeer(&ok, src, dst));
    if (!ok) { printf("no peer access %d->%d
", src, dst); return 2; }
    CK(cudaSetDevice(src)); CK(cudaDeviceEnablePeerAccess(dst, 0));
    CK(cudaSetDevice(dst)); CK(cudaDeviceEnablePeerAccess(src, 0));
    CK(cudaSetDevice(src)); CK(cudaMemset(a, 0x5a, n));
    CK(cudaMemcpyPeer(b, dst, a, src, n));
    CK(cudaDeviceSynchronize());
    CK(cudaSetDevice(dst)); h = malloc(n); CK(cudaMemcpy(h, b, n, cudaMemcpyDeviceToHost));
    int bad = 0; for (size_t i = 0; i < n; i++) if (((unsigned char*)h)[i] != 0x5a) { bad++; break; }
    printf("memcpyPeer %d->%d: %s (%zu bytes)
", src, dst, bad ? "FAIL" : "PASS", n);
    free(h); CK(cudaSetDevice(src)); cudaFree(a); CK(cudaSetDevice(dst)); cudaFree(b);
    return bad ? 1 : 0;
}
int main() {
    int n; CK(cudaGetDeviceCount(&n)); if (n < 2) { printf("need >=2 GPUs
"); return 0; }
    int r = 0; r |= one_way(0, 1, 1 << 20); r |= one_way(1, 0, 1 << 20);
    return r;
}
```

> This is a skeleton on purpose: you **must** add host readback + `memcmp` after each
> `cudaMemcpyPeer`/`cudaDeviceSynchronize()`, the reverse direction, SM remote read/write, and
> `p2pBandwidthLatencyTest`.

## 9. Result table template

| Pair (A↔B) | `topo -m` class | `topo -p2p` r/w/p | memcpy A→B / B→A | SM r/w | one-way GB/s | bidir GB/s | latency µs | PASS? |
|---|---|---|---|---|---|---|---|---|
| GPU0↔GPU1 | PIX/PHB/SYS/NV# | ... | 0/0 | OK | ... | ... | ... | ... |

---

*Verified on our bench: A100↔A100, A100↔CMP 170HX, CMP↔CMP (see [P2P-A100.md](P2P-A100.md), [BENCHMARKS.md](BENCHMARKS.md)).*
