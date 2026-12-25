from vision import *
from pathlib import Path
import sys
c=cv2.VideoCapture(sys.argv[1])
assert c.isOpened()
for t in range(5,int(c.get(7)/c.get(5)),15):
    c.set(0,t*1000)
    ok,f=c.read()
    if not ok:continue
    def count(w,fn):
        a=cv2.resize(f,(w,round(f.shape[0]*w/f.shape[1])))
        img=cv2.imdecode(cv2.imencode(".jpg",a,[1,84])[1],1)
        return sum(d["kind"]=="person" for d in fn(img))
    print(t,count(800,body_detect),count(1600,detect),flush=True)
