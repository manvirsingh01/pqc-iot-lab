CC = cc
CFLAGS = -O2 -std=c99 -Wall -Wextra -fPIC
INCLUDES = -Ishared -Ithird_party/mlkem-native/mlkem -Ithird_party/mldsa-native/mldsa
DEFINES = -DMLK_CONFIG_PARAMETER_SET=512 -DMLD_CONFIG_PARAMETER_SET=44
SOURCES = shared/crypto_adapter.c shared/random_host.c third_party/mlkem-native/mlkem/mlkem_native.c third_party/mldsa-native/mldsa/mldsa_native.c

.PHONY: all test demo benchmark
all: build/libpqc.so
build/libpqc.so: $(SOURCES) shared/crypto_adapter.h
	mkdir -p build
	$(CC) $(CFLAGS) $(INCLUDES) $(DEFINES) -shared $(SOURCES) -o $@
test: all
	python3 scripts/check_vectors.py
	python3 -m unittest discover -s tests -v
demo: all
	python3 -m host.demo
benchmark: all
	python3 scripts/run_matrix.py --profile experiments/pilot.json

.PHONY: web
web: all
	python3 -m host.web_server --port 8080

.PHONY: test-acvp
test-acvp: all
	python3 scripts/check_acvp.py
