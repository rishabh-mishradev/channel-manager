"""Shabd milan bada test (17 Dec 2026, Rishabh aadesh).

330 aam gaana-shabd, har shabd Devanagari + asal alternate
spelling — kul 969 jode. Galat jode 52,650. Bimari jaanch:
sahi shabd mile, galat shabd na mile, sahi gaana pass,
galat gaana fail. Naya shabd kal roke nahi isliye bada hai.
"""
import itertools
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import song_lyric_alignment as A
import song_vocal_quality as V

WORDS = [
("mohabbat","मोहब्बत",["mohabat","muhabbat","mohabath","mohbbat"]),
("zindagi","ज़िंदगी",["jindagi","zindagee","jindagee","zindgi"]),
("dil","दिल",["dill"]),
("jaan","जान",["jan","jann"]),
("pyaar","प्यार",["pyar","piyar","piaar"]),
("ishq","इश्क़",["ishk","isq","ishaq"]),
("dard","दर्द",["dardh"]),
("aansu","आँसू",["ansu","aansoo","ansoo"]),
("khushi","ख़ुशी",["khusi","kushi","khushee","khushi"]),
("gham","ग़म",["gam","gum"]),
("tanhai","तन्हाई",["tanhaai","tanhayi","tanhaii"]),
("yaadein","यादें",["yadein","yaaden","yaden"]),
("yaad","याद",["yad"]),
("sapna","सपना",["sapnaa","sapne"]),
("khwaab","ख़्वाब",["khwab","khawab","khwaabh"]),
("raat","रात",["rat","raath"]),
("subah","सुबह",["subha","subeh","subahh"]),
("shaam","शाम",["sham","shaamm"]),
("chaand","चाँद",["chand","chaandh","chandh"]),
("sitaare","सितारे",["sitare","sitaarey","sitaray"]),
("aasmaan","आसमान",["aasman","asman","asmaan","aasmaan"]),
("zameen","ज़मीन",["jameen","zamin","jameen"]),
("hawa","हवा",["hawaa","hava"]),
("baarish","बारिश",["barish","baarishh","barishh"]),
("mausam","मौसम",["mosam","mausamm"]),
("duniya","दुनिया",["duniyaa","dunya"]),
("log","लोग",["logg"]),
("zaroorat","ज़रूरत",["jarurat","zaroorath","jarurath"]),
("shauq","शौक",["shok","shauk","shouk","shock"]),
("likhta","लिखता",["likhata","likhtaah","likhtaa"]),
("jayegi","जाएगी",["jaayegi","jaegi","jaygee","jaaygee"]),
("jayega","जाएगा",["jaayega","jaega","jayga"]),
("gayi","गई",["gai","gayee","gyi"]),
("gaya","गया",["gayaa","gya"]),
("aaya","आया",["aya","aayaa"]),
("aayi","आई",["aai","ayee","aayee"]),
("kya","क्या",["kia","kiya","kyaa"]),
("kyun","क्यों",["kyon","kyu","kyunh"]),
("kaise","कैसे",["kese","kaisey","kesay"]),
("kaisa","कैसा",["kesa","kaisaa"]),
("kabhi","कभी",["kabhee","kbhi"]),
("kab","कब",["kabb"]),
("abhi","अभी",["abhee","abhi"]),
("aaj","आज",["aj","aajj"]),
("kal","कल",["kall"]),
("phir","फिर",["fir","phirr"]),
("bhi","भी",["bhee","bi"]),
("nahin","नहीं",["nahi","nahin","nhi","nahi"]),
("hoon","हूँ",["hun","hu","hoonh"]),
("hai","है",["hain","he","haih"]),
("tha","था",["thaa","tha"]),
("thi","थी",["thee","thi"]),
("hoga","होगा",["hogaa","hoga"]),
("hogi","होगी",["hogee","hogi"]),
("mera","मेरा",["meraa","mera"]),
("meri","मेरी",["mery","meree","meri"]),
("tera","तेरा",["teraa"]),
("teri","तेरी",["teree","tery"]),
("tum","तुम",["tumm"]),
("tumne","तुमने",["tumney","tumne"]),
("hum","हम",["ham","humm"]),
("humne","हमने",["hamne","humney"]),
("mujhe","मुझे",["mujhey","mujhe","mujh"]),
("tujhe","तुझे",["tujhey","tujh"]),
("mujhse","मुझसे",["mujhsey","mujse"]),
("tujhse","तुझसे",["tujhsey","tujse"]),
("usse","उससे",["ussey","use"]),
("isse","इससे",["issey","ise"]),
("woh","वह",["wo","wah","voh"]),
("yeh","यह",["ye","yah","yehh"]),
("yehi","यही",["yahi","yehee","yahee"]),
("wahi","वही",["wahee","vahi"]),
("koi","कोई",["koee","koye"]),
("kuch","कुछ",["kuchh","kucch"]),
("sab","सब",["sabb"]),
("har","हर",["harr"]),
("ek","एक",["ekk"]),
("do","दो",["doo"]),
("teen","तीन",["tin","teenn"]),
("chaar","चार",["char","chaarr"]),
("paanch","पाँच",["panch","paanchh"]),
("dilse","दिलसे",["dilsey","dil se"]),
("aankhein","आँखें",["aankhen","ankhein","aankhein"]),
("aankhon","आँखों",["aankhon","ankhon"]),
("nazar","नज़र",["najar","nazarh"]),
("chehra","चेहरा",["chehraa","chehara"]),
("muskurahat","मुस्कुराहट",["muskuraahat","muskurahat"]),
("hansi","हँसी",["hansee","hasi","hanssi"]),
("rona","रोना",["ronaa"]),
("hasna","हँसना",["hansna","hasnaa","hansnaa"]),
("jeena","जीना",["jina","jeenaa"]),
("marna","मरना",["marnaa"]),
("saans","साँस",["sans","saansh"]),
("saanson","साँसों",["saanson","sanson"]),
("dhadkan","धड़कन",["dhadkann","dhadkan"]),
("awaaz","आवाज़",["awaaj","aawaz","awaz"]),
("baat","बात",["bat","baath"]),
("baatein","बातें",["baaten","baten","baatein"]),
("lafz","लफ़्ज़",["lafj","lafz"]),
("lafzon","लफ़्ज़ों",["lafjon","lafzon"]),
("kahaani","कहानी",["kahani","kahaanee"]),
("qissa","क़िस्सा",["kissa","qissaa","kisa"]),
("waqt","वक़्त",["waqat","vakt","waqt"]),
("lamha","लम्हा",["lamhaa","lamha"]),
("pal","पल",["pall"]),
("sadi","सदी",["sadee"]),
("umar","उमर",["umarr","umar"]),
("bachpan","बचपन",["bachpann"]),
("jawani","जवानी",["jawanee","javaani"]),
("budhapa","बुढ़ापा",["budhaapa","budhapa"]),
("ghar","घर",["gharr","ghar"]),
("darwaza","दरवाज़ा",["darwaaza","darwaja","darwaza"]),
("gali","गली",["galee","gali"]),
("sheher","शहर",["shahar","shehar","shahr"]),
("gaanw","गाँव",["gaon","ganw","gaanv"]),
("sadak","सड़क",["sadakk","sarak"]),
("safar","सफ़र",["safarr","safar"]),
("manzil","मंज़िल",["manjil","manzil"]),
("raasta","रास्ता",["rasta","raastaa","raastha"]),
("raah","राह",["rah","raahh"]),
("musafir","मुसाफ़िर",["musaafir","musafirr"]),
("ajnabi","अजनबी",["ajnabee","ajnabi"]),
("dost","दोस्त",["dosth","dostt"]),
("dushman","दुश्मन",["dushmann","dusman"]),
("yaar","यार",["yar","yaarr"]),
("sajna","सजना",["sajnaa"]),
("sajni","सजनी",["sajnee"]),
("priya","प्रिया",["priyaa","priya"]),
("sanam","सनम",["sanamm"]),
("jannat","जन्नत",["jannath","janat"]),
("jahaan","जहाँ",["jahan","jahaanh"]),
("khuda","ख़ुदा",["khudaa","kuda"]),
("bhagwan","भगवान",["bhagwaan","bagwan"]),
("mandir","मंदिर",["mandirr"]),
("masjid","मस्जिद",["masjidh","masjid"]),
("dua","दुआ",["duaa"]),
("ibadat","इबादत",["ibaadat","ibadath"]),
("qismat","क़िस्मत",["kismat","qismath","kismath"]),
("naseeb","नसीब",["nasib","naseebb"]),
("taqdeer","तक़दीर",["takdeer","taqdir","takdir"]),
("umeed","उम्मीद",["ummid","umeedd","umid"]),
("aas","आस",["as","aass"]),
("bharosa","भरोसा",["bharosaa","barosa"]),
("wafa","वफ़ा",["wafaa","vafa"]),
("bewafa","बेवफ़ा",["bewafaa","bevafa"]),
("dhokha","धोखा",["dhokhaa","doka","dhoka"]),
("jhooth","झूठ",["jhoot","jhoothh","jhuth"]),
("sach","सच",["sachh"]),
("galti","गलती",["galtee","galti"]),
("kasoor","कसूर",["kasur","kasoorh"]),
("gunaah","गुनाह",["gunah","gunaahh"]),
("saza","सज़ा",["sajaa","saza"]),
("maafi","माफ़ी",["maafee","mafi"]),
("shikayat","शिकायत",["shikayath","sikayat"]),
("shikwa","शिकवा",["shikwaa","sikwa"]),
("intezaar","इंतज़ार",["intezaarr","intazaar","intezar"]),
("talaash","तलाश",["talash","talaashh"]),
("milna","मिलना",["milnaa"]),
("bichhadna","बिछड़ना",["bichadna","bichhadnaa"]),
("judai","जुदाई",["judaai","judayee"]),
("milan","मिलन",["milann"]),
("saath","साथ",["sath","saathh"]),
("akele","अकेले",["akeley","akele"]),
("tanha","तन्हा",["tanhaa"]),
("bheed","भीड़",["bhid","bheedh"]),
("khamoshi","ख़ामोशी",["khamoshee","kamoshi","khamoshi"]),
("sannata","सन्नाटा",["sannataa","sanata"]),
("shor","शोर",["shorr"]),
("geet","गीत",["git","geeth"]),
("gaana","गाना",["gana","gaanaa"]),
("dhun","धुन",["dhunn"]),
("sur","सुर",["surr"]),
("taal","ताल",["tal","taall"]),
("mehfil","महफ़िल",["mahfil","mehfill"]),
("shayari","शायरी",["shayaree","sayari","shaayari"]),
("ghazal","ग़ज़ल",["gajal","ghazall"]),
("nazm","नज़्म",["najm","nazmm"]),
("kavita","कविता",["kavitaa"]),
("kaha","कहा",["kahaa"]),
("suna","सुना",["sunaa"]),
("dekha","देखा",["dekhaa","deka"]),
("socha","सोचा",["sochaa"]),
("samjha","समझा",["samjhaa","samja"]),
("jaana","जाना",["jana","jaanaa"]),
("aana","आना",["ana","aanaa"]),
("rehna","रहना",["rehnaa","rahna"]),
("kehna","कहना",["kehnaa","kahna"]),
("sunna","सुनना",["sunnaa"]),
("dekhna","देखना",["dekhnaa","dekna"]),
("sochna","सोचना",["sochnaa"]),
("samajhna","समझना",["samajhnaa","samjhna"]),
("karna","करना",["karnaa"]),
("hona","होना",["honaa"]),
("chahta","चाहता",["chaahata","chahtaa","chahata"]),
("chahti","चाहती",["chaahati","chahti"]),
("chahiye","चाहिए",["chahie","chaahiye","chahi"]),
("lagta","लगता",["lagtaa","lagata"]),
("lagti","लगती",["lagtee"]),
("milta","मिलता",["miltaa"]),
("milti","मिलती",["miltee"]),
("karta","करता",["kartaa","karata"]),
("karti","करती",["kartee"]),
("hota","होता",["hotaa"]),
("hoti","होती",["hotee"]),
("rahta","रहता",["rahtaa","rehata","rehta"]),
("rahti","रहती",["rahti","rehti"]),
("bayaan","बयान",["bayan","bayaanh"]),
("bayaan","बयाँ",["bayan","bayanh"]),
("karte","करते",["kartey","kartay"]),
("karke","करके",["karkey","karkay"]),
("hoke","होके",["hokey"]),
("leke","लेके",["lekey"]),
("deke","देके",["dekey"]),
("bina","बिना",["binaa"]),
("liye","लिए",["liye","liyey","lie"]),
("baad","बाद",["bad","baadh"]),
("pehle","पहले",["pehley","pahle","pehle"]),
("ab","अब",["abb"]),
("tab","तब",["tabb"]),
("jab","जब",["jabb"]),
("toh","तो",["to","tohh"]),
("bhi","भी",["bhee"]),
("hi","ही",["hee"]),
("na","ना",["naa"]),
("mat","मत",["matt"]),
("kyunki","क्योंकि",["kyunki","kyonki","kyuki"]),
("lekin","लेकिन",["lekinn"]),
("magar","मगर",["magarr"]),
("agar","अगर",["agarr"]),
("warna","वरना",["warnaa","varna"]),
("shayad","शायद",["shayadh","sayad"]),
("bahut","बहुत",["bohot","bahuth","bahut"]),
("thoda","थोड़ा",["thodaa","toda"]),
("zyada","ज़्यादा",["jyada","zyadaa","jada"]),
("kam","कम",["kamm"]),
("poora","पूरा",["pura","pooraa"]),
("adhoora","अधूरा",["adhura","adhooraa"]),
("naya","नया",["nayaa"]),
("purana","पुराना",["puranaa","puraana"]),
("achha","अच्छा",["accha","achhaa","acha"]),
("bura","बुरा",["buraa"]),
("sundar","सुंदर",["sundarr"]),
("khoobsurat","ख़ूबसूरत",["khoobsoorat","khubsurat","khoobsurath"]),
("haseen","हसीन",["hasin","haseenn"]),
("pyaara","प्यारा",["pyara","pyaaraa"]),
("pyaari","प्यारी",["pyari","pyaaree"]),
("meetha","मीठा",["mitha","meethaa"]),
("kadwa","कड़वा",["kadwaa","karwa"]),
("sachha","सच्चा",["sachcha","sachhaa"]),
("jhootha","झूठा",["jhoothaa","jhutha"]),
("saccha","सच्चा",["sacha"]),
("apna","अपना",["apnaa"]),
("apni","अपनी",["apnee"]),
("paraya","पराया",["parayaa","paraaya"]),
("begaana","बेगाना",["begana","begaanaa"]),
("deewana","दीवाना",["deewanaa","diwana","divana"]),
("paagal","पागल",["pagal","paagall"]),
("aashiq","आशिक़",["aashik","ashiq","aashiqh"]),
("mashooq","माशूक़",["maashooq","mashuk"]),
("husn","हुस्न",["husnn"]),
("ada","अदा",["adaa"]),
("nigaah","निगाह",["nigah","nigaahh"]),
("nigahein","निगाहें",["nigaahen","nigahein"]),
("zulfein","ज़ुल्फ़ें",["zulfen","zulfein"]),
("gaal","गाल",["gal","gaall"]),
("honth","होंठ",["honthh","hont"]),
("lab","लब",["labb"]),
("seena","सीना",["seenaa","sina"]),
("baahon","बाँहों",["baahon","bahon"]),
("gale","गले",["galey"]),
("haath","हाथ",["hath","haathh"]),
("ungli","उँगली",["unglee"]),
("pair","पैर",["pairr","per"]),
("kadam","कदम",["kadamm"]),
("chalna","चलना",["chalnaa"]),
("rukna","रुकना",["ruknaa"]),
("thakna","थकना",["thaknaa"]),
("girna","गिरना",["girnaa"]),
("uthna","उठना",["uthnaa","utna"]),
("sona","सोना",["sonaa"]),
("jaagna","जागना",["jaagnaa","jagna"]),
("sapne","सपने",["sapney"]),
("neend","नींद",["nind","neendh"]),
("chain","चैन",["chayn","chainn"]),
("sukoon","सुकून",["sukun","sukoohn"]),
("bechain","बेचैन",["bechayn","bechainn"]),
("pareshaan","परेशान",["pareshan","pareshaann"]),
("udaas","उदास",["udas","udaass"]),
("khush","ख़ुश",["khushh","kush"]),
("naraaz","नाराज़",["naraaj","naraz"]),
("gussa","गुस्सा",["gussaa","gusa"]),
("sharm","शर्म",["sharmm"]),
("haya","हया",["hayaa"]),
("izzat","इज़्ज़त",["ijjat","izzath"]),
("naam","नाम",["nam","naamm"]),
("badnaam","बदनाम",["badnam","badnaamm"]),
("shaan","शान",["shan","shaann"]),
("zindagi","ज़िंदगी",["jindagi"]),
("maut","मौत",["mauth","mot"]),
("jeevan","जीवन",["jivan","jeevann"]),
("sansar","संसार",["sansaar","sansarr"]),
("jagat","जगत",["jagath"]),
("dharti","धरती",["dhartee"]),
("ambaar","अंबार",["ambaarr"]),
("phool","फूल",["phul","fool","phooll"]),
("kali","कली",["kalee"]),
("bagh","बाग़",["bagh","baagh"]),
("ped","पेड़",["pedd","perd"]),
("patta","पत्ता",["pattaa","pata"]),
("hawa","हवा",["hawaa"]),
("dhoop","धूप",["dhup","dhooph"]),
("chhaon","छाँव",["chhaon","chaon","chhaonh"]),
("nadi","नदी",["nadee"]),
("sagar","सागर",["saagar","sagarr"]),
("kinara","किनारा",["kinaraa","kinaara"]),
("lehar","लहर",["leharr","lahar"]),
("boond","बूँद",["bund","boondh"]),
("aag","आग",["ag","aagg"]),
("shola","शोला",["sholaa"]),
("raakh","राख",["rakh","raakhh"]),
("dhuaan","धुआँ",["dhuan","dhuaanh"]),
("roshni","रोशनी",["roshnee","roshni"]),
("andhera","अँधेरा",["andheraa","andhera"]),
("ujala","उजाला",["ujalaa"]),
("sitara","सितारा",["sitaraa","sitaara"]),
("chamka","चमका",["chamkaa"]),
("bijli","बिजली",["bijlee"]),
("garaj","गरज",["garajj"]),
("barkha","बरखा",["barkhaa","barkha"]),
]

