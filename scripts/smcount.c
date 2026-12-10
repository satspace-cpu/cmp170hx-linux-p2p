/* smcount.c — печать SM/памяти для всех CUDA-устройств.
 * Сборка: nvcc -O2 -o smcount scripts/smcount.c
 * Запуск: ./smcount
 */
#include <cstdio>
#include <cuda_runtime.h>

int main(void)
{
    int n = 0;
    if (cudaGetDeviceCount(&n) != cudaSuccess || n == 0) {
        printf("CUDA-устройств не найдено\n");
        return 1;
    }
    for (int i = 0; i < n; i++) {
        cudaDeviceProp p;
        if (cudaGetDeviceProperties(&p, i) != cudaSuccess) continue;
        printf("GPU%d bus=%02x:%02x.%d  SM=%d  mem=%.1f GiB  %s\n",
               i, p.pciBusID, p.pciDeviceID, p.pciDomainID,
               p.multiProcessorCount,
               (double)p.totalGlobalMem / (1024.0 * 1024.0 * 1024.0),
               p.name);
    }
    return 0;
}
