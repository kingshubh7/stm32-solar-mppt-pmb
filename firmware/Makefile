CC_HOST ?= gcc
CFLAGS  := -std=c11 -Wall -Wextra -Werror -O2 -Iboards -Idrivers
DRIVERS := drivers/bq25756.c drivers/ina228.c drivers/load_mgr.c drivers/bms_can.c drivers/telemetry.c drivers/bat_profile.c drivers/mppt_ctrl.c drivers/modbus_rtu.c drivers/rs485_dma.c drivers/status_leds.c drivers/soc_pack.c
BOARD   ?= BOARD_PMB_V3_TRACER60V

.PHONY: test test-all clean

test:
	$(CC_HOST) $(CFLAGS) -D$(BOARD) $(DRIVERS) tests/test_pmb_logic.c -lm -o build_test_pmb
	./build_test_pmb

test-all:
	@for b in BOARD_PMB_V1_8S BOARD_PMB_V2_8S_DUAL BOARD_PMB_V3_TRACER60V BOARD_PMB_CUSTOM_4S BOARD_PMB_CUSTOM_16S; do \
		echo "=== Testing $$b ==="; \
		$(CC_HOST) $(CFLAGS) -D$$b $(DRIVERS) tests/test_pmb_logic.c -lm -o build_test_$$b && ./build_test_$$b || exit 1; \
	done

clean:
	rm -f build_test_*
