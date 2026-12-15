#!/usr/bin/env python3
"""Gaana-reel V9 — Rishabh ki APNI awaaz (voice note) par.
- Awaaz saaf: halki noise-reduction, EQ, compressor, halki goonj (reverb).
  Asal autotune free tool se nahi hota — sur ko zabardasti nahi chheda,
  sirf awaaz ko saaf aur gehra kiya hai (imaandar seema).
- Peeche halka piano-pad instrument, awaaz ke sur (E/C#m) se milta hua,
  awaaz ke neeche dabta hua (ducking), sar-sar bilkul nahi.
- Lyrics EK hi line, shabd-dar-shabd, awaaz ki asal timing par.
- Visual NAYA andaaz: chaand, diya, subah ki sadak, khet, chai —
  purani couple photo bilkul nahi, personal photo nahi.
Output: output/system_v9/
"""
import os as _os_guard
from legacy_guard import require_legacy_optin as _require_legacy_optin
_require_legacy_optin(_os_guard.path.basename(__file__))
import os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageEnhance, ImageFilter

W,H,FPS,SR=1080,1920,24,44100
BASE=os.path.expanduser("~/workspace/management_app/output/system_v9")
ASSETS=os.path.join(BASE,"assets")
V5A=os.path.expanduser("~/workspace/management_app/output/system_v5/assets")
VOICE_SRC=os.path.expanduser("~/workspace/user/files/upload-8a92f3b5.ogg")
LAT_B="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
os.makedirs(ASSETS,exist_ok=True); os.makedirs(os.path.join(BASE,"frames"),exist_ok=True)
def clamp(v,a=0.,b=1.): return max(a,min(b,v))
def ease(t): t=clamp(t); return t*t*(3-2*t)

# Voice note timing (Whisper + energy se naapi hui), pehli 0.8s khamoshi kati,
# 1.3s music intro joda => kul +0.5s shift
SHIFT=-0.25
LINES=[  # dusre voice note ki asal timing (energy se naapi)
 ("Tenu main yaad rakhta hu",        1.55, 4.72),
 ("Apni hi baho mein",               5.58, 8.45),
 ("Har pal yahi lagta tha hame",      9.70,13.45),
 ("Kabhi nahi juda honge",          14.05,18.20),
 ("Par ye nahi pata tha hame",       18.45,21.70),
 ("Alag hona kismat mein hai",       22.15,26.20),
 ("Tenu main yaad rakhta hu",        26.95,30.20),
 ("Apni hi baho mein",               30.70,33.90),
]
SHOTS=["pexels_15698617.jpg", # teal saree, dhundhla mahaul
       "pexels_17657652.jpg", # cream kurta jodi
       "pexels_30125369.jpg", # baithi jodi
       "pexels_36806837.jpg", # ped ke neeche
       "pexels_35228242.jpg", # qareebi udaas pal
       "bg_22893941.jpg",     # subah khaali sadak (alag hona)
       "pexels_5759522.jpg",  # hariyali mein jodi
       "pexels_11254167.jpg"] # aakhri qareebi pal
TOTAL=35.2

def read_wav(p):
    raw=subprocess.check_output(["ffmpeg","-v","error","-i",p,"-f","f32le","-ar",str(SR),"-ac","1","-"])
    return np.frombuffer(raw,dtype=np.float32).copy()
def write_wav(p,x):
    pr=subprocess.Popen(["ffmpeg","-y","-v","error","-f","f32le","-ar",str(SR),"-ac","1","-i","-","-c:a","pcm_s16le",p],stdin=subprocess.PIPE)
    pr.stdin.write(np.clip(x,-1,1).astype(np.float32).tobytes()); pr.stdin.close(); pr.wait()

# --- Awaaz saaf karo ---
clean=os.path.join(ASSETS,"voice2_clean.wav")
chain=("atrim=start=1.25,asetpts=PTS-STARTPTS,"
       "highpass=f=70,afftdn=nf=-28:tn=1,"
       "equalizer=f=250:t=q:w=1:g=-2,equalizer=f=3500:t=q:w=1:g=2.5,"
       "acompressor=threshold=-18dB:ratio=2.2:attack=6:release=160,"
       "aecho=0.85:0.55:55:0.14")
subprocess.check_call(["ffmpeg","-y","-v","error","-i",VOICE_SRC,"-af",chain,"-ar",str(SR),"-ac","1",clean])
voice=read_wav(clean)
print(f"voice {len(voice)/SR:.1f}s",flush=True)

