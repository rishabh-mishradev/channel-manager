#!/usr/bin/env python3
"""Gaana-reel V8 — Rishabh ke asal lyrics.
- Lyrics EK hi line, shabd-dar-shabd, sahi shabd (jaise diye), overlap nahi.
- Visual asal Indian stock photo (Pexels), personal photo bilkul nahi.
- Awaaz natural Hindi (Madhur), dil se boli hui, dheemi lay.
- Music halka saaf piano-pad, sar-sar bilkul nahi.
Output: output/system_v8/
"""
import os as _os_guard
from legacy_guard import require_legacy_optin as _require_legacy_optin
_require_legacy_optin(_os_guard.path.basename(__file__))
import os, subprocess, sys, math
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageEnhance, ImageFilter

W,H,FPS,SR=1080,1920,24,44100
BASE=os.path.expanduser("~/workspace/management_app/output/system_v8")
ASSETS=os.path.join(BASE,"assets")
V5A=os.path.expanduser("~/workspace/management_app/output/system_v5/assets")
TUNNEL=os.path.expanduser("~/workspace/management_app/pipeline/edge_tts_tunnel.py")
PY="/tmp/ttsvenv/bin/python"
LAT_B="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
os.makedirs(ASSETS,exist_ok=True); os.makedirs(os.path.join(BASE,"frames"),exist_ok=True)
def clamp(v,a=0.,b=1.): return max(a,min(b,v))
def ease(t): t=clamp(t); return t*t*(3-2*t)

LINES=[
 ("Tenu main yaad rakhta hu","तेनू मैं याद रखता हूँ।",0.55),
 ("Apni hi baho main","अपनी ही बाहों में।",1.1),
 ("Har par yahi lagta hame","हर पर यही लगता हमें।",0.55),
 ("Kabhi nahi juda honge","कभी नहीं जुदा होंगे।",0.8),
 ("Par ye nahi pata tha hame","पर ये नहीं पता था हमें।",0.55),
 ("Alag hone kismat main hai","अलग होने किस्मत में है।",1.1),
 ("Tenu main yaad rakhta hu","तेनू मैं याद रखता हूँ।",0.55),
 ("Apne hi baho main","अपने ही बाहों में।",0.0),
]
SHOT_IDS=[17657652,35228242,15698617,11254167,5759522,14311014,32212931,8565495]
VOICE="hi-IN-MadhurNeural"; RATE,PITCH="-12%","-2Hz"
CHAIN="aresample=44100,highpass=f=65,acompressor=threshold=-20dB:ratio=1.8:attack=8:release=180"

