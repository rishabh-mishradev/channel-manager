# Mercury Defect4 dry_run probe_media corrected (15 Dec 05:05 IST)

Mercury kul 5,481 token. Sirf corrected function manga gaya.

## Muse jaanch (asal exec, mock ffprobe/ffmpeg)
- PASS: asal prefixed line `[Parsed_volumedetect_0 @ 0x..] max_volume: -3.0 dB` ab parse hoti hai, loud pass; -91 silent fail; -inf fail; exact -40.0 pass; mean missing fail-closed; wrong-size/no-audio par ffmpeg nahi chalta.
- CHOOk (chhoti, apply se pehle band karni hai): (1) path=None par TypeError (purana draft sambhalta tha); (2) size ffprobe format.size se hai, getsize se nahi — format mein size gayab ho toh size_mb=0 aur >300MB jaanch bypass; (3) early/structural/ffmpeg-fail returns mein max_volume_db/mean_volume_db keys gayab (caller .get use karta hai, tootta nahi par asamanata hai).
- Draft lagbhag apply-ready, asal pipeline mein apply abhi nahi. Kuch post nahi hua, posting taale band.

Mercury output: /tmp/mercury_out.txt (is run ka); function upar wali jaanch ke saath rakha gaya hai, poora code pichle draft MERCURY-DEFECT4-DRYRUN-LOUD-15DEC.md ke function ka regex-parse wala sanskaran hai.
