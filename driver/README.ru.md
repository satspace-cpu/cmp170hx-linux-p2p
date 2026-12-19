# driver/ — сборочный набор профиля `20c2-hw80` (80 ГиБ)

[English](README.md)

Это ветка `cmpunlocker` с отдельным профилем для **аппаратно разблокированных** CMP 170HX
(`10de:20c2`, 80 ГиБ). Ничего не пишет в карту: только собирает и устанавливает модули.

## Состав

| Файл | Назначение |
|---|---|
| `VERSION` | версия драйвера (610.57.04) |
| `build.sh` | сборка: скачивает `open-gpu-kernel-modules`, применяет патчи, профиль геометрии, установка |
| `patches/` | 14 патчей (Booter/SEC2, late PMA, BAR0, PCIe, P2P, SKU-маска) |
| `patches/pcie-gen3-disable-forced-gen2.patch` | не входит в порядок по умолчанию; нужен для Gen3 |
| `patches/a100-20b5-guard.patch` | не входит в стандартный порядок; пропускает PCIe-блок для ID, отличных от `20c2/2082`, чтобы сборка работала на сконвертированной A100 — см. [docs/A100-HYBRID-DRIVER.ru.md](../docs/A100-HYBRID-DRIVER.ru.md) |
| `optional/hbm-page-retirement/` | опциональный патч выборочного вывода дефектной 64-КиБ страницы |

Рядом в репозитории: `common/constants.yaml` (профили и геометрия), `tools/read-constants.py`.

## Сборка и установка

```bash
sudo ./scripts/install-80gb-driver.sh          # собрать и установить
sudo ./scripts/install-80gb-driver.sh --build-only
```

Вручную:

```bash
sudo env CMPUNLOCKER_DRIVER_VERSION=610.57.04 \
         CMPUNLOCKER_CARD_PROFILE=20C2-HW80 \
         CMPUNLOCKER_IO_POLICY=local-only \
         CMPUNLOCKER_PCIE_POLICY=preserve \
         ./driver/build.sh
```

## Правила

1. Собирать **из этого каталога** (`driver/build.sh`), не копируя дерево сборки: у Kbuild
   абсолютные пути в `.cmd`, из-за копирования модуль не пересобирается.
2. После сборки проверять, что в модуле есть ожидаемые строки:
   `strings driver/.build/*/kernel-open/nvidia.ko | grep -E "HBM_BLACKLIST|late PMA"`.
3. Все пять модулей ставить из одной сборки.
4. Профиль `8gb` для 80-ГиБ карты не подходит — вернёт 64 ГиБ.

## Ссылки

- [Драйвер 80 ГиБ + P2P](../docs/CMP170HX-80GB-DRIVER-P2P.ru.md)
- [PCIe Gen3/Gen4](../docs/PCIE-GEN4-2026-11-22.ru.md)
- [HBM page retirement](../docs/HBM-PAGE-RETIREMENT.ru.md)
