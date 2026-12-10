# Установка и проверка P2P

[English](INSTALL.md)

> 🇷🇺 **Купить в России переделанные карты CMP 170HX:** [объявление на Avito](https://www.avito.ru/voronezh/tovary_dlya_kompyutera/nvidia_cmp170_hx_x16_anlok_80_gb_110_sm_gen4_8492880790)
>
> 🛠️ **Переделать CMP 170HX в России:** [услуга на Avito](https://www.avito.ru/voronezh/nastolnye_kompyutery/nvidia_cmp_170hx_anlok_80_gig_gen4_sm_do_128_8437550194)

Это руководство охватывает **этап 3** проекта: добавление рабочего CUDA P2P в уже разлоченное дерево драйвера CMP 170HX.

Если ваша карта всё ещё в стоковом состоянии, начните с [UNLOCK.md](UNLOCK.md). Если сначала нужен тюнинг/валидация, читайте [170TUNE.md](170TUNE.md).

## Проверенная конфигурация

- 2× NVIDIA CMP 170HX, по 64 ГБ каждая
- NVIDIA Open GPU Kernel Modules 610.43.03
- ядро Linux 7.0.0-29-generic
- CUDA 13.3
- PCIe Gen2 x16 на каждую GPU
- IOMMU отключён
- ACS redirect отключён на двух соответствующих upstream-портах

Этот репозиторий **не** распространяет проприетарные бинарники NVIDIA.

---

## 1. Начните с заведомо рабочей разлочки

Перед работами по P2P проверьте:

```bash
nvidia-smi
nvidia-smi --query-gpu=index,name,memory.total,pci.bus_id --format=csv
```

Для наших 8-ГБ карт:

```text
NVIDIA CMP 170HX, 65536 MiB
```

Также проверьте загруженный модуль:

```bash
modinfo -n nvidia
modinfo -F version nvidia
```

Не продолжайте, если сама разлочка нестабильна.

---

## 2. Разберитесь с двумя слоями P2P

Рабочая конфигурация состоит из **двух отдельных частей**:

### A. Базовая экспериментальная модификация P2P

Источник, использованный в нашем эксперименте:

https://github.com/aikitoria/open-gpu-kernel-modules/tree/610.43.03-p2p

Комбинированное изменение P2P, которое мы использовали, основано на коммите:

```text
9fb65044  Combined P2P mod based on the one by geohot, 5090 support by nimlgen, NVLink support by valdemardi
```

### B. Исправление mailbox для CMP/GA100 из этого репозитория

```text
patches/p2p-cmp170-mailbox-fix.patch
```

Одна только базовая модификация P2P заставляла CUDA сообщать о peer access, но на нашем пути CMP/GA100 адрес mailbox оставался некорректным и пропускная способность была сломана. Поэтому исправление mailbox применяется **после** базовой модификации P2P.

---

## 3. Сгенерируйте базовый патч P2P для 610.43.03

Мы получили отдельный патч из upstream-ветки P2P, сравнив стоковый коммит 610.43.03 с комбинированным коммитом P2P.

Пример:

```bash
cd /tmp

git clone -b 610.43.03-p2p \
  https://github.com/aikitoria/open-gpu-kernel-modules.git \
  ogkm-610-p2p

cd ogkm-610-p2p

git log --oneline --decorate -15
```

В ветке, использованной для нашего теста, стоковый 610.43.03 — это коммит `452cec62`, а комбинированное изменение P2P — `9fb65044`.

Сгенерируйте патч:

```bash
git diff 452cec62 9fb65044 > /tmp/p2p-bar1-610.patch
```

Проверьте его перед использованием:

```bash
ls -lh /tmp/p2p-bar1-610.patch
head -40 /tmp/p2p-bar1-610.patch
```

> ID коммитов закреплены здесь потому, что именно это мы и тестировали. Если upstream-история изменится, внимательно сравните текущую ветку, а не подставляйте хеши вслепую.

---

## 4. Добавьте базовый патч P2P в свою сборку cmpunlocker

В тестовой системе использовалось рабочее дерево `cmpunlocker`, и патч P2P был добавлен в стек патчей его драйвера.

Пример клонирования:

```bash
git clone https://github.com/amoghmunikote/cmpunlocker.git
cd cmpunlocker
```

Скопируйте сгенерированный патч:

```bash
cp /tmp/p2p-bar1-610.patch driver/patches/
```

Скопируйте также патч mailbox для CMP из этого репозитория:

```bash
cp /path/to/cmp170hx-linux-p2p/patches/p2p-cmp170-mailbox-fix.patch \
   driver/patches/
```

Если вы ведёте разработку/отладку, необязательный патч с отладочной инструментацией можно разместить после него. Обычным пользователям отладочный патч не нужен.

### Порядок патчей, использованный в нашей системе

Наш рабочий порядок был таким:

```text
sec2-postbl-plm-ss-cfg.patch
booter-verify.patch
late-pma.patch
bar0-pramin-clamp.patch
ce-scrub-workarounds.patch
persistent-sw-state.patch
pcie-gen2.patch
pcie-gen2-probe-retrain.patch
pcie-gen2-early-watcher.patch
p2p-bar1-610.patch
p2p-cmp170-mailbox-fix.patch
name-string.patch
```

Для отладочной сборки:

```text
p2p-bar1-610.patch
p2p-cmp170-mailbox-fix.patch
p2p-cmp170-debug.patch
name-string.patch
```

Если в вашей текущей ревизии cmpunlocker другой список патчей, **не перезаписывайте его вслепую**. Сохраняйте существующие патчи разлочки в их upstream-порядке, а базовый P2P + исправление mailbox размещайте в конце стека — после работ по PCIe/Gen2 и перед косметическими изменениями name-string.

---

## 5. Пробный прогон патчей перед сборкой

Настоятельно рекомендуется чистый dry-run.

Скачайте/распакуйте исходники NVIDIA Open GPU Kernel Modules точно той версии, что соответствует драйверу, примените существующие патчи cmpunlocker по порядку, затем:

```bash
patch --dry-run -p1 < /path/to/p2p-bar1-610.patch
patch --dry-run -p1 < /path/to/p2p-cmp170-mailbox-fix.patch
```

Не должно быть ни неудачных хунков, ни файлов `.rej`.

---

## 6. Соберите пропатченные модули

Если вы используете собственную систему сборки cmpunlocker, после добавления патчей применяйте её обычную команду установки/сборки.

Для вручную подготовленного дерева Open GPU Kernel Modules:

```bash
make modules -j$(nproc)
```

Проверьте результат:

```bash
modinfo kernel-open/nvidia.ko | grep -E '^(version|srcversion|vermagic):'
```

`vermagic` должен совпадать с работающим ядром.

---

## 7. Сделайте резервную копию рабочих модулей перед заменой

Найдите пути активных сейчас модулей:

```bash
modinfo -n nvidia
modinfo -n nvidia_uvm
modinfo -n nvidia_modeset
modinfo -n nvidia_drm
modinfo -n nvidia_peermem
```

В нашей системе они лежат в:

```text
/lib/modules/$(uname -r)/updates/cmpunlocker/
```

Пример резервного копирования:

```bash
sudo mkdir -p /root/nvidia-backup-before-p2p
sudo sh -c 'cp -av /lib/modules/$(uname -r)/updates/cmpunlocker/nvidia*.ko /root/nvidia-backup-before-p2p/'
```

Также запишите хеши:

```bash
sudo sh -c 'sha256sum /root/nvidia-backup-before-p2p/nvidia*.ko'
```

---

## 8. Установите пересобранные модули

Пример для нашей раскладки:

```bash
sudo cp -av \
  kernel-open/nvidia.ko \
  kernel-open/nvidia-uvm.ko \
  kernel-open/nvidia-modeset.ko \
  kernel-open/nvidia-drm.ko \
  kernel-open/nvidia-peermem.ko \
  /lib/modules/$(uname -r)/updates/cmpunlocker/

sudo depmod -a
sudo update-initramfs -u -k "$(uname -r)"
```

После установки перезагрузитесь.

---

## 9. Командная строка ядра: 170tune + IOMMU + ACS

### Требование 170tune

Если вы используете 170tune, сохраните:

```text
iomem=relaxed
```

### Требование P2P в нашей системе на «голом железе»

Здоровая пропускная способность P2P требовала:

```text
intel_iommu=off iommu=off
```

Наша машина также отключала ACS redirect на двух соответствующих upstream-портах:

```text
pci=disable_acs_redir=0000:80:02.0
pci=disable_acs_redir=0000:80:03.0
```

Итоговый пример с **нашей** машины:

```text
GRUB_CMDLINE_LINUX_DEFAULT="quiet splash iomem=relaxed intel_iommu=off iommu=off pci=disable_acs_redir=0000:80:02.0 pci=disable_acs_redir=0000:80:03.0"
```

**Никогда не копируйте эти PCI-адреса вслепую.** Используйте `lspci -t`, чтобы определить собственную топологию.

Примените:

```bash
sudo update-grub
sudo reboot
```

Проверьте:

```bash
cat /proc/cmdline
```

> Отключение IOMMU влияет на изоляцию DMA, виртуализацию и PCI passthrough. Используйте его только если такой компромисс приемлем в вашей системе на «голом железе».

---

## 10. Убедитесь, что IOMMU действительно вне пути данных

Проверьте группы:

```bash
find /sys/kernel/iommu_groups/ -maxdepth 1 -mindepth 1 -type d 2>/dev/null | head
```

В нашей финальной рабочей конфигурации эта команда не вернула ни одной группы.

Также просмотрите сообщения загрузки с соответствующими правами:

```bash
sudo dmesg | grep -Ei 'DMAR|IOMMU' | head -100
```

---

## 11. Проверьте ширину и скорость PCIe

Найдите BDF видеокарт:

```bash
nvidia-smi --query-gpu=index,pci.bus_id --format=csv
```

Затем:

```bash
sudo lspci -vv -s 82:00.0 | grep -E 'LnkCap:|LnkSta:'
sudo lspci -vv -s 83:00.0 | grep -E 'LnkCap:|LnkSta:'
```

Наши карты сообщают:

```text
LnkCap: Speed 5GT/s, Width x16
LnkSta: Speed 5GT/s, Width x16
```

Ваши BDF будут другими.

---

## 12. Проверьте поддержку P2P

```bash
nvidia-smi topo -p2p r
nvidia-smi topo -p2p w
nvidia-smi topo -p2p p
```

Между нашими двумя GPU:

```text
OK
```

Но **не останавливайтесь на этом**. `OK` говорит лишь о том, что драйвер объявляет peer-возможности.

---

## 13. Проверьте фактическую пропускную способность и задержку

Соберите NVIDIA CUDA Samples и запустите `p2pBandwidthLatencyTest`.

В зависимости от ревизии CUDA Samples он может находиться в:

```text
Samples/5_Domain_Specific/p2pBandwidthLatencyTest
```

или:

```text
cpp/5_Domain_Specific/p2pBandwidthLatencyTest
```

Запустите:

```bash
./p2pBandwidthLatencyTest
```

Наш здоровый результат на Gen2 x16:

```text
Unidirectional P2P enabled: 6.46 / 6.69 GB/s
Bidirectional P2P enabled: 12.90 / 13.18 GB/s
GPU latency: 1.59–1.65 us
```

Наблюдавшиеся нами сломанные состояния:

```text
P2P capability visible, but bandwidth only 0.29–0.49 GB/s
```

Именно поэтому пропускная способность — финальное доказательство.

---

## 14. Быстрая диагностика из репозитория

Проверка только на чтение:

```bash
bash scripts/check-p2p.sh
```

Отчёт для передачи другим:

```bash
bash scripts/collect-debug-info.sh
```

---

## Откат

Если модифицированный драйвер не работает, восстановите модули из резервной копии, затем:

```bash
sudo depmod -a
sudo update-initramfs -u -k "$(uname -r)"
sudo reboot
```

Если сбой происходит до того, как вы можете попасть в обычную графическую сессию, используйте консоль/SSH/среду восстановления и восстановите файлы модулей из `/root/nvidia-backup-before-p2p/`.
