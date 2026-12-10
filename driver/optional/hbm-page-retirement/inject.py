#!/usr/bin/env python3
"""Опциональный патч: выборочный вывод 64-КиБ страницы HBM из аллокаций.

Использование:
    python3 inject.py <корень исходников open-gpu-kernel-modules>
Затем пересобрать модуль. Параметры задаются при загрузке:
    options nvidia hbm_retire_bdf=81:00.0 hbm_retire_page=0x10ea5d0000
"""
import os
import sys

NV_BLOCK = '''

/* CMP 170HX: параметры выборочного вывода 64-КиБ страницы HBM из аллокаций.
 * Пустое имя / нулевой адрес = механизм выключен. */
char nvHbmRetireBdf[32] = "";
module_param_string(hbm_retire_bdf, nvHbmRetireBdf, sizeof(nvHbmRetireBdf), 0444);
MODULE_PARM_DESC(hbm_retire_bdf, "HBM page retirement target: BUS:DEV.FUN, e.g. 81:00.0 (empty = off)");

unsigned long long nvHbmRetirePage = 0ULL;
module_param_named(hbm_retire_page, nvHbmRetirePage, ullong, 0444);
MODULE_PARM_DESC(hbm_retire_page, "HBM page retirement: physical 64 KiB page base, e.g. 0x10ea5d0000 (0 = off)");
'''

HELPER = '''
/* CMP 170HX: сопоставление параметра "BUS:DEV.FUN" с текущей картой (без libc). */
static NvBool nvHbmBdfMatch(OBJGPU *pGpu, const char *s)
{
    NvU32 parts[3] = { 0U, 0U, 0U };
    NvU32 idx = 0U, val = 0U, digits = 0U;

    if ((s == NULL) || (*s == '\\0'))
    {
        return NV_FALSE;
    }
    for (; *s != '\\0'; s++)
    {
        const char c = *s;
        if ((c == ':') || (c == '.'))
        {
            if ((digits == 0U) || (idx >= 2U)) return NV_FALSE;
            parts[idx++] = val; val = 0U; digits = 0U;
        }
        else if ((c >= '0') && (c <= '9'))
        {
            val = (val << 4) + (NvU32)(c - '0'); digits = 1U;
        }
        else if (((c | 0x20) >= 'a') && ((c | 0x20) <= 'f'))
        {
            val = (val << 4) + (NvU32)((c | 0x20) - 'a' + 10); digits = 1U;
        }
        else
        {
            return NV_FALSE;
        }
    }
    if ((digits == 0U) || (idx != 2U)) return NV_FALSE;
    parts[idx] = val;

    return (((NvU32)gpuGetBus(pGpu) == parts[0]) && ((NvU32)gpuGetDevice(pGpu) == parts[1])) ? NV_TRUE : NV_FALSE;
}
'''

BLOCK = '''    /* --- BEGIN HBM_BLACKLIST (per-card, switchable via module params) --- */
    if ((nvHbmRetirePage != 0ULL) && nvHbmBdfMatch(pGpu, nvHbmRetireBdf))
    {
        const NvU32 nBad = 1U;

        if (pCount == NULL)
        {
            return NV_ERR_INVALID_ARGUMENT;
        }
        if (pBlAddrs == NULL || *pCount < nBad)
        {
            *pCount = nBad;
            return NV_ERR_BUFFER_TOO_SMALL;
        }
        pBlAddrs[0].address = (NvU64)nvHbmRetirePage;
        pBlAddrs[0].type    = NV2080_CTRL_FB_OFFLINED_PAGES_SOURCE_DPR_DBE;
        *pCount = nBad;
        NV_PRINTF(LEVEL_ERROR,
                  "HBM_BLACKLIST %04x:%02x:%02x.%d inst=%u retired %u 64 KiB page(s) (first=0x%llx)\\n",
                  gpuGetDomain(pGpu), gpuGetBus(pGpu), gpuGetDevice(pGpu), 0,
                  (NvU32)pGpu->gpuInstance, nBad, (NvU64)nvHbmRetirePage);
        return NV_OK;
    }
'''

ANCHOR = """    NvU32               baseIndex        = 0;
    NV_STATUS           status           = NV_OK;
    NvU32               idx              = 0;
    NvU32               entryIdx         = 0;
"""


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    root = sys.argv[1]
    nv = os.path.join(root, "kernel-open", "nvidia", "nv.c")
    mm = os.path.join(root, "src", "nvidia", "src", "kernel", "gpu", "mem_mgr",
                      "arch", "ampere", "mem_mgr_ga100.c")
    for p in (nv, mm):
        if not os.path.isfile(p):
            sys.exit("не найден файл: %s" % p)

    s = open(nv, encoding="utf-8").read()
    if "hbm_retire_bdf" not in s:
        marker = 'MODULE_LICENSE("Dual MIT/GPL");'
        if marker not in s:
            sys.exit("не найден MODULE_LICENSE в nv.c")
        s = s.replace(marker, marker + NV_BLOCK, 1)
        open(nv, "w", encoding="utf-8").write(s)
        print("nv.c: параметры добавлены")
    else:
        print("nv.c: уже пропатчен")

    s = open(mm, encoding="utf-8").read()
    if "HBM_BLACKLIST (per-card, switchable" in s:
        print("mem_mgr_ga100.c: уже пропатчен")
        return
    if ANCHOR not in s:
        sys.exit("не найдено место вставки в mem_mgr_ga100.c")
    s = s.replace(ANCHOR, ANCHOR + "\n" + BLOCK, 1)
    s = s.replace("NV_STATUS\nmemmgrGetBlackListPages_GA100",
                  "extern char nvHbmRetireBdf[32];\nextern unsigned long long nvHbmRetirePage;\n" +
                  HELPER + "\nNV_STATUS\nmemmgrGetBlackListPages_GA100", 1)
    open(mm, "w", encoding="utf-8").write(s)
    print("mem_mgr_ga100.c: блок вывода страницы добавлен")


if __name__ == "__main__":
    main()