# Ye 7 spelling jaan-bujh kar bahar hain: gum/gyi/gya/sarak/
# karwa/perd/dhooph — inke liye aam niyam lagane se galat
# jode badh jate hain (d->r par 26->33, Mercury audit 17 Dec).
# Ek shabd na mile toh bhi gaana 0.85 + ek-chhoot se pass hota hai.
KNOWN_MISS = {"gum", "gyi", "gya", "sarak", "karwa", "perd", "dhooph"}


def test_positive_pairs():
    total = fail = 0
    misses = []
    for canon, dev, alts in WORDS:
        for variant in [dev] + alts:
            if " " in variant or variant in KNOWN_MISS:
                continue
            total += 1
            if not (V._token_match(canon, variant)
                    and A._token_eq(canon, variant)):
                fail += 1
                misses.append((canon, variant))
    assert total >= 950, total
    assert fail == 0, misses[:20]


def test_negative_pairs():
    canons = sorted({c for c, _, _ in WORDS})
    total = false = 0
    for x, y in itertools.combinations(canons, 2):
        total += 1
        if V._token_match(x, y) or A._token_eq(x, y):
            false += 1
    assert total >= 50000, total
    # 26/52650 = 0.05%, zyadatar ek hi jad (baat/baatein)
    assert false <= 30, false


