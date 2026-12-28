# Как правильно тестировать P2P (GPU peer-to-peer)

[English](P2P-TESTING.md)

> «P2P включён» — это не результат. Результат — когда данные реально доходят из одной карты в другую и обратно,
> и это проверено содержимым, а не только флагом `nvidia-smi topo -p2p`.

## 1. Что считается «P2P работает» (PASS)

Тест считается пройденным, только если выполнены все пункты:

1. `cudaDeviceCanAccessPeer` = 1 в обе стороны, `cudaDeviceEnablePeerAccess` без ошибок (в обе стороны).
2. `cudaMemcpyPeer` в обе стороны **с проверкой содержимого** (fill → copy → sync → memcmp): 0 расхождений.
3. **SM remote read**: CUDA-ядро читает память чужой карты — сумма/контрольная сумма верна.
4. **SM remote write**: CUDA-ядро пишет в память чужой карты — после синхронизации значение верное.
5. `p2pBandwidthLatencyTest` (NVIDIA CUDA Samples) — пропускная способность близка к линку; bidirectional ≈ 2 × one-way.
6. Производительность с P2P **заметно выше**, чем с P2P-off (иначе это не P2P, а копирование через хост-память).
7. В `dmesg` нет `NVRM: Xid` после теста.

Пункты 1–2 и 5 без 3–4 и без memcmp — **не доказательство**: бывают случаи, когда API возвращает успех, а данные не доставляются.

## 2. Почему «topo показывает OK» ничего не доказывает

- `nvidia-smi topo -m` показывает тип связи (`NV#`, `PIX`, `PXB`, `PHB`, `NODE`, `SYS`), `nvidia-smi topo -p2p r/w/p` — **capability** (флаг, что драйвер разрешает P2P). Это не проверка данных.
- Известные ловушки:
  - путь через mailbox/ящик: топология и `p2p` показывают OK, а peer-VRAM не обновляется (проверяется только memcmp);
  - «P2P» на самом деле гоняет через хост-память (D2D) — работает, но в разы медленнее, чем линк;
  - ACS/IOMMU на мостах: capability есть, а peer-access не включается или идёт медленно;
  - малый BAR1 (64M) — большие аллокации не отображаются;
  - для разных моделей карт (CMP/A100/RTX) нужны свои драйверы/патчи;
  - NVLink и PCIe — разные пути, их пропускная способность отличается.
- Поэтому: любой отчёт о P2P без проверки содержимого — это «отчёт о наличии флага», а не о работе.

## 3. Порядок тестирования

**0. Инвентарь.** Зафиксировать `uname -r`, драйвер, `nvidia-smi -L`; убедиться, что карты в рабочем состоянии (нет Xid).

**1. Топология и линк** (самое «поверхностное», но нужное):
```bash
nvidia-smi topo -m
nvidia-smi topo -p2p r ; nvidia-smi topo -p2p w ; nvidia-smi topo -p2p p
lspci -t
lspci -vv -s <BDF> | grep -E 'LnkCap:|LnkSta:'
```
Проверить IOMMU/ACS и BAR1:
```bash
ls /sys/kernel/iommu_groups | wc -l
lspci -vv | grep -E 'ACSCap:|ACSCtl:'
lspci -vv -s <BDF> | grep 'Region 1'
nvidia-smi -q | grep -A4 'BAR1 Memory Usage'
```
В репозитории это делает `scripts/check-p2p.sh` (read-only).

**2. API.** В собственной программе: `cudaDeviceCanAccessPeer(&ok, A, B)` и `cudaDeviceEnablePeerAccess(B, 0)` в обе стороны; проверить коды возврата.

**3. Проверка содержимого (`cudaMemcpyPeer`).** Заполнить буфер на A счётчиком/шаблоном (4 КБ, 1 МБ, 64 МБ, 256 МБ), `cudaMemcpyPeer`, `cudaDeviceSynchronize`, сравнить на B; повторить в обратную сторону.

**4. SM remote read/write.** Прочитать/записать память чужой карты прямо из ядра (не через `cudaMemcpyPeer`): это ловит PTE/BAR1/маршрут-специфичные проблемы.

**5. Скорость и задержка.** NVIDIA CUDA Samples `p2pBandwidthLatencyTest` (обязательно) + свои замеры с pinned-буферами (например 256 МиБ, 20 итераций). Сравнить с `cudaDeviceDisablePeerAccess()` (P2P-off): P2P должен быть кратно быстрее.

**6. Логи.** `dmesg | grep -i NVRM`, Xid — 0.

**7. Результат** — таблицей по парам (см. шаблон ниже).

## 4. Чек-лист PASS

| Проверка | PASS |
|---|---|
| `cudaDeviceCanAccessPeer` обе стороны | 1 |
| `cudaDeviceEnablePeerAccess` обе стороны | успех |
| `cudaMemcpyPeer` A→B, memcmp | 0 отличий |
| `cudaMemcpyPeer` B→A, memcmp | 0 отличий |
| SM remote read | верные данные |
| SM remote write | значение изменилось правильно |
| `p2pBandwidthLatencyTest` | one-way ≈ линк; bidir ≈ 2×one-way |
| P2P-on vs P2P-off | заметный выигрыш |
| Xid | 0 |

