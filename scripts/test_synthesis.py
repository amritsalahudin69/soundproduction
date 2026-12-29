"""Targeted runtime and regression proof for modular audio synthesis."""
import json
from pathlib import Path
import tempfile
import unittest
import numpy as np
from audio_synthesis import RATE, render_patch, analyze_signal
from audio_core import render, analyze_wav

def patch(layer,n=RATE,seed=12):
    return render_patch({"schema":1,"layers":[layer]},n,seed)

class SynthesisTests(unittest.TestCase):
    def test_additive_frequency_and_harmonics(self):
        x=patch({"type":"additive","frequency":220,"harmonics":[1,.5,.25]})
        spec=np.abs(np.fft.rfft(x*np.hanning(len(x))))
        self.assertEqual(np.argmax(spec),220)
        self.assertAlmostEqual(spec[440]/spec[220],.5,places=2)
        self.assertAlmostEqual(spec[660]/spec[220],.25,places=2)

    def test_automation(self):
        x=patch({"type":"additive","frequency":[[0,100],[1,100],[2,400],[3,400]]},3*RATE)
        self.assertAlmostEqual(analyze_signal(x[:RATE])[0]["dominant_frequency_hz"],100,delta=1)
        self.assertAlmostEqual(analyze_signal(x[2*RATE:])[0]["dominant_frequency_hz"],400,delta=1)

    def test_fm(self):
        x=patch({"type":"fm","frequency":300,"ratio":.5,"index":2})
        spec=np.abs(np.fft.rfft(x*np.hanning(len(x))))
        self.assertGreater(spec[450],spec[390]*100)
        self.assertGreater(spec[600],spec[390]*100)

    def test_noise_band_and_seed(self):
        layer={"type":"band_noise","low_hz":500,"high_hz":2000,"envelope":{"attack":0,"release":0}}
        a,b,c=patch(layer),patch(layer),patch(layer,seed=13)
        self.assertTrue(np.array_equal(a,b))
        self.assertFalse(np.array_equal(a,c))
        power=np.abs(np.fft.rfft(a))**2
        self.assertLess(float((power[:500].sum()+power[2001:].sum())/power.sum()),1e-8)

    def test_modal_decay(self):
        x=patch({"type":"modal","modes":[{"frequency":500,"amplitude":.8,"t60":.5}],"envelope":{"attack":0,"release":0}})
        a=np.sqrt(np.mean(x[:2400]**2)); b=np.sqrt(np.mean(x[24000:26400]**2))
        self.assertAlmostEqual(b/a,.001,delta=.00002)

    def test_adsr(self):
        x=patch({"type":"additive","frequency":1000,"envelope":{"attack":.1,"decay":.1,"sustain":.4,"release":.2}})
        self.assertAlmostEqual(np.max(np.abs(x[11000:20000])),.4,places=3)
        self.assertLess(abs(float(x[-1])),1e-6)
        self.assertLess(np.max(np.abs(x[:480])),.11)

    def test_engine_rpm_and_load(self):
        layer={"type":"engine","cylinders":4,"rpm":[[0,900],[1,900],[2,3600],[3,3600]],"load":[[0,.1],[1,.1],[2,.9],[3,.9]]}
        x=patch(layer,3*RATE)
        idle=analyze_signal(x[:RATE])[0]; high=analyze_signal(x[2*RATE:])[0]
        self.assertAlmostEqual(idle["dominant_frequency_hz"],30,delta=1)
        self.assertAlmostEqual(high["dominant_frequency_hz"],120,delta=1)
        self.assertGreater(high["rms"],idle["rms"]*1.5)

    def test_invalid_rejections(self):
        invalid=[{"type":"additive","frequency":9000,"harmonics":[1,1,1]},
                 {"type":"fm","frequency":8000,"ratio":10,"index":8},
                 {"type":"band_noise","low_hz":1000,"high_hz":100},
                 {"type":"modal","modes":[{"frequency":0}]},
                 {"type":"engine","rpm":-1},
                 {"type":"additive","frequency":[[0,100],[0,200]]},
                 {"type":"additive","envelope":{"attack":.8,"decay":.8}},
                 {"type":"invented"}]
        for layer in invalid:
            with self.subTest(layer=layer), self.assertRaises(ValueError): patch(layer)

    def test_mix_integration_and_analysis(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp); src=d/"plan.json"
            src.write_text(json.dumps({"schema":1,"duration":3,"seed":2,"cues":[{"id":"s","start":1,"end":2,"stem":"sfx","kind":"patch","patch":{"schema":1,"layers":[{"type":"additive","frequency":200}]}}]}))
            a=render(src,d/"a",True);b=render(src,d/"b",False)
            self.assertEqual(a["outputs"]["mix.wav"],b["outputs"]["mix.wav"])
            self.assertEqual(a["cues"][0]["sample_start"],RATE)
            self.assertEqual(a["frames"],3*RATE)
            self.assertEqual(analyze_wav(d/"a"/"mix.wav",0,1)["channels"][0]["sample_peak"],0)
            self.assertEqual(analyze_wav(d/"a"/"mix.wav",1,1)["channels"][0]["dominant_frequency_hz"],200)

if __name__=="__main__": unittest.main()
