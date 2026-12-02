"""Build upstream deterministic examples separately from live entropy binaries."""
import subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def main():
    for name, prefix, level in (("mlkem","MLK",512),("mldsa","MLD",44)):
        repo=ROOT/"third_party"/(name+"-native")
        work=ROOT/"build"/(name+"-vectors"); work.mkdir(parents=True,exist_ok=True)
        link=work/"test_only_rng"
        if not link.exists(): link.symlink_to(repo/"test/notrandombytes",target_is_directory=True)
        subprocess.run(["cc","-O2","-std=c99",
            "-D%s_CONFIG_PARAMETER_SET=%d"%(prefix,level),
            "-D%s_CONFIG_NAMESPACE_PREFIX=%s"%(prefix,name),
            "-I"+str(repo/name),"-I"+str(repo/"test/test_vectors"),"-I"+str(work),
            str(repo/"examples/monolithic_build/main.c"),
            str(repo/name/(name+"_native.c")),str(repo/"test/notrandombytes/notrandombytes.c"),
            "-o",str(work/"vectors")],check=True)
        subprocess.run([str(work/"vectors")],check=True)

if __name__ == "__main__": main()
