"""Compile, run and delete local temporary host tests. This is NOT a real STM32 target."""
import tempfile, subprocess as sp
from pathlib import Path
import os
os.chdir(Path(__file__).resolve().parents[1])
with tempfile.TemporaryDirectory() as folder:
    root=Path(folder)
    (root/'stm32f1xx_hal.h').write_text("""
#include <stdint.h>
#include <assert.h>
typedef int I2C_HandleTypeDef;
typedef int HAL_StatusTypeDef;
#define HAL_OK 0
#define I2C_MEMADD_SIZE_8BIT 1
static int expected_addr, expected_reg, status;
static uint8_t data;
static int HAL_I2C_Mem_Read(int *bus,uint16_t addr,uint16_t reg,uint16_t width,uint8_t *out,uint16_t len,uint32_t timeout){
    assert(bus && addr==expected_addr && reg==expected_reg && width==1 && len==1 && timeout==50);
    if(!status) *out=data;
    return status;
}""",encoding='ascii')
    sp.run(['node','tests/check.cjs',str(root)],check=True)
    files=list(root.glob('*.c'))
    assert len(files)==6
    for src in files:
        dest=src.with_suffix('.exe')
        sp.run(['gcc','-std=c11','-Wall','-Wextra','-Werror',src,'-o',dest],check=True)
        sp.run([str(dest)],check=True)
        print(src.name,"OK")
