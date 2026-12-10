# Gen3/Gen4 поверх драйвера 80 ГиБ

[English](README.md)

Опциональный патч, добавляющий в драйвер `610.57.04` Gen3 GSP-блок, селектор `cmp_fuse_gen4`,
runtime-шаг E1 и один безопасный retrain со стороны root port.

| Файл | Назначение |
|---|---|
| `20c2-hw80-gen3-gen4-610.57.04.patch` | накладывается поверх штатного набора из 14 патчей (`kernel_gsp.c`, `kernel_gsp_tu102.c`, `nv-pci.c`) |
| [`scripts/cmp-gen3-20c2`](../../scripts/cmp-gen3-20c2) | поднять линк до Gen3 (8 GT/s) |
| [`scripts/cmp-gen4-e1-20c2`](../../scripts/cmp-gen4-e1-20c2) | read-only проверка / `--apply` инициализация PHY (E1) |
| [`scripts/cmp-gen4-20c2`](../../scripts/cmp-gen4-20c2) | один retrain со стороны root port до Gen4 (16 GT/s) |
| [`scripts/cmp170-gen4-all-20c2.sh`](../../scripts/cmp170-gen4-all-20c2.sh) | автозапуск при загрузке (unit в [`systemd/`](../../systemd)) |

## Установка

```bash
sudo ./scripts/install-80gb-driver.sh --gen34          # сборка + патч + установка
sudo ./scripts/install-80gb-driver.sh --gen34 --build-only
```

Дальше — по одной карте за загрузку:

```bash
BDF=0000:81:00.0
sudo ./scripts/cmp-gen3-20c2 "$BDF"
sudo ./scripts/cmp-gen4-e1-20c2 "$BDF" --apply
sudo ./scripts/cmp-gen4-20c2 "$BDF"
```

## Риски

Запись E1 в `LINK_CONFIG_0` на двухсокетном EPYC в 5 из 15 попыток вешала хост (нужен BMC power cycle).
Не запускать на нагруженном хосте, не повторять в цикле, не трогать несколько карт сразу. Gen3 оставлять
рабочим до подтверждённого Gen4. Подробности: [PCIe Gen3](PCIE-GEN3-STATUS.ru.md) ·
[PCIe Gen4](PCIE-GEN4-2026-11-22.ru.md).
