# Chotu Stack — Mercury Bulk Assignment (15 Dec 2026, taiyaar, apply NAHI hua)

## Kyun
15 Dec research: ek model 4-5 saal free nahi milega; fallback stack hi saalon chalega.
Abhi code mein (pipeline/dynamic_prompt_engine.py): Groq gpt-oss-120b -> Gemini 2.5 Flash -> NVIDIA Nemotron-3-Super-120B.
App UI mein OpenRouter/GLM naam hai par asal route/key NAHI — ye jhootha daava theek karna hai.
Sabse bada gap: Chotu ka turant smart-jawab backend endpoint juda nahi; mushkil sawal nightly queue mein jata hai.

## Mercury ko kaam (28 Dec se pehle, Mercury-first niyam)
1. Kram badlo: NVIDIA Nemotron pehla, Groq dusra, Gemini teesra (hardest Hindi/planning ke liye bachakar).
   - Har provider par 90% chetaavni / 100% par agla, quota khatm toh rukna, paid raasta kabhi nahi, card kabhi nahi.
   - Key sirf GitHub Secrets/backend mein, browser/chat mein kabhi nahi. Madhav ki key chhoona NAHI, sirf channel-manager naam wali keys.
2. OpenRouter asal route banao (OpenAI-compatible), free model hi, key secret OPENROUTER_API_KEY; key na ho toh saaf skip, jhootha naam UI se hatao jab tak route live na ho.
3. Cloudflare Workers AI text route jodo (abhi Cloudflare sirf FLUX photo ke liye hai), maujooda channel-manager token hi, naya kharcha nahi.
4. Z.ai GLM Flash text route code mein taiyaar rakho par key aane tak band (secret ZAI_API_KEY); Sarvam abhi NAHI (account/key Rishabh ke haan ke bina nahi).
5. Turant jawab endpoint ka design + code: Cloudflare Worker (free) jo app se sawal lekar upar wale kram se jawab de, auth owner-only, rate-limit, koi secret browser mein nahi. Deploy Rishabh ke haan ke baad hi.
6. UI ke saare kram-naam asal code se milao (app.js, deploy/app.js, tests/chotu.test.js) — jo route nahi hai uska naam nahi dikhega.
7. Tests: har provider fail/skip/quota par agla chale; key na ho toh crash nahi; UI naam = asal route. Proof: test output + ek asal sawal ka jawab kis provider se aaya, naam ke saath.

## Rishabh ke haath ka kaam (sirf ye)
- OpenRouter free key banana (card nahi) aur GitHub Secret mein daalna — form Muse bharega, woh sirf generate-copy-paste karega.
- Worker deploy ki haan.
Z.ai/Sarvam key abhi nahi mangni.

## Sakt niyam
Netlify credit NAHI. Posting locks (POSTING_ENABLED=false, 17 Dec se pehle kuch nahi, final OK) chhoona NAHI.
Repo public window khatm hote hi private karna Muse ki zimmedari hai.
