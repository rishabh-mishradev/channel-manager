"""Run #88 jad: jude shabd do line mein bante hon toh line seema.

'ban' (line 3 ka aakhiri) + 'jayegi' (line 4 ka pehla) ek hi
observed shabd 'banjayegi' bankar aaya. Har token ko aadha samay
mila, par line start/end poore observed span se liye gaye — isliye
'line 4 overlaps previous line' + dono start/end mismatch ek saath
aaye aur sahi gaana WAITING ho gaya. Line seema ab token_assign se.
"""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from song_lyric_alignment import align_reference_lyrics

class LineBoundaryJoinedWord(unittest.TestCase):
    def test_joined_word_across_lines_aligns(self):
        lines = ["abhi shok ke liye likhta hu", "kabhi jarurat ban",
                 "jayegi aaj lafzon mein"]
        words = [
            {"word": w, "start": s, "end": e} for w, s, e in [
                ("abhi",0,0.5),("shok",0.5,1),("ke",1,1.3),("liye",1.3,1.8),
                ("likhta",1.8,2.4),("hu",2.4,2.8),("kabhi",3,3.6),
                ("jarurat",3.6,4.4),("banjayegi",4.4,5.6),("aaj",5.8,6.2),
                ("lafzon",6.2,6.9),("mein",6.9,7.4)]]
        r = align_reference_lyrics(lines, words, 10.0)
        self.assertEqual(r["status"], "ALIGNED", r["problems"])
        self.assertEqual(r["lines"][1]["end"], 5.0)
        self.assertEqual(r["lines"][2]["start"], 5.0)

if __name__ == "__main__":
    unittest.main()
