"""Symbolic score compilation, independent MIDI decoding, native audio proof."""
import json,struct,tempfile,unittest,wave
from pathlib import Path
import numpy as np
from audio_score import compile_score,render_score,transform_motif,PPQN,RATE

def fixture():
    return {"schema":1,"duration_beats":6,"tempo":[[0,120],[2,60]],"sections":[{"beat":0,"label":"start"},{"beat":2,"label":"turn"}],
            "tracks":[{"id":"lead","instrument":"keys","notes":[[0,1,[60,64,67],85],[2,1,69,90],[4,1,72,75]]},
                      {"id":"drums","instrument":"percussion","notes":[[1,.5,36,100]]}]}

def decode_smf(path):
    data=path.read_bytes()
    assert data[:4]==b"MThd"
    length,fmt,num,division=struct.unpack(">IHHH",data[4:14])
    assert length==6 and fmt==1
    pos=14; tracks=[]
    for _ in range(num):
        assert data[pos:pos+4]==b"MTrk"
        n=struct.unpack(">I",data[pos+4:pos+8])[0];pos+=8
        end=pos+n;tick=0;events=[]
        def read_vlq():
            nonlocal pos
            value=0
            while True:
                b=data[pos];pos+=1;value=(value<<7)|(b&127)
                if b<128:return value
        while pos<end:
            tick+=read_vlq();status=data[pos];pos+=1
            if status==255:
                typ=data[pos];pos+=1;size=read_vlq();payload=data[pos:pos+size];pos+=size
                events.append((tick,(status,typ),payload))
            else:
                size=1 if status>>4 in (12,13) else 2
                payload=data[pos:pos+size];pos+=size;events.append((tick,(status,),payload))
        assert pos==end
        tracks.append(events)
    assert pos==len(data)
    return division,tracks

class ScoreTests(unittest.TestCase):
    def test_tempo_and_chords(self):
        total,t,tr,markers,_=compile_score(fixture())
        self.assertEqual(total,6*PPQN)
        self.assertEqual(t.seconds(total),5)
        self.assertEqual(t.seconds(3*PPQN),2)
        self.assertEqual(len(tr[0]["notes"]),5)
        self.assertEqual(tr[1]["channel"],9)
        self.assertEqual(len(markers),2)
    def test_motif(self):
        motif=[[0,1,60,80],[1,.5,[64,67],90]]
        self.assertEqual(transform_motif(motif,2,2,4,.5),[[4,2,62,40],[6,1,[66,69],45]])
        self.assertEqual(motif[0],[0,1,60,80])
    def test_rejections(self):
        for mode in ("tempo","end","overlap","pitch","drum","instrument","grid"):
            p=fixture()
            if mode=="tempo":p["tempo"]=[[1,120]]
            if mode=="end":p["tracks"][0]["notes"][0][1]=7
            if mode=="overlap":p["tracks"][0]["notes"].append([.5,1,60,80])
            if mode=="pitch":p["tracks"][0]["notes"][0][2]=120
            if mode=="drum":p["tracks"][1]["notes"][0][2]=60
            if mode=="instrument":p["tracks"][0]["instrument"]="none"
            if mode=="grid":p["tracks"][0]["notes"][0][0]=.0001
            with self.subTest(mode=mode),self.assertRaises(ValueError):compile_score(p)
    def test_audio_midi_determinism(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp);src=d/"score.json";src.write_text(json.dumps(fixture()))
            a=render_score(src,d/"a");b=render_score(src,d/"b")
            self.assertEqual(a["outputs"],b["outputs"]);self.assertEqual(a["duration"],5)
            self.assertGreater(a["peak"],0);self.assertLess(a["peak"],1)
            with wave.open(str(d/"a"/"score.wav"),"rb") as w:
                self.assertEqual(w.getnframes(),5*RATE)
                x=np.frombuffer(w.readframes(5*RATE),dtype="<i2").reshape(-1,2)
            self.assertTrue(x[:RATE//2].any())
            self.assertFalse(x[-RATE:].any())
            division,tracks=decode_smf(d/"a"/"score.mid")
            self.assertEqual(division,PPQN)
            self.assertEqual(len(tracks),3)
            self.assertEqual([int.from_bytes(p,"big") for _,s,p in tracks[0] if s==(255,81)],[500000,1000000])
            self.assertEqual([t for t,s,p in tracks[1] if s==(0x90,) and p[0]==69],[2*PPQN])
            self.assertTrue(any(s==(0x99,) and p[0]==36 for _,s,p in tracks[2]))
            self.assertTrue(all(t[-1][0]==6*PPQN for t in tracks))
    def test_all_instruments(self):
        p={"schema":1,"duration_beats":4,"tracks":[{"id":n,"instrument":n,"notes":[[0,1,36 if n=="percussion" else 60,90]]} for n in ("strings","brass","keys","pluck","bass","pad","percussion")]}
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp);f=d/"p.json";f.write_text(json.dumps(p))
            r=render_score(f,d/"out");self.assertEqual(len(r["note_counts"]),7);self.assertGreater(r["peak"],0)
if __name__=="__main__":unittest.main()
