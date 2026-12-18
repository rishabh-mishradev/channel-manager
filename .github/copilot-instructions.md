# Channel Manager Copilot Rules

- Rishabh ko sirf taiyaar local commits milenge: no push, no deploy, no live posting.
- `POSTING_ENABLED=false` har workflow, app, manifest, aur test setup mein bana rahe.
- Koi paid/card/trial provider configure mat karo; over-limit par rukna hai, charge nahi.
- Madhav ki keys/accounts/Gmail ke saath kaam mat karo. Secrets code/log/commit mein na aaen.
- Pehle reproducing test, phir root fix, phir same test aur focused suite.
- Test assertion ghata kar, skip laga kar, ya expected value badal kar green mat karo.
- Live API/GPU/provider claim ko mock pass se sabit mat karo.
- Full suite command: `python -m pytest pipeline/tests -q`.
- Standalone repository scripts bhi direct run ho sakte hain; CI style loop
  `python <file>` aur JS loop `node <file>` use karein.
- Final change se pehle `python -m compileall pipeline`, `git diff --check`,
  secret scan, posting-taala grep, aur relevant tests verify karo.