n=int(TOTAL*SR); mix=np.zeros(n,dtype=np.float32)
vstart=int(1.0*SR); vend=min(n,vstart+len(voice))
mix[vstart:vend]+=voice[:vend-vstart]*0.95

# --- Instrument: C#m - A - E - B piano arpeggio + pad + bass ---
# Awaaz ka sur E/C#m ke aas-paas naapa gaya, isiliye ye chords.
chords=[  # (bass, [arp notes]) awaaz ke G#/F sur ke aas-paas
 (87.31,[174.61,207.65,261.63,349.23]),   # Fm
 (69.30,[138.59,174.61,207.65,277.18]),   # Db
 (103.83,[207.65,261.63,311.13,415.30]),  # Ab
 (77.78,[155.56,196.00,233.08,311.13]),   # Eb
]
music=np.zeros(n,dtype=np.float32)
bar=4.3; t=0.0; ci=0
while t<TOTAL:
    bass,notes=chords[ci%4]
    # bass: dheema gehra sur
    a=int(t*SR); dur=int(bar*SR); b=min(n,a+dur)
    if a<n:
        tt=np.arange(b-a)/SR
        env=np.minimum(1,tt/0.15)*np.exp(-tt*0.55)
        music[a:b]+=(0.10*np.sin(2*np.pi*bass*tt)*env).astype(np.float32)
        # pad: chord ke sur halke se
        for f in notes[:3]:
            music[a:b]+=(0.016*np.sin(2*np.pi*f*tt)*np.minimum(1,tt/0.8)*np.exp(-tt*0.35)).astype(np.float32)
    # piano arpeggio: har 0.54s ek sur, upar-neeche
    seq=[0,1,2,3,2,1,2,3]
    for j,ni in enumerate(seq):
        st=t+0.15+j*0.54; a=int(st*SR); dur=int(1.9*SR); b=min(n,a+dur)
        if a>=n: break
        tt=np.arange(b-a)/SR; f=notes[ni]
        tone=(np.sin(2*np.pi*f*tt)+0.32*np.sin(2*np.pi*f*2*tt)+0.10*np.sin(2*np.pi*f*3*tt))*np.exp(-tt*1.5)
        music[a:b]+=(0.075*tone).astype(np.float32)
    t+=bar; ci+=1
# Ducking: jahan awaaz hai wahan music dab jaye
venv=np.zeros(n,dtype=np.float32); venv[vstart:vend]=np.abs(voice[:vend-vstart])
win=int(0.25*SR); ker=np.ones(win,dtype=np.float32)/win
venv=np.convolve(venv,ker,mode="same")
duck=1.0-0.55*np.clip(venv*6,0,1)
music*=duck
fade=int(1.6*SR); music[:fade]*=np.linspace(0,1,fade); music[-fade:]*=np.linspace(1,0,fade)
mix=mix+music
# aakhir mein halka fade-out
fo=int(1.2*SR); mix[-fo:]*=np.linspace(1,0.15,fo)
peak=np.max(np.abs(mix)); mix*=0.89/peak
mix_wav=os.path.join(ASSETS,"song2_mix.wav"); write_wav(mix_wav,mix)
print("mix taiyaar",flush=True)

# --- Visual ---
def load_shot(name):
    im=Image.open(os.path.join(V5A,name)).convert("RGB")
    im=ImageEnhance.Color(im).enhance(1.05); im=ImageEnhance.Contrast(im).enhance(1.05)
    im=ImageEnhance.Brightness(im).enhance(0.88)
    return im.filter(ImageFilter.UnsharpMask(radius=2,percent=70,threshold=2))
IMGS=[load_shot(s) for s in SHOTS]
starts=[s+SHIFT for _,s,_ in LINES]
_yy=np.linspace(0,1,H)[:,None]
_alpha=np.clip((_yy-0.52)/0.48,0,1)**1.4*205
_top=np.clip((0.13-_yy)/0.13,0,1)*110
SHADE=Image.fromarray(np.repeat(np.maximum(_alpha,_top).astype(np.uint8),W,axis=1),"L")
BLACK=Image.new("RGB",(W,H),(6,5,10))
def ken(im,prog,idx):
    ratio=W/H; cw=int(im.height*ratio)
    if cw>im.width: cw=im.width
    ch=int(cw/ratio); zoom=1.0+0.055*prog; cw2,ch2=int(cw/zoom),int(ch/zoom)
    cx=0.5+(prog-0.5)*0.035*(1 if idx%2==0 else -1)
    x=int(clamp(cx)*(im.width-cw2)); y=int(0.42*(im.height-ch2))
    return im.crop((x,y,x+cw2,y+ch2)).resize((W,H),Image.LANCZOS)
