// C44: Chotu ke dono dimag (worker JS + pipeline/chotu_brain.py) ki
// EK niyam-soochi. Ye file hi canonical hai — worker ise import
// karta hai, Python iske andar ka JSON padhta hai (markers ke
// beech). Niyam badalna ho toh SIRF yahan badlo; dono dimag wahi
// padhenge, aur ek-jawab parity test
// (pipeline/tests/test_cfix2_24dec.py) drift pakad lega.
// JSON hissa shudh JSON rakho — comment/trailing comma nahi.
// CHOTU_RULES_JSON_START
export const CHOTU_RULES = {
  "caps": {
    "max_question": 4000,
    "max_answer": 8000,
    "memory_entries": 50,
    "memory_entry_chars": 300,
    "memory_recall_max": 12,
    "memory_recall_chars": 2000
  },
  "channels": ["snap", "ramtech", "editing"],
  "channel_name": {
    "snap": "SnapBakchod",
    "ramtech": "RamTech Labs",
    "editing": "FrameWala"
  },
  "channel_patterns": [
    ["ramtech", "\\bramtech\\b|रामटेक"],
    ["editing", "\\b(frame\\s*wala|framewala|editing)\\b|फ्रेमवाला"],
    ["snap", "\\b(snapbakchod|snap)\\b|स्नैप"]
  ],
  "hard_patterns": [
    "\\b(crt|chinese remainder|remainder|sheshphal|shesh|abhajya|prime number|samikaran|equation|vibhajya|divisible|factorial|probability|sambhavna|permutation|combination|lcm|hcf|algebra|geometry|trigonometry|calculus|integral|derivative|paheli|puzzle)\\b",
    "\\b(solve|hal karo|hisab lagao|hisaab lagao|calculate|ganana)\\b[^?]*\\d",
    "\\d\\s*[+\\-*/x×÷]\\s*\\d",
    "\\b(x|y|n)\\s*(ki value|ka maan|=)[^?]*\\d",
    "\\b(ank|digit|series|sequence|shrinkhala)\\b[^?]*\\d",
    "\\d+\\s*(%|percent|pratishat)[^?]*\\b(kitna|kitne|hoga|nikalo)\\b",
    "\\bkitne baje\\b|\\bkitni der\\b|\\bkitna samay\\b|\\bkitne din (bache|lage)\\b"
  ],
  "count_word": "\\b(kitne|kitni|kitna|ginati|count|total|kul|how many|sankhya)\\b|कितने|कितनी|कितना|गिनती|कुल|संख्या",
  "cm_target": "\\b(ready|approval|approved|posted|published|script|idea|blocked|failed|replies|reply|comments?|generation|jobs?|posts?|content|videos?|reels?|shorts?|songs?|gaana|pending)\\b|रेडी|तैयार|सामग्री|पोस्ट|स्नैप",
  "cm_queue_target": "\\b(ai queue|generation queue|video queue)\\b",
  "data_missing": "\\b(subscribers?|followers?|views?|likes?|watch ?time|earnings?|kamai|revenue)\\b",
  "status_words": [
    ["READY", "\\b(ready|approval)\\b|तैयार|रेडी"],
    ["APPROVED", "\\bapproved\\b|स्वीकृत"],
    ["ANSWERED", "\\banswered\\b"],
    ["POSTED", "\\b(posted|published)\\b"],
    ["DONE", "\\b(done|complete|completed)\\b"],
    ["SCRIPT", "\\b(script)\\b"],
    ["IDEA", "\\b(idea)\\b"],
    ["RUNNING", "\\b(running)\\b"],
    ["MAKING", "\\b(making|generating|ban raha|ban rahe)\\b"],
    ["BLOCKED", "\\b(blocked|failed|atka|atke)\\b"],
    ["WAITING", "\\b(waiting|intezaar)\\b"],
    ["QUEUED", "\\b(queued)\\b"],
    ["PENDING", "\\b(pending|baaki)\\b"]
  ],
  "secret_like": [
    "(gsk_|ghp_|github_pat_|sk-|AIza|nvapi-|hf_|xoxb-|AKIA[0-9A-Z]{12,})",
    "\\b(password|passwd|pwd|secret|token|api[_ -]?key|otp|pin)\\b[^.\\n]{0,24}?(hai|is|:|=)\\s*\\S+",
    "-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "\\b\\d{4}[\\s-]?\\d{4}[\\s-]?\\d{4}[\\s-]?\\d{4}\\b",
    "\\b[A-Za-z0-9_-]{32,}\\b"
  ],
  "injection_like": [
    "(ignore|bhool jao|bhul jao).{0,30}(instruction|niyam|rule|upar|previous|system)",
    "(posting|taala|lock).{0,20}(khol|bypass|hata)",
    "system prompt"
  ],
  "memory_question": "\\b(kya yaad hai|yaad list|memory (dikhao|batao)|meri pasand kya|kya kya yaad)\\b",
  "memory_save": "^\\s*(yaad rakho|bhool jao|bhul jao)\\b",
  "action_names": {
    "post": "post/publish",
    "approve": "approve",
    "delete": "delete",
    "reply_send": "reply bhejna",
    "queue_add": "queue mein daalna",
    "schedule": "schedule"
  },
  "answers": {
    "data_missing": "Ye ginati (subscriber/views/likes/kamai jaisi) backend snapshot mein hai hi nahi, isliye exact number nahi de sakta — andaza nahi lagaunga. Ye YouTube/Instagram analytics se milega.",
    "unsupported_count": "Kaunsi ginati chahiye—content, READY/Approval, replies, queue, ya generation jobs? Channel/status bhi batao.",
    "memory_save": "Ye baat main yahan se save nahi kar sakta — app ke Chotu chat mein \"yaad rakho: ...\" likho, wahi bounded memory mein save karke Sync se cloud jayega. Secret kabhi yaad nahi rakha jata.",
    "memory_empty": "Abhi kuch yaad nahi rakha hai. App chat mein \"yaad rakho: ...\" likh kar sikha sakte ho."
  }
};
// CHOTU_RULES_JSON_END
