# pipeline/song_factory.py
"""
Phase 5 Song Factory — canonical lyric/pronunciation contract, weekly identity,
provider routing, and dispatch failure classification.

Pure / offline module. Standard library only. No network, no secrets, no
repository imports beyond stdlib. Intentionally mirrors the *facts* of the
existing pipeline while fixing the known fallbacks and conflicts.
"""
from __future__ import annotations

import hashlib
import re
from datetime import datetime, date, time, timedelta, timezone

__all__ = [
    "ACE_MAX_LINE_LEN", "ACE_MAX_WORD_LEN", "SONG_MAX_DURATION_SEC",
    "deterministic_seed", "sung_lines", "word_duration_floor",
    "IST",
    "SONG_PROVIDER_ORDER",
    "WORD_PRONUNCIATION",
    "LINE_PRONUNCIATION",
    "canonical_lyrics_record",
    "weekly_song_id",
    "ensure_weekly_song_job",
    "song_provider_route",
    "route_provider",
    "arrange",
    "song_structure_plan",
    "providers_sharing_quota",
    "classify_song_failure",
    "ace_payload_contract",
    "resolve_ace_fn_index",
]

IST = timezone(timedelta(hours=5, minutes=30))
UTC = timezone.utc

# ---------------------------------------------------------------------------
# Lyric / pronunciation contract
# ---------------------------------------------------------------------------

