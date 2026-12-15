#!/usr/bin/env python3
"""
System V4 sudhaar (Rishabh feedback 13 Dec):
1) Shayari V4: background sar-sar BILKUL band — koi music/drone/bansuri/echo nahi,
   sirf saaf awaaz. Caption ki jagah sahi: poori line upar, uske NEECHE
   sunehri lakeer, uske neeche shabd-dar-shabd caption. Lakeer kabhi
   dusri pankti par nahi chadhti (naapi hui unchai).
2) Tirchi V2: asal wajah blur ki — AI shot sirf 576x1024 the, upar se zoom-crop
   aur tez shade/light-leak. Ab: 2x Lanczos + unsharp/detail enhance, zoom
   lagbhag band (sirf halka pan), light-leak bahut halka, shade halka,
   encode CRF 15. Source ki seema imaandari se report mein.
Output: ~/workspace/management_app/output/system_v4/
"""
import os as _os_guard
from legacy_guard import require_legacy_optin as _require_legacy_optin
_require_legacy_optin(_os_guard.path.basename(__file__))
import math, os, random, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance, ImageOps

W, H = 1080, 1920
OUT = os.path.expanduser("~/workspace/management_app/output/system_v4")
V3A = os.path.expanduser("~/workspace/management_app/output/system_v3/assets")
SERIF_B = "/usr/share/fonts/truetype/noto/NotoSerifDevanagari-Bold.ttf"
SERIF_M = "/usr/share/fonts/truetype/noto/NotoSerifDevanagari-Medium.ttf"
DEV_B = "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf"
DEV_XB = "/usr/share/fonts/truetype/noto/NotoSansDevanagari-ExtraBold.ttf"
LAT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
SR = 44100

def clamp(v,a=0.0,b=1.0): return max(a,min(b,v))
def ease(t): t=clamp(t); return t*t*(3-2*t)
def font(p,s): return ImageFont.truetype(p,s)
def duration(p):
    return float(subprocess.check_output(["ffprobe","-v","error","-show_entries",
        "format=duration","-of","csv=p=0",p]))

def encode(out,total,fps,audio_inputs,fc,frame_fn,crf="16"):
    cmd=(["ffmpeg","-y","-v","error","-f","rawvideo","-pix_fmt","rgb24",
          "-s",f"{W}x{H}","-r",str(fps),"-i","-"]+audio_inputs+
         ["-filter_complex",fc,"-map","0:v","-map","[aout]",
          "-c:v","libx264","-profile:v","high","-pix_fmt","yuv420p",
          "-vf","scale=in_range=pc:out_range=tv,format=yuv420p",
          "-color_range","tv","-color_primaries","bt709","-color_trc","bt709",
          "-colorspace","bt709","-r",str(fps),"-crf",crf,"-preset","medium",
          "-c:a","aac","-b:a","192k","-ar",str(SR),"-ac","2",
          "-t",f"{total:.3f}","-movflags","+faststart",out])
    proc=subprocess.Popen(cmd,stdin=subprocess.PIPE)
    n=int(total*fps)
    for fi in range(n):
        proc.stdin.write(frame_fn(fi/fps).tobytes())
        if fi%240==0: print(f"  frame {fi}/{n}",flush=True)
    proc.stdin.close()
    if proc.wait()!=0: sys.exit("ffmpeg fail "+out)
    print(f"OK {out} {os.path.getsize(out)/1048576:.2f} MB ~{total:.1f}s")

def wrap_words(d,words,f,maxw,gap=28):
    # gap jod kar naapo, warna lambi line kinare se bahar jaati hai
    lines,line=[],[]
    for wi,wd in enumerate(words):
        trial=line+[(wi,wd)]
        width=sum(d.textlength(w,font=f) for _,w in trial)+gap*(len(trial)-1)
        if width>maxw and line:
            lines.append(line); line=[]
        line.append((wi,wd))
    if line: lines.append(line)
    return lines

def draw_word_lines(d,lines,f,y,alphas,base=(255,244,214),hi=(255,209,64),lh=None,gap=28):
    lh=lh or int(f.size*1.45)
    for ln in lines:
        widths=[d.textlength(w,font=f) for _,w in ln]
        tot=sum(widths)+gap*(len(ln)-1); x=(W-tot)/2
        for (wi,wd),ww in zip(ln,widths):
            a=alphas[wi]
            col=hi if a>=0.98 else base
            alpha=int(255*(0.16+0.84*a))
            d.text((x,y),wd,font=f,fill=col+(alpha,),stroke_width=2,
                   stroke_fill=(0,0,10,int(alpha*0.85)))
            x+=ww+gap
        y+=lh
    return y

