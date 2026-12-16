# Mercury BGM bed seed-variation draft (15 Dec 2026)

Status: DRAFT ONLY. Asal pipeline apply NAHI kiya (laptop copy chal
raha hai). Posting taale band, koi post/deploy/push/network/secrets/
migration nahi. Jhootha done nahi.

## Gap (asal code + probe se verify)

Pichhle reel component-novelty draft ka agla gap yahi tha:
`reel_factory.make_music_bed(kind, durations, out_wav, gain=1.0)`
poori deterministic hai — chord progression kind-wise fixed, koi seed
nahi. Probe: ek hi kind+durations par do baar bed banaya, dono ka
sha256 ek (`f5faa3c6...`), `audio_novelty` fingerprint bhi ek.
Matlab component-novelty ka sakht BGM gate lagte hi dusre job ka bed
repeat maan kar rukega, chahe script/photo/voice sab naye hon.

## Mercury rounds (low, max 65536, ek-ek call)

- Round1 (7,406 token): `seed=None` legacy byte-identical PASS, alag
  seed par sha alag PASS, LEKIN audio_novelty similarity har kind
  (song/shayari/bakchodi/editing/ramtech), do duration set, 6 seed ke
  saare 15 pair mein **1.000**. Transpose/rotation/harmonic/detune ka
  chhota farak 8-band volume-invariant token badalta hi nahi. Test
  chook: malformed list mein `None` (valid legacy hai), Unicode seed
  reject.
- Corrected round (9,260 token): arrangement-family ka khayal sahi,
  par code REJECT — signature invent (`duration` scalar, `gain=0.5`,
  `output_path` optional, tuple return), mono bed, CHORDS ke midi
  note ko Hz maana, `_atomic_write_wav` galat args, meta shape badla,
  tests mein invent `music_bed` module + `audio_novelty()` function.
- Final design neeche Muse splice hai, Mercury ke family khayal par,
  asal anchors (`CHORDS`, `_hz`, `_finite_float`,
  `_atomic_write_wav`, stereo, durations list, meta shape) barkarar.

## Asal seekh (probe se sabit)

Sirf bed badalna kaafi nahi hai. Arrangement-family star ka farak
(register, pad/bass/pluck balance, gating, melody) laane par bhi
purani `audio_novelty.similarity` (band diff <=1, 8 mein 6 band mile
toh window match) alag-seed jodiyon ko zyadaatar >=0.80 deti rahi —
kasauti BGM ke liye zyada moti hai. Isliye draft ke do hisse hain,
dono lazmi:

1. **Seeded arrangement bed** — har job ka bed asal mein alag bane.
2. **BGM-role bareek similarity** — `similarity_fine` sirf
   `role="bgm"` jodiyon par; song/voiceover/final_audio ki purani
   kasauti bilkul nahi badlegi (unka duplicate pakadna kamzor nahi
   hoga).

## Final design

### 1. `make_music_bed(..., seed=None)`

- `seed=None`: purana synthesis loop bilkul waisa hi, byte-identical
  (probe PASS). Purane caller/test nahi tootte.
- Seed str/int; bool/blank/oversize (>256)/control-char/malformed
  par fail-closed `ValueError`/`TypeError`; Unicode printable chalega.
  Raw seed meta mein kabhi nahi — sirf `bed_seed_hash` (sha256 ke
  pehle 8 hex) + `bed_variation` descriptor (family/transpose).
- Seed se deterministic (hashlib + `random.Random(seed_int)`, global
  random/time/`hash()` nahi) 10 arrangement family mein se ek:
  `mid_tremolo`, `bright_pluck`, `sparse_bass_arp`, `high_shimmer`,
  `rhythmic_gated`, `wide_arp`, `deep_bass`, `musicbox`, `pulse`,
  `glass_pad`. Har family ka register band, pad/bass/pluck balance,
  harmonic brightness, arpeggio octave/density/decay, gate duty
  alag hai.
- Family ke andar seed-specific: transpose (family band ke andar),
  chord order permutation, voicing spread, arpeggio order/beat,
  16-step gate pattern + phase, accent pattern, aur soft melody line
  (16-step note pattern, step 0.25/0.5s, octave family ke hisaab se;
  deep_bass par halki/neeche). Note cap: pad/melody <=96 midi,
  pluck <=100 midi (kaan-phod high tone nahi).
- Quality barkarar: chord pad + bass + arpeggio + melody, sine drone
  nahi, peak `0.72*gain`, fade barkarar, ducked gain
  (`BED_GAIN_WITH_VOICE`) par bhi wahi peak niyam. Durations/kind/
  gain validation purani wali hi.
- Wahi seed+kind+durations+gain = byte-identical (retry idempotent,
  probe PASS). Alag seed = alag bytes.

### 2. Caller wiring (`render_with_meta`)

```python
_job_seed = hashlib.sha256("|".join([
    job["id"], job["channel"], job["kind"], "\n".join(lines),
]).encode("utf-8")).hexdigest()
audio_meta = make_music_bed(
    job["kind"], bed_durs, bed_wav,
    gain=BED_GAIN_WITH_VOICE if voice_parts else 1.0,
    seed=_job_seed)
```

