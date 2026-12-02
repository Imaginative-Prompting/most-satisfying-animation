"""Estimate speaking time offline. The local voice writes only temporary AIFF files."""
from pathlib import Path
import sys
import json
import re
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor

here=Path(__file__).resolve().parent
script=Path(sys.argv[1]) if len(sys.argv)>1 else here.parents[1]/'VO.md'
pairs=[(float(t),line.strip()) for t,line in re.findall(r'^([0-9]+\.[0-9]+)\s+(.+)$',script.read_text(),re.M)]
with tempfile.TemporaryDirectory(dir=here) as tmp:
    def measure(arg):
        i,(start,line)=arg
        fn=Path(tmp)/f'{i:02d}.aiff'
        subprocess.run(['say','-v','Samantha','-r','142','-o',str(fn),line],check=True,stdout=subprocess.DEVNULL)
        duration=float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',str(fn)]))
        return {'start':start,'duration':round(duration,2),'end':round(start+duration,2),'words':len(line.split()),'line':line}
    with ThreadPoolExecutor(2) as pool:rows=list(pool.map(measure,enumerate(pairs)))
for row in rows:print(f"{row['start']:5.1f} + {row['duration']:4.2f} = {row['end']:5.2f}   {row['line']}")
(here/'timing.json').write_text(json.dumps(rows,indent=2)+'\n')
