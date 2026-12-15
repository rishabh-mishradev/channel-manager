#!/usr/bin/env python3
"""Batch Week1 SnapBakchod: shayari (v8 andaaz) + bakchodi comedy.
Edge TTS tunnel, Full HD 1080x1920, nayi stock pictures, personal photo nahi."""
import os as _os_guard
from legacy_guard import require_legacy_optin as _require_legacy_optin
_require_legacy_optin(_os_guard.path.basename(__file__))
import os, subprocess, sys, time
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageEnhance
import legacy_paths as lp

W,H,FPS,SR=1080,1920,24,44100
BASE=lp.output_dir("batch_week1")
ASSETS=os.path.join(BASE,"assets")
TUNNEL=lp.tunnel_path()
PY=lp.tts_python()
SERIF_B=lp.font_path("NotoSerifDevanagari-Bold.ttf")
SANS_B=lp.font_path("NotoSansDevanagari-Bold.ttf")  # unused, kept for compatibility/explicit
LAT_B=lp.font_path("DejaVuSans-Bold.ttf")
os.makedirs(os.path.join(ASSETS,"frames"),exist_ok=True)
def clamp(v,a=0.0,b=1.0): return max(a,min(b,v))
def ease(t): t=clamp(t); return t*t*(3-2*t)

