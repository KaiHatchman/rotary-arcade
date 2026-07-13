#!/usr/bin/env python3
"""
Build a soundtrack timed to render_video.py's dialing animation:
 - arcade bass pulse + intro coin jingle
 - a rising 'whir' as the dial rotates to the finger-stop
 - authentic rotary pulse-clicks on the spring-back (N clicks = the digit)
 - a 'connected' chime on the outro
Writes a WAV, then muxes it into rotary-rush.mp4.
"""
import numpy as np, subprocess, os

SR = 44100
FPS = 30
HERE = os.path.dirname(os.path.abspath(__file__))
MP4 = os.path.join(HERE, "rotary-rush.mp4")
WAV = os.path.join(HERE, "rotary-rush.wav")
OUT = os.path.join(HERE, "rotary-rush-sound.mp4")

# ---- timeline (MUST match render_video.py) --------------------------------
NUMBER = "8675309"
INTRO_F, ROT_F, HOLD_F, BACK_F, GAP_F, OUTRO_F = 46, 12, 5, 10, 6, 90
TOTAL_F = INTRO_F + len(NUMBER)*(ROT_F+HOLD_F+BACK_F+GAP_F) + OUTRO_F
DUR = TOTAL_F / FPS
N = int(DUR * SR) + SR//2
buf = np.zeros(N, dtype=np.float32)

def idx(t):
    return int(t * SR)

def add(sig, t, gain=1.0):
    i = idx(t)
    j = min(N, i + len(sig))
    buf[i:j] += sig[:j-i].astype(np.float32) * gain

def env(n, a=0.005, d=0.05, s=0.0, r=0.05, sus=0.7):
    """simple ADSR-ish envelope over n samples."""
    e = np.ones(n)
    ai, di, ri = int(a*SR), int(d*SR), int(r*SR)
    ai, di, ri = min(ai,n), min(di,n), min(ri,n)
    if ai: e[:ai] = np.linspace(0,1,ai)
    if di: e[ai:ai+di] = np.linspace(1,sus,di)
    e[ai+di:n-ri] = sus
    if ri: e[n-ri:] = np.linspace(e[n-ri-1] if n-ri>0 else sus, 0, ri)
    return e

def tone(freq, dur, wave="sine", detune=0.0):
    n = int(dur*SR)
    t = np.arange(n)/SR
    f = freq*(1+detune*np.sin(2*np.pi*5*t))
    ph = 2*np.pi*np.cumsum(f)/SR
    if wave=="sine":  x = np.sin(ph)
    elif wave=="square": x = np.sign(np.sin(ph))
    elif wave=="saw":  x = 2*((ph/(2*np.pi))%1)-1
    elif wave=="tri":  x = 2*np.abs(2*((ph/(2*np.pi))%1)-1)-1
    else: x = np.sin(ph)
    return x

def sweep(f0, f1, dur, wave="saw"):
    n=int(dur*SR); t=np.arange(n)/SR
    f=np.linspace(f0,f1,n); ph=2*np.pi*np.cumsum(f)/SR
    x = 2*((ph/(2*np.pi))%1)-1 if wave=="saw" else np.sin(ph)
    return x

def blip(freq, dur=0.09, wave="square", gain=0.25, sus=0.6):
    x = tone(freq, dur, wave)
    return x*env(len(x), a=0.004, d=0.03, r=0.03, sus=sus)*gain

def click(gain=0.4):
    n=int(0.02*SR); t=np.arange(n)/SR
    # decaying high sine + a touch of noise = mechanical rotary click
    x = np.sin(2*np.pi*1800*t)*np.exp(-t*180)
    x += 0.4*np.random.randn(n)*np.exp(-t*260)
    return x*gain

def chime(freq, dur=0.5, gain=0.3):
    x = tone(freq,dur,"tri")*0.7 + tone(freq*2,dur,"sine")*0.3
    return x*env(len(x), a=0.005, d=0.1, r=0.35, sus=0.5)*gain

# ---- background: arcade bass pulse + shimmer pad --------------------------
BPM = 132
beat = 60/BPM
notes = [55.0, 55.0, 82.41, 65.41]  # A1 A1 E2 C2 loop
t = 0.0; k=0
while t < DUR:
    add(blip(notes[k%len(notes)], dur=beat*0.5, wave="square", gain=0.12, sus=0.5), t)
    # off-beat hat
    add(click(0.08), t+beat*0.5)
    t += beat; k+=1
# soft pad chord underneath
for f in (110.0, 164.81, 220.0):
    pad = tone(f, DUR, "saw", detune=0.002)
    pad *= 0.03
    add(pad, 0.0)

# ---- intro coin jingle ----------------------------------------------------
add(blip(988, 0.08, "square", 0.3), 0.15)
add(blip(1319, 0.14, "square", 0.3), 0.24)
for i,f in enumerate([523,659,784,1047]):
    add(blip(f, 0.12, "square", 0.22), 0.55 + i*0.11)

# ---- walk the dialing timeline -------------------------------------------
f = INTRO_F
for ch in NUMBER:
    d = int(ch)
    pulses = 10 if d == 0 else d
    t_rot   = f / FPS
    t_hold  = (f+ROT_F) / FPS
    t_back  = (f+ROT_F+HOLD_F) / FPS
    back_dur = BACK_F / FPS
    # whir up while rotating to the stop
    w = sweep(220, 660, ROT_F/FPS, "saw")
    w *= env(len(w), a=0.02, d=0.05, r=0.06, sus=0.8) * 0.10
    add(w, t_rot)
    # a soft 'seat' thunk when it reaches the stop
    add(blip(160, 0.06, "tri", 0.18), t_hold)
    # spring-back rotary pulse clicks: N evenly across the back phase
    for p in range(pulses):
        tp = t_back + back_dur * (p+0.5)/pulses
        add(click(0.45), tp)
    f += ROT_F+HOLD_F+BACK_F+GAP_F

# ---- connected chime on outro --------------------------------------------
t_out = (INTRO_F + len(NUMBER)*(ROT_F+HOLD_F+BACK_F+GAP_F)) / FPS
for i,fq in enumerate([523.25, 659.25, 783.99, 1046.5]):
    add(chime(fq, 0.6, 0.32), t_out + i*0.12)
add(chime(1046.5, 1.2, 0.25), t_out + 0.6)
# little sparkle arps
for i in range(6):
    add(blip([1047,1319,1568,1319,1047,784][i], 0.09, "square", 0.14), t_out+0.9+i*0.08)

# ---- normalize + soft clip ------------------------------------------------
buf = np.tanh(buf * 1.2)
peak = np.max(np.abs(buf)) or 1.0
buf = (buf/peak) * 0.92
pcm = (buf * 32767).astype(np.int16)

# write WAV
import wave
with wave.open(WAV, "w") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes(pcm.tobytes())

# ---- mux into the video ---------------------------------------------------
subprocess.run([
    "ffmpeg","-y","-i",MP4,"-i",WAV,
    "-c:v","copy","-c:a","aac","-b:a","192k","-shortest", OUT
], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
print("wrote", OUT, f"({DUR:.1f}s audio)")
