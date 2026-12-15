#!/usr/bin/env python3
"""Dusri awaaz ko gaane jaisa polish karo: saaf awaaz aage, halki goonj,
piano+pad+bass instrument peeche duck hota hua. Asal autotune nahi —
sur zabardasti nahi badla, awaaz saaf/gehri ki hai."""
import os as _os_guard
from legacy_guard import require_legacy_optin as _require_legacy_optin
_require_legacy_optin(_os_guard.path.basename(__file__))
import os, subprocess
import numpy as np
SR=44100; TOTAL=35.2; N=int(TOTAL*SR)
BASE=os.path.expanduser("~/workspace/management_app/output/system_v9")
ASSETS=os.path.join(BASE,"assets"); os.makedirs(ASSETS,exist_ok=True)
SRC=os.path.expanduser("~/workspace/user/files/upload-8a92f3b5.ogg")
clean=os.path.join(ASSETS,"voice2_polished_dry.wav")
chain=("atrim=start=1.25,asetpts=PTS-STARTPTS,"
 "highpass=f=75,afftdn=nf=-30:tn=1,"
 "equalizer=f=220:t=q:w=1:g=-1.5,equalizer=f=900:t=q:w=1.2:g=1.2,"
 "equalizer=f=3200:t=q:w=1:g=2.8,equalizer=f=7500:t=q:w=1:g=1.2,"
 "deesser=i=0.35,"
 "acompressor=threshold=-19dB:ratio=2.6:attack=5:release=170:makeup=2")
subprocess.check_call(["ffmpeg","-y","-v","error","-i",SRC,"-af",chain,"-ar",str(SR),"-ac","1",clean])
def read(p):
 raw=subprocess.check_output(["ffmpeg","-v","error","-i",p,"-f","f32le","-ar",str(SR),"-ac","1","-"])
 return np.frombuffer(raw,dtype=np.float32).astype(np.float64)
voice=read(clean)
# halka gate: khamoshi mein sar-sar dabao (smooth)
win=int(0.08*SR); env=np.convolve(np.abs(voice),np.ones(win)/win,mode="same")
gate=np.clip((env-0.006)/0.025,0.12,1.0)
gate=np.convolve(gate,np.ones(int(0.05*SR))/(int(0.05*SR)),mode="same")
voice*=gate
vstart=int(1.0*SR); vend=min(N,vstart+len(voice)); vlen=vend-vstart
# stereo voice: centre dry + halki chaudi goonj
mix=np.zeros((N,2))
dry=voice[:vlen]*0.92
mix[vstart:vend,0]+=dry; mix[vstart:vend,1]+=dry
# convolution reverb (stereo IR, 1.9s, pre-delay)
rng=np.random.default_rng(7); ir_len=int(1.9*SR)
for ch in range(2):
 ir=rng.standard_normal(ir_len)*np.exp(-np.arange(ir_len)/(0.42*SR))
 # IR ko naram karo (lowpass jaisa smoothing) taaki sar-sar na aaye
 k=90; ir=np.convolve(ir,np.ones(k)/k,mode="same")
 ir/=np.max(np.abs(ir))
 size=1<<int(np.ceil(np.log2(vlen+ir_len)))
 wet=np.fft.irfft(np.fft.rfft(dry,size)*np.fft.rfft(ir,size),size)[:vlen+ir_len]
 wet/= (np.max(np.abs(wet))+1e-9)
 a=vstart+int(0.035*SR); b=min(N,a+len(wet))
 mix[a:b,ch]+=wet[:b-a]*0.20
# halka stereo doubling (12/19ms, bahut neeche) — gaane wali chaudaai
for ch,ms in [(0,12),(1,19)]:
 d=int(ms/1000*SR); a=vstart+d; b=min(N,a+vlen)
 mix[a:b,ch]+=dry[:b-a]*0.10
# --- Instrument: Fm-Db-Ab-Eb piano + strings pad + bass ---
chords=[(87.31,[174.61,207.65,261.63,349.23]),
        (69.30,[138.59,174.61,207.65,277.18]),
        (103.83,[207.65,261.63,311.13,415.30]),
        (77.78,[155.56,196.00,233.08,311.13])]
