"""Extract the main beats and the circular join from both actual encoded movies."""
import argparse
from pathlib import Path
from review import sheet

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--wide',type=Path,required=True)
parser.add_argument('--tall',type=Path,required=True)
parser.add_argument('--folder',type=Path,required=True)
parser.add_argument('--fps',type=int,choices=(30,60),required=True)
args=parser.parse_args()
args.folder.mkdir(parents=True,exist_ok=True)
frames=[1,42,100,116,146,174,185,190,196,202,207,209,218,251,278,286,309,360]
# These source frames are useful milestones in either deliverable.
frames=[1+(f-1)*(args.fps//30) for f in frames]
for fmt,movie,cols,size in [('wide',args.wide,3,(370,208)),('tall',args.tall,6,(171,304))]:
    sheet(movie,frames,args.folder/f'{fmt}.jpg',cols,size)
    seam=list(range(12*args.fps-2,12*args.fps+1))+[1,2,3]
    sheet(movie,seam,args.folder/f'seam-{fmt}.jpg',3 if fmt=='wide' else 6,size)