# Word-level pronunciation map (keys are the documented Roman spellings).
# Values are Devanagari renderings for Hindi vocalisation.
WORD_PRONUNCIATION = {
    "shok": "शौक", "jarurat": "ज़रूरत", "lafzon": "लफ़्ज़ों",
    "bayaan": "बयान", "mohabbat": "मोहब्बत",
    # C1 (24 Dec): aam Hindi Roman shabd — har nayi lyric WAITING par
    # atki thi kyunki map sirf 5 shabd ka tha. Sirf wahi shabd jinka
    # Devanagari roop pakka hai; anjaan shabd ab bhi owner-review
    # (app pronunciation_approved) se hi aage badhega, guess nahi.
    "aaj": "आज", "kal": "कल", "abhi": "अभी", "kabhi": "कभी",
    "yeh": "यह", "ye": "ये", "woh": "वह", "wo": "वो", "hai": "है",
    "hain": "हैं", "tha": "था", "thi": "थी", "hoga": "होगा",
    "hogi": "होगी", "nahi": "नहीं", "nahin": "नहीं", "bhi": "भी",
    "aur": "और", "par": "पर", "mein": "में", "se": "से", "ko": "को",
    "ka": "का", "ki": "की", "ke": "के", "mera": "मेरा", "meri": "मेरी",
    "tere": "तेरे", "teri": "तेरी", "tera": "तेरा", "tum": "तुम",
    "tu": "तू", "main": "मैं", "hum": "हम", "dil": "दिल",
    "pyar": "प्यार", "pyaar": "प्यार", "ishq": "इश्क़", "dard": "दर्द",
    "khushi": "ख़ुशी", "gham": "ग़म", "aansu": "आँसू", "ankhen": "आँखें",
    "aankhen": "आँखें", "raat": "रात", "din": "दिन", "subah": "सुबह",
    "shaam": "शाम", "zindagi": "ज़िंदगी", "muskurahat": "मुस्कुराहट",
    "yaad": "याद", "yaadein": "यादें", "baat": "बात", "baatein": "बातें",
    "sath": "साथ", "saath": "साथ", "bina": "बिना", "liye": "लिए",
    "likhta": "लिखता", "likhti": "लिखती", "karta": "करता",
    "karti": "करती", "hoon": "हूँ", "hu": "हूँ", "jayegi": "जाएगी",
    "jayega": "जाएगा", "aayegi": "आएगी", "aayega": "आएगा",
    "ban": "बन", "gaya": "गया", "gayi": "गई", "raha": "रहा",
    "rahi": "रही", "rahe": "रहे", "chala": "चला", "chali": "चली",
    "aaya": "आया", "aayi": "आई", "dekha": "देखा", "suna": "सुना",
    "kaha": "कहा", "mohabbaton": "मोहब्बतों", "duniya": "दुनिया",
    "log": "लोग", "kuch": "कुछ", "sab": "सब", "har": "हर",
    "ek": "एक", "do": "दो", "phir": "फिर", "jab": "जब", "tab": "तब",
    "kyun": "क्यों", "kaise": "कैसे", "kahan": "कहाँ", "wahin": "वहीं",
    "yahin": "यहीं", "door": "दूर", "paas": "पास", "akela": "अकेला",
    "akeli": "अकेली", "tanhai": "तन्हाई", "safar": "सफ़र",
    "manzil": "मंज़िल", "raasta": "रास्ता", "rasta": "रास्ता",
    "khwab": "ख़्वाब", "sapna": "सपना", "sapne": "सपने",
    "umeed": "उम्मीद", "waqt": "वक़्त", "lamha": "लम्हा",
    "lamhe": "लम्हे", "pal": "पल", "saansein": "साँसें",
    "dhadkan": "धड़कन", "awaaz": "आवाज़", "awaz": "आवाज़",
    "geet": "गीत", "gaana": "गाना", "kahani": "कहानी",
    "kissa": "क़िस्सा", "sach": "सच", "jhooth": "झूठ",
    "waada": "वादा", "wada": "वादा", "kasam": "क़सम",
    "dua": "दुआ", "khuda": "ख़ुदा", "bhagwan": "भगवान",
    "maa": "माँ", "papa": "पापा", "bhai": "भाई", "ghar": "घर",
    "gaon": "गाँव", "sheher": "शहर", "mitti": "मिट्टी",
    "baarish": "बारिश", "hawa": "हवा", "chaand": "चाँद",
    "chand": "चाँद", "taare": "तारे", "suraj": "सूरज",
    "roshni": "रोशनी", "andhera": "अँधेरा", "ujala": "उजाला",
    "muskaan": "मुस्कान", "hansi": "हँसी", "rona": "रोना",
    "toota": "टूटा", "tooti": "टूटी", "bikhra": "बिखरा",
    "sambhala": "सँभाला", "chhoda": "छोड़ा", "chhuta": "छूटा",
    "mila": "मिला", "mili": "मिली", "khoya": "खोया",
    "paaya": "पाया", "chaha": "चाहा", "chahat": "चाहत",
    "tamanna": "तमन्ना", "arzoo": "आरज़ू", "intezaar": "इंतज़ार",
    "intazaar": "इंतज़ार", "judai": "जुदाई", "milna": "मिलना",
    "bichhad": "बिछड़", "laut": "लौट", "aana": "आना",
    "jaana": "जाना", "rehna": "रहना", "jeena": "जीना",
    "marna": "मरना", "saans": "साँस", "zinda": "ज़िंदा",
    "bekarar": "बेक़रार", "bechain": "बेचैन", "sukoon": "सुकून",
    "chain": "चैन", "neend": "नींद", "khamoshi": "ख़ामोशी",
    "sannata": "सन्नाटा", "shor": "शोर", "galiyon": "गलियों",
    "galiyan": "गलियाँ", "deewar": "दीवार", "darwaza": "दरवाज़ा",
    "khidki": "खिड़की", "aangan": "आँगन", "chhat": "छत",
    "seedhi": "सीढ़ी", "kadam": "क़दम", "nishaan": "निशान",
    "tasveer": "तस्वीर", "khat": "ख़त", "paigham": "पैग़ाम",
    "khabar": "ख़बर", "sawaal": "सवाल", "sawal": "सवाल",
    "jawaab": "जवाब", "jawab": "जवाब", "wajah": "वजह",
    "bahaana": "बहाना", "bahana": "बहाना", "galti": "ग़लती",
    "maafi": "माफ़ी", "saza": "सज़ा", "naseeb": "नसीब",
    "kismat": "क़िस्मत", "muqaddar": "मुक़द्दर", "hunar": "हुनर",
    "mehnat": "मेहनत", "pasina": "पसीना", "roti": "रोटी",
    "bhookh": "भूख", "pyaas": "प्यास", "thakan": "थकान",
    "majboori": "मजबूरी", "gareebi": "ग़रीबी", "ameeri": "अमीरी",
    "paisa": "पैसा", "daulat": "दौलत", "shoharat": "शोहरत",
    "izzat": "इज़्ज़त", "naam": "नाम", "pehchan": "पहचान",
    "chehra": "चेहरा", "aaina": "आईना", "parchaai": "परछाई",
    "saaya": "साया", "aks": "अक्स", "rang": "रंग",
    "khushboo": "ख़ुशबू", "mehak": "महक", "phool": "फूल",
    "kaante": "काँटे", "gulab": "गुलाब", "bahar": "बहार",
    "bahaar": "बहार", "patjhad": "पतझड़", "mausam": "मौसम",
    "sardi": "सर्दी", "garmi": "गर्मी", "dhoop": "धूप",
    "chhaon": "छाँव", "nadi": "नदी", "kinara": "किनारा",
    "lehar": "लहर", "samandar": "समंदर", "sahil": "साहिल",
    "kashti": "कश्ती", "naav": "नाव", "musaafir": "मुसाफ़िर",
    "musafir": "मुसाफ़िर", "raahi": "राही", "manzilon": "मंज़िलों",
    "thikana": "ठिकाना", "bhatka": "भटका", "bhatke": "भटके",
    "gumshuda": "गुमशुदा", "talaash": "तलाश", "talash": "तलाश",
    "dhoondha": "ढूँढा", "dhundha": "ढूँढा", "dhundta": "ढूँढता",
    "dhoondhta": "ढूँढता",
    # Guarantee-C (28 Dec): aam Hindi shabd aur badhao — adhoora/
    # dikha/suhana/bheegi jaise roz ke shabd map mein na hone se
    # har nayi lyric pronunciation-review par atak jati thi, gaana
    # quota tak pahunchta hi nahi tha. Sirf pakke Devanagari roop;
    # anjaan shabd ab bhi owner-review se hi aage badhega.
    "adhoora": "अधूरा", "adhura": "अधूरा", "adhoori": "अधूरी",
    "adhuri": "अधूरी", "adhoore": "अधूरे", "poora": "पूरा",
    "pura": "पूरा", "poori": "पूरी", "puri": "पूरी",
    "dikha": "दिखा", "dikhi": "दिखी", "dikhe": "दिखे",
    "dikhta": "दिखता", "dikhti": "दिखती", "dikhaya": "दिखाया",
    "suhana": "सुहाना", "suhani": "सुहानी", "suhane": "सुहाने",
    "bheegi": "भीगी", "bheega": "भीगा", "bheege": "भीगे",
    "bheeg": "भीग", "bheegta": "भीगता", "bheegti": "भीगती",
    "barsaat": "बरसात", "barish": "बारिश", "boondein": "बूँदें",
    "boond": "बूँद", "chandni": "चाँदनी", "chaandni": "चाँदनी",
    "thandi": "ठंडी", "thanda": "ठंडा", "thand": "ठंड",
    "garam": "गरम", "naram": "नरम", "mulayam": "मुलायम",
    "pyaara": "प्यारा", "pyara": "प्यारा", "pyaari": "प्यारी",
    "pyari": "प्यारी", "pyaare": "प्यारे", "sundar": "सुंदर",
    "khoobsurat": "ख़ूबसूरत", "khubsurat": "ख़ूबसूरत",
    "masoom": "मासूम", "nadaan": "नादान", "nadan": "नादान",
    "deewana": "दीवाना", "deewani": "दीवानी", "deewane": "दीवाने",
    "pagal": "पागल", "pagli": "पगली", "aashiq": "आशिक़",
    "sajan": "सजन", "sajni": "सजनी", "balma": "बलमा",
    "piya": "पिया", "priya": "प्रिया", "priye": "प्रिये",
    "jaan": "जान", "jaaneman": "जानेमन",
    "dilbar": "दिलबर", "dildar": "दिलदार", "sanam": "सनम",
    "mehboob": "महबूब", "mehbooba": "महबूबा", "haseen": "हसीन",
    "haseena": "हसीना", "adaa": "अदा", "ada": "अदा",
    "nazar": "नज़र", "nazrein": "नज़रें", "nigah": "निगाह",
    "nigahein": "निगाहें", "palkein": "पलकें", "palkon": "पलकों",
    "zulfein": "ज़ुल्फ़ें", "zulf": "ज़ुल्फ़", "gesu": "गेसू",
    "honth": "होंठ", "honthon": "होंठों", "lab": "लब",
    "labon": "लबों", "muskura": "मुस्कुरा", "muskuraya": "मुस्कुराया",
    "muskurayi": "मुस्कुराई", "muskurate": "मुस्कुराते",
    "hasna": "हँसना", "hasta": "हँसता", "hasti": "हँसती",
    "rote": "रोते", "roya": "रोया", "royi": "रोई",
    "tadap": "तड़प", "tadapta": "तड़पता", "tadapti": "तड़पती",
    "sisak": "सिसक", "aah": "आह", "aahen": "आहें",
    "fariyaad": "फ़रियाद", "fariyad": "फ़रियाद", "shikwa": "शिकवा",
    "shikayat": "शिकायत", "gila": "गिला", "shikayatein": "शिकायतें",
    "rootha": "रूठा", "roothi": "रूठी", "roothna": "रूठना",
    "manaana": "मनाना", "manana": "मनाना", "manaya": "मनाया",
    "samjhaya": "समझाया", "samjha": "समझा", "samjhi": "समझी",
    "bataya": "बताया", "batayi": "बताई", "sunaya": "सुनाया",
    "sunayi": "सुनाई", "gaaya": "गाया",
    "gaayi": "गाई", "gaata": "गाता", "gaati": "गाती",
    "naacha": "नाचा", "naachi": "नाची", "jhooma": "झूमा",
    "jhoomi": "झूमी", "jhoom": "झूम", "lehraya": "लहराया",
    "mehka": "महका", "mehki": "महकी", "khila": "खिला",
    "khili": "खिली", "khilna": "खिलना", "murjhaya": "मुरझाया",
    "murjhayi": "मुरझाई", "sookha": "सूखा", "sookhi": "सूखी",
    "hara": "हरा", "hari": "हरी", "peela": "पीला", "peeli": "पीली",
    "laal": "लाल", "neela": "नीला", "neeli": "नीली",
    "kaala": "काला", "kaali": "काली", "safed": "सफ़ेद",
    "sunahra": "सुनहरा", "sunahri": "सुनहरी", "chaandi": "चाँदी",
    "chandi": "चाँदी", "sona": "सोना", "heera": "हीरा",
    "moti": "मोती", "motiyon": "मोतियों", "sitaara": "सितारा",
    "sitara": "सितारा", "sitaare": "सितारे", "aasmaan": "आसमान",
    "aasman": "आसमान", "aasmaanon": "आसमानों", "zameen": "ज़मीन",
    "jameen": "ज़मीन", "dharti": "धरती", "ambar": "अंबर",
    "badal": "बादल", "badli": "बदली", "bijli": "बिजली",
    "garaj": "गरज", "chamak": "चमक", "damak": "दमक",
    "kirnein": "किरणें", "kiran": "किरण", 
    "savera": "सवेरा", "savere": "सवेरे",
    "dopahar": "दोपहर", "sham": "शाम", "raatein": "रातें",
    "raaton": "रातों", "andheri": "अँधेरी", 
    "ujli": "उजली", "ujla": "उजला", "roshan": "रोशन",
    "jagmag": "जगमग", "jhalak": "झलक", "jhalki": "झलकी",
    "aahat": "आहट", "aahatein": "आहटें", "dastak": "दस्तक",
    "sargoshi": "सरगोशी", "khamosh": "ख़ामोश", "chup": "चुप",
    "chupke": "चुपके", "dheere": "धीरे", "dheerey": "धीरे",
    "aahista": "आहिस्ता", "ahista": "आहिस्ता", "tez": "तेज़",
    "tezii": "तेज़ी", "raftaar": "रफ़्तार", "raftar": "रफ़्तार",
    "thahra": "ठहरा", "thahri": "ठहरी", "thaharna": "ठहरना",
    "ruka": "रुका", "ruki": "रुकी", "rukna": "रुकना",
    "badha": "बढ़ा", "badhi": "बढ़ी", "badhna": "बढ़ना",
    "ghata": "घटा", "ghati": "घटी", "ghatna": "घटना",
    "samaaya": "समाया", "samaya": "समाया", "samaayi": "समाई",
    "basaa": "बसा", "basa": "बसा", "basi": "बसी",
    "ujda": "उजड़ा", "ujdi": "उजड़ी", "ujadna": "उजड़ना",
    "bikhri": "बिखरी", "bikhre": "बिखरे", "simta": "सिमटा",
    "simti": "सिमटी", "lipat": "लिपट", "lipatna": "लिपटना",
    "gale": "गले", "baahon": "बाँहों", "baanhein": "बाँहें",
    "seene": "सीने", "seena": "सीना", "kandha": "कंधा",
    "kandhe": "कंधे", "haath": "हाथ", "haathon": "हाथों",
    "ungli": "उँगली", "ungliyan": "उँगलियाँ", "pair": "पैर",
    "pairon": "पैरों", "kadmon": "क़दमों", "chaal": "चाल",
    "chaalein": "चालें", "thumka": "ठुमका", "payal": "पायल",
    "payalein": "पायलें", "ghungroo": "घुँघरू", "kangan": "कंगन",
    "choodi": "चूड़ी", "choodiyan": "चूड़ियाँ", "mehndi": "मेहँदी",
    "mehendi": "मेहँदी", "sindoor": "सिंदूर", "bindi": "बिंदी",
    "kajra": "कजरा", "kaajal": "काजल", "kajal": "काजल",
    "aankhon": "आँखों", "ankhon": "आँखों", "aankhein": "आँखें",
    "dilasa": "दिलासा", "tasalli": "तसल्ली", "sahara": "सहारा",
    "sahaara": "सहारा", "aasra": "आसरा", "bharosa": "भरोसा",
    "bharose": "भरोसे", "yakeen": "यक़ीन", "yaqeen": "यक़ीन",
    "umeedein": "उम्मीदें", "umeedon": "उम्मीदों", "aasha": "आशा",
    "asha": "आशा", "niraasha": "निराशा", "nirasha": "निराशा",
    "haar": "हार", "jeet": "जीत", "jeeta": "जीता", "jeeti": "जीती",
    "haara": "हारा", "haari": "हारी", "ladna": "लड़ना",
    "ladta": "लड़ता", "ladti": "लड़ती", "ladai": "लड़ाई",
    "jang": "जंग", "aman": "अमन", "sulah": "सुलह",
    "dushman": "दुश्मन", "dushmani": "दुश्मनी", "dost": "दोस्त",
    "dosti": "दोस्ती", "doston": "दोस्तों", "yaar": "यार",
    "yaari": "यारी", "yaaron": "यारों", "saathi": "साथी",
    "saathiyon": "साथियों", "hamsafar": "हमसफ़र",
    "hamraahi": "हमराही", "hamrahi": "हमराही", "ajnabi": "अजनबी",
    "ajnabee": "अजनबी", "pehchaan": "पहचान", "anjaana": "अंजाना",
    "anjaani": "अंजानी", "anjaane": "अंजाने", "begaana": "बेगाना",
    "begaani": "बेगानी", "paraaya": "पराया", "paraayi": "पराई",
    "apna": "अपना", "apni": "अपनी", "apne": "अपने",
    "apnon": "अपनों", "rishta": "रिश्ता", "rishte": "रिश्ते",
    "rishton": "रिश्तों", "naata": "नाता", "naate": "नाते",
    "bandhan": "बंधन", "dor": "डोर", "dori": "डोरी",
    "ganth": "गाँठ", "uljha": "उलझा", "uljhi": "उलझी",
    "uljhan": "उलझन", "uljhanein": "उलझनें", "suljha": "सुलझा",
    "suljhi": "सुलझी", "mushkil": "मुश्किल", "mushkilein": "मुश्किलें",
    "aasaan": "आसान", "aasan": "आसान", "kathin": "कठिन",
    "sahaj": "सहज", "saral": "सरल", "gehra": "गहरा",
    "gehri": "गहरी", "gehraai": "गहराई", "gehrai": "गहराई",
    "ooncha": "ऊँचा", "oonchi": "ऊँची", "neecha": "नीचा",
    "neechi": "नीची", "bada": "बड़ा", "badi": "बड़ी",
    "chhota": "छोटा", "chhoti": "छोटी", "chhote": "छोटे",
    "naya": "नया", "nayi": "नई", "naye": "नए",
    "purana": "पुराना", "purani": "पुरानी", "purane": "पुराने",
    "pehla": "पहला", "pehli": "पहली", "pehle": "पहले",
    "aakhri": "आख़िरी", "aakhiri": "आख़िरी", "aakhir": "आख़िर",
    "shuruaat": "शुरुआत", "shuruat": "शुरुआत", "ant": "अंत",
    "anjaam": "अंजाम", "anjam": "अंजाम", "aagaaz": "आगाज़",
    "aghaaz": "आगाज़", "ibteda": "इब्तेदा", "inteha": "इंतहा",
    "intehaa": "इंतहा", "hadd": "हद", "had": "हद",
    "sarhad": "सरहद", "sarhadein": "सरहदें", "deewarein": "दीवारें",
    "deewaron": "दीवारों", "darwaze": "दरवाज़े", "darwazon": "दरवाज़ों",
    "khidkiyan": "खिड़कियाँ", "khidkiyon": "खिड़कियों",
    "raaste": "रास्ते", "raaston": "रास्तों", 
    "gali": "गली", "mohalla": "मोहल्ला", "mohalle": "मोहल्ले",
    "chauraaha": "चौराहा", "chauraha": "चौराहा", "mod": "मोड़",
    "mude": "मुड़े", "muda": "मुड़ा", "mudi": "मुड़ी",
    "ghuma": "घूमा", "ghumi": "घूमी", "ghumta": "घूमता",
    "ghumti": "घूमती", "phira": "फिरा", "phiri": "फिरी",
    "lauta": "लौटा", "lauti": "लौटी", "laute": "लौटे",
    "lautna": "लौटना", "aate": "आते", "aati": "आती",
    "aata": "आता", "jaate": "जाते", "jaati": "जाती",
    "jaata": "जाता", "jaao": "जाओ", "aao": "आओ",
    "rehte": "रहते", "rehti": "रहती",
    "rehta": "रहता", "jeete": "जीते", 
    "marte": "मरते", "marti": "मरती",
    "marta": "मरता", "sote": "सोते", "soti": "सोती",
    "sota": "सोता", "soya": "सोया", "soyi": "सोई",
    "jaaga": "जागा", "jaagi": "जागी", "jaage": "जागे",
    "jaagna": "जागना", "uthna": "उठना", "utha": "उठा",
    "uthi": "उठी", "uthe": "उठे", "girna": "गिरना",
    "gira": "गिरा", "giri": "गिरी", "gire": "गिरे",
    "sambhalna": "सँभलना", "sambhli": "सँभली", "sambhle": "सँभले",
    "thama": "थामा", "thami": "थामी", "thaama": "थामा",
    "chhodi": "छोड़ी", "chhode": "छोड़े",
    "chhodna": "छोड़ना", "pakda": "पकड़ा", "pakdi": "पकड़ी",
    "pakadna": "पकड़ना", "khoja": "खोजा", "khoji": "खोजी",
    "khojna": "खोज़ना", "paayi": "पाई", "paaye": "पाए",
    "paana": "पाना", "chaaha": "चाहा", "chaahi": "चाही",
    "chaahta": "चाहता", "chaahti": "चाहती", "chahta": "चाहता",
    "chahti": "चाहती", "maanga": "माँगा", "maangi": "माँगी",
    "maangta": "माँगता", "maangti": "माँगती", "mangta": "माँगता",
    "diya": "दिया", "diye": "दिये", "di": "दी",
    "liya": "लिया", "li": "ली",
    "kiya": "किया", "kiye": "किये", 
    "hua": "हुआ", "hui": "हुई", "hue": "हुए",
    "hote": "होते", "hoti": "होती", "hota": "होता",
    "hone": "होने", 
    "honge": "होंगे", "hongi": "होंगी", 
    "the": "थे", "rahega": "रहेगा",
    "rahegi": "रहेगी", "rahenge": "रहेंगे", "milega": "मिलेगा",
    "milegi": "मिलेगी", "milenge": "मिलेंगे", "mile": "मिले",
    "milte": "मिलते", "milti": "मिलती", "milta": "मिलता",
    "bichhda": "बिछड़ा", "bichhdi": "बिछड़ी", "bichhadna": "बिछड़ना",
    "judaa": "जुदा", "juda": "जुदा", "judna": "जुड़ना",
    "judaai": "जुदाई", "jodna": "जोड़ना", "joda": "जोड़ा",
    "jodi": "जोड़ी", "todna": "तोड़ना", "toda": "तोड़ा",
    "todi": "तोड़ी", "toote": "टूटे", 
    "phoota": "फूटा", "phooti": "फूटी",
    "phootna": "फूटना", "bharna": "भरना", "bhara": "भरा",
    "bhari": "भरी", "bhare": "भरे", "khaali": "ख़ाली",
    "khali": "ख़ाली", "khaalipan": "ख़ालीपन", "sunaapan": "सूनापन",
    "soona": "सूना", "sooni": "सूनी", "soone": "सूने",
    "veeraan": "वीरान", "veeran": "वीरान", "veeraani": "वीरानी",
    "aabaad": "आबाद", "abaad": "आबाद", "barbaad": "बरबाद",
    "barbad": "बरबाद", "tabaah": "तबाह", "tabah": "तबाह",
    "fanaa": "फ़ना", "fana": "फ़ना", "mita": "मिटा",
    "miti": "मिटी", "mitna": "मिटना", "mitaya": "मिटाया",
    "banaya": "बनाया", "banayi": "बनाई", "banaye": "बनाए",
    "banta": "बनता", "banti": "बनती", "bante": "बनते",
    "bana": "बना", "bani": "बनी", "bane": "बने",
    "sajaya": "सजाया", "sajayi": "सजाई", "saja": "सजा",
    "saji": "सजी", "saje": "सजे", "sajna": "सजना",
    "sanwara": "सँवारा", "sanwari": "सँवारी", "sanwarna": "सँवरना",
    "nikhra": "निखरा", "nikhri": "निखरी", "nikharna": "निखरना",
}

