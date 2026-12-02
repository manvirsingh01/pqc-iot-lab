"""Isolated ESP-IDF target builds: never resets baseline sdkconfig."""
import argparse,os,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def main():
 p=argparse.ArgumentParser();p.add_argument('target',choices=['esp32','esp32c3','esp32s3','esp32c6']);p.add_argument('--study',action='store_true');a=p.parse_args()
 if not os.environ.get('IDF_PATH'):p.error('Activate the pinned ESP-IDF installation first')
 build=ROOT/'build'/('port-'+a.target+('-study' if a.study else ''))
 build.mkdir(parents=True,exist_ok=True)
 defaults=str(ROOT/'firmware/sdkconfig.defaults')
 if a.study:defaults+=';'+str(ROOT/'firmware/sdkconfig.study')
 subprocess.run(['idf.py','-C',str(ROOT/'firmware'),'-B',str(build),'-D','IDF_TARGET='+a.target,'-D','SDKCONFIG='+str(build/'sdkconfig'),'-D','SDKCONFIG_DEFAULTS='+defaults,'build'],check=True)
 print('Compile-only candidate. Target-specific entropy, flash settings and execution still need validation.')
if __name__=='__main__':main()