def bg_at(t):
    idx=0
    for i,s in enumerate(starts):
        if t>=s-0.9: idx=i
    seg_start=(starts[idx]-0.9) if idx>0 else 0.0
    seg_end=(starts[idx+1]-0.9) if idx<len(starts)-1 else TOTAL
    prog=clamp((t-seg_start)/max(0.1,seg_end-seg_start))
    fr=ken(IMGS[idx],prog,idx)
    if idx>0 and t<starts[idx]+0.4:
        prev=ken(IMGS[idx-1],1.0,idx-1)
        fr=Image.blend(prev,fr,ease(clamp((t-(starts[idx]-0.9))/1.3)))
    return fr
def frame(t):
    fr=Image.composite(BLACK,bg_at(t),SHADE); d=ImageDraw.Draw(fr,"RGBA")
    # title sirf shuruaat mein
    if t<2.6:
        a=int(255*ease(clamp(t/0.6))*(1-ease(clamp((t-1.9)/0.7))))
        f=ImageFont.truetype(LAT_B,58); txt="Tenu Main Yaad Rakhta Hu"
        tw=d.textlength(txt,font=f)
        d.text(((W-tw)/2,300),txt,font=f,fill=(255,240,210,a),stroke_width=2,stroke_fill=(0,0,0,int(a*0.85)))
    for mi,(line,s0,e0) in enumerate(LINES):
        s,e=s0+SHIFT,e0+SHIFT
        hold=(starts[mi+1]-0.5) if mi<len(LINES)-1 else TOTAL-0.5
        if not (s-0.15<=t<=hold): continue
        fade=ease(clamp((t-(s-0.15))/0.4))*(1-ease(clamp((t-(hold-0.5))/0.5)))
        words=line.split(); size=68
        while size>40:
            f=ImageFont.truetype(LAT_B,size)
            if d.textlength(line,font=f)<=960: break
            size-=2
        widths=[d.textlength(w,font=f) for w in words]; gap=24
        wts=[max(2,len(w)) for w in words]; wtime=[]; acc=0.0
        for wt in wts:
            wtime.append((s+(e-s)*acc/sum(wts),s+(e-s)*(acc+wt)/sum(wts))); acc+=wt
        shown=[]
        for wi,(ws,we) in enumerate(wtime):
            a=clamp((t-ws)/max(0.15,we-ws))
            if a>0: shown.append((wi,a))
        if shown:
            tot=sum(widths[wi] for wi,_ in shown)+gap*(len(shown)-1)
            x=(W-tot)/2; y=1420
            for wi,a in shown:
                col=(255,214,110) if a<1 else (255,248,230)
                alpha=int(255*fade*(0.35+0.65*a))
                d.text((x,y),words[wi],font=f,fill=col+(alpha,),stroke_width=2,stroke_fill=(0,0,0,int(alpha*0.9)))
                x+=widths[wi]+gap
        break
    fb=ImageFont.truetype(LAT_B,42); tw=d.textlength("@snapbakchod",font=fb)
    d.text(((W-tw)/2,H-96),"@snapbakchod",font=fb,fill=(255,255,255,215),stroke_width=2,stroke_fill=(0,0,0,200))
    return fr
def render():
    out=os.path.join(BASE,"snapbakchod_tenu_yaad_dusri_awaaz.mp4")
    cmd=["ffmpeg","-y","-v","error","-f","rawvideo","-pix_fmt","rgb24","-s",f"{W}x{H}","-r",str(FPS),"-i","-","-i",mix_wav,
         "-map","0:v","-map","1:a","-c:v","libx264","-profile:v","high","-pix_fmt","yuv420p",
         "-vf","scale=in_range=pc:out_range=tv,format=yuv420p","-color_range","tv","-color_primaries","bt709",
         "-color_trc","bt709","-colorspace","bt709","-r",str(FPS),"-crf","17","-preset","medium",
         "-c:a","aac","-b:a","192k","-ar",str(SR),"-ac","2","-t",f"{TOTAL:.3f}","-movflags","+faststart",out]
    proc=subprocess.Popen(cmd,stdin=subprocess.PIPE); nfr=int(TOTAL*FPS)
    for fi in range(nfr):
        proc.stdin.write(frame(fi/FPS).tobytes())
        if fi%240==0: print(f"frame {fi}/{nfr}",flush=True)
    proc.stdin.close()
    if proc.wait()!=0: sys.exit("ffmpeg fail")
    print(f"OK {out} {os.path.getsize(out)/1048576:.2f} MB {TOTAL:.1f}s",flush=True)
if __name__=="__main__": render()