# Full-line pronunciation map. The production deployment should populate this
# with the same lines used by reel_factory._PRONUNCIATION. The module cannot
# import that private map (repository import forbidden here), so we keep an
# explicit, local, empty placeholder — callers may override at runtime.
LINE_PRONUNCIATION: dict[str, str] = {
    "abhi shok ke liye likhta hu": "अभी शौक के लिए लिखता हूँ",
    "kabhi jarurat ban jayegi": "कभी ज़रूरत बन जाएगी",
    "aaj lafzon mein bayaan karta hoon": "आज लफ़्ज़ों में बयान करता हूँ",
    "aaj lafzon mein bayaan karta hoon,": "आज लफ़्ज़ों में बयान करता हूँ",
    "kal yehi mohabbat ban jayegi": "कल यही मोहब्बत बन जाएगी",
}

# Splits a line into word-like chunks and everything else, in order. This
# preserves exact display spelling while letting us annotate each Roman word.
_TOKEN_RE = re.compile(
    r"([A-Za-z]+|[\u0900-\u097F]+|[0-9]+|[^A-Za-z0-9\u0900-\u097F]+)"
)

_DEVA_RE = re.compile(r"[\u0900-\u097F]")

# Hard caps (generous but bounded). No silent truncation.
MAX_LINES = 2000
# C3/C26 (24 Dec): ek hi cap/seema har jagah — reel_factory bhi yahi
# padhta hai, do copy ke alag cap par crash khatm.
# 1 Jan 2027: song duration ACE ke documented max 600s (10 min) tak,
# lines 2000 tak — chhote artificial caps hataye.
ACE_MAX_LINE_LEN = 500
ACE_MAX_WORD_LEN = 50
SONG_MAX_DURATION_SEC = 600
MAX_LINE_LEN = 2000
MAX_TOTAL_CHARS = 200000
MAX_TITLE_LEN = 200
MAX_VERSION = 1000
MIN_VERSION = 1
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
# For lyrics we allow newline and tab, but still reject NUL/other controls/DEL.
_LYRICS_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _is_devanagari_word(token: str) -> bool:
    return bool(_DEVA_RE.search(token)) and not re.search(r"[A-Za-z]", token)


def _validate_text_field(value, field_name: str, max_len: int) -> None:
    """Validate a text field: non-empty string, no control chars, length cap."""
    if not isinstance(value, str):
        raise ValueError(f"{field_name} must be a string")
    if not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")
    if _CONTROL_RE.search(value):
        raise ValueError(f"{field_name} must not contain control characters")
    if len(value) > max_len:
        raise ValueError(f"{field_name} exceeds maximum length {max_len}")


_ROMAN_DEVA = [("chh","छ"),("kh","ख"),("gh","घ"),("ch","च"),("jh","झ"),
    ("th","थ"),("dh","ध"),("ph","फ"),("bh","भ"),("sh","श"),("aa","ा"),
    ("ee","ी"),("oo","ू"),("ai","ै"),("au","ौ"),("a",""),("i","ि"),
    ("u","ु"),("e","े"),("o","ो"),("k","क"),("g","ग"),("j","ज"),("t","त"),
    ("d","द"),("n","न"),("p","प"),("b","ब"),("m","म"),("y","य"),("r","र"),
    ("l","ल"),("v","व"),("w","व"),("s","स"),("h","ह"),("z","ज़"),("f","फ़"),
    ("q","क़"),("c","क"),("x","क्स")]
