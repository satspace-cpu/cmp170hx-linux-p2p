#!/bin/bash
# Установка драйвера NVIDIA 610.57.04 с профилем 20c2-hw80 (80 ГиБ) из этого репозитория.
# Запуск:  sudo ./scripts/install-80gb-driver.sh [--build-only]
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DRIVER="$REPO/driver"
BUILD_ONLY=0
GEN34=0
for a in "$@"; do
    case "$a" in
        --build-only) BUILD_ONLY=1 ;;
        --gen34)      GEN34=1 ;;
        *) die "неизвестный аргумент: $a" ;;
    esac
done

die() { echo "[FAIL] $*" >&2; exit 1; }
info() { echo "[INFO] $*"; }

[[ "$(id -u)" -eq 0 ]] || die "запускать от root: sudo $0"
KVER="$(uname -r)"
[[ -d "/lib/modules/$KVER/build" ]] || die "нет заголовков ядра: sudo apt install linux-headers-$KVER"
command -v python3 >/dev/null || die "нужен python3"
python3 -c "import yaml" 2>/dev/null || die "нужен python3-yaml: sudo apt install python3-yaml"
command -v curl >/dev/null || die "нужен curl"
[[ -f "$DRIVER/VERSION" ]] || die "нет $DRIVER/VERSION"
[[ -d "$DRIVER/patches" ]] || die "нет каталога патчей"

info "карта должна быть аппаратно разблокирована (80 ГиБ). Проверка до установки:"
echo "    nvidia-smi --query-gpu=memory.total --format=csv   # ожидается 81920 MiB после установки"
echo "    если стоит стоковый NVIDIA — он будет заменён модулями из этой сборки"

# резервная копия текущих модулей
BACKUP="/root/cmp170-backup-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$BACKUP"
for m in nvidia nvidia-modeset nvidia-drm nvidia-uvm nvidia-peermem; do
    p="$(modinfo -n "$m" 2>/dev/null || true)"
    [[ -n "$p" ]] && cp -a "$p" "$BACKUP/" || true
done
info "резервная копия модулей: $BACKUP"

info "сборка (610.57.04, профиль 20C2-HW80)"
BUILD_ONLY_ARG="$BUILD_ONLY"
[[ "$GEN34" -eq 1 ]] && BUILD_ONLY_ARG=1
env CMPUNLOCKER_DRIVER_VERSION=610.57.04 \
    CMPUNLOCKER_CARD_PROFILE=20C2-HW80 \
    CMPUNLOCKER_IO_POLICY=local-only \
    CMPUNLOCKER_PCIE_POLICY=preserve \
    CMPUNLOCKER_BUILD_ONLY="$BUILD_ONLY_ARG" \
    "$DRIVER/build.sh"

if [[ "$GEN34" -eq 1 ]]; then
    GEN34_PATCH="$DRIVER/optional/gen3-gen4/20c2-hw80-gen3-gen4-610.57.04.patch"
    [[ -f "$GEN34_PATCH" ]] || die "нет $GEN34_PATCH"
    SRC="$(ls -d "$DRIVER"/.build*/open-gpu-kernel-modules-610.57.04 2>/dev/null | head -1)"
    [[ -n "$SRC" ]] || die "не найдено подготовленное дерево исходников"
    info "Gen3/Gen4: применяю $GEN34_PATCH"
    ( cd "$SRC" && patch -p1 --forward < "$GEN34_PATCH" )
    rm -f "$SRC"/kernel-open/nvidia.ko
    info "пересборка с Gen3/Gen4"
    make -C "$SRC" -j"$(nproc)" modules SYSSRC="/lib/modules/$KVER/build" CC=gcc

    if [[ "$BUILD_ONLY" -eq 1 ]]; then
        info "сборка с Gen3/Gen4 завершена (--build-only): $SRC"
        exit 0
    fi

    DEST="/lib/modules/$KVER/updates/cmpunlocker"
    mkdir -p "$DEST"
    for m in nvidia nvidia-modeset nvidia-drm nvidia-uvm nvidia-peermem; do
        ko="$(find "$SRC" -path "*/kernel-open/$m.ko" | head -1)"
        [[ -n "$ko" ]] || die "не найден $m.ko после пересборки"
        install -m 0644 "$ko" "$DEST/$m.ko"
    done
    depmod -a "$KVER"
    if command -v update-initramfs >/dev/null; then update-initramfs -u -k "$KVER"; fi
    if command -v dracut >/dev/null; then dracut --force --kver "$KVER"; fi
fi

if [[ "$BUILD_ONLY" -eq 1 && "$GEN34" -eq 0 ]]; then
    info "сборка завершена (--build-only). Модули в $DRIVER/.build/"
    exit 0
fi

info "проверка установленных модулей"
modinfo -F version nvidia || true
for m in nvidia nvidia-modeset nvidia-drm nvidia-uvm nvidia-peermem; do
    p="$(modinfo -n "$m" 2>/dev/null || true)"
    [[ -n "$p" ]] || die "модуль $m не найден после установки"
    echo "  $m -> $p"
done

cat <<'TXT'

Готово. Дальше:
  1) перезагрузка: sudo reboot
  2) проверка:    nvidia-smi --query-gpu=memory.total --format=csv   # 81920 MiB
                  dmesg -T | grep -E 'late PMA|Booter|Xid' | tail -20
  3) P2P (если нужен): см. docs/CMP170HX-80GB-DRIVER-P2P.ru.md, раздел 5-6
     ВАЖНО: оставшийся в cmdline module_blacklist=gpu_unlock молча отключает P2P.
TXT