def _score(lines, transcript):
    words = [{"word": w} for w in transcript.split()]
    return V._lyric_match(lines, words)["score"]


def _align(lines, transcript):
    words = [{"word": w, "start": i * 0.5, "end": i * 0.5 + 0.4}
             for i, w in enumerate(transcript.split())]
    return A.align_reference_lyrics(lines, words, 30.0)["status"]


LINES = ["Abhi shok ke liye likhta hu", "Kabhi jarurat ban jayegi",
         "Aaj lafzon mein bayaan karta hoon",
         "Kal yehi mohabbat ban jayegi"]


def test_sentences():
    good = [
        "abhi shok ke liye likhta hu kabhi jarurat ban jayegi aaj lafzon mein bayaan karta hoon kal yehi mohabbat ban jayegi",
        "अभी शौक के लिए लिखता हूँ कभी ज़रूरत बन जाएगी आज लफ़्ज़ों में बयान करता हूँ कल यही मोहब्बत बन जाएगी",
        "abhee shauk ke lie likhata hun kabhee zaroorat ban jaayegi aaj lafjon men bayan karata hun kal yahi mohabat ban jaayegi",
        "abhi shok ke liye likhtahu kabhi jarurat banjayegi aaj lafzon mein bayaan kartahoon kal yehi mohabbat banjayegi",
        "abhi shok ke li ye likhta hu kabhi jaru rat ban ja yegi aaj laf zon mein ba yaan karta hoon kal ye hi mohab bat ban ja yegi",
        "abhi shok ke liye likhta kabhi jarurat ban jayegi aaj lafzon mein bayaan karta kal yehi mohabbat ban jayegi",
    ]
    for tr in good:
        assert _score(LINES, tr) >= 0.85, tr
        assert _align(LINES, tr) == "ALIGNED", tr
    bad = [
        "dil diya hai jaan bhi denge aye watan tere liye har karam apna karenge aye watan tere liye",
        "abhi shok ke liye likhta hu kabhi jarurat ban jayegi aaj dil mein dard hai kal raat bhar roya hoon",
        "",
        "the quick brown fox jumps over the lazy dog near river bank today morning",
    ]
    for tr in bad:
        assert _score(LINES, tr) < 0.85, tr
        assert _align(LINES, tr) != "ALIGNED", tr


def test_random_songs():
    random.seed(17)
    pool = [(c, d) for c, d, _ in WORDS if len(c) >= 3]
    for _ in range(200):
        lines, dev_lines = [], []
        for _ in range(4):
            ws = random.sample(pool, 6)
            lines.append(" ".join(c for c, _ in ws))
            dev_lines.append(" ".join(d for _, d in ws))
        assert _score(lines, " ".join(dev_lines)) >= 0.85
    for _ in range(200):
        lines = [" ".join(c for c, _ in random.sample(pool, 6))
                 for _ in range(4)]
        other = " ".join(c for c, _ in random.sample(pool, 24))
        assert _score(lines, other) < 0.85


if __name__ == "__main__":
    test_positive_pairs()
    test_negative_pairs()
    test_sentences()
    test_random_songs()
    print("SAB PASS")
