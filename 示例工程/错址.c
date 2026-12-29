/* BME280 | STM32F1 HAL | SDO = VDDIO | ID p.27 | address p.32 */
#include "stm32f1xx_hal.h"
#define BME280_ADDR7 0x77u
#define BME280_REG_ID 0xD0u
/* 0 match, 1 unexpected ID, 2 bus error, 3 invalid argument. */
int BME280_probe(I2C_HandleTypeDef *bus, uint8_t *id) {
    if (!bus || !id) return 3;
    HAL_StatusTypeDef rc = HAL_I2C_Mem_Read(bus, (BME280_ADDR7 << 1),
        BME280_REG_ID, I2C_MEMADD_SIZE_8BIT, id, 1, 50);
    if (rc != HAL_OK) return 2;
    return *id == 0x60u ? 0 : 1;
}
