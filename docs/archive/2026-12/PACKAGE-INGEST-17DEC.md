# Package Ingest — ChatGPT packages system-layak (17 Dec 2026)

## Sach pehle
Packages (FrameWala 1–16, SnapBakchod 01–18 corrected, RamTech 17 kits)
scripts/plans hain, asal media nahi. Ye kaam unhe Channel Manager ki
maujooda queue ke job shape mein badalne ka rasta hai — **3 live proof
ka badal nahi hai, side kaam hai.** Asal package script abhi ChatGPT
chats mein hai; repo mein nakli script nahi bhara gaya, sirf khaali
templates (`pipeline/packages/*.json`) taiyaar hain.

## Kaise chalega
1. Package entry `pipeline/packages/framewala.json` /
   `snapbakchod.json` / `ramtech.json` mein list ke roop mein rakho.
2. Nightly mein `PACKAGE_INGEST_ENABLED=true` ho tabhi
   `pipeline/package_ingest.apply_package_ingest()` chalega
   (default band — flag band par state bilkul untouched).
3. Har entry validate hoti hai, no-repeat ledger
   (`usedSeedTopics`, weekly_queue wala hi) se takrati hai, phir
   cadence din par queue job banti hai. Din aane par waiting job
   queued ho jata hai. Generation runner use manual job ki tarah
   uthata hai.
4. Posting se koi lena-dena nahi — approve/post sirf Rishabh ki
   final haan par.

## Entry format
```json
{
  "package_id": "framewala-01",
  "channel": "framewala",
  "kind": "reels",
  "topic": "portrait grade ki teen galtiyaan",
  "hook": "Photo dull lag rahi hai? Ye teen galtiyaan hain",
  "script": ["Pehli galti: zyada saturation", "..."],
  "caption": "Portrait grade ki teen aam galtiyaan #editing",
  "tags": ["photoediting", "portrait", "framewala"],
  "title": "optional — na ho toh hook se banta hai",
  "format": "optional (FrameWala) / occupation, service, problem (RamTech)"
}
```

- channel: `snap|snapbakchod|editing|framewala|ramtech|ramtechlabs`
- kind: snap → `shayari|comedy|song_master`; editing/ramtech → `reels`
- caption ≤ 500 akshar, tags ≤ 30, script ≤ 40 line
- RamTech job par `concept demo` label zabardasti lagta hai
  (jhootha client/result nahi)
- Di hui purani shayari, secret-jaisi string, bidi/control akshar —
  reject, wajah nightly summary mein dikhegi

## No-repeat + cadence
- Topic exact ya near-duplicate (≥0.85 jaccard) ledger mein ho toh
  reject; accepted topic usi ledger mein likhta hai.
- `package_id` dobara ingest nahi hota (`packageLedger` + maujood job).
- Cadence weekly_queue wali hi: Snap shayari Som/Budh/Shukra, comedy
  Mangal/Guru/Ravi, song Shanivaar, FrameWala/RamTech Som–Shani.
  Ek din ek channel/kind ka ek hi package job — roz kul 3 wali
  cadence tootti nahi, baaki agle cadence dinon par lagte hain.

## Baaki kaam (asal content)
ChatGPT chats se 16 + 18 + 17 entries is format mein nikal kar
templates mein bharna hai — woh content yahan invent nahi kiya gaya.
Bharne ke baad flag on karke ek nightly run mein accepted/rejected
summary dekhna asal pariksha hogi.