music=np.zeros((N,2)); bar=4.4; t=0.0; ci=0
while t<TOTAL:
 bass,notes=chords[ci%4]; a=int(t*SR); b=min(N,a+int(bar*SR))
 if a<N:
  tt=np.arange(b-a)/SR
  benv=np.minimum(1,tt/0.12)*np.exp(-tt*0.45)
  for ch in range(2):
   music[a:b,ch]+=0.11*np.sin(2*np.pi*bass*tt)*benv
   music[a:b,ch]+=0.035*np.sin(2*np.pi*bass*1.5*tt)*benv
  # strings pad: halki detune ke saath dono kaanon mein
  for f in notes[:3]:
   for ch,det in [(0,0.998),(1,1.002)]:
    music[a:b,ch]+=0.020*np.sin(2*np.pi*f*det*tt)*np.minimum(1,tt/0.9)*np.exp(-tt*0.30)
 seq=[0,1,2,3,2,1,2,3]
 for j,ni in enumerate(seq):
  st=t+0.12+j*0.55; a=int(st*SR); b=min(N,a+int(2.0*SR))
  if a>=N: break
  tt=np.arange(b-a)/SR; f=notes[ni]
  tone=(np.sin(2*np.pi*f*tt)+0.30*np.sin(2*np.pi*f*2*tt)+0.08*np.sin(2*np.pi*f*3*tt))*np.exp(-tt*1.45)
  pan=0.35+0.3*(j%2)  # halka idhar-udhar
  music[a:b,0]+=0.085*tone*(1-pan); music[a:b,1]+=0.085*tone*pan
 t+=bar; ci+=1
# ducking: awaaz aate hi instrument peeche
venv=np.zeros(N); venv[vstart:vend]=np.abs(dry)
win=int(0.28*SR); venv=np.convolve(venv,np.ones(win)/win,mode="same")
duck=1.0-0.62*np.clip(venv*7,0,1)
music*=duck[:,None]
fade=int(1.4*SR); music[:fade]*=np.linspace(0,1,fade)[:,None]; music[-fade:]*=np.linspace(1,0,fade)[:,None]
mix+=music
fo=int(1.1*SR); mix[-fo:]*=np.linspace(1,0.12,fo)[:,None]
# naram limiter + normalize
mix=np.tanh(mix*1.15)/np.tanh(1.15)
mix*=0.89/np.max(np.abs(mix))
out_wav=os.path.join(ASSETS,"song2_polished_mix.wav")
pr=subprocess.Popen(["ffmpeg","-y","-v","error","-f","f32le","-ar",str(SR),"-ac","2","-i","-","-c:a","pcm_s16le",out_wav],stdin=subprocess.PIPE)
pr.stdin.write(mix.astype(np.float32).tobytes()); pr.stdin.close(); pr.wait()
print("polished mix taiyaar",out_wav)
# video par nayi awaaz + halki send copy
src_v=os.path.join(BASE,"snapbakchod_tenu_yaad_dusri_awaaz.mp4")
for name,crf in [("snapbakchod_tenu_yaad_dusri_awaaz_polished.mp4","17"),
                 ("snapbakchod_tenu_yaad_dusri_awaaz_send.mp4","20")]:
 out=os.path.join(BASE,name)
 subprocess.check_call(["ffmpeg","-y","-v","error","-i",src_v,"-i",out_wav,
  "-map","0:v","-map","1:a","-c:v","libx264","-profile:v","high","-pix_fmt","yuv420p",
  "-color_range","tv","-color_primaries","bt709","-color_trc","bt709","-colorspace","bt709",
  "-crf",crf,"-preset","medium","-c:a","aac","-b:a","192k","-ar",str(SR),"-ac","2",
  "-t",str(TOTAL),"-movflags","+faststart",out])
 print(name,round(os.path.getsize(out)/1048576,2),"MB")
