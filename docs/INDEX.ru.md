# Указатель документации по CMP 170HX

[English](INDEX.md)

> 🇷🇺 **Купить в России переделанные карты CMP 170HX:** [объявление на Avito](https://www.avito.ru/voronezh/tovary_dlya_kompyutera/nvidia_cmp170_hx_x16_anlok_80_gb_110_sm_gen4_8492880790)
>
> 🛠️ **Переделать CMP 170HX в России:** [услуга на Avito](https://www.avito.ru/voronezh/nastolnye_kompyutery/nvidia_cmp_170hx_anlok_80_gig_gen4_sm_do_128_8437550194)

Этот репозиторий задуман как практическая карта для владельцев CMP 170HX: от только что купленной карты до разблокированной и проверенной многокарточной системы.

## Путь для начинающих

1. **Разблокировать память и вычислительные возможности** — [`UNLOCK.md`](UNLOCK.md) / [Русский](UNLOCK.ru.md)
2. **Аппаратная переделка PCIe x4 → x16** — [`PCIE-X16-HARDWARE-MOD.md`](PCIE-X16-HARDWARE-MOD.md) / [Русский](PCIE-X16-HARDWARE-MOD.ru.md)
3. **Настройка и проверка с 170tune** — [`170TUNE.md`](170TUNE.md) / [Русский](170TUNE.ru.md)
4. **Карты 80 GiB с аппаратной разблокировкой: собрать драйвер и безопасно включить P2P** — [`CMP170HX-80GB-DRIVER-P2P.md`](CMP170HX-80GB-DRIVER-P2P.md) / [Русский](CMP170HX-80GB-DRIVER-P2P.ru.md)
5. **Карты 80 GiB с аппаратной разблокировкой: включить и проверить BAR1 128 GiB** — [`BAR1-128GB-80GB.md`](BAR1-128GB-80GB.md) / [Русский](BAR1-128GB-80GB.ru.md)
6. **Карты 64 GiB: установить и проверить Static BAR1 P2P** — [`STATIC-BAR1-P2P.md`](STATIC-BAR1-P2P.md) / [Русский](STATIC-BAR1-P2P.ru.md)
7. **Посмотреть измеренное влияние NUMA/root complex на Static BAR1 P2P** — [`STATIC-BAR1-P2P.md#three-gpu-numa-root-complex`](STATIC-BAR1-P2P.md#three-gpu-numa-root-complex) / [Русский](STATIC-BAR1-P2P.ru.md#three-gpu-numa-root-complex)
8. **Диагностировать и исключить физическую страницу HBM** — [`HBM-PAGE-RETIREMENT.md`](HBM-PAGE-RETIREMENT.md) / [Русский](HBM-PAGE-RETIREMENT.ru.md)
9. **Разобраться в историческом исследовании mailbox** — [`P2P-EXPLAINED.md`](P2P-EXPLAINED.md)
10. **Сравнить реализации и ограничения P2P** — [`P2P-ALTERNATIVE-PATHS.md`](P2P-ALTERNATIVE-PATHS.md) / [Русский](P2P-ALTERNATIVE-PATHS.ru.md)
11. **Посмотреть измеренные результаты** — [`BENCHMARKS.md`](BENCHMARKS.md)
12. **Решение проблем** — [`TROUBLESHOOTING.md`](TROUBLESHOOTING.md) · [RU](TROUBLESHOOTING.ru.md)
13. **Как правильно тестировать P2P (проверка содержимого, SM remote read/write, пропускная способность)** — [`P2P-TESTING.ru.md`](P2P-TESTING.ru.md) / [English](P2P-TESTING.md)
14. **Сконвертированная A100 80GB PCIe (`20b5`): драйвер, гибрид и P2P** — [`A100-80GB-DRIVER.ru.md`](A100-80GB-DRIVER.ru.md) / [`A100-HYBRID-DRIVER.ru.md`](A100-HYBRID-DRIVER.ru.md) / [`P2P-A100.ru.md`](P2P-A100.ru.md) / [English](A100-80GB-DRIVER.md)


## Перспективные направления / исследования

- **Текущий отчёт по PCIe Gen3 / Gen4 и измерения проекта** — [`PCIE-GEN4-2026-11-22.md`](PCIE-GEN4-2026-11-22.md) / [Русский](PCIE-GEN4-2026-11-22.ru.md)
- **Исторический срез исследований за август 2026** — [`PCIE-GEN3-STATUS.md`](PCIE-GEN3-STATUS.md) / [Русский](PCIE-GEN3-STATUS.ru.md)

Текущий статус проекта: Gen4 x16 (16 GT/s) воспроизведён на четырёх аппаратно разблокированных картах CMP 170HX по 80 GiB. Pinned H2D — 24.17–24.38 GiB/s; работают все 12 направленных пар P2P с двунаправленной пропускной способностью 46.84–48.50 GB/s. Включённый загрузочный сервис восстановил все четыре линии Gen4 и P2P 47.18–49.11 GB/s после перезагрузки.

30 ноября 2026 года все четыре карты были также проверены с BAR1 128 GiB (`131072 MiB` в NVML). Gen4 x16 и все пары P2P остались работоспособными; после BAR128 CUDA-пример показал 25.36–25.96 GB/s в одну сторону, 47.59–48.88 GB/s в обе стороны и задержку GPU 2.19–2.26 us.

## Реализации P2P, отслеживаемые здесь

### Путь для 80 GiB с аппаратной разблокировкой — проверенная сопровождающая схема

Конфигурация на 80 GiB использует выделенный профиль драйвера NVIDIA `20c2-hw80`
вместе с минимальным companion-модулем `gpu-unlock 3.0.0-beta`. Исходный профиль не
изменяет размер BAR1, и его нельзя смешивать с опциями модуля Static BAR1 для 64 GiB.
Необязательный, отдельно описанный путь BAR128 на раннем ядре теперь даёт полное
окно 128 GiB на каждую карту. Peer copy, прямой удалённый read через SM и прямой удалённый
write через SM прошли в обе стороны.

См. [`CMP170HX-80GB-DRIVER-P2P.md`](CMP170HX-80GB-DRIVER-P2P.md) / [Русский](CMP170HX-80GB-DRIVER-P2P.ru.md) и [`BAR1-128GB-80GB.md`](BAR1-128GB-80GB.md) / [Русский](BAR1-128GB-80GB.ru.md).

### Путь Static BAR1 — проверен для 64 GiB

Проверено на паре GPU1↔GPU2 Gen2 x16 в этом репозитории с проверкой содержимого:

```text
5.30 GB/s each way
10.27 GB/s bidirectional
1.69–1.71 us GPU latency
```

См. [`STATIC-BAR1-P2P.md`](STATIC-BAR1-P2P.md) — необработанный вывод и ограничения.

### Путь Mailbox/default — исторический, признан недействительным

Альтернативная реализация поддерживается в:

- <https://github.com/bayley/cmpunlocker>

Старый результат Mailbox B2 оставлен только для исследования/восстановления. Это
не доказательство работающего P2P: последующие проверки содержимого показали, что
память соседней GPU не обновлялась. Для карт 64 GiB практический путь — Static BAR1
выше; для карт 80 GiB с аппаратной разблокировкой используйте отдельное
сопровождающее руководство.

Перед выбором протокольного пути см. [`P2P-ALTERNATIVE-PATHS.md`](P2P-ALTERNATIVE-PATHS.md).

## Апстрим-проекты, за которыми стоит следить

- <https://github.com/amoghmunikote/cmpunlocker>
- <https://github.com/bayley/cmpunlocker>
- <https://github.com/Consensus-Protocol/cmp170hx>
- <https://github.com/cachenetics/170tune>
- <https://github.com/aikitoria/open-gpu-kernel-modules>

Цель этого репозитория — сохранять ссылки, проверенные процедуры, противоречивые результаты и реальные измерения, не делая вид, что каждый экспериментальный метод воспроизводим повсеместно.
