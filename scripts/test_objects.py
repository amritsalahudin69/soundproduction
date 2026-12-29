"""Object lifecycle, state binding, deterministic event audio and cached audition."""
import copy,json,tempfile,unittest,wave
from pathlib import Path
import numpy as np
from audio_objects import compile_scene,inspect_scene,diff_scenes,audition_window
from audio_core import render,RATE

def fixture():
    return {"schema":1,"duration":6,"seed":12,"objects":[
        {"id":"car","start":1,"end":5,"state":{"rpm":[[1,900],[2,900],[3,3600],[5,3600]],"load":[[1,.3]],"pan":[[1,-.6],[5,.6]]},
         "bindings":[{"id":"motor","type":"engine","controls":{"rpm":"rpm","load":"load","pan":"pan"},"config":{"cylinders":4}}]},
        {"id":"walker","start":0,"end":6,"state":{"pan":[[0,.4]]},
         "contacts":[{"id":"step","time":5.25,"material":"wood","action":"step","tail":.3}]}]}

def pcm(path):
    with wave.open(str(path),"rb") as w:return np.frombuffer(w.readframes(w.getnframes()),dtype="<i2").reshape(-1,2).copy()

def peak_hz(x):
    x=x.astype(float); x-=x.mean()
    return np.argmax(np.abs(np.fft.rfft(x*np.hanning(len(x)))))*RATE/len(x)

class ObjectsTests(unittest.TestCase):
    def test_lifecycle_seek(self):
        f=fixture()
        self.assertNotIn("car",inspect_scene(f,.99)["active_objects"])
        self.assertEqual(inspect_scene(f,1)["active_objects"]["car"]["rpm"],900)
        self.assertEqual(inspect_scene(f,2.5)["active_objects"]["car"]["rpm"],2250)
        self.assertNotIn("car",inspect_scene(f,5)["active_objects"])
        self.assertEqual(inspect_scene(f,6)["active_objects"],{})
        a=inspect_scene(f,2.5);inspect_scene(f,4);self.assertEqual(a,inspect_scene(f,2.5))
    def test_binding_rebase(self):
        f=fixture();f["objects"][0]["bindings"][0].update(start=1.5,end=3.5)
        plan,_=compile_scene(f);c=plan["cues"][0]
        self.assertEqual(c["start"],1.5)
        self.assertEqual(c["patch"]["layers"][0]["rpm"],[[0,900],[.5,900],[1.5,3600],[2,3600]])
        contact=plan["cues"][1]
        self.assertEqual(contact["start"],5.25)
        self.assertEqual(contact["model"]["events"][0]["object_id"],"walker")
        self.assertEqual(contact["model"]["events"][0]["time"],0)
    def test_independent_instances_and_diff(self):
        f=fixture();clone=copy.deepcopy(f["objects"][0]);clone["id"]="car2";f["objects"].append(clone)
        g=copy.deepcopy(f);g["objects"][0]["state"]["rpm"][0][1]=1200
        self.assertEqual(inspect_scene(g,1)["active_objects"]["car2"]["rpm"],900)
        r=diff_scenes(f,g)
        self.assertEqual(r["changed"],["car/binding/motor"])
        self.assertEqual(r["unchanged"],["car2/binding/motor","walker/contact/step"])
        g["objects"][1]["contacts"].append({"id":"new","time":.4,"material":"stone"})
        self.assertEqual(diff_scenes(f,g)["added"],["walker/contact/new"])
        g["seed"]=99
        self.assertEqual(len(diff_scenes(f,g)["changed"]),3)
    def test_order_stability(self):
        f=fixture();g=copy.deepcopy(f);g["objects"].reverse()
        a,ar=compile_scene(f);b,br=compile_scene(g)
        self.assertEqual(a,b);self.assertEqual(ar["plan_hash"],br["plan_hash"])
    def test_invalid(self):
        for mutate in (
            lambda f:f["objects"].append(copy.deepcopy(f["objects"][0])),
            lambda f:f["objects"][0].update(end=1),
            lambda f:f["objects"][0]["state"]["rpm"].append([4,900]),
            lambda f:f["objects"][0]["bindings"][0]["controls"].update(rpm="missing"),
            lambda f:f["objects"][0]["bindings"][0].update(start=.5),
            lambda f:f["objects"][0]["bindings"][0].update(type="unsupported"),
            lambda f:f["objects"][1]["contacts"][0].update(time=6),
            lambda f:f["objects"][0]["state"]["rpm"][0].__setitem__(1,float("nan")),
        ):
            f=fixture();mutate(f)
            with self.assertRaises(ValueError):compile_scene(f)
        with self.assertRaises(ValueError):inspect_scene(fixture(),float("inf"))
    def test_actual_render_and_audition(self):
        with tempfile.TemporaryDirectory() as td:
            d=Path(td);p=d/"plan.json";plan,_=compile_scene(fixture());p.write_text(json.dumps(plan),encoding="utf-8")
            a=render(p,d/"a",True);b=render(p,d/"b",False)
            self.assertEqual(a["outputs"]["mix.wav"],b["outputs"]["mix.wav"])
            source=d/"a"/"mix.wav";x=pcm(source)
            self.assertEqual(len(x),6*RATE)
            self.assertFalse(x[:RATE].any())
            self.assertAlmostEqual(peak_hz(x[int(1.2*RATE):int(1.8*RATE),0]),30,delta=2)
            self.assertAlmostEqual(peak_hz(x[int(3.5*RATE):int(4.5*RATE),0]),120,delta=2)
            self.assertFalse(x[5*RATE:int(5.25*RATE)].any())
            self.assertTrue(x[int(5.25*RATE):int(5.5*RATE)].any())
            self.assertFalse(x[int(5.55*RATE):].any())
            r=audition_window(source,3.5,.5,d/"window.wav")
            self.assertEqual(r["frames"],RATE//2)
            self.assertTrue(np.array_equal(pcm(d/"window.wav"),x[int(3.5*RATE):4*RATE]))
            with self.assertRaises(ValueError):audition_window(source,5.8,.5,d/"bad.wav")

if __name__=="__main__":unittest.main()