def roman_suggestion(word):
    """Anjaan Roman shabd ka Devanagari sujhav (owner approval ke liye,
    khud approve nahi). Pehla akshar swar ho toh swar-akshar."""
    w=word.lower(); out=""; i=0
    _swar={"a":"अ","aa":"आ","i":"इ","ee":"ई","u":"उ","oo":"ऊ","e":"ए","ai":"ऐ","o":"ओ","au":"औ"}
    while i<len(w):
        hit=None
        for k,v in _ROMAN_DEVA:
            if w.startswith(k,i): hit=(k,v); break
        if hit is None: i+=1; continue
        k,v=hit
        if not out and k in _swar: out+=_swar[k]
        elif v: out+=v
        i+=len(k)
    return out

def _line_pronunciation(line: str, approved=None):
    """Return (singing parts, needs_review) for one display line.

    Parts preserve every token of the original line, in order.
    """
    stripped = line.strip()
    key = stripped.lower()
    if key in LINE_PRONUNCIATION:
        return [LINE_PRONUNCIATION[key]], False, []

    parts: list[str] = []
    review = False
    unknown: list[str] = []
    approved = approved or {}
    for chunk in _TOKEN_RE.findall(line):
        if re.fullmatch(r"[A-Za-z]+", chunk):
            key = chunk.lower()
            mapped = WORD_PRONUNCIATION.get(key) or approved.get(key)
            if mapped is not None:
                parts.append(mapped)
            else:
                # Unknown Roman word → never silently guess, mark for review.
                parts.append(chunk)
                review = True
                if key not in unknown: unknown.append(key)
        elif _is_devanagari_word(chunk):
            parts.append(chunk)  # Devanagari pronunciation is self-evident.
        else:
            parts.append(chunk)  # digits / punctuation / whitespace
    return parts, review, unknown


def deterministic_seed(*parts) -> int:
    """C15: seed job/lyrics/style se pakka — wahi job do baar wahi
    seed, -1 random record-bina kabhi nahi. 0..2^31-1."""
    h = hashlib.sha256()
    for part in parts:
        h.update(str(part or "").encode("utf-8"))
        h.update(b"\x00")
    return int(h.hexdigest()[:8], 16) % 2147483648


def word_duration_floor(lines, chorus_repeat=False, cap=300):
    """Shabd-ginati duration floor (Guarantee-C 28 Dec): item/env
    duration chhoti ho toh bhi gaana shabd thoons kar nahi gayega.
    1.5 shabd/second + har line saans + intro/outro; 30..cap.
    Ek hi formula har jagah (ace_payload + escalation)."""
    sung = [str(x) for x in (lines or []) if str(x).strip()]
    words = sum(len(ln.split()) for ln in sung)
    if chorus_repeat is True:
        words *= 2
    try:
        cap = int(cap)
    except (TypeError, ValueError):
        cap = 300
    cap = max(30, min(300, cap))
    return max(30, min(cap, round(words / 1.5 + len(sung) * 2 + 6)))


def sung_lines(lines, chorus_repeat=False):
    """C11: chorus repeat mein doosri baar bhi caption/photo chahiye —
    expected sung lines wahi kram mein do baar."""
    out = [str(x) for x in (lines or []) if str(x).strip()]
    return out + out if chorus_repeat is True else out


def is_section_header(line) -> bool:
    """Ek hi section-header niyam har parat par (guarantee3).

    Canonical record poori bracket line ([Verse], [Verse 1],
    [Pre Chorus], [Chorus x2], [Bridge - soft]) ko gaya-hua
    nahi maanta, par vocal/alignment/_lines/arrange sirf exact
    [Verse] jaise naam pehchante the — [Verse 1] wali sahi
    lyrics vocal mein 2 missing shabd aur alignment mein
    WAITING (shuruaat par bandha antar hi nahi) ban jati thi,
    aur caption mein header dikhta tha. Ab sab yahi niyam:
    poori line bracket mein = section, gaya nahi jata.
    Bracket ke baad shabd hon ([Verse] dil se) toh woh sung
    line hai, header nahi."""
    if not isinstance(line, str):
        return False
    s = line.strip()
    return len(s) >= 2 and s.startswith("[") and s.endswith("]")


def canonical_lyrics_record(
    display_lines,
    title: str,
    author: str = "Rishabh",
    singing_lines=None,
    pronunciation_version: int = 1,
    approved_word_map=None,
) -> dict:
    """Build the canonical lyrics record.

    Contract
    --------
    * `display_lines`: iterable of strings. Each entry is preserved EXACTLY
      (no truncation, no word altering cleanup). Empty/blank-only/non-str
      lines are rejected. Repeated lines are preserved.
    * `singing_lines`: optional list of same length as display_lines. When
      supplied it overrides the auto-generated singing text; length must
      match exactly. ``None`` entries mean auto for that line.
    * Unknown Roman words are flagged ``pronunciation_status == "review"``.
      Known words and Devanagari are flagged ``"ok"``. We never guess.
    * ``display_lyrics_sha256`` / ``singing_lyrics_sha256`` are full sha256
      hex digests of the exact lines joined with newlines.
    * ``status`` is ``"approved-lyrics"`` if no review lines, otherwise
      ``"needs-pronunciation-review"``.
    """
    # Reject bare string/bytes/dict to avoid character/key iteration.
    if isinstance(display_lines, (str, bytes, dict)):
        raise TypeError("display_lines must be an iterable of strings, not a string")
    if isinstance(singing_lines, (str, bytes, dict)):
        raise TypeError("singing_lines must be a list or None, not a string")

    _validate_text_field(title, "title", MAX_TITLE_LEN)
    _validate_text_field(author, "author", MAX_TITLE_LEN)

    if isinstance(pronunciation_version, bool) or not isinstance(
        pronunciation_version, int
    ):
        raise ValueError("pronunciation_version must be an int (not bool)")
    if not (MIN_VERSION <= pronunciation_version <= MAX_VERSION):
        raise ValueError(
            f"pronunciation_version must be between {MIN_VERSION} and {MAX_VERSION}"
        )

    # Owner-approved pronunciation (app se): {roman: devanagari}.
    # Galat shape fail-closed — nakli approval se gaana nahi chalega.
    _approved = {}
    if approved_word_map is not None:
        if not isinstance(approved_word_map, dict):
            raise ValueError("approved_word_map dict hona chahiye")
        for _k, _v in approved_word_map.items():
            if (not isinstance(_k, str) or not isinstance(_v, str)
                    or not re.fullmatch(r"[A-Za-z]+", _k.strip())
                    or not _DEVA_RE.search(_v) or re.search(r"[A-Za-z]", _v)
                    or len(_v) > 60 or _CONTROL_RE.search(_v)):
                raise ValueError(f"approved_word_map galat entry: {_k!r}")
            _approved[_k.strip().lower()] = _v.strip()
    lines = list(display_lines)
    if not lines:
        raise ValueError("display_lines must not be empty")
    if len(lines) > MAX_LINES:
        raise ValueError(f"display_lines exceeds maximum {MAX_LINES} lines")

    total_chars = 0
    for idx, ln in enumerate(lines):
        if not isinstance(ln, str):
            raise ValueError(f"display_lines[{idx}] must be a string")
        if not ln.strip():
            raise ValueError(f"display_lines[{idx}] is empty/blank-only")
        if _CONTROL_RE.search(ln):
            raise ValueError(f"display_lines[{idx}] contains control characters")
        if len(ln) > MAX_LINE_LEN:
            raise ValueError(f"display_lines[{idx}] exceeds {MAX_LINE_LEN} chars")
        total_chars += len(ln)
    if total_chars > MAX_TOTAL_CHARS:
        raise ValueError(f"total display characters exceed {MAX_TOTAL_CHARS}")

    if singing_lines is not None:
        singing_lines = list(singing_lines)
        if len(singing_lines) != len(lines):
            raise ValueError(
                f"singing_lines length {len(singing_lines)} != "
                f"display_lines length {len(lines)}"
            )
        for idx, sl in enumerate(singing_lines):
            if sl is not None:
                if not isinstance(sl, str):
                    raise ValueError(f"singing_lines[{idx}] must be a string or None")
                # Section-header line ([Verse]) ki singing khaali hi hoti
                # hai — supplied blank wahan asal shape hai, singable
                # line par blank reject.
                disp = lines[idx].strip()
                is_section = is_section_header(disp)
                if not sl.strip() and not is_section:
                    raise ValueError(f"singing_lines[{idx}] is empty/blank-only")
                if _CONTROL_RE.search(sl):
                    raise ValueError(f"singing_lines[{idx}] contains control characters")
                if len(sl) > MAX_LINE_LEN:
                    raise ValueError(f"singing_lines[{idx}] exceeds {MAX_LINE_LEN} chars")
    else:
        singing_lines = [None] * len(lines)

    record_lines: list[dict] = []
    _all_unknown: list[str] = []
    current_section = "verse"
    overall_review = False

    for order, display_line in enumerate(lines):
        stripped = display_line.strip()
        if is_section_header(stripped):
            # Section header, e.g. [Verse] / [Chorus] — no singing content.
            section = re.sub(r"[^A-Za-z0-9]+", "_", stripped[1:-1]).lower()
            current_section = section or "verse"
            record_lines.append(
                {
                    "line_id": f"L{order + 1:03d}",
                    "section_id": current_section,
                    "display_text": display_line,
                    "singing_text": "",
                    "display_order": order,
                    "language": "hi",
                    "pronunciation_status": "ok",
                }
            )
            continue

        parts, line_review, _unknown = _line_pronunciation(
            display_line, _approved)
        singing_line = (
            singing_lines[order]
            if singing_lines[order] is not None
            else "".join(parts)
        )
        if singing_lines[order] is not None:
            line_review = False
            _unknown = []
        # Input-pipe jaanch (28 Dec): singing text ACE ko seedha
        # jata hai — supplied singing_lines Urdu/emoji/digit ya
        # display se alag shabd-ginati wali ho toh pehle approved
        # ban jati thi, ACE bekar input gaata tha aur alignment
        # display par fail hoti thi. Singing sirf Devanagari +
        # saans-punctuation; baaki sab owner-review (WAITING),
        # quota nahi jalega. Auto raaste par digit/emoji bhi yahi
        # pakda jayega.
        _bad = [tok for tok in singing_line.split()
                if re.search(r"[^\u0900-\u097F\u200c\u200d"
                             r"\s.,!?।\-–—'’\"():;]", tok)]
        if _bad:
            line_review = True
            for _w in _bad:
                if _w not in _unknown: _unknown.append(_w)
        if (singing_lines[order] is not None
                and len(singing_line.split())
                != len(display_line.split())):
            line_review = True
            _tag = "singing-shabd-ginati-alag"
            if _tag not in _unknown: _unknown.append(_tag)
        for _w in _unknown:
            if _w not in _all_unknown: _all_unknown.append(_w)
        if line_review:
            overall_review = True
        record_lines.append(
            {
                "line_id": f"L{order + 1:03d}",
                "section_id": current_section,
                "display_text": display_line,
                "singing_text": singing_line,
                "display_order": order,
                "language": "hi",
                "pronunciation_status": "review" if line_review else "ok",
            }
        )

    # Require at least one singable (non-section) line.
    if not any(r["singing_text"] for r in record_lines):
        raise ValueError("lyrics must contain at least one non-section line")

    display_joined = "\n".join(lines)
    singing_joined = "\n".join(r["singing_text"] for r in record_lines)
    display_sha = hashlib.sha256(
        display_joined.encode("utf-8")
    ).hexdigest()
    singing_sha = hashlib.sha256(
        singing_joined.encode("utf-8")
    ).hexdigest()

    # Determine singing_source (sirf singable lines par; section
    # header ki khaali/None singing source nahi badalti)
    singable = [sl for sl, r in zip(singing_lines, record_lines)
                if r["singing_text"] or sl]
    if all(sl is None or not str(sl).strip() for sl in singable):
        singing_source = "auto"
    elif all(sl is not None and str(sl).strip() for sl in singable):
        singing_source = "supplied"
    else:
        singing_source = "mixed"

    return {
        "lyrics_id": display_sha,
        "channel": "snap",
        "display_language": "hi-roman",
        "singing_language": "hi",
        "title": title,
        "author": author,
        "pronunciation_version": pronunciation_version,
        "lines": record_lines,
        "line_count": len(record_lines),
        "display_lyrics_sha256": display_sha,
        "singing_lyrics_sha256": singing_sha,
        "singing_source": singing_source,
        "unknown_words": _all_unknown,
        "pronunciation_suggestions": {
            w: roman_suggestion(w) for w in _all_unknown},
        "status": (
            "approved-lyrics"
            if not overall_review
            else "needs-pronunciation-review"
        ),
        "created_at": datetime.now(IST).isoformat(),
    }


