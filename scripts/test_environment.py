"""Procedural environment/interaction validation, no media dependency."""
import json
import tempfile
import unittest
from pathlib import Path
import numpy as np
from audio_environment import RATE, MODELS, MATERIALS, render_procedural
from audio_core import render, analyze_wav

def proc(model,seconds=2,seed=42):
    return render_procedural({"schema":1,**model},round(seconds*RATE),seed)

def rms(y): return float(np.sqrt(np.mean(y*y)))

class EnvironmentTests(unittest.TestCase):
    def test_weather_determinism_and_no_loop(self):
        for kind in ("wind","rain","water","fire"):
            with self.subTest(kind=kind):
                model={"type":kind,"intensity":.8,"density":.7,"turbulence":.6}
                a,rec=proc(model);b,rec2=proc(model)
                self.assertTrue(np.array_equal(a,b));self.assertEqual(rec,rec2)
                self.assertFalse(np.array_equal(a[:RATE],a[RATE:]))
                self.assertFalse(np.array_equal(a,proc(model,seed=12)[0]))
                self.assertGreater(rms(a),0)
    def test_zero_intensity(self):
        for kind in ("wind","rain","water","fire"):
            a,r=proc({"type":kind,"intensity":0,"density":1})
            self.assertFalse(a.any());self.assertEqual(r["generated_transients"],0)
    def test_rain_density(self):
        a,r=proc({"type":"rain","intensity":.8,"density":.1},5)
        b,s=proc({"type":"rain","intensity":.8,"density":.9},5)
        self.assertGreater(s["generated_transients"],r["generated_transients"]*4)
        self.assertGreater(rms(b),rms(a))
    def test_weather_automation(self):
        a,_=proc({"type":"wind","intensity":[[0,0],[.5,0],[1.5,1],[2,1]],"turbulence":0})
        self.assertFalse(a[:RATE//2].any());self.assertGreater(rms(a[3*RATE//2:]),.05)
        a,r=proc({"type":"water","flow":0,"intensity":1})
        b,s=proc({"type":"water","flow":1,"intensity":1})
        self.assertEqual(r["generated_transients"],0);self.assertGreater(s["generated_transients"],0)
        self.assertFalse(np.array_equal(a,b))
    def test_materials_distinct_and_onsets(self):
        waves=[]
        for name in MATERIALS:
            a,r=proc({"type":"contacts","events":[{"id":"event","material":name,"time":.5,"action":"impact","mass_kg":1,"velocity_mps":4}]})
            self.assertFalse(a[:RATE//2].any())
            self.assertTrue(a[RATE//2:RATE].any())
            self.assertEqual(r["events"][0]["sample_start"],RATE//2)
            waves.append(a)
        self.assertEqual(len({a.tobytes() for a in waves}),len(MATERIALS))
    def test_contact_dynamics_and_event_identity(self):
        e={"id":"step","time":.2,"material":"soil","action":"step","mass_kg":8,"velocity_mps":.5,"object_id":"walker"}
        m={"type":"contacts","events":[e]}
        a,r=proc(m)
        b,s=proc({"type":"contacts","events":[{**e,"velocity_mps":2}]})
        self.assertGreater(rms(b),rms(a)*1.5)
        self.assertEqual(r["events"][0]["object_id"],"walker")
        c,_=proc({"type":"contacts","events":[{"id":"later","material":"metal","time":1.5},e]})
        self.assertTrue(np.array_equal(a[:RATE],c[:RATE]))
        d,_=proc({"type":"contacts","events":[{**e,"action":"impact"}]})
        self.assertFalse(np.array_equal(a,d))
    def test_friction_controls(self):
        a,_=proc({"type":"friction","material":"gravel","speed_mps":0})
        b,_=proc({"type":"friction","material":"gravel","speed_mps":1,"pressure":0})
        self.assertFalse(a.any());self.assertFalse(b.any())
        c,_=proc({"type":"friction","material":"gravel","speed_mps":1,"pressure":.2})
        d,_=proc({"type":"friction","material":"gravel","speed_mps":4,"pressure":.8})
        self.assertGreater(rms(d),rms(c)*3)
    def test_invalid(self):
        cases=[{"type":"not-implemented"},{"type":"rain","density":2},{"type":"wind","intensity":[[0,.2],[0,.4]]},
               {"type":"contacts","events":[{"id":"x","time":2,"material":"wood"}]},
               {"type":"contacts","events":[{"id":"x","time":.2,"material":"unknown"}]},
               {"type":"contacts","events":[{"id":"x","time":.2,"material":"wood"},{"id":"x","time":1,"material":"wood"}]},
               {"type":"friction","material":"stone","speed_mps":-2}]
        for m in cases:
            with self.subTest(m=m),self.assertRaises(ValueError):proc(m)
    def test_mixer_receipt_and_boundaries(self):
        with tempfile.TemporaryDirectory() as temp:
            d=Path(temp);p=d/"plan.json"
            p.write_text(json.dumps({"schema":1,"duration":4,"cues":[{"id":"objects","kind":"procedural","stem":"sfx","start":1,"end":3,"model":{"schema":1,"type":"contacts","events":[{"id":"touch","time":.5,"material":"stone"}]}}]}))
            report=render(p,d/"a",True);r2=render(p,d/"b",False)
            self.assertEqual(report["outputs"]["mix.wav"],r2["outputs"]["mix.wav"])
            self.assertEqual(report["frames"],4*RATE)
            self.assertEqual(report["cues"][0]["sample_start"],RATE)
            self.assertEqual(report["cues"][0]["procedural"]["events"][0]["sample_start"],RATE//2)
            self.assertEqual(analyze_wav(d/"a"/"mix.wav",0,1)["channels"][0]["sample_peak"],0)
            self.assertGreater(analyze_wav(d/"a"/"mix.wav",1.5,.5)["channels"][0]["sample_peak"],0)
if __name__=="__main__": unittest.main()
