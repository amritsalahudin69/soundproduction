import json,tempfile,unittest,wave
from pathlib import Path
import numpy as np
from audio_spatial import process,trajectory,render_scene,RATE,C

def track(p,d=3):return trajectory([[0,p]],d)
def tone(f=1000,d=2):return np.sin(2*np.pi*f*np.arange(round(d*RATE))/RATE)*.5
def rms(x):return np.sqrt(np.mean(x*x))
def hz(x):
    return np.argmax(np.abs(np.fft.rfft(x*np.hanning(len(x)))))*RATE/len(x)

class SpatialTests(unittest.TestCase):
    def test_propagation(self):
        dry=np.zeros(RATE);dry[0]=.8
        x,_=process(dry,2,0,track([0,0,34.3]),track([0,0,0]))
        self.assertEqual(np.argmax(abs(x[:,0])),4800)
        self.assertFalse(x[:4799].any())
    def test_distance_and_pan(self):
        l=track([0,0,0]);dry=tone()
        a,_=process(dry,2,0,track([0,0,2]),l)
        b,_=process(dry,2,0,track([0,0,4]),l)
        self.assertAlmostEqual(rms(a[10000:60000])/rms(b[10000:60000]),2,places=2)
        r,_=process(dry,2,0,track([2,0,0]),l)
        self.assertLess(rms(r[:,0]),1e-7);self.assertGreater(rms(r[:,1]),.01)
        r,_=process(dry,2,0,track([2,0,0]),l,yaw=np.pi)
        self.assertLess(rms(r[:,1]),1e-7)
    def test_doppler_source(self):
        l=track([0,0,0])
        for start,end,expected in ((90,30,1000*C/(C-30)),(30,90,1000*C/(C+30))):
            x,_=process(tone(),2,0,trajectory([[0,[0,0,start]],[2,[0,0,end]]],2),l)
            self.assertAlmostEqual(hz(x[24000:72000,0]),expected,delta=2)
    def test_doppler_listener(self):
        l=trajectory([[0,[0,0,0]],[2,[0,0,40]]],2)
        x,_=process(tone(),2,0,track([0,0,100]),l)
        self.assertAlmostEqual(hz(x[24000:72000,0]),1000*(C+20)/C,delta=2)
    def test_occlusion(self):
        src,l=track([0,0,4]),track([0,0,0])
        dry=tone(5000)
        a,_=process(dry,2,0,src,l)
        b,s=process(dry,2,0,src,l,obstacles=[(np.array([-1,-1,1]),np.array([1,1,2]),.1)])
        self.assertEqual(s["occluded_samples"],2*RATE)
        self.assertLess(rms(b[10000:60000]),.12*rms(a[10000:60000]))
    def test_image_reflection(self):
        # Source and receiver each 3 m from x=0; direct 4 m, reflected sqrt(52).
        dry=np.zeros(RATE);dry[0]=.5
        x,_=process(dry,1,0,track([3,0,4]),track([3,0,0]),planes=[(0,0,.8)])
        for dist in (4,np.sqrt(52)):
            sample=dist/C*RATE
            self.assertGreater(np.max(np.abs(x[int(sample)-1:int(sample)+2])),.01)
    def test_room_tail_and_determinism(self):
        dry=np.zeros(2400);dry[0]=1
        x,_=process(dry,1,0,track([0,0,1]),track([0,0,0]),rt60=.6,wet=.6)
        y,_=process(dry,1,0,track([0,0,1]),track([0,0,0]),rt60=.6,wet=.6)
        self.assertTrue(np.array_equal(x,y))
        self.assertGreater(rms(x[5000:15000]),1e-6)
        self.assertGreater(rms(x[5000:10000]),rms(x[20000:25000])*3)
    def test_invalid(self):
        with self.assertRaises(ValueError):trajectory([[0,[0,0,0]],[.1,[11,0,0]]],1)
        with self.assertRaises(ValueError):trajectory([[.1,[0,0,0]]],1)
    def test_pipeline(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)
            with wave.open(str(p/"dry.wav"),"wb") as w:
                w.setparams((1,2,RATE,0,"NONE","not compressed"));w.writeframes((tone(d=.3)*32767).astype("<i2").tobytes())
            scene=dict(schema=1,duration=1,listener={"position":[[0,[0,0,0]]]},sources=[dict(id="a",path="dry.wav",position=[[0,[0,0,3]]])])
            (p/"scene.json").write_text(json.dumps(scene))
            a=render_scene(p/"scene.json",p/"a");b=render_scene(p/"scene.json",p/"b")
            self.assertEqual(a["mix"]["outputs"]["mix.wav"],b["mix"]["outputs"]["mix.wav"])
            self.assertEqual(a["mix"]["frames"],RATE)
            self.assertLessEqual(a["mix"]["peak"],1)

if __name__=="__main__":unittest.main()
