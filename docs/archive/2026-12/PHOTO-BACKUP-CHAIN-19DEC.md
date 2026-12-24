# Photo backup chain — 19 Dec 2026 research faisla

Research: `~/workspace/research_notes/photo-backup-api-permanent-20261219-0929/report.md`
Sach: koi ek provider permanent + free + no-card + quality sab nahi deta.

## Chain (lagi hui / lagni hai)

1. **Cloudflare FLUX.2 klein-4b** — primary. 10,000 neurons/day,
   per-run budget 4,500, photo 576×1024 (~104 neurons).
2. **Agnes AI** (`agnes-image-2.5-flash`, fallback 2.1) — **lag gaya
   19 Dec**. Free trial price $0, card kabhi nahi (card maange toh
   rukna hai). Key: platform.agnes-ai.com par channel-manager naam
   ki alag key → GitHub secret `AGNES_API_KEY` (owner step).
   Quality A/B test pehle: `tools/agnes_ab_test.py` — 10 prompt
   dono route, contact sheet, faisla Rishabh ka. Trial kabhi bhi
   khatm ho sakta hai, isliye akela bharosa nahi.
3. **NVIDIA flux.2-klein-4b** — wahi model, quality pakki, par
   trial terms production rokta hai. **Faisla Rishabh ka hai,
   bina uski haan production mein nahi lagega.**
4. **Kaggle T4 batch self-host klein** — sabse tikau raasta,
   jaanch neeche.
5. **LightCanvas 10/day + AI Horde** — overflow filler, baad mein.
6. **Runware $2** — emergency reserve, abhi claim nahi karna
   (expiry clock shuru ho sakta hai).

## Kaggle batch photo raasta — jaanch (19 Dec)

- Maujooda bandobast: Kaggle account phone-verified, T4×2,
  ~30 GPU-h/week, ACE-Step gaana yahi chalta hai
  (`pipeline/kaggle_api.py` push/poll/output wiring maujood).
- Model: FLUX.2 klein 4B Apache-2.0, ~13 GB VRAM bf16; T4 par
  bf16 hardware nahi — fp16/GGUF Q8/Q4 lagega. Measured
  374 img/h batched 1024² (research), 36 photo ≈ 15–40 min
  download mila kar.
- Download ~16 GB/run sabse bada kharcha — weights ek baar
  private Kaggle Dataset bana kar attach karna hoga (owner step,
  ek baar ka kaam).
- Queue stall >1 h report hai — just-in-time nahi, **stockpile**
  ke liye sahi hai: agle run ki photo pehle se bana kar rakho.
- Kaggle terms personal/non-commercial report hai — monetised
  use se pehle kaggle.com/terms asal padhna baaki.
- Faisla: abhi banana nahi; Agnes A/B pass ho jaye toh Kaggle
  batch dusra backup bankar baad mein lagega. Agnes fail ho toh
  yahi pehla kaam hoga.
