# Патчи

[English](README.md)

## `gpu-unlock-3.0.0-beta-20c2-hw80-p2p.patch`

Это минимальное дополнение для P2P и мониторинга HBM для аппаратно
разлоченных карт CMP 170HX на 80 ГиБ (`10de:20c2`). Оно применяется к коммиту
`50c30a31f92f37d590bc0047c841cb42c22654c4` из ветки `3.0.0-beta` репозитория
Zagitta `gpu-unlock`.

В отличие от апстримного рецепта для CMP 170HX, этот профиль не записывает
стандартную геометрию 64 ГиБ `cmp170hx_8gb_geometry`, не изменяет размер BAR1,
не переобучает PCIe, не меняет ECC/InfoROM и не применяет переопределения
частот из ROM. Он открывает только защищённые разрешения P2P и добавляет
переключатель, позволяющий `170tune` сохранить управление частотой HBM:

```bash
git checkout 50c30a31f92f37d590bc0047c841cb42c22654c4
git apply --check --unidiff-zero /path/to/gpu-unlock-3.0.0-beta-20c2-hw80-p2p.patch
git apply --unidiff-zero /path/to/gpu-unlock-3.0.0-beta-20c2-hw80-p2p.patch
```

Используйте его только вместе с отдельным профилем драйвера NVIDIA для 80 ГиБ,
описанным в
[`docs/CMP170HX-80GB-DRIVER-P2P.md`](../docs/CMP170HX-80GB-DRIVER-P2P.md).
Не сочетайте его с `RMForceStaticBar1=1` или `RMPcieP2PType=1`.

## `gpu-unlock-3.0.0-beta-a100-p2p-20b5.patch`

Добавляет профиль A100 в тот же companion `gpu-unlock 3.0.0-beta` (применять **после**
`gpu-unlock-3.0.0-beta-20c2-hw80-p2p.patch`, тот же коммит `50c30a31...`).
Пишет два регистра WPR1 в `ga100_hbm_access` и регистрирует новое семейство
`A100 80GB PCIe hw80 P2P` с `p2p = true` и таблицей handover.

```bash
git apply --unidiff-zero /path/to/gpu-unlock-3.0.0-beta-20c2-hw80-p2p.patch
git apply --unidiff-zero /path/to/gpu-unlock-3.0.0-beta-a100-p2p-20b5.patch
```

С обоими патчами companion `gpu_unlock` включает P2P на A100 80GB PCIe и в смешанных
парах A100↔CMP. Проверенные цифры и порядок: [`docs/P2P-A100.ru.md`](../docs/P2P-A100.ru.md).

## `p2p-cmp170-mailbox-fix.patch`

Это исправление, специфичное для CMP 170HX, найденное при тестировании NVIDIA Open GPU Kernel Modules 610.43.03.

Оно меняет:

```c
pKernelBif->pcieP2PType = NV_REG_STR_RM_PCIEP2P_TYPE_BAR1;
```

на:

```c
pKernelBif->pcieP2PType = NV_REG_STR_RM_PCIEP2P_TYPE_DEFAULT;
```

На тестируемой системе CMP 170HX на базе GA100 принудительное включение BAR1 приводило к тому, что штатная настройка PCIe-мейлбокса пропускалась, хотя путь мейлбокса GM200/GA100 всё равно использовался позже. В результате адрес write-мейлбокса оставался недействительным (`0xffffffffffffffff`).

После этого патча мейлбокс выделялся корректно, а проверка выравнивания на страницу (assertion) исчезла.

## Применение

Из корня соответствующего дерева исходников открытых модулей ядра NVIDIA:

```bash
patch -p1 < /path/to/p2p-cmp170-mailbox-fix.patch
```

## Проверенный порядок

В протестированном дереве разлочки CMP релевантный хвост порядка патчей был таким:

```text
pcie-gen2.patch
pcie-gen2-probe-retrain.patch
pcie-gen2-early-watcher.patch
p2p-bar1-610.patch
p2p-cmp170-mailbox-fix.patch
name-string.patch
```

Исправление мейлбокса намеренно применяется **после** общего P2P-патча, потому что именно этот P2P-патч принудительно включает режим BAR1.

## Отладочный патч

Во время разработки использовался временный локальный отладочный патч, который печатал значения мейлбокса, базового адреса и выравнивания. Для нормальной работы он не нужен и намеренно не включён в набор обязательных production-патчей.

## Совместимость

Проверено только с NVIDIA 610.43.03. В других выпусках смещения в патче или окружающий код могут отличаться. Всегда сначала выполняйте пробный прогон (dry-run) на чистом дереве исходников:

```bash
patch --dry-run -p1 < p2p-cmp170-mailbox-fix.patch
```