## 5. Ориентиры по скорости (из наших замеров и здравого смысла)

| Линк | One-way | Bidirectional | Latency |
|---|---|---|---|
| PCIe Gen4 x16 (16 GT/s) | ~25–26 ГБ/с | ~47–50 ГБ/с | ~2.2 мкс |
| PCIe Gen3 x16 (8 GT/s) | ~10–13 ГБ/с | ~19–21 ГБ/с | ~2–6 мкс |
| PCIe Gen2 x16 (5 GT/s) | ~5.3–6.7 ГБ/с | ~10–13 ГБ/с | ~1.6–1.7 мкс |
| PCIe x8 / x4 | ~½ / ~¼ | ~½ / ~¼ | выше |

Двунаправленная — не «2× линка»: это сумма двух направлений, упор в один линк по каждому. Если «bidir» внезапно ≈ one-way или всё выглядит как D2D через хост (единицы ГБ/с при Gen4) — что-то не так с путём.

## 6. Типичные ошибки

- Проверять только `nvidia-smi topo -p2p` и радоваться «OK».
- Не синхронизировать перед сравнением; сравнивать не все байты; забыть заполнить память шаблоном.
- Вызвать `cudaDeviceEnablePeerAccess` только на одном устройстве или не проверить коды.
- Малые размеры (не видят проблем с большими страницами) или один размер (нужен ряд 4КБ…256МБ).
- Не проверить P2P-off для сравнения (не видно, что P2P вообще помогает).
- ACS/IOMMU на PCIe-мостах; карты за разными root-complex (PXB/SYS).
- BAR1 слишком мал — `cudaMalloc` больших объёмов не отображается, P2P «не работает» при верном capability.
- Смешанные карты без нужных патчей: на CMP 170HX → A100 нужны `gpu_unlock` + патчи, иначе `GNS`/ошибки (см. ниже).

## 7. Инструменты в этом репозитории

- [`scripts/check-p2p.sh`](../scripts/check-p2p.sh) — read-only проверка (драйвер, топология, LnkSta, IOMMU, ACS, BAR1, `topo -p2p`).
- [`P2P-A100.ru.md`](P2P-A100.ru.md) — A100↔A100 и A100↔CMP: что нужно, результаты, команды.
- [`P2P-EXPLAINED.ru.md`](P2P-EXPLAINED.ru.md) — почему mailbox-путь и «флаг» недостаточны.
- [`P2P-ALTERNATIVE-PATHS.ru.md`](P2P-ALTERNATIVE-PATHS.ru.md) — сравнение путей (mailbox / Static BAR1 / BAR1-128G / hybrid).
- [`STATIC-BAR1-P2P.ru.md`](STATIC-BAR1-P2P.ru.md) и [`BAR1-128GB-80GB.ru.md`](BAR1-128GB-80GB.ru.md) — требования к BAR1 и замеры.
- [`BENCHMARKS.ru.md`](BENCHMARKS.ru.md) — сводка замеров; сырые логи — в [`results/`](../results/).
- [`INSTALL.ru.md`](INSTALL.ru.md) — сборка и запуск CUDA Samples `p2pBandwidthLatencyTest`.
- CMP 170HX: [`CMP170HX-80GB-DRIVER-P2P.ru.md`](CMP170HX-80GB-DRIVER-P2P.ru.md); A100-конверсия: [`A100-HYBRID-DRIVER.ru.md`](A100-HYBRID-DRIVER.ru.md), [`A100-80GB-DRIVER.ru.md`](A100-80GB-DRIVER.ru.md).

## 8. Минимальный собственный тест (пример, CUDA)

```cuda
// p2p_content.cu: проверка содержимого cudaMemcpyPeer в обе стороны (хост-проверка)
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

> В примере намеренно показан каркас: **обязательно** добавьте `cudaMemcpy` в хост-буфер и `memcmp`
> (или kernel-сумму) после каждого `cudaMemcpyPeer` и `cudaDeviceSynchronize()`, а также обратное
> направление, SM remote read/write и `p2pBandwidthLatencyTest`.

## 9. Шаблон таблицы результатов

| Пара (A↔B) | Признак в `topo -m` | `topo -p2p` r/w/p | memcpy A→B / B→A | SM r/w | one-way, ГБ/с | bidir, ГБ/с | latency, мкс | PASS? |
|---|---|---|---|---|---|---|---|---|
| GPU0↔GPU1 | PIX/PHB/SYS/NV# | ... | 0/0 | OK | ... | ... | ... | ... |

---

*Проверено на нашем стенде: A100↔A100, A100↔CMP 170HX, CMP↔CMP (см. [P2P-A100.ru.md](P2P-A100.ru.md), [BENCHMARKS.ru.md](BENCHMARKS.ru.md)).*