# ---------------------------------------------------------------------------
# Weekly identity
# ---------------------------------------------------------------------------


def weekly_song_id(moment=None) -> str:
    """Asia/Kolkata ISO week identifier: "snap-song-YYYY-Www".

    Uses fixed +05:30 offset; no tzdata dependency. Naive datetimes are
    treated as UTC to make behaviour deterministic.
    """
    if moment is None:
        dt = datetime.now(IST)
    elif isinstance(moment, datetime):
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=UTC)
        dt = moment.astimezone(IST)
    elif isinstance(moment, date):
        dt = datetime.combine(moment, time.min).replace(tzinfo=IST)
    else:
        raise TypeError("moment must be datetime, date, or None")

    iso_year, iso_week, _ = dt.isocalendar()
    return f"snap-song-{iso_year}-W{iso_week:02d}"


# ---------------------------------------------------------------------------
# Weekly job seeding (idempotent, compatible with nightly shapes)
# ---------------------------------------------------------------------------

_SHA_RE = re.compile(r"^[0-9a-f]{64}$")


def _validate_lyrics_record(lyrics_record) -> tuple[bool, str]:
    """Validate a lyrics_record dict. Returns (ok, error_message)."""
    if not isinstance(lyrics_record, dict):
        return False, "lyrics_record must be a dict"

    sha = lyrics_record.get("display_lyrics_sha256")
    if not isinstance(sha, str) or not _SHA_RE.fullmatch(sha):
        return False, "display_lyrics_sha256 must be lowercase 64 hex"

    lines = lyrics_record.get("lines")
    if not isinstance(lines, list) or not lines:
        return False, "lines must be a non-empty list"
    if len(lines) > MAX_LINES:
        return False, f"lines exceed maximum {MAX_LINES}"

    display_texts = []
    has_singable = False
    total_chars = 0
    for i, line in enumerate(lines):
        if not isinstance(line, dict):
            return False, f"lines[{i}] must be a dict"
        dt = line.get("display_text")
        if not isinstance(dt, str) or not dt.strip():
            return False, f"lines[{i}].display_text must be a non-empty string"
        if _CONTROL_RE.search(dt):
            return False, f"lines[{i}].display_text contains control characters"
        if len(dt) > MAX_LINE_LEN:
            return False, f"lines[{i}].display_text exceeds {MAX_LINE_LEN} chars"
        total_chars += len(dt)
        display_texts.append(dt)
        if not is_section_header(dt):
            has_singable = True
    if not has_singable:
        return False, "lyrics must contain at least one non-section line"
    if total_chars > MAX_TOTAL_CHARS:
        return False, f"total display characters exceed {MAX_TOTAL_CHARS}"

    expected_sha = hashlib.sha256(
        "\n".join(display_texts).encode("utf-8")
    ).hexdigest()
    if sha != expected_sha:
        return False, "display_lyrics_sha256 does not match lines"

    lyrics_id = lyrics_record.get("lyrics_id")
    if lyrics_id is not None and lyrics_id != sha:
        return False, "lyrics_id does not match display_lyrics_sha256"
    singing_sha = lyrics_record.get("singing_lyrics_sha256")
    if singing_sha is not None:
        singing_texts = [line.get("singing_text") for line in lines]
        if not all(isinstance(t, str) for t in singing_texts):
            return False, "singing_text must be a string on every line"
        expected_singing = hashlib.sha256(
            "\n".join(singing_texts).encode("utf-8")).hexdigest()
        if singing_sha != expected_singing:
            return False, "singing_lyrics_sha256 does not match lines"

    title = lyrics_record.get("title")
    if title is not None:
        if not isinstance(title, str) or not title.strip():
            return False, "title must be a non-empty string if present"
        if _CONTROL_RE.search(title):
            return False, "title contains control characters"
        if len(title) > MAX_TITLE_LEN:
            return False, f"title exceeds {MAX_TITLE_LEN} chars"

    return True, ""


def _normalize_status(status) -> str:
    """Normalize a generation_status string: strip, lower."""
    if not isinstance(status, str):
        return ""
    return status.strip().lower()


def _norm_lyric_lines(lines):
    """Wahi lyrics, alag likhawat (space/case/aakhri viram) = wahi gaana.
    Exact sha alag hone par bhi normalized barabar ho toh takraav nahi
    (nightly #17: wahi lyrics | format mein phir aaye, purana job
    alag samajh kar CONFLICT de raha tha)."""
    out = []
    for ln in lines or []:
        if not isinstance(ln, str):
            continue
        t = " ".join(ln.strip().lower().split()).strip(" ,.;:!?|")
        if t:
            out.append(t)
    return out


def _existing_lyric_lines(item):
    if not isinstance(item, dict):
        return []
    lr = item.get("lyrics_record")
    if isinstance(lr, dict) and isinstance(lr.get("lines"), list):
        got = [r.get("display_text") for r in lr["lines"]
               if isinstance(r, dict) and r.get("display_text")]
        if got:
            return got
    if isinstance(item.get("lines"), list) and item["lines"]:
        return [x for x in item["lines"] if isinstance(x, str)]
    for k in ("lyrics", "script"):
        if isinstance(item.get(k), str) and item[k].strip():
            return item[k].replace("|", "\n").splitlines()
    return []


