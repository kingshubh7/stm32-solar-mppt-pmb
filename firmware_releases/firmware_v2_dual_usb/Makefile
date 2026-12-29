CC_HOST ?= gcc
CFLAGS  := -std=c11 -Wall -Wextra -Werror -O2 -DBOARD_PMB_V2_8S_DUAL -Iboards -Idrivers
DRIVERS := drivers/bq25756.c drivers/ina228.c drivers/load_mgr.c drivers/bms_can.c drivers/telemetry.c drivers/status_leds.c drivers/soc_pack.c

.PHONY: test clean
test:
	$(CC_HOST) $(CFLAGS) $(DRIVERS) tests/test_pmb_logic.c -lm -o build_test_pmb
	./build_test_pmb

clean:
	rm -f build_test_pmb
