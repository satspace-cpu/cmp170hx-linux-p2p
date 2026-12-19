# A100 80GB PCIe после конверсии: драйвер и запуск

[English](A100-80GB-DRIVER.md)

> Относится к картам CMP 170HX, переведённым на идентичность **NVIDIA A100 80GB PCIe**
> (`10de:20b5`, VBIOS `92.00.A0.00.03`, Subsystem `10de:1533`).
> См. также: [гибридный драйвер](A100-HYBRID-DRIVER.ru.md) · [P2P для A100](P2P-A100.ru.md) · [драйвер 80 ГиБ для CMP](CMP170HX-80GB-DRIVER-P2P.ru.md)

После конверсии (DEVIDA/B = `0x20b5` + A100 VBIOS `92.00.A0.00.03`) карта для Linux —
обычная **NVIDIA A100 80GB PCIe**: штатный драйвер NVIDIA работает без патчей.
Отдельный драйвер нужен только для Gen3/Gen4-фиксов `20c2` или для разгона HBM.

## Что должно быть готово до установки драйвера

| Проверка | Ожидается |
|---|---|
| `lspci -Dn \| grep 10de` | `10de:20b5` |
| VBIOS (`nvflashk --version`) | `92.00.A0.00.03` |
| `SS_FFMA / FMLA16 / FMLA32 / IMLA0..4` | `0` (SS0/SS1 прожжены) |
| `FEAT_READOUT_1` (`0x823818`) | `0x40` |
| BIOS | Above 4G on, ReBAR on, CSM off, Secure Boot off |

Если SS0/SS1 не прожжены — A100 VBIOS не даст полную скорость compute (CUDA-ядра троттлятся).

## Какой драйвер выбрать

| Путь | Когда использовать |
|---|---|
| **Штатный NVIDIA** `610.57.04` / `615.71.09` | A100-карта в обычной системе — рекомендуемый путь |
| **Гибрид** `0f2e8656` (7.0.0-42) / `526eea479b1b` (7.0.12) | в той же системе есть CMP 170HX (`20c2`) или нужен Gen3 на `20c2` — см. [A100-HYBRID-DRIVER.ru.md](A100-HYBRID-DRIVER.ru.md) |
| `615.71.09 a100pro` (NDIV=72) | разгон HBM: 1944 МГц (2233–2234 ГБ/с), см. `a100pro-hbm-oc` в скилле проекта |

## Установка штатного драйвера (Ubuntu)

1. Убедитесь, что прежние патченые модули не подгружены (или удалите их из
   `/lib/modules/$(uname -r)/updates/`), и что `Secure Boot` выключен.
2. Скачайте официальный `.run` нужной версии (например `NVIDIA-Linux-x86_64-610.57.04.run`).
3. Установите:

```bash
chmod +x NVIDIA-Linux-x86_64-610.57.04.run
sudo ./NVIDIA-Linux-x86_64-610.57.04.run
```

4. `sudo reboot`
5. Проверьте: `nvidia-smi` → **NVIDIA A100 80GB PCIe**, 81920 MiB.

## `/etc/modprobe.d/a100.conf`

```text
options nvidia NVreg_NvLinkDisable=1
options nvidia NVreg_RegistryDwords="ForceP2P=0x11"
```

- `NVreg_NvLinkDisable=1` — обязателен на A100 (убирает цикл `knvlinkCoreShutdown`).
- `ForceP2P=0x11` — по сообществу; P2P-патч для A100 см. в [P2P-A100.ru.md](P2P-A100.ru.md).

## Проверка

```bash
nvidia-smi --query-gpu=name,memory.total,pci.link.gen.current,pci.link.width.current --format=csv
nvidia-smi -q -d MEMORY | grep -A1 "BAR1 Memory"        # ожидается 131072 MiB
nvcc -O2 -o smcount scripts/smcount.c && ./smcount      # SM по дефектам
sudo dmesg | grep -cE "NVRM.*Xid"                       # 0
sudo lspci -vv -s <bdf> | grep LnkSta                   # Gen3/Gen4 x16
```

## Ограничения и заметки

- **HBM 1512 МГц** — штатная частота A100 VBIOS; для 1944 МГц нужен `615.71.09 a100pro` с NDIV=72.
- **FP64** — `1/32` (`SS_DP=1`, column-фьюз не трогали).
- **ECC** — не включался; column-фьюзы не тронуты, NVML может показывать `N/A`.
- **Gen3/Gen4** — зависит от платы и драйвера; наш 4-карточный сервер работал в Gen4 x16.
- **x16** — только после аппаратной распайки AC-конденсаторов (см. [PCIE-X16-HARDWARE-MOD.ru.md](PCIE-X16-HARDWARE-MOD.ru.md)).
- **Смена версии драйвера**: обновляйте одновременно модули, GSP firmware, userspace и initramfs —
  иначе `NVRM: API mismatch` / `Failed to initialize NVML: Driver/library version mismatch`.