# ================= SHAYARI V4 =================
def shayari():
    print("== SHAYARI V4: sar-sar band, shabd line ke neeche ==")
    misre=[
        "रात भर जागकर सपनों को सींचा है मैंने,",
        "थककर भी हार का नाम नहीं लिया मैंने।",
        "माँ की दुआएँ साथ हैं हर कदम मेरे,",
        "तभी तो गिरकर भी खुद को संभाला है मैंने।",
    ]
    # Awaaz: V3 ke asal Edge clips, par echo/music ke bina, sirf saaf safai.
    # Sar-sar ka kaaran pichli bansuri-synth ki breath-noise + drone + echo tha.
    os.makedirs(os.path.join(OUT,"assets"),exist_ok=True)
    clips,starts,durs=[],[],[]
    tcur=1.4
    for i in range(4):
        raw=os.path.join(V3A,f"shayari3_edge{i}.mp3")
        dst=os.path.join(OUT,"assets",f"shayari4_v{i}.wav")
        # highpass + halka denoise + loudness barabar; koi echo nahi, koi music nahi
        chain=("aresample=44100,highpass=f=75,afftdn=nf=-28,"
               "acompressor=threshold=-18dB:ratio=2.2:attack=5:release=140,"
               "loudnorm=I=-16:TP=-1.5:LRA=9")
        subprocess.check_call(["ffmpeg","-y","-v","error","-i",raw,"-af",chain,
                               "-ar","44100","-ac","1",dst])
        d=duration(dst); clips.append(dst); starts.append(tcur); durs.append(d)
        print(f"  [{i}] {tcur:.2f}s +{d:.2f}s {misre[i]}")
        tcur+=d+1.05
    voice_end=starts[-1]+durs[-1]
    total=voice_end+2.4
    # audio mix: SIRF awaaz, background mein kuch nahi
    inputs,fc,labels=[],[],[]
    for idx,(c,s) in enumerate(zip(clips,starts),start=1):
        inputs+=["-i",c]
        fc.append(f"[{idx}:a]aresample={SR},adelay={int(s*1000)}|{int(s*1000)}[v{idx}]")
        labels.append(f"[v{idx}]")
    fc.append("".join(labels)+f"amix=inputs={len(labels)}:duration=longest:"
              f"dropout_transition=0:normalize=0,atrim=0:{total:.3f},"
              "alimiter=limit=0.95[aout]")
    # saaf background: gehri gradient + halki garam roshni + patli sunehri kinari
    yy=np.linspace(0,1,H)[:,None]
    top=np.array([15,13,29]); mid=np.array([36,25,43]); bot=np.array([22,15,19])
    grad=np.where(yy<0.55, top+(mid-top)*(yy/0.55), mid+(bot-mid)*((yy-0.55)/0.45))
    scene=Image.fromarray(np.repeat(grad[:,None,:],W,axis=1).astype(np.uint8),"RGB")
    glow=Image.new("L",(W,H),0); gd=ImageDraw.Draw(glow)
    gd.ellipse([W*0.18,H*0.64,W*0.82,H*1.08],fill=58)
    glow=glow.filter(ImageFilter.GaussianBlur(170))
    scene=Image.composite(Image.new("RGB",(W,H),(116,72,32)),scene,glow)
    bd=ImageDraw.Draw(scene)
    bd.rounded_rectangle([46,46,W-46,H-46],28,outline=(198,158,92),width=3)

    def frame(t):
        fr=scene.copy(); d=ImageDraw.Draw(fr,"RGBA")
        ft=font(SERIF_M,46); txt="— थका हूँ, पर रुका नहीं —"
        d.text(((W-d.textlength(txt,font=ft))/2,150),txt,font=ft,fill=(255,226,160,215))
        cur=-1
        for i,s in enumerate(starts):
            if t>=s-0.35: cur=i
        # purane misre upar halke, ek-ek pankti, naapi jagah par
        y_prev=430
        for i in range(max(0,cur)):
            f=font(SERIF_M,47)
            d.text(((W-d.textlength(misre[i],font=f))/2,y_prev),misre[i],font=f,
                   fill=(235,228,210,125))
            y_prev+=84
        if cur>=0:
            s=starts[cur]; m=misre[cur]; words=m.split()
            weights=[max(2,len(w.strip(",।"))) for w in words]
            elapsed=clamp((t-s)/durs[cur])*sum(weights)
            alphas=[]; acc=0
            for wt in weights:
                alphas.append(clamp((elapsed-acc)/wt)); acc+=wt
            fade=ease(clamp((t-(s-0.35))/0.7))
            # 1) POORI LINE upar — saaf, sthir, badi serif
            f_line=font(SERIF_B,70)
            lines=wrap_words(d,words,f_line,930)
            lh_line=104
            y_line=760
            y_after=draw_word_lines(d,lines,f_line,y_line,
                                    [0.9*fade]*len(words),lh=lh_line)
            # 2) sunehri lakeer line ke NEECHE (naapi hui, kabhi shabdon par nahi)
            y_rule=y_after+26
            lw=max(16.0,460*clamp((t-s)/durs[cur]))
            d.rounded_rectangle([(W-lw)/2,y_rule,(W+lw)/2,y_rule+6],3,
                                fill=(255,196,64,int(210*fade)))
            # 3) SHABD-DAR-SHABD caption lakeer ke NEECHE
            f_cap=font(DEV_B,54)
            cap_lines=wrap_words(d,words,f_cap,900,gap=24)
            # halka dabba taaki caption saaf padhe
            cap_h=len(cap_lines)*82+36
            d.rounded_rectangle([70,y_rule+34,W-70,y_rule+34+cap_h],34,
                                fill=(6,6,18,int(120*fade)))
            draw_word_lines(d,cap_lines,f_cap,y_rule+52,
                            [a*fade for a in alphas],lh=82,gap=24)
        if t>=voice_end+0.25:
            a=ease(clamp((t-voice_end-0.25)/0.8))
            f=font(SERIF_B,62); txt="माँ की दुआएँ साथ हैं..."
            d.text(((W-d.textlength(txt,font=f))/2,1560),txt,font=f,
                   fill=(255,226,160,int(255*a)),stroke_width=2,
                   stroke_fill=(0,0,10,int(200*a)))
        fb=font(LAT_B,44); txt="@snapbakchod"
        tw=d.textlength(txt,font=fb)
        d.rounded_rectangle([(W-tw)/2-30,H-166,(W+tw)/2+30,H-88],39,fill=(0,0,0,130))
        d.text(((W-tw)/2,H-151),txt,font=fb,fill=(255,255,255,240))
        return fr
    encode(os.path.join(OUT,"snapbakchod_shayari_v4.mp4"),total,30,inputs,";".join(fc),frame)

