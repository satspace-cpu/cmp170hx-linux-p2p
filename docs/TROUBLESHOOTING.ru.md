# Решение проблем

> 🇷🇺 **Купить в России переделанные карты CMP 170HX:** [объявление на Avito](https://www.avito.ru/voronezh/tovary_dlya_kompyutera/nvidia_cmp170_hx_x16_anlok_80_gb_110_sm_gen4_8492880790)
>
> 🛠️ **Переделать CMP 170HX в России:** [услуга на Avito](https://www.avito.ru/voronezh/nastolnye_kompyutery/nvidia_cmp_170hx_anlok_80_gig_gen4_sm_do_128_8437550194)

[English](TROUBLESHOOTING.md)

Эта страница — для случаев, когда CUDA сообщает о доступности peer access, но скорость низкая,
либо патченный драйвер ведёт себя не так, как ожидалось.

## 1. CUDA говорит, что peer access доступен, но P2P медленнее, чем без P2P

Типичный сломанный результат:

```text
P2P Disabled: ~5.9 GB/s
P2P Enabled:  ~0.3–0.5 GB/s
```

Проверяйте по порядку.

### Убедитесь, что применён mailbox-фикс

В исходниках должно быть:

```c
pKernelBif->pcieP2PType = NV_REG_STR_RM_PCIEP2P_TYPE_DEFAULT;
```

а не принудительный BAR1 по умолчанию.

### Проверьте IOMMU

```bash
cat /proc/cmdline
find /sys/kernel/iommu_groups -maxdepth 1 -mindepth 1 -type d 2>/dev/null | head
```

На проверенной bare-metal системе рабочему P2P требовалось:

```text
intel_iommu=off iommu=off
```

и отсутствие активных IOMMU-групп.

## 2. `nvidia-smi topo -p2p` показывает GNS, NS, TNS или DR

```bash
nvidia-smi topo -p2p r
nvidia-smi topo -p2p w
nvidia-smi topo -p2p p
```

Значения:

- `GNS` — GPU не поддерживается текущим путём драйвера
- `TNS` — топология не поддерживается
- `NS` — не поддерживается
- `DR` — отключено настройкой реестра/драйвера
- `OK` — путь доступен

`OK` необходимо, но недостаточно: после него обязательно замеряйте полосу.

## 3. PCIe-линк не x16 или работает на другой скорости

```bash
sudo lspci -vv -s <GPU_BDF> | grep -E 'LnkCap:|LnkSta:'
```

Проверенный результат CMP 170HX:

```text
LnkCap: Speed 5GT/s, Width x16
LnkSta: Speed 5GT/s, Width x16
```

Если `LnkSta` показывает меньшую ширину — сначала чините железо/линк, потом судите о P2P.

## 4. ACS-редиректы всё ещё активны

Найдите root port над каждой картой через `lspci -t`, затем проверьте ACS:

```bash
sudo lspci -vv -s <ROOT_PORT_BDF> | grep -E 'ACSCap|ACSCtl'
```

На проверенной системе оба root-порта были настроены так, что редиректы запросов и завершений
не были активны. Конкретные порты зависят от материнской платы.

## 5. Падение на `base & RM_PAGE_MASK`

Сломанный mailbox-путь может давать:

```text
Assertion failed: ((base & RM_PAGE_MASK) == 0)
```

Если включить отладочную инструментацию и увидеть:

```text
mailbox=0xffffffffffffffff
baseMask=0xfff
```

значит mailbox выделен неправильно. После mailbox-фикса на проверенной системе:

```text
mailbox=0x0
baseMask=0x0
```

## 6. Модуль загружается, но разблокировка памяти пропала

В этом репозитории лежит только P2P-специфичный фикс. Если вы используете отдельный проект
разблокировки CMP, убедитесь, что P2P-патч наложен на то же дерево исходников и тот же процесс
сборки, что даёт вашу разблокировку памяти.

Не заменяйте рабочий драйвер разблокировки обычной upstream-сборкой NVIDIA.

## 7. Несовпадение версии модуля или ядра

```bash
uname -r
modinfo kernel-open/nvidia.ko | grep -E '^(version|vermagic):'
```

`vermagic` модуля должен совпадать с запущенным ядром.

## 8. Secure Boot блокирует модуль

Если `modprobe nvidia` падает после пересборки своего модуля:

```bash
sudo dmesg | tail -100
```

Secure Boot может требовать подписи модуля или отключения Secure Boot — зависит от дистрибутива.

## 9. P2P работает синтетически, но LLM не ускоряется

Это нормально. `p2pBandwidthLatencyTest` измеряет возможности транспорта, а скорость приложения зависит от:

- стратегии tensor split;
- архитектуры модели;
- размера батча;
- размера контекста;
- частоты синхронизаций;
- планирования ядер;
- того, сколько данных реально ходит между GPU.

Сначала проверьте транспорт CUDA-сэмплом, затем сравнивайте одну и ту же модель и настройки.

## 10. Что приложить к issue на GitHub

```bash
uname -a
cat /proc/cmdline
nvidia-smi
nvidia-smi topo -m
nvidia-smi topo -p2p r
nvidia-smi topo -p2p w
nvidia-smi topo -p2p p
lspci -t
```

Плюс полный вывод `p2pBandwidthLatencyTest` и строки `LnkCap/LnkSta` по каждой карте.

## 11. Драйвер загрузился, но памяти по-прежнему 64 ГиБ

Симптом: `nvidia-smi` показывает `65536 MiB` после установки «80-ГиБ» модуля.

Причины по вероятности:

1. Модуль собран с профилем `8gb` вместо `20C2-HW80`. Проверка:
   `grep -R "20c2-hw80" driver common`, пересобрать с `CMPUNLOCKER_CARD_PROFILE=20C2-HW80`.
2. Из initramfs грузится старый модуль: проверить `modinfo -F srcversion nvidia` и
   `lsinitramfs /boot/initrd.img-$(uname -r) | grep nvidia`, затем
   `sudo depmod -a && sudo update-initramfs -u -k "$(uname -r)"`.
3. Карта не разблокирована аппаратно (фьюзы 64 ГиБ). Нужен read-only дамп:
   `FBP_dis` должен быть `0x840`, `CRC=0x55`, `GFW=0x3ff`.

## 12. Отказы Booter и шторм повторов инициализации (`0x31`, `0x65`)

Симптом: в `dmesg` десятки строк `s_executeBooterUcode_TU102: Booter failed`, карте нужно 5–20 попыток
инициализации, иногда линк остаётся на 2.5 GT/s.

Причины:

1. Модуль собран без Gen3-набора патчей (несоответствие профиля/политики PCIe).
2. Модуль собран в **скопированном** дереве: `.cmd`-файлы Kbuild указывают на исходные пути, объекты
   не пересобираются, и в `.ko` попадает смешанный код. На нашем стенде это дало применение
   HBM-блэклиста ко всем картам и 20+ попыток инициализации.
   Решение: собирать в чистом каталоге сборки либо очистить объекты и проверить
   `strings nvidia.ko | grep HBM_BLACKLIST`.
3. Пересборку делать из **корня исходников** (`make -j modules SYSSRC=/lib/modules/$(uname -r)/build`),
   а не из `kernel-open`: модуль может вообще не перелинковаться.

## 13. P2P молча исчез после экспериментов с гличем (`topo -p2p` = GNS)

P2P-компаньон для 80 ГиБ даёт `gpu_unlock`. Ломают его без ошибок две вещи:

1. `module_blacklist=gpu_unlock`, оставшийся в командной строке ядра после глича.
2. Отсутствие параметров: `gpu_unlock.targets=all gpu_unlock.hbm_governor=0 gpu_unlock.resume=0`.

Проверка: `lsmod | grep gpu_unlock`, `dmesg | grep 'gpu_unlock: stage'`, `nvidia-smi topo -p2p r`.
