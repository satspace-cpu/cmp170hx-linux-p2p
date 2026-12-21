# Гибридный драйвер 610.57.04: один комплект для CMP 170HX (20c2) и A100 (20b5)

[English](A100-HYBRID-DRIVER.md)

## Что это

Сборка NVIDIA Open Kernel Modules `610.57.04` на базе профиля `20c2-hw80` (80 ГиБ, см.
[CMP170HX-80GB-DRIVER-P2P.ru.md](CMP170HX-80GB-DRIVER-P2P.ru.md)) + **одна защита**:
PCIe-блок (Gen2/Gen3/Gen4 training) в `kernel_gsp.c` выполняется только при
`pcieDevId == 0x20C2 || 0x2082`.

Для A100 (`0x20b5`) блок пропускается — иначе тот же драйвер на A100 виснет
(`Booter failed ... 0x65`). На CMP (`20c2`) поведение не меняется.

Патч: [`driver/patches/a100-20b5-guard.patch`](../driver/patches/a100-20b5-guard.patch)

## Проверенные сборки

| SHA256 (`nvidia.ko`, 12 символов) | Ядро | Где стоял |
|---|---|---|
| `0f2e8656fd75` | `7.0.0-42-generic` | стенд `.4`/`.44` — и CMP, и A100 |
| `526eea479b1b` | `7.0.12-cmp170bar128test` | сервер `.19` |

## Сборка

1. Соберите обычный 80 ГиБ драйвер:

```bash
sudo ./scripts/install-80gb-driver.sh --build-only
```

2. Примените guard к дереву исходников и пересоберите модули:

```bash
SRC=driver/.build/open-gpu-kernel-modules-610.57.04
cd "$SRC"
patch -p1 < "$OLDPWD/driver/patches/a100-20b5-guard.patch"
make -j"$(nproc)" modules SYSSRC=/lib/modules/$(uname -r)/build
```

3. Установите 5 модулей, depmod, initramfs:

```bash
K=$(uname -r); D=/lib/modules/$K/updates/cmpunlocker
sudo mkdir -p "$D"
sudo install -m 0644 kernel-open/nvidia.ko kernel-open/nvidia-modeset.ko \
  kernel-open/nvidia-drm.ko kernel-open/nvidia-uvm.ko kernel-open/nvidia-peermem.ko "$D/"
sudo depmod -a "$K"; sudo update-initramfs -u -k "$K"
```

## Настройки

`/etc/modprobe.d/cmp-gen3.conf`:

```text
options nvidia NVreg_EnablePCIeGen3=1 NVreg_RegistryDwords="RmForceEnableGen2=1;RMPcieLinkSpeed=0x5;CmpGen3=1;CmpReconfig=1"
```

`/etc/modprobe.d/nvlink.conf`:

```text
options nvidia NVreg_NvLinkDisable=1
```

Если в системе есть CMP-карты — `gpu_unlock` (см. [CMP170HX-80GB-DRIVER-P2P.ru.md](CMP170HX-80GB-DRIVER-P2P.ru.md)),
GRUB: `gpu_unlock.targets=all gpu_unlock.hbm_governor=0 gpu_unlock.resume=0`.

### SM RECONFIG для CMP-карт

`CmpReconfig=1` в конфигурации выше включает драйверный SM RECONFIG для
CMP 170HX (`20c2`) в смешанной сборке; на A100 (`20b5`) он не действует.
На аппаратно разблокированной 80 ГиБ карте он может вернуть до **+4 SM**.
Условия, проверка по dmesg (`SM-RECONFIG`) и откат (`CmpReconfig=0` +
холодная перезагрузка) описаны в
[руководстве по драйверу CMP 170HX 80 ГиБ](CMP170HX-80GB-DRIVER-P2P.ru.md)
(раздел 7b).

## Проверка

```bash
sha256sum /lib/modules/$(uname -r)/updates/cmpunlocker/nvidia.ko | cut -c1-12
nvidia-smi --query-gpu=index,name,serial,memory.total --format=csv
```

Ожидается одна и та же загрузка: CMP — `CMP 170HX` 81920 MiB, A100 — `A100 80GB PCIe` 81920 MiB.

## Ограничения

- Сборка привязана к ядру — собирайте под своё `uname -r`.
- Проверено только на 610.57.04.
- Гибрид не заменяет **штатный драйвер A100**: если CMP в системе нет, используйте
  штатный NVIDIA (см. [A100-80GB-DRIVER.ru.md](A100-80GB-DRIVER.ru.md)).
