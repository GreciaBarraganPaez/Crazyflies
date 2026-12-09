"""Bounded startup warmup and a Windows camera backend fallback."""
import sys
import time
import cv2


class CameraCapture:
    def __init__(self,index,platform=None):
        self.index=index;self.platform=platform or sys.platform
        self.capture=cv2.VideoCapture(index);self.started=False;self.fallback_used=False
        self.configure()
        if not self.capture.isOpened() and self.platform=='win32':self.fallback()

    def fallback(self):
        self.capture.release();self.fallback_used=True
        time.sleep(.15)
        print('Camera startup: trying Windows DirectShow backend.')
        self.capture=cv2.VideoCapture(self.index,cv2.CAP_DSHOW)
        self.configure()

    def configure(self):
        # Backends may ignore this property; do not make unsupported settings fatal.
        setter=getattr(self.capture,'set',None)
        if setter:
            try:setter(cv2.CAP_PROP_BUFFERSIZE,1)
            except cv2.error:pass

    def isOpened(self):return self.capture.isOpened()

    def read(self):
        ok,frame=self.capture.read()
        if ok:self.started=True;return ok,frame
        if self.started:return ok,frame
        # Startup only: no gesture commands are enabled while warming up.
        for _ in range(3):
            time.sleep(.1);ok,frame=self.capture.read()
            if ok:self.started=True;return ok,frame
        if self.platform=='win32' and not self.fallback_used:
            self.fallback()
            for _ in range(8):
                ok,frame=self.capture.read()
                if ok:self.started=True;return ok,frame
                time.sleep(.1)
        return False,None

    def release(self):self.capture.release()
