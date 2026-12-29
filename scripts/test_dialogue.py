import unittest,tempfile,json,wave,copy
from pathlib import Path
import numpy as np
from audio_dialogue import process_voice,mouth_activity,import_phonemes,produce,write_mono,read_voice,RATE
from audio_core import sha

def tone(f,seconds=1):return .25*np.sin(2*np.pi*f*np.arange(round(seconds*RATE))/RATE)
def rms(x):return np.sqrt(np.mean(x*x))
class DialogueTests(unittest.TestCase):
    def test_filter_and_length(self):
        x=tone(1000)+tone(8000)
        y,_=process_voice(x,{"highpass_hz":300,"lowpass_hz":3000,"compress_ratio":1})
        p=np.abs(np.fft.rfft(y))
        self.assertEqual(len(x),len(y));self.assertGreater(p[1000]/p[8000],30)
    def test_compression(self):
        x=np.concatenate((tone(500)*.1,tone(500)*3))
        y,_=process_voice(x,{"compress_ratio":4,"compress_threshold_db":-24})
        self.assertLess(rms(y[70000:90000])/rms(y[10000:30000]),15)
        self.assertLessEqual(np.max(np.abs(y)),.90001)
    def test_activity(self):
        x=np.concatenate((np.zeros(RATE//2),tone(500,1),np.zeros(RATE//2)))
        cues=mouth_activity(x)
        self.assertEqual(cues[0][1],0);self.assertEqual(cues[-1],(len(x),0.))
        self.assertGreater(max(w for _,w in cues),.5)
    def test_phoneme_mapping(self):
        marks=[dict(start=.1,end=.3,phoneme="m"),dict(start=.3,end=.6,phoneme="a")]
        c=import_phonemes(marks,RATE,RATE,"manual_verified")
        self.assertEqual([v["viseme"] for v in c],["REST","MBP","A","REST"])
        self.assertEqual(c[1]["start_sample"],52800)
        for origin,items in (("guessed",marks),("external_aligner",[dict(start=0,end=.5,phoneme="?")]),("manual_verified",marks+marks)):
            with self.assertRaises(ValueError):import_phonemes(items,0,RATE,origin)
    def test_silence(self):
        with self.assertRaises(ValueError):process_voice(np.zeros(RATE),{})
    def test_source_binding_and_receipts(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);write_mono(p/"speech.wav",tone(600,.5))
            v=dict(character_id="A",provider="fixture",voice_ref="voice-A",language="en")
            line=dict(id="one",character_id="A",text="test",path="speech.wav",sha256=sha(p/"speech.wav"),voice_ref="voice-A",start=.5)
            plan=dict(schema=1,duration=2,voices=[v],lines=[line])
            q=p/"plan.json";q.write_text(json.dumps(plan))
            a=produce(q,p/"a");b=produce(q,p/"b")
            self.assertEqual(a["mix"]["outputs"]["mix.wav"],b["mix"]["outputs"]["mix.wav"])
            face=json.loads((p/"a"/"facial_cues.json").read_text())
            self.assertEqual(face["lines"][0]["mode"],"amplitude_jaw_only")
            self.assertEqual(face["lines"][0]["start_sample"],24000)
            self.assertEqual(a["mix"]["frames"],2*RATE)
            self.assertIn("00:00:00,500 --> 00:00:01,000",(p/"a"/"dialogue.srt").read_text())
            for change in ("voice","hash","overlap","duration"):
                z=copy.deepcopy(plan)
                if change=="voice":z["lines"][0]["voice_ref"]="voice-B"
                if change=="hash":z["lines"][0]["sha256"]="bad"
                if change=="overlap":z["lines"].append(dict(line,id="two",start=.6))
                if change=="duration":z["lines"][0]["start"]=1.8
                q.write_text(json.dumps(z))
                with self.assertRaises(ValueError):produce(q,p/change)
    def test_distinct_speakers_and_import(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);write_mono(p/"a.wav",tone(440,.5));write_mono(p/"b.wav",tone(700,.5))
            voices=[dict(character_id=c,provider="fixture",voice_ref=c,language="id") for c in ("a","b")]
            lines=[dict(id=c,character_id=c,voice_ref=c,path=c+".wav",sha256=sha(p/(c+".wav")),text=c,start=.2,
                        phonemes=[dict(start=.1,end=.2,phoneme="i")],phoneme_origin="manual_verified") for c in ("a","b")]
            q=p/"p.json";q.write_text(json.dumps(dict(schema=1,duration=1,voices=voices,lines=lines)))
            produce(q,p/"out")
            f=json.loads((p/"out"/"facial_cues.json").read_text())
            self.assertEqual({x["character_id"] for x in f["lines"]},{"a","b"})
            self.assertEqual(f["lines"][0]["cues"][1]["viseme"],"I")
if __name__=="__main__":unittest.main()