def synth(text,out):
    if os.path.exists(out) and os.path.getsize(out)>2000: return
    import time
    for a in range(5):
        try:
            subprocess.check_call([PY,TUNNEL,text,VOICE,out,RATE,PITCH],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            if os.path.getsize(out)>2000: return
        except Exception: pass
        time.sleep(2+a*2)
    raise RuntimeError("TTS fail "+text)
def read_wav(p):
    raw=subprocess.check_output(["ffmpeg","-v","error","-i",p,"-f","f32le","-ar",str(SR),"-ac","1","-"])
    return np.frombuffer(raw,dtype=np.float32).copy()
def write_wav(p,x):
    pr=subprocess.Popen(["ffmpeg","-y","-v","error","-f","f32le","-ar",str(SR),"-ac","1","-i","-","-c:a","pcm_s16le",p],stdin=subprocess.PIPE)
    pr.stdin.write(np.clip(x,-1,1).astype(np.float32).tobytes()); pr.stdin.close(); pr.wait()

phrases=[]; parts=[]; tcur=1.0
for i,(disp,speak,pause) in enumerate(LINES):
    mp3=os.path.join(ASSETS,f"lyr{i}.mp3"); wav=os.path.join(ASSETS,f"lyr{i}.wav")
    synth(speak,mp3)
    subprocess.check_call(["ffmpeg","-y","-v","error","-i",mp3,"-af",CHAIN,"-ar",str(SR),"-ac","1",wav])
    x=read_wav(wav); idx=np.where(np.abs(x)>0.012)[0]
    if len(idx): x=x[max(0,idx[0]-900):idx[-1]+1600]
    f=int(0.02*SR); x[:f]*=np.linspace(0,1,f); x[-f:]*=np.linspace(1,0,f)
    d=len(x)/SR; phrases.append(dict(words=disp.split(),start=tcur,dur=d)); parts.append((tcur,x))
    print(f"line{i} @{tcur:.2f} +{d:.2f} {disp}",flush=True); tcur+=d+pause
TOTAL=tcur+2.2; print(f"total {TOTAL:.1f}s",flush=True)
n=int(TOTAL*SR); mix=np.zeros(n,dtype=np.float32)
for s,x in parts:
    a=int(s*SR); b=min(n,a+len(x)); mix[a:b]+=x[:b-a]
# halka saaf piano-pad: Am F C G, pure tone, koi noise/sar-sar nahi
chords=[[220.0,261.63,329.63],[174.61,220.0,261.63],[261.63,329.63,392.0],[196.0,246.94,293.66]]
music=np.zeros(n,dtype=np.float32); bar=3.2
t=0.0; ci=0
while t<TOTAL:
    for j,freq in enumerate(chords[ci%4]):
        st=t+j*0.45; a=int(st*SR); dur=int(2.6*SR); b=min(n,a+dur)
        if a>=n: break
        tt=np.arange(b-a)/SR
        tone=(np.sin(2*np.pi*freq*tt)+0.35*np.sin(2*np.pi*freq*2*tt)+0.12*np.sin(2*np.pi*freq*3*tt))*np.exp(-tt*1.15)
        music[a:b]+= (0.055*tone).astype(np.float32)
    t+=bar; ci+=1
fade=int(1.5*SR); music[:fade]*=np.linspace(0,1,fade); music[-fade:]*=np.linspace(1,0,fade)
mix=mix*0.92+music
peak=np.max(np.abs(mix)); mix*=0.88/peak
mix_wav=os.path.join(ASSETS,"lyrics_mix.wav"); write_wav(mix_wav,mix)

def load_shot(pid):
    im=Image.open(os.path.join(V5A,f"pexels_{pid}.jpg")).convert("RGB")
    im=ImageEnhance.Color(im).enhance(1.06); im=ImageEnhance.Contrast(im).enhance(1.04)
    im=ImageEnhance.Brightness(im).enhance(0.86)
    return im.filter(ImageFilter.UnsharpMask(radius=2,percent=70,threshold=2))
SHOTS=[load_shot(i) for i in SHOT_IDS]
starts=[p["start"] for p in phrases]
_yy=np.linspace(0,1,H)[:,None]
_alpha=np.clip((_yy-0.55)/0.45,0,1)**1.4*200
_top=np.clip((0.14-_yy)/0.14,0,1)*100
SHADE=Image.fromarray(np.repeat(np.maximum(_alpha,_top).astype(np.uint8),W,axis=1),"L")
BLACK=Image.new("RGB",(W,H),(6,5,10))
def ken(im,prog,idx):
    ratio=W/H; cw=int(im.height*ratio)
    if cw>im.width: cw=im.width
    ch=int(cw/ratio); zoom=1.0+0.05*prog; cw2,ch2=int(cw/zoom),int(ch/zoom)
    cx=0.5+(prog-0.5)*0.03*(1 if idx%2==0 else -1)
    x=int(clamp(cx)*(im.width-cw2)); y=int(0.45*(im.height-ch2))
    return im.crop((x,y,x+cw2,y+ch2)).resize((W,H),Image.LANCZOS)
def bg_at(t):
    idx=0
    for i,s in enumerate(starts):
        if t>=s-1.0: idx=i
    seg_start=(starts[idx]-1.0) if idx>0 else 0.0
    seg_end=(starts[idx+1]-1.0) if idx<len(starts)-1 else TOTAL
    prog=clamp((t-seg_start)/max(0.1,seg_end-seg_start))
    fr=ken(SHOTS[idx],prog,idx)
    if idx>0 and t<starts[idx]+0.3:
        prev=ken(SHOTS[idx-1],1.0,idx-1)
        fr=Image.blend(prev,fr,ease(clamp((t-(starts[idx]-1.0))/1.3)))
    return fr
def frame(t):
    fr=Image.composite(BLACK,bg_at(t),SHADE); d=ImageDraw.Draw(fr,"RGBA")
    for mi,p in enumerate(phrases):
        s=p["start"]; hold=(starts[mi+1]-0.6) if mi<len(phrases)-1 else TOTAL-0.4
        if not (s-0.15<=t<=hold): continue
        fade=ease(clamp((t-(s-0.15))/0.4))*(1-ease(clamp((t-(hold-0.5))/0.5)))
        words=p["words"]; line=" ".join(words); size=66
        while size>40:
            f=ImageFont.truetype(LAT_B,size)
            if d.textlength(line,font=f)<=960: break
            size-=2
        widths=[d.textlength(w,font=f) for w in words]; gap=24
        wts=[max(2,len(w)) for w in words]; wtime=[]; acc=0.0
        for wt in wts:
            wtime.append((s+p["dur"]*acc/sum(wts),s+p["dur"]*(acc+wt)/sum(wts))); acc+=wt
        shown=[]
        for wi,(ws,we) in enumerate(wtime):
            a=clamp((t-ws)/max(0.15,we-ws))
            if a>0: shown.append((wi,a))
        if shown:
            tot=sum(widths[wi] for wi,_ in shown)+gap*(len(shown)-1)
            x=(W-tot)/2; y=1400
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
    out=os.path.join(BASE,"snapbakchod_lyrics_reel.mp4")
    cmd=["ffmpeg","-y","-v","error","-f","rawvideo","-pix_fmt","rgb24","-s",f"{W}x{H}","-r",str(FPS),"-i","-","-i",mix_wav,
         "-map","0:v","-map","1:a","-c:v","libx264","-profile:v","high","-pix_fmt","yuv420p",
         "-vf","scale=in_range=pc:out_range=tv,format=yuv420p","-color_range","tv","-color_primaries","bt709",
         "-color_trc","bt709","-colorspace","bt709","-r",str(FPS),"-crf","17","-preset","medium",
         "-c:a","aac","-b:a","192k","-ar",str(SR),"-ac","2","-t",f"{TOTAL:.3f}","-movflags","+faststart",out]
    proc=subprocess.Popen(cmd,stdin=subprocess.PIPE); n=int(TOTAL*FPS)
    for fi in range(n):
        proc.stdin.write(frame(fi/FPS).tobytes())
        if fi%240==0: print(f"frame {fi}/{n}",flush=True)
    proc.stdin.close()
    if proc.wait()!=0: sys.exit("ffmpeg fail")
    print(f"OK {out} {os.path.getsize(out)/1048576:.2f} MB {TOTAL:.1f}s",flush=True)
if __name__=="__main__": render()