Retry par wahi job/lines = wahi bed; naya job ya nayi lines = naya
bed. `audio_path` (ACE gaya gaana) wale raaste par bed banta hi
nahi, woh raasta untouched.

### 3. `audio_novelty.similarity_fine` (sirf BGM jodi par)

```python
def similarity_fine(fp_a, fp_b):
    """BGM ke liye bareek kasauti: window match tabhi jab 8 band ka
    ausat antar <=0.375 ho (purani kasauti: 6/8 band mein diff<=1).
    Silence/alignment niyam similarity() wale hi."""
    if not _valid_fp(fp_a) or not _valid_fp(fp_b):
        return 0.0
    a, b = fp_a["tokens"], fp_b["tokens"]
    query, target = (a, b) if len(a) <= len(b) else (b, a)
    q_live = sum(1 for t in query if t != -1)
    if q_live < MIN_MATCH_WINDOWS:
        return 0.0
    qa, ta = _arr(query), _arr(target)
    q_live_mask = qa[:, 0] != -9
    best = 0
    for start in range(len(target) - len(query) + 1):
        seg = ta[start:start + len(query)]
        mad = np.abs(qa.astype(int) - seg.astype(int)).mean(axis=1)
        m = int(((mad <= 0.375) & q_live_mask
                 & (seg[:, 0] != -9)).sum())
        best = max(best, m)
    return best / q_live
```

`check_and_register` mein: `role == "bgm"` aur entry ka role bhi
`"bgm"` ho tabhi `similarity_fine`, warna purani `similarity`.
Threshold wahi: >=0.80 blocked, >=0.55 waiting. Same-job chhoot,
shadow niyam, fail-closed sab barkarar.

## Jaanch (offline, asal run, /tmp prototype splice)

Prototype asal `reel_factory`/`audio_novelty` import karke, network
zero:

- `seed=None` legacy byte-identical: PASS. Same seed byte-identical:
  PASS.
- Wahi seeded bed volume 0.25 / MP3 64k / 1s trim+9s cut par
  `similarity_fine` = **1.000** teeno — asal repeat ab bhi pakda
  jata hai, kasauti kamzor nahi hui.
- Alag seed, 12 seed/kind, durations `[3,3,3,3]`, gain ducked,
  66 jodi/kind, `similarity_fine` max:
  song **0.766**, shayari **0.638**, bakchodi **0.617**,
  editing **0.702**, ramtech **0.787**. Kisi kind mein koi jodi
  >=0.80 nahi (blocked nahi hogi). Kuch jodi >=0.55 hain
  (song 2, shayari 2, bakchodi 2, editing 2, ramtech 7) — woh
  WAITING_FOR_MEDIA_REVIEW mein jayengi, chup pass nahi; ye seema
  owner ko batani hogi.
- Tulna: purani kasauti par wahi jodiyon mein 32-49 jodi/kind
  >=0.80 thi. Sirf seed-variation se kaam nahi banta tha, ye saboot
  hai.

Seema: ye prototype splice ki naap hai, asal `reel_factory` splice
ki nahi. Sunne ki quality (family bed awaaz ke neeche achha lagta
hai ya nahi) NOT VERIFIED — asal sunna Rishabh ka faisla hai.
Threshold calibration asal channel audio par baaki hai.

## Tests (apply par lazmi)

Plain unittest, network zero, tempfile:

1. `seed=None` meta purana shape, `bed_seed_hash` nahi; deterministic.
2. Same seed sha ek; alag seed sha alag; meta mein raw seed nahi.
3. Malformed seed fail (bool/blank/oversize/control/float/list);
   Unicode seed valid.
4. Gain peak <=0.72*gain; chords >=3; spectrum peaks >12 (purana
   test seed ke saath bhi); durations validation barkarar.
5. `similarity_fine`: wahi bed volume/MP3/trim par >=0.80;
   alag seed jodi <0.80 (upar wale 12-seed set par).
6. `check_and_register` role=bgm: pehla ok, wahi fp dusra job
   blocked, alag-seed fp ok/waiting (blocked nahi), same-job chhoot;
   role=voiceover par purani kasauti barkarar.

## Apply order / rollback

1. Component-novelty draft (photo/voiceover/BGM fingerprint return +
   gate loop) pehle ya saath — BGM fingerprint hi nahi hoga toh ye
   draft akela kuch nahi rokega.
2. `reel_factory.make_music_bed` seed param + seeded branch
   (legacy branch untouched) + caller seed wiring.
3. `audio_novelty.similarity_fine` + bgm-role chunav.
4. Upar wale tests + poori offline suite; phir sakht BGM gate ON.
Rollback ulta kram: gate pehle band/shadow, phir similarity_fine
chunav hatao, phir seed wiring hatao (seed=None legacy wapas);
registry entries barkarar, delete nahi.

## NOT VERIFIED / owner faisle

- Sunne ki quality har family ki, khaas kar deep_bass/glass_pad
  awaaz ke neeche — Rishabh sun kar faisla karega.
- >=0.55 waiting jodiyon ki dar asal job seed par — calibration
  baaki; waiting matlab owner review, repeat chup-chaap pass nahi.
- Asal render splice, laptop copy/push/CI baaki.

Agla gap: component-novelty + ye draft ka apply lane, ya agla
untouched gap.
