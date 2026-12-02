"""Compile and execute shared port smoke tests on the host, never an MCU claim."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def main():
    sources = ['shared/crypto_adapter.c', 'shared/random_host.c',
               'third_party/mlkem-native/mlkem/mlkem_native.c',
               'third_party/mldsa-native/mldsa/mldsa_native.c', 'ports/common/selftest.c']
    includes = ['shared', 'ports/common', 'firmware/main',
                'third_party/mlkem-native/mlkem', 'third_party/mldsa-native/mldsa']
    with tempfile.TemporaryDirectory() as directory:
        shim = Path(directory) / 'platform.c'
        shim.write_text('''#include <time.h>
#include "platform.h"
unsigned long long pqc_time_us(void) {
 return (unsigned long long)clock() * 1000000ULL / CLOCKS_PER_SEC;
}
const char *pqc_environment(void) { return "host"; }
int main(void) { return pqc_port_selftest() ? 1 : 0; }
''')
        for signing in (0, 1):
            binary = Path(directory) / ('selftest-%d' % signing)
            cmd = [os.environ.get('CC', 'cc'), '-std=c99', '-O2', '-Wall', '-Wextra',
                   '-DMLK_CONFIG_PARAMETER_SET=512', '-DMLD_CONFIG_PARAMETER_SET=44',
                   '-DMLD_CONFIG_REDUCE_RAM', '-DPQC_BENCH_SIGNING=%d' % signing]
            cmd += ['-I' + str(ROOT / p) for p in includes]
            cmd += [str(ROOT / p) for p in sources] + [str(shim), '-o', str(binary)]
            subprocess.run(cmd, check=True)
            result = subprocess.run([str(binary)], check=True, capture_output=True, text=True)
            records = [json.loads(line) for line in result.stdout.splitlines()]
            assert len([r for r in records if 'operation' in r]) == (7 if signing else 5)
            assert all(r['status'] == 'PASS' and r['environment'] == 'host' for r in records)
            assert records[-1]['event'] == 'port_selftest_complete'
            print(json.dumps({'event': 'host_port_harness_validation', 'signing': bool(signing),
                              'status': 'PASS', 'timing_source': 'host_process_cpu_clock'}))
            print(result.stdout, end='')


if __name__ == '__main__':
    main()
