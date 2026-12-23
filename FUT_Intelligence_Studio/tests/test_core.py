import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from core import database,save_video,get_videos,import_csv,video_diagnostics,hook_review,parse_silences,srt_timestamp

class CoreTests(unittest.TestCase):
    def test_persistence_and_import(self):
        with tempfile.TemporaryDirectory() as d:
            con=database(Path(d)/'test.sqlite')
            save_video(con,{'platform':'TikTok','title':'Teste real','views':100})
            n,errs=import_csv(con,'platform,title,views\nYouTube Shorts,Outro,200\nInstagram Reels,Terceiro,50\n')
            self.assertEqual((n,len(errs)),(2,0))
            self.assertEqual(len(get_videos(con)),3)
            with self.assertRaises(ValueError):save_video(con,{'platform':'TikTok','title':'Inválido','views':-1})
    def test_silence(self):
        events='silence_start: 2.0\nsilence_end: 3.0 | silence_duration: 1.0\nsilence_start: 5.0\nsilence_end: 5.7'
        clips=parse_silences(events,8,pad=0.1)
        self.assertEqual(len(clips),3)
        self.assertAlmostEqual(clips[0][1],2.1)
    def test_srt(self):
        self.assertEqual(srt_timestamp(61.234),'00:01:01,234')
    def test_hooks_and_diagnostic(self):
        self.assertTrue(hook_review('Olá pessoal, hoje tem futebol.'))
        row={'id':1,'platform':'TikTok','views':150,'duration_sec':30,'avg_watch_sec':8,'completion_pct':10}
        self.assertTrue(video_diagnostics(row,[row]))

if __name__=='__main__':unittest.main()
