# CMP 170HX 80 ГиБ: отдельный драйвер NVIDIA 610.57.04, P2P и датчики HBM

> 🇷🇺 **Купить в России переделанные карты CMP 170HX:** [объявление на Avito](https://www.avito.ru/voronezh/tovary_dlya_kompyutera/nvidia_cmp170_hx_x16_anlok_80_gb_110_sm_gen4_8492880790)
>
> 🛠️ **Переделать CMP 170HX в России:** [услуга на Avito](https://www.avito.ru/voronezh/nastolnye_kompyutery/nvidia_cmp_170hx_anlok_80_gig_gen4_sm_do_128_8437550194)

[English version](CMP170HX-80GB-DRIVER-P2P.md)

Эта инструкция описывает **проверенную на реальном сервере** конфигурацию для CMP 170HX `10de:20c2`, аппаратно разблокированных методом GA100VFI до 80 ГиБ. Она не предназначена для обычных карт 8 ГБ, программно разлоченных до 64 ГиБ.

Главный принцип: функции разделены между двумя модулями.

- Отдельная сборка NVIDIA Open Kernel Modules `610.57.04` задаёт геометрию 80 ГиБ и управляет CUDA.
- Минимальный companion-модуль на основе `gpu-unlock 3.0.0-beta` открывает P2P и экспортирует температуры HBM, но **не меняет геометрию памяти, BAR1, PCIe, ECC, InfoROM или частоты**.

> Не устанавливайте стандартный профиль `8gb` поверх аппаратной 80-ГиБ карты: в публичном `cmpunlocker` он рассчитан на 64 ГиБ. Не включайте прежний 64-ГиБ Static BAR1: при 80-ГиБ framebuffer он приводил к зависанию драйвера и `nvidia-smi`. Отдельный ранний kernel path для **128-ГиБ BAR1** проверен позже и описан в [новой инструкции BAR128](BAR1-128GB-80GB.ru.md).

> **Обновление 26.11.2026:** эта же разделённая архитектура 80 ГиБ/P2P проверена на четырёх `20c2` при PCIe Gen4 x16. P2P companion не изменялся. Полный [драйверный путь Gen4, автозапуск, измерения и графики](PCIE-GEN4-2026-11-22.ru.md).

> **Обновление 30.11.2026:** на четырёх картах внедрён BAR1 `131072 MiB` на карту. Все 12 P2P-пар сохранились; получено 25.36–25.96 GB/s в одну сторону и 47.59–48.88 GB/s bidirectional. [Кодировки, изменения ядра, сборка, проверка и откат](BAR1-128GB-80GB.ru.md).

## Что проверено

Текущий стенд server 19, повторно проверенный 7 декабря 2026 года:

- Ubuntu, ядро `7.0.12-cmp170bar128test`;
- NVIDIA Open Kernel Modules `610.57.04`, профиль `20c2-hw80`;
- 4× CMP 170HX `10de:20c2`, аппаратно разблокированные до `81920 MiB`;
- PCIe Gen4 x16: `LnkSta: Speed 16GT/s, Width x16` на каждой карте;
- BAR1 `131072 MiB` на каждой карте;
- P2P read/write во всех 12 направленных парах;
- HBM stack sensors A–E и показатель `Hottest`.

Проверенные результаты P2P:

```text
nvidia-smi topo -p2p r/w: OK, все 12 направленных пар
cudaMemcpyPeer:           PASS
SM remote read/write:     PASS
Одно направление:         25.36–25.96 GB/s
Два направления:          47.59–48.88 GB/s
GPU latency:              2.19–2.26 us
```

[Полная матрица последнего CUDA P2P-теста](../results/gen4-bar128-80gb-4gpu-2026-11-30.txt).

Первичная двухкарточная проверка Gen2 x16 давала 5.28–5.30 GB/s в одну сторону
и 10.27 GB/s bidirectional; она остаётся исторической базовой точкой. Для
текущего состояния физическую скорость проверяйте через `lspci`: патченный RM
может отображать Gen3 в `nvidia-smi`, хотя endpoint реально обучен на Gen4 x16.

## Быстрый старт

```bash
git clone https://github.com/satspace-cpu/cmp170hx-linux-p2p.git
cd cmp170hx-linux-p2p
sudo ./scripts/install-80gb-driver.sh    # резервная копия + сборка 610.57.04 (20C2-HW80) + установка
sudo reboot

# после загрузки
nvidia-smi --query-gpu=memory.total,pci.link.gen.current,pci.link.width.current --format=csv
nvcc -O2 -o smcount scripts/smcount.c && ./smcount      # SM должен совпасть с дампом фьюзов
dmesg -T | grep -E 'late PMA|Booter|Xid' | tail -20
```

Ожидается: `81920 MiB`, одна успешная инициализация, `Xid 0`. P2P — разделы 5–6 (и предупреждение:
оставшийся `module_blacklist=gpu_unlock` молча отключает P2P).

## 1. Обязательные условия и резервная копия

Нужны аппаратно разблокированная карта, KVM/физический доступ, отключённый Secure Boot, headers текущего ядра и уже установленный userspace NVIDIA `610.57.04`.

Перед изменениями сохраните все пять модулей NVIDIA, initramfs и настройки:

```bash
KVER="$(uname -r)"
BACKUP="$HOME/cmp170-backup-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$BACKUP/modules" "$BACKUP/config"

for m in nvidia nvidia-modeset nvidia-drm nvidia-uvm nvidia-peermem; do
    p="$(modinfo -n "$m" 2>/dev/null || true)"
    [ -n "$p" ] && cp -a "$p" "$BACKUP/modules/"
done

cp -a /etc/default/grub "$BACKUP/config/" 2>/dev/null || true
cp -a /etc/modprobe.d "$BACKUP/config/" 2>/dev/null || true
cp -a "/boot/initrd.img-$KVER" "$BACKUP/" 2>/dev/null || true
uname -a > "$BACKUP/uname.txt"
nvidia-smi -q > "$BACKUP/nvidia-smi-q.txt"
lspci -nnvv > "$BACKUP/lspci-nnvv.txt"
```

## 2. Чем профиль `20c2-hw80` отличается от обычного `8gb`

Для аппаратно разблокированной `20c2` на нашем стенде использованы:

```text
FBPA CFG1:       0x02779000
MMU/LMR:         0x0000028B
GSP FB length:   0x0000001400000000  (80 GiB)
PCI device ID:   10de:20c2
```

У обычного 64-ГиБ профиля `20c2/8gb` LMR равен `0x0000020B`, а FB length — `0x0000001000000000`. CFG1 остаётся прежним: аппаратный unlock меняет доступный объём, а не размер одного FBPA.

В отдельном профиле должны быть согласованы одновременно:

1. значения CFG1/LMR, записываемые через SEC2/GSP;
2. `GspStaticConfigInfo.fb_length` и последний FB region;
3. WPR/GSP reserved regions;
4. диапазоны heap/PMA;
5. отсутствие 32-битного переполнения и наложения регионов;
6. запрет Static BAR1 и других 64-ГиБ предположений.

Нельзя считать изменение одного числа в `nvidia-smi` достаточной разблокировкой.

## 3. Сборка основного драйвера 610.57.04

> **Патчсет и установка из этого репозитория.** Каталог [`driver/`](../driver) — это и есть ветка
> `20c2-hw80`: `build.sh`, `VERSION`, 14 патчей в [`driver/patches/`](../driver/patches),
> [`common/constants.yaml`](../common/constants.yaml) и [`tools/read-constants.py`](../tools/read-constants.py).
>
> ```bash
> git clone https://github.com/satspace-cpu/cmp170hx-linux-p2p.git
> cd cmp170hx-linux-p2p
> sudo ./scripts/install-80gb-driver.sh      # сборка + установка (--build-only — только собрать)
> sudo reboot
> ```
>
> Скрипт сохраняет текущие модули в `/root/cmp170-backup-*`, собирает `610.57.04` с профилем
> `20C2-HW80` (`IO_POLICY=local-only`, `PCIE_POLICY=preserve`), ставит модули, делает `depmod` и initramfs.
>
> **Все пять модулей должны быть из одной сборки** (`nvidia`, `nvidia-modeset`, `nvidia-drm`,
> `nvidia-uvm`, `nvidia-peermem`) — смешивание версий даёт отказ инициализации.


Используйте отдельную копию исходников `cmpunlocker`, чтобы не менять рабочий 64-ГиБ профиль. В проверенной ветке сборочный скрипт поддерживал отдельные политики `20c2-hw80`, `local-only`, `preserve` и режим build-only:

```bash
cd cmp170hx-linux-p2p/driver

sudo env \
  CMPUNLOCKER_CARD_PROFILE=20c2-hw80 \
  CMPUNLOCKER_IO_POLICY=local-only \
  CMPUNLOCKER_PCIE_POLICY=preserve \
  CMPUNLOCKER_DRIVER_VERSION=610.57.04 \
  CMPUNLOCKER_BUILD_ONLY=1 \
  ./driver/build.sh
```

Эти дополнительные профили и переменные относятся к подготовленной ветке
`20c2-hw80`; в обычном upstream `cmpunlocker` их может не быть. Перед сборкой
проверьте `grep -R "20c2-hw80\|CMPUNLOCKER_IO_POLICY" driver common`. Если
совпадений нет, не подставляйте профиль `8gb`: он вернёт 64-ГиБ предположения.

`local-only` означает: не добавлять Static BAR1 и отдельные P2P-патчи в основной NVIDIA-модуль. `preserve` означает: не смешивать эксперимент PCIe с первым запуском 80 ГиБ.

Перед установкой проверьте, что собраны все пять файлов:

```bash
find driver -type f \( \
  -name 'nvidia.ko' -o -name 'nvidia-modeset.ko' -o \
  -name 'nvidia-drm.ko' -o -name 'nvidia-uvm.ko' -o \
  -name 'nvidia-peermem.ko' \) -print
```

Скопируйте их в отдельный каталог `/lib/modules/$(uname -r)/updates/cmpunlocker/`, затем выполните:

```bash
sudo depmod -a
sudo update-initramfs -u -k "$(uname -r)"
sudo reboot
```

Если система фактически создаёт initramfs через dracut, используйте также:

```bash
sudo dracut --force --kver "$(uname -r)"
```

После загрузки:

```bash
modinfo -n nvidia
modinfo -F version nvidia
nvidia-smi --query-gpu=pci.bus_id,name,memory.total,uuid,serial --format=csv
dmesg -T | grep -iE 'SEC2_DEBUG|NVRM|Xid|AER' | tail -200
```

Ожидается `81920 MiB`, но это только первая проверка.

## 3a. Что входит в драйвер: список патчей

В каталоге [`driver/patches/`](../driver/patches) — 14 патчей. Порядок применения задан в
[`driver/build.sh`](../driver/build.sh), менять его произвольно нельзя.

| Патч | Назначение |
|---|---|
| `sec2-postbl-plm-ss-cfg.patch` | SEC2/PLM и speed-select: конфигурация после Booter (включая SM RECONFIG под гейтом `CmpReconfig`) |
| `booter-verify.patch` | проверка загрузки Booter (нужна для 80 ГиБ) |
| `late-pma.patch` | позднее расширение PMA под 80 ГиБ |
| `bar0-pramin-clamp.patch` | ограничение BAR0 (защита от «отравленного» BAR0) |
| `ce-scrub-workarounds.patch` | обходы CE-scrub |
| `persistent-sw-state.patch` | политика состояния (`restart-on-close`) |
| `pcie-gen2.patch` | форсирование Gen2 (в профиле `20c2-hw80` не применяется) |
| `pcie-gen2-probe-retrain.patch` | retrain при probe (то же) |
| `p2p-bar1-610.patch` | Static BAR1 для 64-ГиБ схемы (в `local-only` не применяется) |
| `p2p-cmp170-mailbox-fix.patch` | исправление mailbox-пути P2P |
| `name-string.patch` | имя устройства в lspci/nvidia-smi |
| `bar1-resize-unlock.patch` | увеличение BAR1 (в `local-only` не применяется) |
| `cmp-sku-mask.patch` | маска SKU |
| `pcie-gen3-disable-forced-gen2.patch` | **не в порядке по умолчанию**: снимает принудительный Gen2, нужен для Gen3 |

Профиль `20c2-hw80` собирается с `PCIE_POLICY=preserve` и `IO_POLICY=local-only`:
Gen2 не форсируется, Static BAR1 и mailbox в основной модуль не добавляются (для 80 ГиБ это опасно).

Опционально: [`driver/optional/hbm-page-retirement/`](../driver/optional/hbm-page-retirement) —
вывод одной дефектной 64-КиБ страницы HBM (см. [HBM page retirement](HBM-PAGE-RETIREMENT.ru.md)).

## 4. Обязательная проверка всех 80 ГиБ

Память — не единственный критерий: число SM должно совпадать с дампом фьюзов (110/122/126/128).

```bash
nvcc -O2 -o smcount scripts/smcount.c && ./smcount
```


До P2P проверьте одну карту отдельно:

1. выделение CUDA-памяти выше 64 ГиБ;
2. запись разных шаблонов ниже и выше границ 40/64/72/79 ГиБ;
3. обратное чтение и сравнение;
4. отсутствие aliasing — запись в верхний адрес не должна менять нижний;
5. полный тест чтения/записи HBM;
6. отсутствие Xid/AER после теста.

Если карта только показывает `81920 MiB`, но верхняя память алиасится, портит данные или недоступна allocator-у, профиль нельзя считать рабочим.

## 5. P2P без Static BAR1

Для 80 ГиБ использован `gpu-unlock 3.0.0-beta` на точном upstream commit `50c30a31f92f37d590bc0047c841cb42c22654c4` и минимальный патч из этого репозитория:

- [`gpu-unlock-3.0.0-beta-20c2-hw80-p2p.patch`](../patches/gpu-unlock-3.0.0-beta-20c2-hw80-p2p.patch)

Патч создаёт отдельное семейство `GA100 CMP 170HX hw80 P2P companion`. Для `20c2` оно открывает только необходимые защищённые разрешения P2P. Оно намеренно не применяет стандартную 64-ГиБ геометрию `cmp170hx_8gb_geometry`, BAR1 resize, PCIe relink, ECC или ROM overrides.

Сборка:

```bash
git clone --branch 3.0.0-beta https://github.com/Zagitta/gpu-unlock.git
cd gpu-unlock
git checkout 50c30a31f92f37d590bc0047c841cb42c22654c4
git apply --check --unidiff-zero /path/to/cmp170hx-linux-p2p/patches/gpu-unlock-3.0.0-beta-20c2-hw80-p2p.patch
git apply --unidiff-zero /path/to/cmp170hx-linux-p2p/patches/gpu-unlock-3.0.0-beta-20c2-hw80-p2p.patch

make assets
make -C kernel/gpu_unlock -j"$(nproc)"
```

В upstream `gpu-unlock` номер `610.43.03` относится к пакету, из которого
извлекаются подписанные firmware assets companion-модуля. Основной NVIDIA
драйвер на проверенном стенде оставался `610.57.04`.

Установите firmware, overrides и интеграцию именно вашего генератора initramfs. На проверенном сервере использовался dracut:

```bash
sudo make ASSETS="$HOME/.cache/gpu-unlock/assets" \
  install-firmware install-overrides install-dracut

sudo install -D -m 0644 kernel/gpu_unlock/gpu_unlock.ko \
  "/lib/modules/$(uname -r)/updates/gpu-unlock-monitor/gpu_unlock.ko"
sudo depmod -a
```

Для `initramfs-tools` вместо `install-dracut` используйте `install-initramfs-tools`.

## 6. Параметры загрузки и выбор карт

Узнайте PCI-адреса:

```bash
nvidia-smi --query-gpu=pci.bus_id,uuid,serial --format=csv
```

Добавьте в существующую строку `GRUB_CMDLINE_LINUX_DEFAULT`:

```text
gpu_unlock.targets=0000:81:00.0,0000:82:00.0 gpu_unlock.hbm_governor=0 gpu_unlock.resume=0
```

Замените BDF на адреса своих карт. После перестановки карты в другой слот этот список нужно изменить.

`hbm_governor=0` оставляет управление частотой HBM программе `170tune`. `resume=0` отключает непроверенный повторный unlock после сна. Датчики температур при этом продолжают работать.

Примените загрузочную конфигурацию:

```bash
sudo update-grub
sudo update-initramfs -u -k "$(uname -r)"
# Если initramfs создаёт dracut:
sudo dracut --force --kver "$(uname -r)"
sudo reboot
```

Не добавляйте:

```text
RMForceStaticBar1=1;RMPcieP2PType=1
```

Эти ключи относятся к отдельной проверенной 64-ГиБ схеме [Static BAR1](STATIC-BAR1-P2P.ru.md), а не к 80-ГиБ профилю.

## 7. Проверка P2P и температур

Сначала проверьте раннюю загрузку companion-модуля:

```bash
cat /proc/cmdline
lsmod | grep gpu_unlock
dmesg -T | grep -i gpu_unlock
```

Затем:

```bash
nvidia-smi topo -m
nvidia-smi topo -p2p r
nvidia-smi topo -p2p w
```

`OK` — необходимое, но недостаточное условие. Обязательно запустите тест, который сравнивает содержимое после `cudaMemcpyPeer`, SM remote read и SM remote write в обе стороны. Только затем измеряйте `p2pBandwidthLatencyTest`.

После теста:

```bash
dmesg -T | grep -iE 'NVRM|Xid|AER|pcie.*error' | tail -200
```

Температуры HBM:

```bash
sudo install -m 0755 scripts/cmp-hbm-temp.sh /usr/local/bin/cmp-hbm-temp
cmp-hbm-temp
```

`Hottest` — это максимум среди реальных датчиков стеков HBM, а не отдельный физический датчик.

## 7a. Gen3 и Gen4 — следующий шаг, а не часть установки

**Важно:** опубликованный драйвер `20c2-hw80` — это 80 ГиБ + P2P. Gen3/Gen4 в него **не входят**:

| Что | Где |
|---|---|
| Gen2 не форсируется (`preserve`) | профиль драйвера |
| Gen3 | отдельный патч `pcie-gen3-disable-forced-gen2.patch` + скрипт [`scripts/cmp-gen3-20c2`](../scripts/cmp-gen3-20c2) |
| Gen4 | опциональный патч [`driver/optional/gen3-gen4/`](../driver/optional/gen3-gen4) + [`scripts/cmp-gen4-e1-20c2`](../scripts/cmp-gen4-e1-20c2) и [`scripts/cmp-gen4-20c2`](../scripts/cmp-gen4-20c2) |
| Автозапуск после загрузки | [`scripts/cmp170-gen4-all-20c2.sh`](../scripts/cmp170-gen4-all-20c2.sh) + [`systemd/cmp170-gen4.service`](../systemd/cmp170-gen4.service) |

Порядок для каждой карты, по одной попытке за загрузку:

```bash
# сборка и установка с Gen3/Gen4
sudo ./scripts/install-80gb-driver.sh --gen34

BDF=0000:81:00.0        # подставить свой BDF
sudo ./scripts/cmp-gen3-20c2 "$BDF"
sudo ./scripts/cmp-gen4-e1-20c2 "$BDF" --apply
sudo ./scripts/cmp-gen4-20c2 "$BDF"
```

Подробности и измерения — в отдельных статьях:

- [PCIe Gen3: статус и путь](PCIE-GEN3-STATUS.ru.md)
- [PCIe Gen4 x16: патчи, фьюзы, риски и результаты](PCIE-GEN4-2026-11-22.ru.md)

**Риски Gen4 (с нашей практики):** на двухсокетном EPYC записи E1 в `LINK_CONFIG_0` в 5 из 15 попыток
вешали хост (лечится BMC power cycle); на Intel-стенде зависаний не было. Не запускать E1/retrain
на сервере с активной нагрузкой CUDA/vLLM, не автоматизировать повторы, не трогать несколько карт сразу.
Оставлять Gen3 рабочим до подтверждённого Gen4.

## 7b. SM RECONFIG: до +4 SM через `CmpReconfig=1` (опционально)

В драйвере `20c2-hw80` уже есть блок SM RECONFIG из
`sec2-postbl-plm-ss-cfg.patch`. При загрузке GSP драйвер может
переопределить маску TPC по GPC и вернуть SM, выключенные floorsweep по
фьюзам. Опция **по умолчанию выключена** и управляется DWORD в реестре:
`CmpReconfig=1`.

- Только для аппаратно разблокированных 80 ГиБ карт **CMP 170HX `10de:20c2`**.
  A100 (`20b5`) и 8 ГиБ карт не касается.
- Ожидаемо до **+4 SM** (например 114 -> 118 или 108 -> 112); результат
  зависит от дефектных масок конкретной карты.
- Это драйверный override: фьюзы не прожигаются, VBIOS не меняется,
  выключается `CmpReconfig=0` и холодной перезагрузкой.
- Если модуль собран до 21.12.2026 — пересоберите его с текущим
  `sec2-postbl-plm-ss-cfg.patch` (блок с гейтом). Проверить модуль:

```bash
strings /lib/modules/$(uname -r)/updates/cmpunlocker/nvidia.ko | grep -E 'CmpReconfig|SM-RECONFIG'
```

Включение:

```text
# /etc/modprobe.d/cmp-gen3.conf
options nvidia NVreg_EnablePCIeGen3=1 NVreg_RegistryDwords="RmForceEnableGen2=1;RMPcieLinkSpeed=0x5;CmpGen3=1;CmpReconfig=1"
```

```bash
sudo update-initramfs -u -k "$(uname -r)"
sudo reboot
```

Проверка:

```bash
sudo dmesg | grep -E 'SM-RECONFIG|OPT_GPC_DISABLE'
nvidia-smi -q | grep -iE 'SM|Xid'
```

Ожидается одна строка `SEC2_DEBUG: SM-RECONFIG start OPT_GPC_DISABLE=0x...`
и 8 строк `SEC2_DEBUG: SM-RECONFIG GPCn OVR<-0xff STATUS 0x...->0x...`.
Сравните число SM с фьюзовым планом (прирост не больше +4) и убедитесь,
что в журнале нет Xid.

Откат: `CmpReconfig=0` (или удалить) и холодная перезагрузка. Фьюзы и VBIOS
не меняются.

**Важно:** если после включения `nvidia-smi` зависает или появился Xid —
сразу вернуть `CmpReconfig=0` и холодно перезагрузиться. Повторы не делать.

## 8. Откат

При зависании `nvidia-smi`, Xid, aliasing или ошибке верхней памяти:

1. загрузитесь через KVM/recovery;
2. удалите `gpu_unlock.targets=...` из параметров ядра;
3. восстановите сохранённые пять модулей NVIDIA;
4. удалите или замените `gpu_unlock.ko`;
5. выполните `depmod`, пересоберите GRUB/initramfs и перезагрузитесь.

Не пытайтесь лечить зависание дополнительными регистрами, Static BAR1, прошивкой VBIOS или записью InfoROM.

## Важные ограничения

- Метод проверен на конкретных аппаратно разблокированных `10de:20c2`; он не превращает обычную 64-ГиБ карту в 80-ГиБ.
- P2P зависит от PCIe topology, root complex, ACS/IOMMU и должен проверяться для каждой направленной пары.
- Новый secure mailbox/permission path в `gpu-unlock 3.0` не следует путать со старым Mailbox B2 из истории этого проекта. Старый путь дал ложноположительный benchmark; новый прошёл проверку содержимого.
- Не включайте ECC/InfoROM только ради P2P.
- После обновления ядра оба внешних модуля нужно пересобрать.
- `gpu-unlock 3.0.0-beta` — beta-код; сохраняйте точный commit и рабочий rollback.

## Смежные документы

- [HBM page retirement](HBM-PAGE-RETIREMENT.ru.md) — если на карте дефектная ячейка.
- [PCIe Gen3/Gen4](PCIE-GEN4-2026-11-22.ru.md) — следующий шаг после рабочего 80 ГиБ.
- [Решение проблем](TROUBLESHOOTING.ru.md) — типовые отказы.

## Источники

- [cmpunlocker](https://github.com/amoghmunikote/cmpunlocker)
- [gpu-unlock 3.0.0-beta](https://github.com/Zagitta/gpu-unlock/tree/3.0.0-beta)
- [Проверенный Static BAR1 для 64 ГиБ](STATIC-BAR1-P2P.ru.md)
- [Диагностика и исключение дефектной страницы HBM](HBM-PAGE-RETIREMENT.ru.md)