# ================= TIRCHI V2 (sharp) =================
LINES=[
    (0.4,7.2,"हम तो पुराने हैं, दिल के दीवाने हैं, अब भी… अब भी"),
    (9.2,16.9,"मैं दिल में जब भी मिले, नज़रें तो अब भी मिले, तिरछी… तिरछी"),
    (19.3,24.0,"बातों में कुछ भी नहीं, फिर भी बहुत कुछ कहे"),
    (24.0,29.2,"चुपके से दिल ये मेरा, तुझको ही देखता रहे"),
]

def enhance_shot(n):
    im=Image.open(os.path.join(V3A,f"shot{n}.jpg")).convert("RGB")
    im=im.crop((0,0,im.width,int(im.height*0.96)))      # watermark hissa bahar
    im=im.resize((im.width*2,im.height*2),Image.LANCZOS) # 1152x1904
    im=ImageOps.autocontrast(im,cutoff=0.4)
    im=ImageEnhance.Color(im).enhance(1.09)
    im=ImageEnhance.Contrast(im).enhance(1.06)
    im=im.filter(ImageFilter.UnsharpMask(radius=2.0,percent=155,threshold=3))
    im=im.filter(ImageFilter.UnsharpMask(radius=0.9,percent=70,threshold=4))
    return im

