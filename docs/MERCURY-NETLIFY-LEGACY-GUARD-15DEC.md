# Mercury draft — NETLIFY-LEGACY-GUARD — 15 Dec 2026

> Raw Mercury draft (low, ek-ek). Asal code apply NAHI. Apply lane asal code se verify karke, invented hissa reject karke jode.

Gap: netlify.toml publish='.' legacy hai; Netlify credits sakt band hain, galti se build chale toh poora repo publish + credit kharch. Guard/removal ka surakshit draft, Cloudflare deploy par asar nahi.

---

# Channel Manager Draft — Netlify publish="." GAP

**Channels:** SnapBakchod | RamTech Labs | FrameWala  
**Posting:** DISABLED (NOT_BEFORE 2026-12-17)

---

## 1) Root cause (saboot ke saath)

`netlify.toml` mein:

```toml
[build]
  publish = "."
```

Ye legacy config hai. Matlab: koi bhi Netlify build trigger hone par **poora repo** publish hota hai — `.git/`, `node_modules/`, koi bhi secret file, sab. Netlify credits band hain → accidental build = credit kharch + poori repo public exposure.

## 2) Code badlav ka sketch

`netlify.toml` (root **aur** `deploy/` dono — parity maintain karne ke liye):

```toml
[build]
  publish = "deploy/"
```

Agar Netlify use nahi hota: dono jagah `netlify.toml` ko `netlify.toml.disabled` rename karo.

**Cloudflare deploy par asar nahi** — wo alag pipeline hai.

## 3) Test list

- [ ] `netlify build` local — sirf `deploy/` publish ho, poora repo nahi
- [ ] GitHub Actions `deploy-pages.yml` parity check pass ho (root ↔ `deploy/`)
- [ ] Cloudflare deploy pipeline unaffected rahe
- [ ] `deploy/` allowlist jaanch pass ho (koi stray file na ho)

## 4) Behaviour badlav (owner ko batane layak)

- Netlify build ab sirf `deploy/` folder publish karega, poora repo nahi
- Root-level file change jo `deploy/` mein sync nahi → deploy fail hoga (parity check)
- Netlify credit kharch sirf tab hoga jab `deploy/` ka content change ho

## 5) NOT VERIFIED

- Ye draft **NOT VERIFIED** hai — production par test nahi hua
- Pehle local `netlify build` + GitHub Actions workflow test karo, phir rollout