def synth(text,voice,rate,pitch,out):
    if os.path.exists(out) and os.path.getsize(out)>2000: return
    for a in range(5):
        try:
            subprocess.check_call([PY,TUNNEL,text,voice,out,rate,pitch],
                stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            if os.path.getsize(out)>2000: return
        except Exception: pass
        time.sleep(2+a*2)
    raise RuntimeError("TTS fail "+text)

CHAIN=("aresample=44100,highpass=f=65,"
 "acompressor=threshold=-22dB:ratio=1.5:attack=12:release=220,lowpass=f=7500,volume=0.92")
def read_wav(p):
    raw=subprocess.check_output(["ffmpeg","-v","error","-i",p,"-f","f32le","-ar",str(SR),"-ac","1","-"])
    return np.frombuffer(raw,dtype=np.float32).copy()
def write_wav(p,x):
    pr=subprocess.Popen(["ffmpeg","-y","-v","error","-f","f32le","-ar",str(SR),"-ac","1","-i","-","-c:a","pcm_s16le",p],stdin=subprocess.PIPE)
    pr.stdin.write(np.clip(x,-1,1).astype(np.float32).tobytes()); pr.stdin.close(); pr.wait()

def build_audio(tag,lines,voice,rate,pitch,lead=0.7,tail=1.6,pad_amp=0.0):
    """lines: [(speak_text, display_words_list, pause_after)]"""
    phrases=[]; parts=[]; tcur=lead
    for i,(speak,words,pause) in enumerate(lines):
        mp3=os.path.join(ASSETS,f"{tag}_{i}.mp3"); wav=os.path.join(ASSETS,f"{tag}_{i}.wav")
        synth(speak,voice,rate,pitch,mp3)
        subprocess.check_call(["ffmpeg","-y","-v","error","-i",mp3,"-af",CHAIN,"-ar",str(SR),"-ac","1",wav])
        x=read_wav(wav); idx=np.where(np.abs(x)>0.012)[0]
        if len(idx): x=x[max(0,idx[0]-900):idx[-1]+1600]
        f=int(0.02*SR); x[:f]*=np.linspace(0,1,f); x[-f:]*=np.linspace(1,0,f)
        d=len(x)/SR
        phrases.append(dict(words=words,start=tcur,dur=d))
        parts.append((tcur,x)); print(tag,i,f"@{tcur:.2f}+{d:.2f}s",speak,flush=True)
        tcur+=d+pause
    total=tcur+tail; n=int(total*SR)
    mix=np.zeros(n,dtype=np.float32)
    for s,x in parts:
        a=int(s*SR); b=min(n,a+len(x)); mix[a:b]+=x[:b-a]
    if pad_amp>0:  # halki sine pad, noise bilkul nahi, awaaz par duck
        tt=np.arange(n)/SR; pad=np.zeros(n)
        chords=[(261.63,329.63,392.0),(220.0,261.63,329.63),(174.61,220.0,261.63),(196.0,246.94,293.66)]
        seg=total/4
        for ci,ch in enumerate(chords):
            a,b=ci*seg-1.2,(ci+1)*seg+1.2
            m=(tt>=a)&(tt<=b)
            env=np.sin(np.pi*np.clip((tt[m]-a)/(b-a),0,1))**1.5
            for fr in ch: pad[m]+=env*(np.sin(2*np.pi*fr*tt[m])+0.25*np.sin(4*np.pi*fr*tt[m]))/3
        duck=np.ones(n)
        for s,x in parts:
            a=max(0,int((s-0.12)*SR)); b=min(n,int((s+len(x)/SR+0.2)*SR)); duck[a:b]=0.3
        k=int(0.3*SR); duck=np.convolve(duck,np.ones(k)/k,mode="same")
        fade=np.minimum(1,np.minimum(tt/1.0,(total-tt)/1.8))
        mix=mix+(pad*duck*fade*pad_amp).astype(np.float32)
    mix*=0.88/np.max(np.abs(mix))
    out=os.path.join(ASSETS,f"{tag}_mix.wav"); write_wav(out,mix)
    # khamoshi noise jaanch
    s0=int((phrases[0]["start"]+phrases[0]["dur"]+0.15)*SR)
    segx=mix[s0:s0+int(0.35*SR)]
    print(tag,f"total {total:.1f}s pauseRMS {20*np.log10(np.sqrt(np.mean(segx**2))+1e-9):.1f}dB",flush=True)
    return phrases,total,out

def load_bg(pid,bright):
    im=Image.open(os.path.join(ASSETS,f"bg_{pid}.jpg")).convert("RGB")
    im=ImageEnhance.Color(im).enhance(1.07); im=ImageEnhance.Brightness(im).enhance(bright)
    return im

_yy=np.linspace(0,1,H)[:,None]
def make_shade(strength=195):
    a=np.clip((_yy-0.40)/0.60,0,1)**1.35*strength
    top=np.clip((0.13-_yy)/0.13,0,1)*95
    return Image.fromarray(np.repeat(np.maximum(a,top).astype(np.uint8),W,axis=1),"L")
SHADE=make_shade(); SHADE_C=make_shade(215)
BLACK=Image.new("RGB",(W,H),(6,5,10))
_yx,_xx=np.mgrid[0:H,0:W]
_r=np.sqrt(((_xx-W/2)/(W*0.72))**2+((_yy*H-H*0.46)/(H*0.62))**2)
VIG=Image.fromarray((np.clip(_r-0.55,0,1)**1.6*140).astype(np.uint8),"L")

def ken_burns(im,prog,idx):
    ratio=W/H; cw=int(im.height*ratio)
    if cw>im.width: cw=im.width
    ch=int(cw/ratio); zoom=1.0+0.06*prog
    cw2,ch2=int(cw/zoom),int(ch/zoom)
    cx=0.5+(prog-0.5)*0.04*(1 if idx%2==0 else -1)
    x=int(clamp(cx)*(im.width-cw2)); y=int(0.42*(im.height-ch2))
    return im.crop((x,y,x+cw2,y+ch2)).resize((W,H),Image.LANCZOS)

class Scene:
    def __init__(self,bgs,phrases,total,shade):
        self.bgs=bgs; self.phrases=phrases; self.total=total; self.shade=shade
        self.starts=[p["start"] for p in phrases]
    def bg_at(self,t):
        idx=0
        for i,s in enumerate(self.starts):
            if t>=s-0.9: idx=min(i,len(self.bgs)-1)
        seg_start=(self.starts[idx]-0.9) if idx>0 else 0.0
        seg_end=(self.starts[idx+1]-0.9) if idx+1<len(self.starts) else self.total
        prog=clamp((t-seg_start)/max(0.1,seg_end-seg_start))
        fr=ken_burns(self.bgs[idx],prog,idx)
        if idx>0 and t<self.starts[idx]+0.3:
            prev=ken_burns(self.bgs[idx-1],1.0,idx-1)
            fr=Image.blend(prev,fr,ease(clamp((t-(self.starts[idx]-0.9))/1.2)))
        return fr
    def base(self,t):
        fr=Image.composite(BLACK,self.bg_at(t),self.shade)
        return Image.composite(BLACK,fr,VIG)

def word_times(p):
    wts=[max(2,len(w)) for w in p["words"]]; out=[]; acc=0.0
    for wt in wts:
        out.append((p["start"]+p["dur"]*acc/sum(wts),p["start"]+p["dur"]*(acc+wt)/sum(wts))); acc+=wt
    return out

def watermark(d):
    fb=ImageFont.truetype(LAT_B,42); tw=d.textlength("@snapbakchod",font=fb)
    d.text(((W-tw)/2,H-96),"@snapbakchod",font=fb,fill=(255,255,255,215),
           stroke_width=2,stroke_fill=(0,0,0,200))

def render(scene,frame_fn,wav,outname):
    out=os.path.join(BASE,outname)
    cmd=["ffmpeg","-y","-v","error","-f","rawvideo","-pix_fmt","rgb24","-s",f"{W}x{H}",
         "-r",str(FPS),"-i","-","-i",wav,"-map","0:v","-map","1:a",
         "-c:v","libx264","-profile:v","high","-pix_fmt","yuv420p",
         "-vf","scale=in_range=pc:out_range=tv,format=yuv420p","-color_range","tv",
         "-color_primaries","bt709","-color_trc","bt709","-colorspace","bt709",
         "-r",str(FPS),"-crf","17","-preset","medium","-c:a","aac","-b:a","192k",
         "-ar",str(SR),"-ac","2","-t",f"{scene.total:.3f}","-movflags","+faststart",out]
    pr=subprocess.Popen(cmd,stdin=subprocess.PIPE)
    n=int(scene.total*FPS)
    for fi in range(n):
        pr.stdin.write(frame_fn(fi/FPS).tobytes())
        if fi%240==0: print(outname,fi,"/",n,flush=True)
    pr.stdin.close()
    if pr.wait()!=0: sys.exit("ffmpeg fail "+outname)
    print("OK",out,f"{os.path.getsize(out)/1048576:.2f}MB",f"{scene.total:.1f}s",flush=True)
    return out

# ---------- 1. SHAYARI ----------
SH=[
 ("परीक्षा की रात भी चुपके से मुस्कुराया हूँ।","परीक्षा की रात भी चुपके से मुस्कुराया हूँ",0.8),
 ("थकी हुई आँखों में भी सपना सजाया हूँ।","थकी हुई आँखों में भी सपना सजाया हूँ",1.3),
 ("लोग पूछते हैं, इतनी हिम्मत कहाँ से आई?","लोग पूछते हैं, इतनी हिम्मत कहाँ से आई",0.8),
 ("मैं माँ की दुआओं का साया साथ लाया हूँ।","मैं माँ की दुआओं का साया साथ लाया हूँ",0.0),
]
ph,total,wav=build_audio("sh_w1",[(s,d.split(),p) for s,d,p in SH],
    "hi-IN-SwaraNeural","-14%","+2Hz",lead=0.7,tail=2.0,pad_amp=0.0)
scene=Scene([load_bg(i,0.80) for i in (167699,3014850,247431,847448)],ph,total,SHADE)
def sh_frame(t):
    fr=scene.base(t); d=ImageDraw.Draw(fr,"RGBA")
    for mi,p in enumerate(ph):
        hold=(ph[mi+1]["start"]-0.6) if mi+1<len(ph) else total-0.4
        if not (p["start"]-0.15<=t<=hold): continue
        fade=ease(clamp((t-(p["start"]-0.15))/0.4))*(1-ease(clamp((t-(hold-0.5))/0.5)))
        words=p["words"]; line=" ".join(words); size=74
        while size>44:
            f=ImageFont.truetype(SERIF_B,size)
            if d.textlength(line,font=f)<=950: break
            size-=2
        widths=[d.textlength(w,font=f) for w in words]; gap=26
        shown=[]
        for wi,(ws,we) in enumerate(word_times(p)):
            a=clamp((t-ws)/max(0.15,we-ws))
            if a>0: shown.append((wi,a))
        if shown:
            tot=sum(widths[wi] for wi,_ in shown)+gap*(len(shown)-1)
            x=(W-tot)/2; y=1330
            for wi,a in shown:
                col=(255,214,110) if a<1 else (255,248,230)
                al=int(255*fade*(0.35+0.65*a))
                d.text((x,y),words[wi],font=f,fill=col+(al,),stroke_width=2,stroke_fill=(0,0,0,int(al*0.9)))
                x+=widths[wi]+gap
        break
    watermark(d); return fr
render(scene,sh_frame,wav,"snapbakchod_shayari.mp4")

# ---------- 2. BAKCHODI COMEDY ----------
CO=[
 ("एग्ज़ाम कल है, और सिलेबस आज भी बिल्कुल नया लग रहा है!",
  "Exam kal hai, aur syllabus aaj bhi bilkul naya lag raha hai!",0.45),
 ("मैंने बोला, बस पाँच मिनट रील देख लेता हूँ।",
  "Maine bola, bas paanch minute reel dekh leta hoon.",0.4),
 ("पाँच मिनट कब पाँच घंटे बने, पता ही नहीं चला!",
  "Paanch minute kab paanch ghante bane, pata hi nahi chala!",0.55),
 ("फिर दोस्त का मैसेज आया, भाई, तू तो टॉपर बनेगा!",
  "Phir dost ka message aaya — bhai, tu toh topper banega!",0.45),
 ("मैंने कहा, हाँ, बस पेपर में रील वाले सवाल आ जाएँ!",
  "Maine kaha, haan... bas paper mein reel wale sawal aa jayein!",0.55),
 ("और आख़िर में वही पुराना फ़ॉर्मूला, जो आता है, वही सबसे लंबा लिखो!",
  "Aur aakhir mein wahi purana formula — jo aata hai, wahi sabse lamba likho!",0.0),
]
ph2,total2,wav2=build_audio("co_w1",[(s,d.split(),p) for s,d,p in CO],
    "hi-IN-MadhurNeural","+5%","+0Hz",lead=0.35,tail=1.8,pad_amp=0.010)
scene2=Scene([load_bg(i,0.86) for i in (1438072,1181298,4050315,1181676,3762800,5212345)],ph2,total2,SHADE_C)
def co_frame(t):
    fr=scene2.base(t); d=ImageDraw.Draw(fr,"RGBA")
    # upar hook label
    fb=ImageFont.truetype(LAT_B,44); lab="STUDENT LIFE"
    tw=d.textlength(lab,font=fb)
    d.rounded_rectangle([(W-tw)/2-26,120,(W+tw)/2+26,196],radius=38,fill=(0,0,0,130))
    d.text(((W-tw)/2,132),lab,font=fb,fill=(255,214,110,240))
    for mi,p in enumerate(ph2):
        hold=(ph2[mi+1]["start"]-0.25) if mi+1<len(ph2) else total2-0.35
        if not (p["start"]-0.1<=t<=hold): continue
        fade=ease(clamp((t-(p["start"]-0.1))/0.3))*(1-ease(clamp((t-(hold-0.35))/0.35)))
        words=p["words"]; size=66
        while size>40:
            f=ImageFont.truetype(LAT_B,size)
            # 2 line wrap jaanch
            lines=[[]]; cur=0
            for w in words:
                ww=d.textlength(w,font=f)+22
                if cur+ww>940 and lines[-1]: lines.append([]); cur=0
                lines[-1].append(w); cur+=ww
            if len(lines)<=2: break
            size-=3
        wt=word_times(p)
        # word index -> (line, x offset) pehle se
        gap=22; y0=1400 if len(lines)==1 else 1330
        wi=0
        for li,line_words in enumerate(lines):
            widths=[d.textlength(w,font=f) for w in line_words]
            tot=sum(widths)+gap*(len(line_words)-1); x=(W-tot)/2; y=y0+li*92
            for k,w in enumerate(line_words):
                ws,we=wt[wi]; a=clamp((t-ws)/max(0.12,we-ws))
                if a>0:
                    col=(255,214,110) if a<1 else (255,255,255)
                    al=int(255*fade*(0.4+0.6*a))
                    d.text((x,y),w,font=f,fill=col+(al,),stroke_width=3,stroke_fill=(0,0,0,int(al*0.95)))
                x+=widths[k]+gap; wi+=1
        break
    watermark(d); return fr
render(scene2,co_frame,wav2,"snapbakchod_bakchodi.mp4")
print("DONE")
