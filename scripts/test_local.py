"""Portable negative tests. Optional real runtime proof is documented in portability.md."""
import json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from audio_local import packs, check_model, list_voices, render_sampled, speak
from setup_runtime import install_voice

class LocalTests(unittest.TestCase):
    def test_inventory_not_installed(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertTrue(all(x['status']=='MISSING_OR_CORRUPT' for x in list_voices(d)))
    def test_no_silent_fallback(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):check_model(next(iter(packs())),d)
    def test_model_hash_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            voice=next(iter(packs())); entry=packs()[voice];(Path(d)/entry['files'][0]['name']).write_bytes(b'invalid')
            with self.assertRaises(ValueError):check_model(voice,d)
    def test_no_download_without_research_permission(self):
        with tempfile.TemporaryDirectory() as d:
            with patch('urllib.request.urlopen') as network:
                with self.assertRaises(ValueError):install_voice(d,next(iter(packs())))
                network.assert_not_called()
    def test_catalog_file_names_and_pins(self):
        for voice, entry in packs().items():
            self.assertEqual(entry['files'][0]['name'],voice+'.onnx')
            self.assertEqual(entry['files'][1]['name'],voice+'.onnx.json')
            for row in entry['files']:
                self.assertRegex(row['sha256'],r'^[a-f0-9]{64}$')
                self.assertGreater(row['size'],0)
    def test_soundfont_authorization_first(self):
        with self.assertRaises(ValueError):render_sampled('missing','missing','missing',False)
    def test_setup_verified_cache_and_corrupt_download(self):
        import hashlib, io
        payload=b'modelfixture'; row=dict(name='example.onnx',size=len(payload),sha256=hashlib.sha256(payload).hexdigest(),url='https://example.invalid/models')
        with tempfile.TemporaryDirectory() as d, patch('setup_runtime.packs',return_value={'test':{'research_only':False,'files':[row]}}), patch('urllib.request.urlopen',return_value=io.BytesIO(payload)) as net:
            install_voice(d,'test')
            install_voice(d,'test')
            self.assertEqual(net.call_count,1)
            p=Path(d)/'models'/row['name']; self.assertEqual(p.read_bytes(),payload)
            p.write_bytes(b'bad');net.return_value=io.BytesIO(b'wrong')
            with self.assertRaises(ValueError):install_voice(d,'test')
            self.assertEqual(p.read_bytes(),b'bad')
if __name__=='__main__':unittest.main()
