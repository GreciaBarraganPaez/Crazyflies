"""Local camera-range calibration; it never changes the flight workspace."""
from dataclasses import dataclass
import json
import math
from pathlib import Path
from statistics import median
import tempfile

CALIBRATION_FILE = Path(__file__).resolve().parents[1]/'data'/'calibration'/'follow-camera.json'


def calibration_allowed(status):
    context=bool(status and ((status.get('mode')=='menu' and status.get('phase')=='menu') or
                            (status.get('mode')=='follow' and status.get('phase')=='active')))
    return bool(context
                and status.get('state')=='grounded' and status.get('armed') is False)


@dataclass(frozen=True)
class CameraRange:
    left: float = 0.
    right: float = 1.
    top: float = 0.
    bottom: float = 1.

    def __post_init__(self):
        values=(self.left,self.right,self.top,self.bottom)
        if any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or not 0<=v<=1 for v in values):
            raise ValueError('Camera bounds must be finite values between 0 and 1')
        if self.right-self.left < .25 or self.bottom-self.top < .25:
            raise ValueError('Use at least a quarter of the camera width and height')

    def map(self, point):
        if len(point)!=2 or not all(math.isfinite(v) and 0<=v<=1 for v in point):
            raise ValueError('Invalid camera point')
        return tuple(max(0.,min(1.,value)) for value in (
            (point[0]-self.left)/(self.right-self.left),
            (point[1]-self.top)/(self.bottom-self.top)))

    def save(self, path=CALIBRATION_FILE):
        path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=path.parent,delete=False) as stream:
            temporary=Path(stream.name)
            json.dump(dict(version=1,**self.__dict__),stream,indent=2)
        try: temporary.replace(path)
        finally: temporary.unlink(missing_ok=True)

    @classmethod
    def load(cls, path=CALIBRATION_FILE):
        path=Path(path)
        if not path.exists(): return cls()
        data=json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(data,dict) or data.pop('version',None)!=1 or set(data)!={'left','right','top','bottom'}:
            raise ValueError('Unknown camera calibration format')
        return cls(**data)


class CalibrationWizard:
    steps=('LEFT edge','RIGHT edge','TOP edge','BOTTOM edge')

    def __init__(self):
        self.values=[];self.samples=[];self.capturing=False;self.error=''

    @property
    def hint(self):
        if len(self.values)==4:return 'Calibration complete'
        return f'{len(self.values)+1}/4: point at comfortable {self.steps[len(self.values)]}; SPACE to capture'

    def capture(self):
        self.capturing=True;self.samples=[];self.error=''

    def update(self, point, pointing, now):
        if not self.capturing:return None
        if not pointing or point is None or not all(math.isfinite(v) and 0<=v<=1 for v in point):
            self.samples=[];return None
        if self.samples and max(abs(point[i]-self.samples[0][1][i]) for i in (0,1))>.035:
            self.samples=[]
        self.samples.append((now,point))
        if len(self.samples)<5 or now-self.samples[0][0]<.7:return None
        axis=0 if len(self.values)<2 else 1
        value=median(sample[1][axis] for sample in self.samples)
        index=len(self.values)
        valid=(value<=.75 if index in (0,2) else value-self.values[index-1]>=.25)
        self.capturing=False;self.samples=[]
        if not valid:
            self.error='Range too small. Move farther toward this edge, then SPACE to retry.'
            return None
        self.values.append(value)
        if len(self.values)==4:return CameraRange(*self.values)
