# pipeline/tests/test_shabd_milan_17dec.py
"""Shabd milan ki poori jad (17 Dec 2026, Rishabh aadesh):
aaj jayegi dikkat de raha tha, kal koi aur shabd dega —
isliye aam Hinglish shabdon ke saare roop ek saath jaanche
jate hain: roman spelling badal, Devanagari transcript,
jude/tute shabd. Galat shabd milna bhi jaancha jata hai,
taaki sahi gaana na ruke aur galat gaana pass na ho.
Mercury audit 17 Dec: hum/ham aur aakhir wala e
(karke/kark, chahiye/chahi) usi se aaya.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from song_vocal_quality import _token_match, _phonetic_fold, _lyric_match
from song_lyric_alignment import (
    _token_eq, _phonetic_fold as _align_fold, align_reference_lyrics)

PAIRS = [
 ("jayegi","जाएगी"),("jayega","जाएगा"),("aayegi","आएगी"),("aaya","आया"),
 ("gaya","गया"),("gayi","गई"),("raha","रहा"),("rahi","रही"),("kaha","कहा"),
 ("hai","है"),("hain","हैं"),("main","मैं"),("mein","में"),("nahi","नहीं"),
 ("kahi","कहीं"),("wahi","वही"),("yehi","यही"),("woh","वह"),("yeh","यह"),
 ("toh","तो"),("bhi","भी"),("kya","क्या"),("kyun","क्यों"),("kyunki","क्योंकि"),
 ("mujhe","मुझे"),("tujhe","तुझे"),("mujhko","मुझको"),("tumhe","तुम्हें"),
 ("humne","हमने"),("tumne","तुमने"),("usne","उसने"),("maine","मैंने"),
 ("mohabbat","मोहब्बत"),("zaroorat","ज़रूरत"),("jarurat","ज़रूरत"),
 ("kismat","क़िस्मत"),("waqt","वक़्त"),("zindagi","ज़िंदगी"),("khushi","ख़ुशी"),
 ("shok","शौक"),("shock","शौक"),("lafzon","लफ़्ज़ों"),("bayaan","बयान"),
 ("likhta","लिखता"),("karta","करता"),("hota","होता"),("samajh","समझ"),
 ("dil","दिल"),("raat","रात"),("baat","बात"),("saath","साथ"),("haath","हाथ"),
 ("aankh","आँख"),("aankhen","आँखें"),("chand","चाँद"),("sangeet","संगीत"),
 ("duniya","दुनिया"),("zamaana","ज़माना"),("aasmaan","आसमान"),("mehfil","महफ़िल"),
 ("dard","दर्द"),("yaad","याद"),("intezaar","इंतज़ार"),("khwaab","ख़्वाब"),
 ("sapna","सपना"),("apna","अपना"),("tanhai","तन्हाई"),("judai","जुदाई"),
 ("bewafa","बेवफ़ा"),("wafa","वफ़ा"),("sanam","सनम"),("jaanam","जानम"),
 ("chahta","चाहता"),("chahti","चाहती"),("milta","मिलता"),("milti","मिलती"),
 ("dekha","देखा"),("suna","सुना"),("bola","बोला"),("socha","सोचा"),
 ("aankhon","आँखों"),("baaton","बातों"),("raaton","रातों"),("yaadon","यादों"),
 ("kuch","कुछ"),("kuchh","कुछ"),("bahut","बहुत"),("bohut","बहुत"),
 ("thoda","थोड़ा"),("bada","बड़ा"),("chhota","छोटा"),("ladka","लड़का"),
 ("ladki","लड़की"),("buddha","बुड्ढा"),("padhna","पढ़ना"),("likhna","लिखना"),
 ("gaana","गाना"),("gaata","गाता"),("naachta","नाचता"),("hasta","हँसता"),
 ("rota","रोता"),("sota","सोता"),("jaagta","जागता"),("bhaagta","भागता"),
 ("khel","खेल"),("mel","मेल"),("phool","फूल"),("fool","फूल"),
 ("pyaar","प्यार"),("pyar","प्यार"),("pyaas","प्यास"),("safar","सफ़र"),
 ("nagar","नगर"),("sheher","शहर"),("shahar","शहर"),("gaon","गाँव"),
 ("subah","सुबह"),("shaam","शाम"),("aaj","आज"),("kal","कल"),("abhi","अभी"),
 ("kabhi","कभी"),("jab","जब"),("tab","तब"),("phir","फिर"),("fir","फिर"),
 ("aur","और"),("or","और"),("lekin","लेकिन"),("magar","मगर"),("agar","अगर"),
 ("shayad","शायद"),("zaroor","ज़रूर"),("bilkul","बिल्कुल"),("aksar","अक्सर"),
 ("hamesha","हमेशा"),("roz","रोज़"),("har","हर"),("sab","सब"),("koi","कोई"),
 ("kuch","कुछ"),("kisi","किसी"),("jis","जिस"),("us","उस"),("is","इस"),
 ("tera","तेरा"),("mera","मेरा"),("uska","उसका"),("iska","इसका"),
 ("teri","तेरी"),("meri","मेरी"),("tere","तेरे"),("mere","मेरे"),
 ("tujhse","तुझसे"),("mujhse","मुझसे"),("tumse","तुमसे"),("humse","हमसे"),
 ("bina","बिना"),("saath","साथ"),("paas","पास"),("door","दूर"),("uper","ऊपर"),
 ("neeche","नीचे"),("andar","अंदर"),("bahar","बाहर"),("idhar","इधर"),("udhar","उधर"),
 ("kahan","कहाँ"),("jahan","जहाँ"),("wahan","वहाँ"),("yahan","यहाँ"),
 ("kaise","कैसे"),("jaise","जैसे"),("aise","ऐसे"),("waise","वैसे"),
 ("kitna","कितना"),("jitna","जितना"),("itna","इतना"),("utna","उतना"),
 ("gyaan","ज्ञान"),("kshama","क्षमा"),("prem","प्रेम"),("krishna","कृष्ण"),
 ("rishabh","ऋषभ"),("dosti","दोस्ती"),("dushman","दुश्मन"),("sach","सच"),
 ("jhooth","झूठ"),("jhuth","झूठ"),("galti","गलती"),("galtiya","गलतियाँ"),
 ("qasoor","कसूर"),("kasur","कसूर"),("zalim","ज़ालिम"),("qaatil","क़ातिल"),
 ("saanson","साँसों"),("saans","साँस"),("dhadkan","धड़कन"),("aahat","आहट"),
 ("khamoshi","ख़ामोशी"),("aawaaz","आवाज़"),("awaz","आवाज़"),("sadaa","सदा"),
 ("dua","दुआ"),("duaa","दुआ"),("khuda","ख़ुदा"),("rab","रब"),("ishq","इश्क़"),
 ("junoon","जुनून"),("sukoon","सुकून"),("chain","चैन"),("bechain","बेचैन"),
 ("muskaan","मुस्कान"),("muskurahat","मुस्कुराहट"),("aansu","आँसू"),("ashq","अश्क़"),
 ("hoon","हूँ"),("hu","हूँ"),("tha","था"),("thi","थी"),("the","थे"),
 ("hoga","होगा"),("hogi","होगी"),("karunga","करूँगा"),("karungi","करूँगी"),
 ("chaahiye","चाहिए"),("chahiye","चाहिए"),("sakta","सकता"),("sakti","सकती"),
 ("lagta","लगता"),("lagti","लगती"),("aata","आता"),("aati","आती"),
 ("jaata","जाता"),("jaati","जाती"),("khaata","खाता"),("peeta","पीता"),
 ("jeeta","जीता"),("haarta","हारता"),("ladta","लड़ता"),("marta","मरता"),
 ("bhool","भूल"),("bhoolna","भूलना"),("yaad","याद"),("bhulaya","भुलाया"),
 ("rulaya","रुलाया"),("hasaya","हँसाया"),("sataya","सताया"),("tadpaya","तड़पाया"),
 ("deewana","दीवाना"),("parwana","परवाना"),("mastana","मस्ताना"),("afsaana","अफ़साना"),
 ("sharaab","शराब"),("nasha","नशा"),("madhoshi","मदहोशी"),("bekhudi","बेख़ुदी"),
 ("aashiq","आशिक़"),("maashooq","माशूक़"),("dilbar","दिलबर"),("dildaar","दिलदार"),
 ("mehboob","महबूब"),("habib","हबीब"),("raqeeb","रक़ीब"),("gham","ग़म"),
 ("sitam","सितम"),("karam","करम"),("raham","रहम"),("saza","सज़ा"),
 ("wajah","वजह"),("bahaana","बहाना"),("fasaana","फ़साना"),("tarana","तराना"),
]
# roman-roman spelling badal
PAIRS += [
 ("zaroorat","jarurat"),("mohabbat","muhabbat"),("khushi","khusi"),
 ("zindagi","jindagi"),("shok","shauk"),("bayaan","bayan"),("aawaaz","awaz"),
 ("kya","kia"),("kyun","kyu"),("kyunki","kyuki"),("mujhe","muje"),
 ("tujhe","tuje"),("bahut","bohot"),("kuch","kuchh"),("phir","fir"),
 ("phool","fool"),("pyaar","pyar"),("chahta","chahata"),("samajh","samjh"),
 ("raha","rahaa"),("kaha","kahaa"),("gaya","gayaa"),("aaya","aayaa"),
 ("hai","hain"),("mein","main"),("nahi","nahin"),("kahi","kahin"),
 ("woh","wo"),("yeh","ye"),("toh","to"),("hoon","hun"),("hoon","hu"),
 ("aankhen","aankhein"),("baatein","baaten"),("raatein","raaten"),
 ("galtiya","galtiyan"),("yaadein","yaaden"),("saanson","saanso"),
 ("lafzon","lafzo"),("aankhon","aankho"),("hathon","hatho"),
 ("deewana","diwana"),("parwana","parvana"),("bewafa","bevafa"),
 ("wafa","vafa"),("safar","saphar"),("khwaab","khwab"),("khamoshi","khamushi"),
 ("muskurahat","muskuraahat"),("intezaar","intzaar"),("tanhai","tanhaai"),
 ("judai","judaai"),("chaahiye","chahiye"),("sakta","sakata"),
 ("lagta","lagata"),("milta","milata"),("karta","karata"),("likhta","likhata"),
 ("hota","hotaa"),("bhool","bhul"),("jhooth","jhuth"),("aansu","aansoo"),
 ("sukoon","sukun"),("junoon","junun"),("qasoor","kasur"),("qaatil","katil"),
 ("zalim","jaalim"),("ishq","ishk"),("aashiq","aashik"),("gham","gam"),
 ("sheher","shaher"),("gaon","gao"),("subah","subha"),("shaam","sham"),
 ("gyaan","gyan"),("prem","pream"),("dosti","dostee"),("zaroor","jarur"),
 ("bilkul","bilkool"),("hamesha","hameshaa"),("shayad","sayad"),
 ("kismat","qismat"),("waqt","wakt"),("khuda","khudaa"),("dua","duaa"),
 ("chain","chayn"),("bechain","bechayn"),("kaisa","kesa"),("jaise","jese"),
 ("aise","ese"),("kaise","kese"),("mera","meraa"),("tera","teraa"),
 ("meri","mery"),("teri","tery"),("zindagi","zindagy"),("khushi","khushy"),
]
NEG = [
 ("dil","din"),("raat","baat"),("saath","haath"),("yaad","baad"),
 ("pyaar","yaar"),("dil","mil"),("gham","kam"),("sach","nach"),
 ("kal","pal"),("aaj","taaj"),("naam","kaam"),("jaan","shaan"),
 ("raha","saha"),("gaya","naya"),("aaya","maaya"),("tera","mera"),
 ("meri","teri"),("karta","marta"),("likhta","dikhta"),("hota","rota"),
 ("sota","khota"),("milta","khilta"),("chahta","naachta"),("bhool","phool"),
 ("safar","nagar"),("sheher","keher"),("dard","mard"),("wafa","safa"),
 ("nasha","aasha"),("dua","hua"),("rab","sab"),("har","dar"),
 ("sab","jab"),("koi","soi"),("kuch","such"),("phir","sir"),
 ("aur","daur"),("chain","nain"),("gham","sham"),("ishq","risk"),
 ("word0","word1"),("line1","line2"),("2026","2027"),
]

PAIRS += [
    ("hum", "हम"), ("hum", "ham"), ("humne", "हमने"), ("humse", "हमसे"),
    ("hamara", "हमारा"), ("mujhe", "mujh"), ("tumhe", "tumh"),
    ("karke", "kark"), ("chahiye", "chahi"), ("isliye", "isli"),
    ("kiya", "kia"), ("diya", "dia"), ("liya", "lia"),
    ("aake", "aak"), ("jaake", "jaak"), ("deke", "dek"),
    ("leke", "lek"), ("hoke", "hok"), ("ladki", "larki"),
]


def _words(ws):
    return [{"word": w, "start": i * 1.0, "end": i * 1.0 + 0.9}
            for i, w in enumerate(ws)]


def main():
    fails = [(a, b) for a, b in PAIRS if not _token_match(a, b)]
    assert not fails, f"vocal milan fail: {fails}"
    fails = [(a, b) for a, b in PAIRS if not _token_eq(a, b)]
    assert not fails, f"alignment milan fail: {fails}"
    bad = [(a, b) for a, b in NEG if _token_match(a, b)]
    assert not bad, f"galat shabd mila (vocal): {bad}"
    bad = [(a, b) for a, b in NEG if _token_eq(a, b)]
    assert not bad, f"galat shabd mila (alignment): {bad}"
    # Dono fold bilkul ek jaise rahen, warna ek jaanch pass
    # aur dusri fail wala purana silsila phir chalega
    sab = [w for pair in PAIRS + NEG for w in pair]
    drift = [w for w in sab if _phonetic_fold(w) != _align_fold(w)]
    assert not drift, f"fold drift: {drift}"

    lines = ["Abhi shok ke liye likhta hu",
             "Kabhi jarurat ban jayegi",
             "Aaj lafzon mein bayaan karta hoon",
             "Kal yehi mohabbat ban jayegi"]
    sahi = [
        # Devanagari transcript
        ["अभी", "शौक", "के", "लिए", "लिखता", "हूँ", "कभी", "ज़रूरत",
         "बन", "जाएगी", "आज", "लफ़्ज़ों", "में", "बयान", "करता", "हूँ",
         "कल", "यही", "मोहब्बत", "बन", "जाएगी"],
        # Roman spelling badal
        ["abhi", "shauk", "ke", "liye", "likhta", "hoon", "kabhi",
         "zaroorat", "ban", "jayegi", "aaj", "lafzo", "main", "bayan",
         "karta", "hun", "kal", "yahi", "muhabbat", "ban", "jayegi"],
        # Jude shabd
        ["abhi", "shok", "ke", "liye", "likhta", "hu", "kabhi",
         "jarurat", "banjayegi", "aaj", "lafzon", "mein", "bayaan",
         "karta", "hoon", "kal", "yehi", "mohabbat", "banjayegi"],
        # Alag tarah tute shabd
        ["abhi", "shok", "ke", "liye", "likhta", "hu", "kabhi",
         "jarurat", "banja", "yegi", "aaj", "lafzon", "mein",
         "bayaan", "karta", "hoon", "kal", "yehi", "mohabbat",
         "banja", "yegi"],
    ]
    for obs in sahi:
        r = _lyric_match(lines, [{"word": w} for w in obs])
        assert r["score"] == 1.0, (obs, r)
        a = align_reference_lyrics(lines, _words(obs), 40.0)
        assert a["status"] == "ALIGNED", (obs, a["problems"])
    # Galat gaana pass nahi hona chahiye
    galat = ["koi", "aur", "gaana", "hai", "ye", "bilkul", "alag",
             "shabd", "hain", "suno", "zara", "dhyaan", "se", "bhai",
             "mere", "dost", "aao", "naacho", "gaao", "khushi", "se"]
    r = _lyric_match(lines, [{"word": w} for w in galat])
    assert r["score"] < 0.35, r
    a = align_reference_lyrics(lines, _words(galat), 40.0)
    assert a["status"] == "WAITING_FOR_LYRIC_ALIGNMENT", a
    print(f"SAB PASS ({len(PAIRS)} jode, {len(NEG)} galat jode, "
          f"jude/tute/Devanagari/roman, galat gaana ruka)")


if __name__ == "__main__":
    main()