def tirchi():
    print("== TIRCHI V2 sharp ==")
    TOTAL=30.0; FPS=24
    shots=[enhance_shot(i) for i in range(1,9)]
    for i,s in enumerate(shots,1): print(f"  shot{i} enhanced {s.size}")
    shot_dur=TOTAL/8
    # halka shade sirf neeche lyrics ke peeche (pehle se aadha)
    yy=np.linspace(0,1,H)[:,None]
    alpha=np.clip((yy-0.66)/0.34,0,1)**1.7*150
    top=np.clip((0.13-yy)/0.13,0,1)*80
    shade=Image.fromarray(np.repeat(np.maximum(alpha,top).astype(np.uint8),W,axis=1),"L")
    black=Image.new("RGB",(W,H),(5,4,12))
    # light leak bahut halka
    leak=Image.new("RGB",(W,H),(0,0,0)); ld=ImageDraw.Draw(leak)
    ld.ellipse([-W*0.4,-H*0.25,W*0.75,H*0.45],fill=(255,140,40))
    leak=leak.filter(ImageFilter.GaussianBlur(200))
    rng=random.Random(5)
    parts=[(rng.random(),rng.random(),rng.uniform(1.6,3.6),rng.uniform(0.01,0.03),
            rng.uniform(0,6.28)) for _ in range(42)]

    def shot_frame(idx,prog):
        im=shots[idx]
        # zoom lagbhag band: sirf 1.5% halka, pan bhi halka — blur nahi badhega
        cw,ch=1080,1920
        maxx,maxy=im.width-cw,im.height-ch
        dirs=[(0.5,0.45),(0.5,0.35),(0.5,0.5),(0.5,0.45),
              (0.5,0.45),(0.5,0.4),(0.5,0.5),(0.5,0.45)]
        cx,cy=dirs[idx]
        x=int(clamp(cx+(prog-0.5)*0.10)*maxx)
        y=int(clamp(cy+(prog-0.5)*0.08)*maxy)
        return im.crop((x,y,x+cw,y+ch))

    def frame(t):
        idx=min(7,int(t/shot_dur)); local=t-idx*shot_dur; prog=clamp(local/shot_dur)
        fr=shot_frame(idx,prog)
        if idx>0 and local<0.4:
            prev=shot_frame(idx-1,1.0)
            fr=Image.blend(prev,fr,ease(local/0.4))
            fr=Image.blend(fr,Image.blend(fr,leak,0.5),(1-local/0.4)*0.14)
        fr=Image.composite(black,fr,shade)
        d=ImageDraw.Draw(fr,"RGBA")
        for px,py,r,sp,ph in parts:
            yyy=(py-t*sp)%1.0
            a=int(80*(0.4+0.6*abs(math.sin(t*0.8+ph))))
            d.ellipse([px*W-r,yyy*H-r,px*W+r,yyy*H+r],fill=(255,214,150,a))
        if t<3.4:
            a=ease(clamp(t/0.5))*(1-ease(clamp((t-2.9)/0.5)))
            f=font(SERIF_B,104); txt="तिरछी तिरछी"
            d.text(((W-d.textlength(txt,font=f))/2,200),txt,font=f,
                   fill=(255,226,160,int(255*a)),stroke_width=3,
                   stroke_fill=(20,8,0,int(255*a)))
            f2=font(LAT_B,52); txt2="SnapBakchod"
            d.text(((W-d.textlength(txt2,font=f2))/2,350),txt2,font=f2,
                   fill=(255,255,255,int(230*a)),stroke_width=2,
                   stroke_fill=(0,0,0,int(230*a)))
        for (s0,s1,line) in LINES:
            if s0-0.2<=t<=s1+0.9:
                fade=ease(clamp((t-(s0-0.2))/0.5))*(1-ease(clamp((t-s1-0.3)/0.6)))
                words=line.split()
                weights=[max(2,len(w.strip(",।…"))) for w in words]
                elapsed=clamp((t-s0)/(s1-s0))*sum(weights)
                alphas=[]; acc=0
                for wt in weights:
                    alphas.append(clamp((elapsed-acc)/wt)); acc+=wt
                f=font(DEV_XB,66)
                lines=wrap_words(d,words,f,900,gap=30)
                y=1560-104*len(lines)/2
                draw_word_lines(d,lines,f,y,[a*fade for a in alphas],
                                base=(255,255,255),lh=104,gap=30)
        fb=font(LAT_B,40); txt="@snapbakchod"
        d.text(((W-d.textlength(txt,font=fb))/2,H-92),txt,font=fb,
               fill=(255,255,255,220),stroke_width=2,stroke_fill=(0,0,0,200))
        return fr
    audio=os.path.join(V3A,"tirchi_tirchi.mp3")
    inputs=["-ss","0","-t",str(TOTAL),"-i",audio]
    fc=f"[1:a]aresample=44100,afade=t=out:st={TOTAL-1.2}:d=1.2,alimiter=limit=0.95[aout]"
    encode(os.path.join(OUT,"tirchi_tirchi_anime_reel_v2.mp4"),TOTAL,FPS,inputs,fc,frame,crf="15")

if __name__=="__main__":
    os.makedirs(OUT,exist_ok=True)
    which=sys.argv[1] if len(sys.argv)>1 else "both"
    if which in ("shayari","both"): shayari()
    if which in ("tirchi","both"): tirchi()
