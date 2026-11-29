# BAR1 128 ГиБ на 4× аппаратно разблокированных CMP 170HX 80 ГиБ

> 🇷🇺 **Купить в России переделанные карты CMP 170HX:** [объявление на Avito](https://www.avito.ru/voronezh/tovary_dlya_kompyutera/nvidia_cmp170_hx_x16_anlok_80_gb_110_sm_gen4_8492880790)
>
> 🛠️ **Переделать CMP 170HX в России:** [услуга на Avito](https://www.avito.ru/voronezh/nastolnye_kompyutery/nvidia_cmp_170hx_anlok_80_gig_gen4_sm_do_128_8437550194)

[English version](BAR1-128GB-80GB.md)

30 ноября 2026 года на реальном сервере проекта BAR1 был увеличен с 64 МиБ до
**128 ГиБ на каждой из четырёх CMP 170HX**. Карты аппаратно разблокированы до
80 ГиБ методом GA100VFI, имеют PCI ID `10de:20c2` и работают по PCIe Gen4 x16.

Это отдельный экспериментальный путь. Он не является прежним `RMForceStaticBar1`
для 64-ГиБ карт и не предназначен для стоковых CMP 170HX.

## Проверенный результат

```text
GPU:                 4× NVIDIA CMP 170HX, 81920 MiB
PCIe:                16 GT/s x16 (Gen4 x16), все четыре карты
BAR1:                131072 MiB на каждой карте
P2P read/write:      OK во всех 12 направленных парах
P2P one-way:         25.36–25.96 GB/s
P2P bidirectional:   47.59–48.88 GB/s
P2P GPU latency:     2.19–2.26 us
NVIDIA driver:       610.57.04
Kernel:              7.0.12-cmp170bar128test
```

Физическое состояние линка нужно проверять через `lspci`, а не только через
`nvidia-smi`. В этой нестандартной сборке RM показывал Gen3, хотя PCI config
space всех четырёх карт подтверждал:

```text
LnkSta: Speed 16GT/s, Width x16
```

Реальная P2P-скорость также соответствует Gen4 x16.

## Почему обычного параметра драйвера недостаточно

Размер PCI BAR определяется до загрузки NVIDIA RM, во время PCI enumeration.
Если карта при старте объявляет только 64 МиБ, позднее изменение параметра
NVIDIA не даёт ядру возможности заново выделить 128-ГиБ MMIO-окно.

Поэтому рабочая реализация состоит из трёх согласованных частей:

1. ранний PCI quirk для `10de:20c2`, выполняющийся до распределения ресурсов;
2. корректный учёт выравнивания больших bridge windows в PCI allocator;
3. пересборка NVIDIA-модулей и `gpu_unlock` точно под новое ядро.

## Использованные кодировки GA100

Для 128 ГиБ использованы:

```text
NV_XVE_CYA_RESIZE_BAR1:  0x31
NV_XVE_BAR1_CONFIG:      0x8000000B
ReBAR BAR1 size code:    17
```

После записи quirk обязательно читает capability/control обратно. На стенде:

```text
cap  = 0x003ffc00
ctrl = 0x00001101
```

В коде оставлен автоматический fallback на проверенные 64 ГиБ, если код 17 не
принимается устройством. Нельзя вслепую применять эту кодировку к другому PCI
ID или к карте без аппаратной разблокировки.

## Изменения ядра

Изменены два файла дерева Linux `7.0.12`:

```text
drivers/pci/quirks.c
drivers/pci/setup-bus.c
```

Quirk ограничен `PCI_VENDOR_ID_NVIDIA` и device ID `0x20c2`. Он выполняется до
обычного назначения BAR, программирует 128-ГиБ capability/control и проверяет
readback. В `setup-bus.c` расчёт большого bridge window изменён с прибавления
максимума размера/выравнивания на фактическое выравнивание размера:

```diff
- size += max(r_size, align);
+ size += ALIGN(r_size, align);
```

Без этой части allocator мог сначала сообщать `BAR 1 ... failed to assign`,
несмотря на достаточные 64-битные MMIO-окна платформы.

## Сборка и установка

Сначала сохраните рабочее ядро, initramfs, конфигурацию GRUB и все пять модулей
NVIDIA. Новое ядро должно иметь другое имя, чтобы старое осталось доступно для
отката:

```text
старое: 7.0.12-cmp170bar1test
новое:  7.0.12-cmp170bar128test
```

Пример последовательности:

```bash
make olddefconfig
make -j"$(nproc)" modules
make -j"$(nproc)" bzImage
sudo make modules_install
sudo make install
```

Полную сборку лучше выполнять на NVMe: рабочее дерево с объектами занимало
около 31 ГиБ, а сборка на медленном HDD существенно задерживала линковку.

Затем пересоберите все пять NVIDIA Open Kernel Modules `610.57.04` с
`KERNEL_UNAME`, `SYSSRC` и `SYSOUT`, указывающими на новое дерево:

```bash
make -j"$(nproc)" modules \
  KERNEL_UNAME=7.0.12-cmp170bar128test \
  SYSSRC=/path/to/linux-7.0.12-cmp170bar128test \
  SYSOUT=/path/to/linux-7.0.12-cmp170bar128test
```

Установите `nvidia.ko`, `nvidia-modeset.ko`, `nvidia-drm.ko`, `nvidia-uvm.ko`
и `nvidia-peermem.ko` в отдельный каталог нового ядра. Companion-модуль тоже
нужно пересобрать:

```bash
make -C kernel/gpu_unlock \
  KDIR=/path/to/linux-7.0.12-cmp170bar128test -j"$(nproc)"
```

После установки:

```bash
sudo depmod -a 7.0.12-cmp170bar128test
sudo update-initramfs -u -k 7.0.12-cmp170bar128test
sudo update-grub
```

Сначала загрузите новое ядро однократно через GRUB/KVM. Только после успешной
проверки назначайте его постоянным `GRUB_DEFAULT`. На стенде старое ядро и
полный backup сохранены.

## Проверка после перезагрузки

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

На проверенном сервере итоговый `lspci` показал четыре независимых окна:

```text
01:00.0 Region 1: Memory at 2a000000000 [size=128G]
41:00.0 Region 1: Memory at 22000000000 [size=128G]
81:00.0 Region 1: Memory at 1a000000000 [size=128G]
c6:00.0 Region 1: Memory at 12000000000 [size=128G]
```

А NVML для каждой карты:

```text
BAR1 Memory Usage
    Total : 131072 MiB
```

Ранние строки `failed to assign` сами по себе не являются окончательным
результатом: на этом стенде они появлялись во время промежуточного прохода PCI,
после чего финальное распределение успешно назначило все четыре 128-ГиБ окна.
Оценивайте итоговый `lspci`, NVML и работу CUDA после полной загрузки.

## Ограничения и откат

- Платформа должна иметь достаточно 64-битного MMIO address space и отдельные
  подходящие root-port windows.
- Размер в `nvidia-smi` не доказывает исправность: обязательны CUDA/P2P-тесты и
  проверка отсутствия aliasing.
- Не смешивайте этот quirk с 64-ГиБ Static BAR1 и не переносите кодировки на
  `2082` или другие профили.
- При зависании загрузитесь со старого ядра через GRUB, верните старые NVIDIA
  modules/initramfs и выполните `depmod`.
- Прошивка VBIOS, EEPROM и eFuse для внедрения BAR128 не выполнялась.

Связанные материалы: [драйвер 80 ГиБ и P2P](CMP170HX-80GB-DRIVER-P2P.ru.md),
[PCIe Gen4](PCIE-GEN4-2026-11-22.ru.md),
[Static BAR1 для 64 ГиБ](STATIC-BAR1-P2P.ru.md).