def ensure_weekly_song_job(state, lyrics_record=None, moment=None,
                           replace_frozen=False) -> dict:
    """Seed (at most) one weekly song job; posts/generation_jobs LISTS hain.
    Missing lyrics -> WAITING_FOR_LYRICS, state untouched. Same week same
    lyrics -> EXISTS (done/queued/running dobara seed nahi; blocked/waiting
    retry queued). Different lyrics -> CONFLICT, overwrite kabhi nahi.

    Malformed state or record -> CONFLICT, no mutation.
    """
    if not isinstance(state, dict):
        raise TypeError("state must be a dict")
    week_id = weekly_song_id(moment)

    if lyrics_record is None:
        return {"id": week_id, "seeded": False,
                "status": "WAITING_FOR_LYRICS", "job": None}

    ok, err = _validate_lyrics_record(lyrics_record)
    if not ok:
        return {"id": week_id, "seeded": False, "status": "CONFLICT",
                "wajah": err, "job": None}

    provided_sha = lyrics_record["display_lyrics_sha256"]

    # Validate containers without mutation.
    # Missing keys are allowed (seed/retry par baneinge); only present
    # non-list containers are malformed. CONFLICT/EXISTS par state
    # mutation bilkul nahi — container bhi nahi banta.
    for key in ("posts", "generation_jobs"):
        if key in state and not isinstance(state[key], list):
            return {"id": week_id, "seeded": False, "status": "CONFLICT",
                    "wajah": f"{key} must be a list", "job": None}

    # Collect all entries with this week id.
    posts = [item for item in state.get("posts", []) if isinstance(item, dict) and item.get("id") == week_id]
    jobs = [item for item in state.get("generation_jobs", []) if isinstance(item, dict) and item.get("id") == week_id]

    # Divergence: multiple entries in same container.
    if len(posts) > 1 or len(jobs) > 1:
        return {"id": week_id, "seeded": False, "status": "CONFLICT",
                "wajah": "multiple entries for same week found", "job": None}

    # If both containers have an entry, they must agree.
    if posts and jobs:
        post, job = posts[0], jobs[0]
        post_sha = post.get("lyrics_id")
        job_sha = job.get("lyrics_id")
        if post_sha != job_sha:
            _prov = _norm_lyric_lines(
                [r.get("display_text") for r in lyrics_record.get("lines", [])
                 if isinstance(r, dict)])
            _both_same = (_norm_lyric_lines(_existing_lyric_lines(post))
                          == _norm_lyric_lines(_existing_lyric_lines(job))
                          == _prov and bool(_prov))
            if not _both_same and provided_sha not in (post_sha, job_sha):
                return {"id": week_id, "seeded": False, "status": "CONFLICT",
                        "wajah": "posts and generation_jobs disagree on lyrics_id",
                        "job": None}
        post_st = _normalize_status(post.get("generation_status"))
        job_st = _normalize_status(job.get("generation_status"))
        if post_st != job_st:
            # Mirror copies (posts/generation_jobs) ek hi job hain; asal
            # flow mein ek copy blocked ho jaye aur dusri queued reh jaye
            # toh ye divergence nahi, retry hai (nightly docstring: blocked
            # retry wahi job queued). Done/rendered/running/waiting_for_*
            # wali copy jeetegi — done gaana resurrect nahi hoga.
            retryable = {"blocked", "waiting", "failed", "qa_failed"}
            sts = {post_st, job_st}
            if sts & {"done", "rendered", "running"} or \
                    any(x.startswith("waiting_for_") for x in sts):
                mirror_status = "done"
            elif sts <= retryable | {"queued"} and sts & retryable:
                mirror_status = post_st if post_st in retryable else job_st
            else:
                return {"id": week_id, "seeded": False, "status": "CONFLICT",
                        "wajah": "posts and generation_jobs disagree on generation_status",
                        "job": None}

    existing = posts[0] if posts else (jobs[0] if jobs else None)
    mirror_status = locals().get("mirror_status")

    if existing is not None:
        ex_sha = existing.get("lyrics_id")
        st = mirror_status or _normalize_status(existing.get("generation_status"))
        if ex_sha != provided_sha:
            _prov = _norm_lyric_lines(
                [r.get("display_text") for r in lyrics_record.get("lines", [])
                 if isinstance(r, dict)])
            _exist = _norm_lyric_lines(_existing_lyric_lines(existing))
            _same = bool(_prov) and _prov == _exist
            _retryable = st in ("blocked", "waiting", "failed", "qa_failed")
            # Lyrics freeze (run #87 jad): ek hafte ke lyrics tay hone
            # ke baad koi doosri lyrics overwrite nahi kar sakti.
            # Guarantee2-A escape: owner khud manual lyrics de
            # (replace_frozen=True, sirf manual dispatch raasta) aur
            # gaana abhi bana/Approval-ready na ho toh kharab frozen
            # lyrics badli ja sakti hai — warna ek galat freeze
            # poora hafta band kar deta tha. Done/ready gaana kabhi
            # overwrite nahi hoga.
            _entries_all = [e for e in (posts[:1] + jobs[:1]) if e]
            _ready_existing = any(
                e.get("approval_pending") or e.get("package_ready")
                for e in _entries_all)
            _actual_sts = {
                _normalize_status(e.get("generation_status"))
                for e in _entries_all}
            _replace_ok = (
                replace_frozen is True and not _ready_existing
                and not (_actual_sts
                         & {"done", "rendered", "running"}))
            if not _same and existing.get("lyrics_frozen") is True \
                    and not _replace_ok:
                return {"id": week_id, "seeded": False,
                        "status": "CONFLICT",
                        "wajah": "existing frozen lyrics — overwrite band",
                        "existing_job": existing,
                        "provided_lyrics_id": provided_sha}
            if not _same and _replace_ok:
                st = "blocked"
            if not _same and not _retryable and not _replace_ok:
                # Done/queued/running gaana alag lyrics se kabhi
                # overwrite nahi. Blocked/waiting (kabhi bana hi nahi)
                # purana job naye diye lyrics lekar aage badhega —
                # run takraav par rukega nahi (nightly #17).
                return {"id": week_id, "seeded": False, "status": "CONFLICT",
                        "wajah": "existing entry has different lyrics_id",
                        "existing_job": existing,
                        "provided_lyrics_id": provided_sha}
            if _same and st in ("done", "queued", "running", "rendered"):
                return {"id": week_id, "seeded": False, "status": "EXISTS",
                        "job": existing}
            # same-normalized ya blocked-adopt: neeche retry raasta
            # lyrics_id/record taaza karke queued karega.
            if st not in ("blocked", "waiting", "failed", "qa_failed"):
                st = "blocked"

        _ready = bool(existing.get("approval_pending")
                      or existing.get("package_ready"))
        if st in ("done", "rendered") and not _ready and (
                existing.get("media_url") or existing.get("video_url")
                or existing.get("audio_url")):
            st = "blocked"  # run57: done par Approval-ready nahi, requeue
        if (st in ("done", "queued", "running", "rendered")
                or st.startswith("waiting_for_")):
            # Same sha, terminal/active/waiting (WAITING_FOR_FREE_QUOTA
            # aadi asal persisted status hain) → EXISTS, no mutation,
            # dobara seed/requeue nahi.
            return {"id": week_id, "seeded": False, "status": "EXISTS",
                    "job": existing}

        if st in ("blocked", "waiting", "failed", "qa_failed"):
            # Retry: set both containers to queued, update record fields.
            display = [r.get("display_text", "") for r in lyrics_record.get("lines", [])
                       if isinstance(r, dict) and r.get("display_text")]
            for item in (posts[0] if posts else None, jobs[0] if jobs else None):
                if item is None:
                    continue
                item.update({"lyrics_record": lyrics_record,
                             "lyrics_id": provided_sha, "lines": display,
                             "lyrics": "\n".join(display),
                             "script": "\n".join(display),
                             "lyrics_frozen": True,
                             "lyrics_sha256": provided_sha,
                             "status": "MAKING", "generation_status": "queued",
                             "generation_kind": "song_reel", "reel_kind": "song",
                             "platform": item.get("platform", "")})
                if ex_sha != provided_sha:
                    # Guarantee2-A: lyrics badli toh purane lyrics
                    # ke attempt/improvement/winner/kernel naye
                    # gaane par na lagein — wahi seed/recipe
                    # dohrana aur attempt ghata khana band.
                    item["vocal_attempts"] = 0
                    item.pop("vocal_attempts_lyrics_sha", None)
                    item.pop("song_improvement", None)
                    item.pop("song_winner", None)
                    item.pop("kaggle_kernel_version", None)
                    item["lyrics_replaced_from"] = ex_sha
            # If only one container had an entry, create the counterpart
            # (missing container yahin, seed/retry par hi banta hai).
            if not posts and jobs:
                job = jobs[0]
                post = dict(job); post["post_id"] = week_id
                state.setdefault("posts", []).insert(0, post)
            elif posts and not jobs:
                post = posts[0]
                job = dict(post); job["post_id"] = week_id
                state.setdefault("generation_jobs", []).insert(0, job)
            return {"id": week_id, "seeded": True, "status": "EXISTS",
                    "job": posts[0] if posts else jobs[0]}

        # Unknown status → CONFLICT.
        return {"id": week_id, "seeded": False, "status": "CONFLICT",
                "wajah": f"unknown generation_status: {st!r}", "job": None}

    # No existing entry → create new.
    display = [r.get("display_text", "") for r in lyrics_record.get("lines", [])
               if isinstance(r, dict) and r.get("display_text")]
    created_at = datetime.now(IST).isoformat()
    post = {"id": week_id, "channel": "snap", "platform": "",
            "destinations": ["youtube", "instagram"],
            "title": lyrics_record.get("title") or "Gaana — Rishabh ke shabd",
            "script": "\n".join(display), "lines": display,
            "lyrics": "\n".join(display), "lyrics_record": lyrics_record,
            "lyrics_id": provided_sha, "lyrics_frozen": True,
            "lyrics_sha256": provided_sha,
            "description": "", "caption": "",
            "source": "weekly song factory", "rights": "green",
            "status": "MAKING", "generation_status": "queued",
            "generation_kind": "song_reel", "reel_kind": "song",
            "requested_at": created_at[:10], "created_at": created_at}
    gen = dict(post); gen["post_id"] = week_id
    state.setdefault("posts", []).insert(0, post)
    state.setdefault("generation_jobs", []).insert(0, gen)
    return {"id": week_id, "seeded": True, "status": "CREATED", "job": post}


# ---------------------------------------------------------------------------
# Provider route (authoritative ordering)
# ---------------------------------------------------------------------------

# Faisla 15 Dec 2026: Kaggle primary, HuggingFace backup.
# Manifest quota ["kaggle", "hf_zerogpu"] aur generation_jobs._run_song
# dono ab yahi kram chalate hain.
#
# HF official and HF fallback spaces share the *same* ZeroGPU quota pool:
# if official hits quota, the fallback spaces will hit the same quota. They
# are distinct providers for routing/fallback order, but grouped for quota
# accounting.
#
# Kaggle's GPU is independent and tried first; HF official/fallback
# run only as backup when Kaggle fails or is not configured.
#
# No paid provider ever participates (Rs.0/free only).
# Faisla 15 Dec 2026 (Rishabh): Kaggle pehle, HuggingFace backup.
SONG_PROVIDER_ORDER: tuple[str, ...] = (
    "kaggle",              # primary — independent GPU pool
    "hf_official",         # backup
    "hf_fallback_spaces",  # backup, same ZeroGPU pool as hf_official
)


