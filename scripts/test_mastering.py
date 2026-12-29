import json,tempfile,unittest
from pathlib import Path
import numpy as np
from audio_mastering import equalize,compressor,duck_envelope,mastering,measure_audio,render_master,read_stereo,RATE
from audio_core import sha,write_wav


def tone(f=1000,seconds=2,amp=.1):
    x=(amp*np.sin(2*np.pi*f*np.arange(round(seconds*RATE))/RATE)).astype(np.float32)
    return np.column_stack((x,x))

def rms(x):return float(np.sqrt(np.mean(x*x)))

class MasteringTests(unittest.TestCase):
    def test_eq_gain(self):
        x=tone(1000)+tone(5000)
        y=equalize(x,[dict(frequency_hz=1000,q=4,gain_db=-12)])
        a=np.abs(np.fft.rfft(x[RATE:,0]));b=np.abs(np.fft.rfft(y[RATE:,0]))
        self.assertAlmostEqual(20*np.log10(b[1000]/a[1000]),-12,delta=.15)
        self.assertLess(abs(20*np.log10(b[5000]/a[5000])),.3)
        self.assertEqual(y.shape,x.shape)
    def test_compression_linked(self):
        x=np.concatenate((tone(seconds=1,amp=.05),tone(seconds=1,amp=.6)))
        x[:,1]*=.5
        y,reduction=compressor(x,dict(threshold_db=-25,ratio=4))
        self.assertGreater(reduction,10)
        self.assertLess(rms(y[-RATE//2:])/rms(y[:RATE//2]),4)
        self.assertTrue(np.allclose(y[:,1],y[:,0]*.5))
    def test_ducking(self):
        x=np.zeros((3*RATE,2),np.float32);x[RATE:2*RATE]=tone(seconds=1,amp=.2)
        env,maximum=duck_envelope(x,dict(depth_db=12,threshold_db=-40,attack_ms=20,release_ms=150))
        self.assertAlmostEqual(maximum,12,delta=.1)
        self.assertEqual(env[0],1)
        self.assertLess(env[int(1.5*RATE)],.3)
        self.assertGreater(env[-1],.99)
        self.assertTrue(np.all(duck_envelope(np.zeros_like(x),{})[0]==1))
    def test_loudness_preserve(self):
        x=tone(seconds=3,amp=.04)
        y,m=mastering(x,dict(target_lufs=-16,ceiling_dbtp=-1,mode="preserve"))
        self.assertTrue(m["target_within_1_lu"])
        self.assertLessEqual(m["output"]["true_peak_dbtp"],-1)
        self.assertEqual(x.shape,y.shape)
        self.assertFalse(m["limiter_used"])
    def test_ceiling_limiter_and_preserve_constraint(self):
        x=tone(seconds=3,amp=.04);x[60000:60240]=tone(seconds=.005,amp=.98)
        _,m=mastering(x,dict(target_lufs=-12,ceiling_dbtp=-1,mode="preserve"))
        self.assertFalse(m["target_within_1_lu"])
        self.assertLessEqual(m["output"]["true_peak_dbtp"],-1)
        y,l=mastering(x,dict(target_lufs=-12,ceiling_dbtp=-1,mode="limit"))
        self.assertTrue(l["limiter_used"])
        self.assertEqual(y.shape,x.shape)
        self.assertLessEqual(l["output"]["true_peak_dbtp"],-1)
        self.assertGreater(l["output"]["integrated_lufs"],m["output"]["integrated_lufs"])
        # Confirm latency compensation: impulses stay at same sample.
        self.assertLess(abs(np.argmax(np.abs(y[:,0]))-np.argmax(np.abs(x[:,0]))),241)
    def test_silent_and_invalid(self):
        self.assertIsNone(measure_audio(np.zeros((RATE,2),np.float32))["integrated_lufs"])
        with self.assertRaises(ValueError):mastering(np.zeros((RATE,2),np.float32),{})
        with self.assertRaises(ValueError):equalize(tone(),[dict(frequency_hz=25000,q=1,gain_db=2)])
    def test_full_pipeline(self):
        with tempfile.TemporaryDirectory() as td:
            d=Path(td)
            x=tone(500,2);x[:RATE]=0
            write_wav(d/"voice.wav",x);write_wav(d/"bed.wav",tone(1000,2))
            p=d/"p.json";plan=dict(schema=1,duration=2,stems=[
                dict(id="voice",role="dialogue",path="voice.wav",sha256=sha(d/"voice.wav")),
                dict(id="bed",role="music",path="bed.wav",sha256=sha(d/"bed.wav"))],
                duck=dict(depth_db=9),master=dict(target_lufs=-16,ceiling_dbtp=-1))
            p.write_text(json.dumps(plan))
            r=render_master(p,d/"a")
            self.assertEqual(len(read_stereo(d/"a"/"master.wav")),2*RATE)
            self.assertGreater(r["duck_max_db"],8)
            self.assertLessEqual(r["master_file"]["true_peak_dbtp"],-1)
            self.assertEqual(r["hashes"]["master.wav"],sha(d/"a"/"master.wav"))
            plan["stems"][0]["sha256"]="bad";p.write_text(json.dumps(plan))
            with self.assertRaises(ValueError):render_master(p,d/"b")
if __name__=="__main__":unittest.main()