def providers_sharing_quota(provider: str) -> set[str]:
    """Providers sharing the same free quota bucket."""
    if not isinstance(provider, str):
        return set()
    if provider in ("hf_official", "hf_fallback_spaces"):
        return {"hf_official", "hf_fallback_spaces"}
    return {provider}


def song_provider_route(available: dict, last_error=None) -> dict:
    """Decide which free providers may be attempted.

    ``available`` maps provider -> True/False/None:
      * True  -> verified eligible (strict).
      * False -> quota exhausted / cannot use (skip).
      * None  -> eligibility unverified -> never try.

    Returns a routing dict; when no provider is eligible it also returns a
    final wait state (``WAITING_FOR_FREE_QUOTA`` or ``WAITING_FOR_FREE_GPU``)
    plus a reason (``wajah``).
    """
    if not isinstance(available, dict):
        return {
            "status": "wait",
            "routes": [],
            "eligible": [],
            "unverified": [],
            "quota_skip": [],
            "final_state": "WAITING_FOR_FREE_GPU",
            "reason": "available must be a dict",
        }

    eligible = [
        p
        for p in SONG_PROVIDER_ORDER
        if isinstance(available.get(p), bool) and available[p] is True
    ]
    # None ke saath junk truthy/falsy value bhi unverified hai — sirf
    # strict True eligible, sirf strict False quota-skip.
    unverified = [p for p in SONG_PROVIDER_ORDER
                  if not isinstance(available.get(p), bool)]
    quota_skip = [
        p for p in SONG_PROVIDER_ORDER if available.get(p) is False
    ]

    if eligible:
        return {
            "status": "proceed",
            "routes": eligible,
            "eligible": eligible,
            "unverified": unverified,
            "quota_skip": quota_skip,
            "final_state": None,
            "reason": "",
        }

    final_state = "WAITING_FOR_FREE_GPU"
    if last_error:
        cls = classify_song_failure(last_error)
        if cls in ("WAITING_FOR_FREE_QUOTA", "WAITING_FOR_FREE_GPU"):
            final_state = cls

    if unverified:
        reason = (
            "No provider has verified eligibility; unverified providers "
            f"are never tried: {', '.join(unverified)}. "
            "Eligibility must be verified before any attempt."
        )
    elif quota_skip:
        reason = (
            "All known providers are currently reported unavailable "
            f"(quota exhausted: {', '.join(quota_skip)}). "
            "Waiting for a free slot."
        )
    else:
        reason = "No provider currently reports a free GPU."

    return {
        "status": "wait",
        "routes": [],
        "eligible": [],
        "unverified": unverified,
        "quota_skip": quota_skip,
        "final_state": final_state,
        "reason": reason,
    }


# ---------------------------------------------------------------------------
# Failure classification
# ---------------------------------------------------------------------------

_QUOTA_RE = re.compile(
    r"\b(?:quota|resource exhausted|too many requests|rate[ -]?limit|"
    r"limits?|limited)\b|\b429\b",
    re.IGNORECASE,
)
_GPU_RE = re.compile(
    r"\b(?:gpu|cuda|capacity|zero[ -]?gpu|no free|busy|"
    r"out of capacity|backlog|queued)\b",
    re.IGNORECASE,
)
_LYRICS_RE = re.compile(r"\b(?:lyrics?|sing(?:ing)?|pronunciation)\b", re.IGNORECASE)
_ELIG_RE = re.compile(
    r"\b(?:eligib\w*|unverified|unknown provider|provider unknown)\b",
    re.IGNORECASE,
)

_WAIT_STATES = {
    "WAITING_FOR_LYRICS",
    "WAITING_FOR_FREE_QUOTA",
    "WAITING_FOR_FREE_GPU",
    "PROVIDER_ELIGIBILITY_UNVERIFIED",
}


def classify_song_failure(error_text="", status="") -> str:
    """Map a failure to a canonical wait/block state.

    Quota errors always classify as ``WAITING_FOR_FREE_QUOTA`` so callers do
    NOT fall back to another provider sharing the same quota bucket.
    """
    if isinstance(status, str) and status in _WAIT_STATES:
        return status
    # Non-string inputs are treated as empty (no crash, no repr leak).
    err = error_text if isinstance(error_text, str) else ""
    st = status if isinstance(status, str) else ""
    combined = f"{err} {st}"
    if _QUOTA_RE.search(combined):
        return "WAITING_FOR_FREE_QUOTA"
    if _GPU_RE.search(combined):
        return "WAITING_FOR_FREE_GPU"
    if _LYRICS_RE.search(combined):
        return "WAITING_FOR_LYRICS"
    if _ELIG_RE.search(combined):
        return "PROVIDER_ELIGIBILITY_UNVERIFIED"
    return "blocked"


# ---------------------------------------------------------------------------
# ACE payload contract
# ---------------------------------------------------------------------------

ACE_MODEL = "acestep-v15-turbo"

_ACE_ALLOWED_KEYS = {
    "instrumental", "vocal_language", "model", "bpm",
    "duration", "lyrics", "chorus_repeat",
    "thinking", "steps", "batch_size", "style", "seed", "shift",
}
# Documented ACE seemayein (INFERENCE doc): caption max 512,
# lyrics max 4096 akshar. Isse zyada model chup-chaap kaat deta
# hai — kata caption/lyrics mumbling ki jad, isliye contract
# yahin pakdega.
_ACE_MAX_LYRICS_LEN = 4096
_ACE_MAX_STYLE_LEN = 512


def ace_payload_contract(payload) -> list[str]:
    """Validate an ACE payload dict. Returns list of problems (empty == OK)."""
    problems: list[str] = []
    if not isinstance(payload, dict):
        return ["payload must be a dict"]

    # Instrumental must be first problem when missing/true.
    if payload.get("instrumental") is not False:
        problems.append("instrumental must be explicitly False")

    # Reject unknown keys (especially fn_index).
    extra = set(payload) - _ACE_ALLOWED_KEYS
    if extra:
        problems.append(f"unknown keys not allowed: {', '.join(sorted(extra))}")

    if payload.get("vocal_language") != "hi":
        problems.append("vocal_language must be 'hi'")

    model = payload.get("model")
    if model != ACE_MODEL:
        problems.append(f"model must be {ACE_MODEL!r} (got {model!r})")

    bpm = payload.get("bpm")
    if isinstance(bpm, bool) or not isinstance(bpm, int):
        problems.append("bpm must be an int (reject bool)")
    elif not (40 <= bpm <= 240):
        problems.append("bpm must be within 40..240 (default 84)")

    duration = payload.get("duration")
    if isinstance(duration, bool) or not isinstance(duration, int):
        problems.append("duration must be an int (reject bool)")
    elif not (10 <= duration <= 600):
        problems.append("duration must be within 10..600 seconds (default 60)")

    # Optional keys validation.
    if "thinking" in payload and not isinstance(payload["thinking"], bool):
        problems.append("thinking must be a bool if present")
    if "steps" in payload:
        steps = payload["steps"]
        if isinstance(steps, bool) or not isinstance(steps, int):
            problems.append("steps must be an int if present")
        elif not (1 <= steps <= 64):
            problems.append("steps must be within 1..64 if present")
    if "batch_size" in payload:
        bs = payload["batch_size"]
        if isinstance(bs, bool) or not isinstance(bs, int):
            problems.append("batch_size must be an int if present")
        elif not (1 <= bs <= 16):
            problems.append("batch_size must be within 1..16 if present")
    # Turbo shift pakka 3.0 (documented); 1.0 base/SFT default
    # hai aur turbo par khud sudharta nahi — galat shift wala
    # payload contract par hi ruke, quota jalne ke baad nahi.
    shift = payload.get("shift")
    if isinstance(shift, bool) or not isinstance(shift, (int, float)):
        problems.append("shift must be 3.0 for acestep-v15-turbo")
    elif float(shift) != 3.0:
        problems.append(
            f"shift must be 3.0 for acestep-v15-turbo (got {shift!r})")
    if "style" in payload:
        style = payload["style"]
        if not isinstance(style, str) or not style.strip():
            problems.append("style must be a non-empty string if present")
        else:
            if len(style) > _ACE_MAX_STYLE_LEN:
                problems.append(f"style exceeds maximum length {_ACE_MAX_STYLE_LEN}")
            if _CONTROL_RE.search(style):
                problems.append("style must not contain control characters")
    if "chorus_repeat" in payload and not isinstance(payload["chorus_repeat"], bool):
        problems.append("chorus_repeat must be a bool if present")
    if "seed" in payload:
        seed = payload["seed"]
        if isinstance(seed, bool) or not isinstance(seed, int):
            problems.append("seed must be an int if present")
        elif not (-1 <= seed <= 2147483647):
            problems.append("seed must be -1 or 0..2147483647")

    lyrics = payload.get("lyrics")
    if not isinstance(lyrics, str) or not lyrics.strip():
        problems.append("lyrics must be a non-empty string with section tags")
    else:
        if len(lyrics) > _ACE_MAX_LYRICS_LEN:
            problems.append(f"lyrics exceeds maximum length {_ACE_MAX_LYRICS_LEN}")
        if _LYRICS_CONTROL_RE.search(lyrics):
            problems.append("lyrics must not contain control characters (NUL, DEL, etc.)")
        if "[Verse]" not in lyrics and "[Chorus]" not in lyrics:
            problems.append("lyrics must contain section tags like [Verse]/[Chorus]")
        if payload.get("chorus_repeat") is not True:
            sections: dict[str, list[str]] = {}
            current = None
            for raw in lyrics.splitlines():
                s = raw.strip()
                msec = re.match(r"\[([^\]]+)\]$", s)
                if msec:
                    current = msec.group(1).lower()
                    sections.setdefault(current, [])
                    continue
                if current is not None:
                    sections[current].append(s)
            verse_text = "\n".join(sections.get("verse", []))
            chorus_text = "\n".join(sections.get("chorus", []))
            if verse_text and verse_text == chorus_text:
                problems.append(
                    "arrangement duplicates Verse and Chorus without "
                    "chorus_repeat=True"
                )
    return problems


# ---------------------------------------------------------------------------
# ACE fn index resolution (pure; no hardcoded fallback)
# ---------------------------------------------------------------------------

_MAX_DEPTH = 100
_MAX_NODES = 10000


def resolve_ace_fn_index(config_dict):
    """Return the index of ``generation_wrapper`` inside config_dict.

    No hardcoded 77 fallback. Returns ``None`` when not found — caller must
    WAIT/BLOCK rather than guess. Handles cyclic structures and huge configs
    via visited set, depth limit, and node count limit.
    """
    if not isinstance(config_dict, dict):
        return None

    # Preferred path: dependencies list with api_name.
    deps = config_dict.get("dependencies")
    if isinstance(deps, list):
        if len(deps) > _MAX_NODES:
            return None
        for i, dep in enumerate(deps):
            if isinstance(dep, dict) and dep.get("api_name") == "generation_wrapper":
                return i
        return None

    # Fallback DFS with guards.
    visited = set()
    stack = [(config_dict, 0)]
    nodes = 0
    while stack:
        obj, depth = stack.pop()
        if depth > _MAX_DEPTH:
            continue
        nodes += 1
        if nodes > _MAX_NODES:
            return None
        # Use id() to avoid treating equal-value objects as same (cycles).
        obj_id = id(obj)
        if obj_id in visited:
            continue
        visited.add(obj_id)

        if isinstance(obj, dict):
            if "generation_wrapper" in obj:
                v = obj["generation_wrapper"]
                if isinstance(v, int) and not isinstance(v, bool) and v >= 0:
                    return v
            # Push children with depth+1
            for v in obj.values():
                if isinstance(v, (dict, list)):
                    stack.append((v, depth + 1))
        elif isinstance(obj, list):
            if len(obj) <= _MAX_NODES and "generation_wrapper" in obj:
                return obj.index("generation_wrapper")
            for v in obj:
                if isinstance(v, (dict, list)):
                    stack.append((v, depth + 1))
    return None


route_provider = song_provider_route


_SECTION_TAGS = {
    "verse": "[Verse]", "chorus": "[Chorus]", "bridge": "[Bridge]",
    "intro": "[Intro]", "outro": "[Outro]",
    "pre chorus": "[Pre-Chorus]", "prechorus": "[Pre-Chorus]",
    "hook": "[Chorus]", "refrain": "[Chorus]",
}


def _section_tag(line):
    """Bracket header ko ACE ke jaane-pehchane tag mein badlo.

    [Verse 1]/[Chorus x2]/[Bridge - soft] -> [Verse]/[Chorus]/
    [Bridge]. Anjaan bracket ([दिल]) tag nahi hai — gaya bhi
    nahi jayega, ACE ko ajnabee tag bhi nahi jayega.
    """
    inner = line.strip()[1:-1].strip().lower()
    inner = re.sub(r"[\s_\-]+", " ", inner)
    inner = re.sub(r"\s*(x\s*\d+|\d+|repeat|soft|slow)$", "",
                   inner).strip()
    return _SECTION_TAGS.get(inner)


def arrange(lines, chorus_repeat=False):
    """Structured ACE lyrics; Verse+Chorus duplicate sirf explicit repeat par.

    Input-pipe jaanch (28 Dec): pehle har section header phenk
    kar sab [Verse] ban jata tha — asal [Chorus]/[Bridge]
    structure ACE tak pahunchta hi nahi tha. Ab jaana-pehchana
    header normalize hokar wahi jagah rehta hai; bina header
    purana [Verse] (+ chorus_repeat par [Chorus] duplicate).
    """
    if isinstance(lines, (str, bytes, dict)):
        raise TypeError("lines must be an iterable of strings, not a string")
    if lines is None:
        lines = []
    clean = []
    parts = []
    total = 0
    for x in lines:
        if not isinstance(x, str):
            raise TypeError(f"each line must be a string, got {type(x).__name__}")
        if _LYRICS_CONTROL_RE.search(x):
            raise ValueError("line contains control characters")
        if len(x) > MAX_LINE_LEN:
            raise ValueError(f"line exceeds {MAX_LINE_LEN} chars")
        s = x.strip()
        if is_section_header(s):
            tag = _section_tag(s)
            if tag and (not parts or parts[-1] != tag):
                parts.append(tag)
            continue
        if s:
            clean.append(s)
            parts.append(s)
            total += len(s)
            if len(clean) > MAX_LINES or total > MAX_TOTAL_CHARS:
                raise ValueError("lyrics caps se bahar hain")
    if not clean:
        raise ValueError("lines khaali hain")
    if not any(p.startswith("[") for p in parts):
        text = "[Verse]\n" + "\n".join(clean)
        if chorus_repeat is True:
            # Section ke beech khaali line: documented saaf section
            # separation — bina iske model verse/chorus ghula deta hai.
            text += "\n\n[Chorus]\n" + "\n".join(clean)
        return text
    if not parts[0].startswith("["):
        parts.insert(0, "[Verse]")
    out = []
    for part in parts:
        if part.startswith("[") and out:
            out.append("")
        out.append(part)
    text = "\n".join(out)
    if chorus_repeat is True and "[Chorus]" not in parts:
        text += "\n\n[Chorus]\n" + "\n".join(clean)
    return text

# ---------------------------------------------------------------------------
# Song structure / duration plan (explicit target only)
# ---------------------------------------------------------------------------
# Owner faisla (full-song duration) abhi baaki hai, isliye:
#   * target_duration_seconds ka KOI default nahi — caller ko explicit
#     target dena hi hoga; 60s default chup-chaap 171s NAHI banta.
#   * ace_payload_contract validator hi rehta hai: payload mutate nahi
#     karta, missing duration ab bhi problem hai.
#   * arrange() asal signature (lines, chorus_repeat) barkarar hai —
#     draft ka arrange(lyrics, bpm, target) invented tha, reject.
#   * WORD_PRONUNCIATION / LINE_PRONUNCIATION bilkul untouched.
# Teaser alag variant hai: sirf mukhda+chorus, antara/bridge/outro nahi,
# chorus_repeat=False (ace contract mein bool hi chalta hai, int nahi).

_STRUCTURE_WEIGHTS = {
    "full": (("intro", 1), ("mukhda", 2), ("antara", 3), ("chorus", 2),
             ("bridge", 1), ("chorus_repeat", 2), ("outro", 1)),
    "teaser": (("mukhda", 2), ("chorus", 2)),
}
# Chhote target par section chunne ki priority (canonical order baad mein).
_STRUCTURE_PRIORITY = ("mukhda", "chorus", "antara", "chorus_repeat",
                       "intro", "bridge", "outro")


def song_structure_plan(target_duration_seconds, bpm=84, variant="full"):
    """Explicit target par section/bars ka plan; koi default duration nahi.

    target_duration_seconds: int 10..600 (ACE documented range; bool
    reject). bpm: int 40..240. variant: "full" ya "teaser".
    Return dict mein ace_duration_seconds wahi explicit target hai jo
    caller ne diya — helper payload nahi banata/badalta, aur estimated
    duration bars se hisaab hai (ACE output ki guarantee nahi).
    """
    if isinstance(target_duration_seconds, bool) or not isinstance(
            target_duration_seconds, int):
        raise ValueError(
            "target_duration_seconds must be an int (reject bool); "
            "explicit target do, default duration nahi hai")
    if not (10 <= target_duration_seconds <= SONG_MAX_DURATION_SEC):
        raise ValueError(
            "target_duration_seconds must be within 10..600 seconds")
    if isinstance(bpm, bool) or not isinstance(bpm, int):
        raise ValueError("bpm must be an int (reject bool)")
    if not (40 <= bpm <= 240):
        raise ValueError("bpm must be within 40..240")
    if variant not in _STRUCTURE_WEIGHTS:
        raise ValueError('variant must be "full" or "teaser"')

    seconds_per_bar = 240 / bpm  # 4/4 time
    total_bars = max(1, round(target_duration_seconds / seconds_per_bar))

    weighted = list(_STRUCTURE_WEIGHTS[variant])
    if total_bars < len(weighted):
        keep = set(_STRUCTURE_PRIORITY[:total_bars])
        weighted = [(n, w) for n, w in weighted if n in keep]

    # Har section ko kam se kam 1 bar, baaki weight se (largest remainder).
    bars = {name: 1 for name, _ in weighted}
    remaining = total_bars - len(weighted)
    if remaining > 0:
        total_weight = sum(w for _, w in weighted)
        quotas = [(name, remaining * w / total_weight)
                  for name, w in weighted]
        for name, quota in quotas:
            bars[name] += int(quota)
        leftover = total_bars - sum(bars.values())
        for name, _ in sorted(quotas,
                              key=lambda kv: kv[1] - int(kv[1]),
                              reverse=True)[:leftover]:
            bars[name] += 1

    sections = [{"name": name, "bars": bars[name],
                 "estimated_seconds": round(bars[name] * seconds_per_bar, 2)}
                for name, _ in weighted]
    return {
        "variant": variant,
        "target_duration_seconds": target_duration_seconds,
        "ace_duration_seconds": target_duration_seconds,
        "duration_source": "explicit_target",
        "default_applied": False,
        "bpm": bpm,
        "seconds_per_bar": round(seconds_per_bar, 4),
        "total_bars": total_bars,
        "estimated_duration_seconds": round(total_bars * seconds_per_bar),
        "chorus_repeat": any(s["name"] == "chorus_repeat"
                             for s in sections),
        "sections": sections,
    }

