"""Composes the guitar pieces and sound effects for Our-Story. Everything is synthesised here, nothing is sampled.
Usage: python make_audio.py <folder for wav files>"""
import sys, wave, numpy as np
SR=44100; OUT=sys.argv[1]; rng=np.random.default_rng(23)
hz=lambda m:440*2**((m-69)/12)
def conv(x,h):
    n=len(x)+len(h)-1; k=1<<(n-1).bit_length(); return np.fft.irfft(np.fft.rfft(x,k)*np.fft.rfft(h,k),k)[:n]
def band(x,lo,hi,soft=.35):
    "smooth band filter in the frequency domain"
    f=np.fft.rfftfreq(len(x),1/SR)+1e-6; g=1/(1+(lo/f)**(2/soft))/(1+(f/hi)**(2/soft)); return np.fft.irfft(np.fft.rfft(x)*g,len(x))
def env(n,a,r):
    e=np.ones(n);a=max(1,int(a*SR));r=max(1,int(r*SR));e[:a]=.5-.5*np.cos(np.linspace(0,np.pi,a))[:n];e[-r:]*=(.5+.5*np.cos(np.linspace(0,np.pi,r)))[-n:];return e

# ---------- nylon guitar: a plucked-string model through a small wooden body ----------
def _body():
    t=np.arange(int(.12*SR))/SR; h=np.zeros(len(t)); h[0]=1
    for f,d,g in [(103,.030,.020),(196,.022,.022),(285,.014,.013),(410,.010,.010),(620,.007,.007)]: h+=g*np.sin(2*np.pi*f*t)*np.exp(-t/d)
    return h
BODY=_body(); cache={}
def string(m,vel,dur):
    key=(m,round(vel,1),round(dur,1))
    if key in cache: return cache[key]
    f=hz(m); n=int(dur*SR); P=SR/f; a=min(.25,46/f); D=int(P)-2; fr=P-1-1-D  # total loop delay = D + 1 (damping) + 1+fr (interpolation)
    while fr>=1: D+=1; fr-=1
    x=1+fr; lag=np.array([-(x-1)*(x-2)*(x-3)/6, x*(x-2)*(x-3)/2, -x*(x-1)*(x-3)/2, x*(x-1)*(x-2)/6])
    taps=np.convolve([a,1-2*a,a],lag)*10**(-3/(f*(4.2 if m<55 else 3.2 if m<67 else 3.3)))
    L=int(P)+1; p=np.arange(L)/L; b=.2; tri=np.where(p<b,p/b,(1-p)/(1-b)); ex=np.diff(np.r_[tri,tri[0]])*L*.16+rng.normal(0,.10+.12*vel,L)
    k=np.hanning(int(9-4*vel)|1); ex=np.convolve(np.r_[ex,ex,ex],k/k.sum(),'same')[L:2*L]; ex-=ex.mean()
    pad=D+8; y=np.zeros(pad+n+D); y[pad:pad+L]=ex[:L]; i=pad
    src=y.copy(); y[:]=0; y[pad:pad+D]=src[pad:pad+D]; i=pad+D
    while i<pad+n:
        e=min(i+D,pad+n); s=src[i:e].copy()
        for j,c in enumerate(taps): s+=c*y[i-D-j:e-D-j]
        y[i:e]=s; i=e
    y=y[pad:pad+n]
    nz=int(.012*SR); y[:nz]+=band(rng.normal(0,1,nz),300,1800)*np.hanning(nz)*.25*vel   # fingertip
    y=conv(y,BODY)[:n]; y=band(y,65,5200); y*=vel*env(n,.0015,min(.16,dur/3))/ (np.abs(y).max()+1e-9)*(1.05 if m<52 else 1)
    cache[key]=y; return y
def bell(m,vel,dur=2.4):
    n=int(dur*SR);t=np.arange(n)/SR;f=hz(m);y=sum(g*np.sin(2*np.pi*f*r*t)*np.exp(-t/d) for r,g,d in [(1,1,.75),(2,.18,.45),(3.01,.10,.22),(5.4,.05,.07)]);return y*vel*env(n,.002,.3)
def pad(ms,vel,dur):
    n=int(dur*SR);t=np.arange(n)/SR;y=np.zeros((n,2))
    for m in ms:
        for c,dt in ((0,-.06),(1,.06)):
            f=hz(m+dt);y[:,c]+=np.sin(2*np.pi*f*t+rng.random()*6)+.25*np.sin(4*np.pi*f*t+rng.random()*6)
    return y*vel*env(n,min(1.3,dur*.4),min(1.4,dur*.4))[:,None]/len(ms)
def room(sec,seed,dark):
    r=np.random.default_rng(seed);n=int(sec*SR);t=np.arange(n)/SR;out=[]
    for c in range(2): out.append(band(r.normal(0,1,n)*np.exp(-t*6.9/sec)*np.minimum(1,t/.018),180,dark))
    h=np.array(out).T; return h/np.sqrt((h**2).sum(0)).mean()
class Mix:
    def __init__(s,sec): s.b=np.zeros((int(sec*SR),2)); 
    def add(s,t,y,g=1,p=0):
        if y.ndim==1: y=np.stack([y*np.cos((p+1)*np.pi/4),y*np.sin((p+1)*np.pi/4)],1)*1.2
        i=max(0,int(t*SR)); y=y[:max(0,len(s.b)-i)]; s.b[i:i+len(y)]+=y*g
    def wet(s,amt,sec=1.9,dark=3800,seed=1):
        h=room(sec,seed,dark); w=np.stack([conv(s.b[:,c],h[:,c])[:len(s.b)] for c in (0,1)],1); return s.b+w*amt
def save(name,y,peak=None):
    y=np.asarray(y); y=y if y.ndim==2 else np.stack([y,y],1)
    if peak: y=y/np.abs(y).max()*peak
    assert np.abs(y).max()<=1.0,(name,np.abs(y).max())
    with wave.open(f'{OUT}/{name}.wav','wb') as w: w.setnchannels(2);w.setsampwidth(2);w.setframerate(SR);w.writeframes((y*32767).astype('<i2').tobytes())
    return y

# ---------- the story's clock ----------
D0,G=13.9,3.05; FIN=D0+G*10+.7; MID=FIN+4.9; LEN=63
BARS=[(2.05+G*i,G) for i in range(4)]+[(D0+.35+G*i,G) for i in range(10)]
BARS[-1]=(BARS[-1][0],FIN-BARS[-1][0]); BARS+=[(FIN,2.45),(FIN+2.45,2.45),(MID,3.05),(MID+3.05,3.4)]; LAST=MID+6.45
def play(M,t,m,v,d,p=0): M.add(max(0,t+rng.normal(0,.006)),string(m,float(np.clip(v+rng.normal(0,.025),.1,1)),d),1,p)
def roll(M,t,ms,v,d,gap=.055):
    for i,m in enumerate(ms): play(M,t+i*gap,m,v*(1-.03*i),d-i*gap,-.25+.09*i)

def first_message():
    "Fingerpicked, warm, moving gently forward. G major."
    C={'G':(43,50,55,59,62),'D':(42,50,57,62,66),'E':(40,47,55,59,64),'C':(48,43,55,60,64),'A':(45,52,55,60,64),'S':(50,45,57,62,67)}
    seq='GCGC'+'GDECGDEACS'+'ED'+'GC'
    mel=[[],[],[(4,74),(6,71)],[(0,67),(4,74)],[(0,71),(3,74),(4,71),(6,67)],[(0,69),(3,71),(4,69),(6,66)],[(0,67),(3,71),(4,74),(6,76)],[(0,74),(4,72),(6,71)],
      [(0,71),(2,74),(4,79),(6,78)],[(0,76),(3,74),(4,69)],[(0,71),(3,74),(4,76),(6,74)],[(0,72),(4,71),(6,69)],[(0,67),(3,69),(4,71),(6,74)],[(0,74),(4,69),(6,71)],
      [(0,71),(2,74),(4,76),(6,79)],[(0,78),(2,76),(4,74),(6,78)],[(0,79),(3,83),(4,79),(6,74)],[(0,76),(4,74),(6,71)]]
    M=Mix(LEN)
    for b,((t,L),c,ml) in enumerate(zip(BARS,seq,mel)):
        c=C[c];e=L/8;soft=.62 if b<4 else .8 if b<14 else .9
        pat=[(0,0),(2,2),(4,3),(6,4)] if b<2 else [(0,0),(1,2),(2,1),(3,3),(4,0),(5,4),(6,1),(7,3)]
        for k,s in pat: play(M,t+k*e,c[s],soft*(.62 if s<2 else .40),min(3.4,L-k*e+.25),-.25+.12*s)
        for k,m in ml: play(M,t+k*e+.008,m,soft*.74,2.3,.22)
    roll(M,LAST,[43,50,55,59,67,71,74],.62,6,.09); play(M,LAST+1.5,79,.36,4,.2); play(M,LAST+2.2,83,.26,3.5,.3)
    return M.wet(.30)
def quiet_evening():
    "Slow and spacious with a soft warm pad. D major."
    C={'D':(38,50,57,61,66),'G':(43,50,59,62,66),'B':(47,54,57,62,66),'A':(45,52,57,62,64),'E':(40,52,59,62,67)}
    seq='DGDG'+'DBGADBEGBA'+'GA'+'DG'
    mel=[[],[],[(4,69)],[(4,66)],[(0,69),(5,74)],[(0,73),(4,69)],[(0,71),(5,74)],[(0,76),(4,73)],[(0,74),(3,78),(5,81)],[(0,78),(4,73)],[(0,71),(4,74),(6,76)],[(0,74),(4,71)],[(0,73),(4,74)],[(0,76),(4,69)],
      [(0,71),(3,74),(6,78)],[(0,76),(3,73),(6,76)],[(0,78),(4,81),(6,78)],[(0,74),(4,71)]]
    M=Mix(LEN)
    for b,((t,L),c,ml) in enumerate(zip(BARS,seq,mel)):
        c=C[c];e=L/8;v=.6 if b<4 else .76
        for k,s in [(0,0),(1,1),(2,2),(3,3),(5,2),(6,4)][:4 if b<2 else 6]: play(M,t+k*e+.02*s,c[s],v*(.62 if s==0 else .36),min(3.6,L-k*e+.5),-.2+.1*s)
        for k,m in ml: play(M,t+k*e,m,v*.72,2.8,.2)
        if b>=2: M.add(max(0,t-.5),pad([x+12 if x<50 else x for x in c[1:]],.075 if b<14 else .1,L+1.4))
    roll(M,LAST,[38,50,57,62,66,69,74],.58,6.2,.11); M.add(LAST-.6,pad([50,57,62,66],.09,6.2)); play(M,LAST+1.7,81,.3,4,.25)
    return M.wet(.42,2.6,3200,2)
def little_garden():
    "The cutest one: light guitar with a music box singing on top. C major."
    C={'C':(48,55,60,64,67),'G':(47,55,59,62,67),'A':(45,52,60,64,69),'F':(41,53,57,60,65),'D':(50,57,60,65,69),'S':(43,55,60,62,67)}
    seq='CFCF'+'CGAFCGDSAF'+'FS'+'CF'
    mel=[[],[],[(4,79),(6,76)],[(0,77),(4,72)],[(0,76),(2,79),(4,84)],[(0,83),(2,79),(4,74)],[(0,76),(2,81),(4,84),(6,83)],[(0,81),(4,77)],[(0,79),(2,84),(4,88),(6,86)],[(0,86),(4,83),(6,79)],[(0,81),(2,84),(4,86)],[(0,84),(2,83),(4,79)],
      [(0,81),(2,84),(4,88)],[(0,84),(4,81),(6,84)],[(0,81),(2,84),(4,89),(6,88)],[(0,86),(2,83),(4,86),(6,91)],[(0,91),(2,88),(4,84),(6,88)],[(0,89),(4,84),(6,81)]]
    M=Mix(LEN)
    for b,((t,L),c,ml) in enumerate(zip(BARS,seq,mel)):
        c=C[c];e=L/8;v=.62 if b<4 else .78
        for k,s in ([(0,0),(2,2),(4,3),(6,2)] if b<2 else [(0,0),(1,2),(2,3),(3,4),(4,1),(5,3),(6,4),(7,2)]): play(M,t+k*e,c[s],v*(.60 if s==0 else .40),min(2.8,L-k*e+.2),-.3+.12*s)
        for k,m in ml: M.add(t+k*e,bell(m,.15 if b<4 else .19),1,.3); 
    roll(M,LAST,[48,55,60,64,67,72,76],.56,6,.09)
    for i,m in enumerate([84,88,91,96]): M.add(LAST+.9+i*.26,bell(m,.15-.02*i,3.2),1,.3)
    return M.wet(.32,2.1,4600,3)

# ---------- sound effects ----------
def T(d): return np.arange(int(d*SR))/SR
def whoosh(d,lo,hi,peak=.5,seed=5):
    "air moving past: noise whose tone rises and falls"
    r=np.random.default_rng(seed);n=int(d*SR);x=r.normal(0,1,n);out=np.zeros(n);w=2048;h=np.hanning(w)
    for i in range(0,n-w,w//4):
        k=i/n;c=lo+(hi-lo)*np.exp(-((k-peak)/.23)**2);f=np.fft.rfftfreq(w,1/SR);out[i:i+w]+=np.fft.irfft(np.fft.rfft(x[i:i+w]*h)*np.exp(-(np.log((f+1)/c)/.55)**2),w)*h
    k=np.linspace(0,1,n);return out*np.exp(-((k-peak)/.24)**2)*env(n,.03,.05)
def pop(f0,f1,d=.13): t=T(d);f=f1+(f0-f1)*np.exp(-t*38);return np.sin(2*np.pi*np.cumsum(f)/SR)*np.exp(-t*30)*env(len(t),.003,.03)
def seqn(sec,items,wet=.3,rs=1.4,dark=6000):
    M=Mix(sec)
    for t,y,g,p in items: M.add(t,y,g,p)
    return M.wet(wet,rs,dark,7)
def key(i,space=False):
    "one mechanical switch: sharp click, then the key bottoming out on the case, then a lighter release"
    r=np.random.default_rng(100+i);n=int(.15*SR);t=np.arange(n)/SR;y=np.zeros(n);v=r.uniform(.93,1.08)*(.72 if space else 1)
    def tick(at,g,modes,nd,nl,nh):
        k=int(at*SR);u=t[:n-k];h=band(r.normal(0,1,n),nl,nh)[:n-k]*np.exp(-u/nd)*.9
        for f,d,a in modes: h=h+a*np.sin(2*np.pi*f*v*u+r.random())*np.exp(-u/d)
        y[k:]+=g*h
    tick(.001,.55,[(3900,.0022,.7),(5600,.0013,.4)],.0011,2500,9000)                              # click
    tick(.011+r.random()*.004,1,[(215,.016,.95),(430,.010,.6),(1180,.0055,.55),(2350,.003,.35)],.0035,300,5200) # bottom out
    tick(.062+r.random()*.012,.26,[(620,.006,.5),(2900,.002,.6)],.0012,1500,8000)                  # release
    return y*env(n,.0004,.03)
def norm(y): return y/np.abs(y).max()
def shimmer(d,ms,seed=3):
    r=np.random.default_rng(seed);return [(k*d+r.random()*.05,bell(int(r.choice(ms))+12*int(k>.5),.35+.3*r.random(),1.6),.5+.5*k,r.uniform(-.7,.7)) for k in np.linspace(0,1,22)]
TYPE,TYPE_LEN=4.9,3.7   # must match TYPE and its length in story.html
MSG='Do you have the picture of us from standard 3rd?'
SFX={
 '01-open-chime':(seqn(2.4,[(0,bell(79,.6),1,-.1),(.13,bell(83,.6),1,.1),(.26,bell(86,.5),1,.2)]),.50),
 '02-phone-arrives':(seqn(2,[(0,whoosh(1.5,220,900,.55),1,0)],.2),.26),
 '03-typing':(seqn(4.2,[((i+1)*TYPE_LEN/len(MSG)-.012+rng.normal(0,.007),key(i,c==' '),.6+.4*rng.random(),rng.uniform(-.2,.2)) for i,c in enumerate(MSG)],.07,.35,5000),.62),
 '04-message-sent':(seqn(1.4,[(0,norm(whoosh(.5,700,3200,.6,8)),.5,0),(.30,pop(420,880),.8,.1)],.18,.8),.38),
 '05-typing-reply':(seqn(1,[(0,pop(300,520),.8,.15),(.12,pop(340,590),.55,.15)],.15,.7),.26),
 '06-dive-into-chat':(seqn(2.8,[(0,norm(whoosh(1.7,120,1500,.68,9)),1,0),(1.15,np.sin(2*np.pi*(52+40*np.exp(-T(1)*9))*T(1))*np.exp(-T(1)*5)*env(SR,.01,.2),.6,0)],.35,1.8,3500),.48),
 '07-paper-plane':(seqn(1.5,[(0,norm(whoosh(1.05,600,2300,.45,11))*(.72+.28*np.sin(2*np.pi*17*T(1.05))),1,0)],.18,.9),.15),
 '08-photo-pop':(seqn(1,[(0,pop(260,560,.16),1,0),(.035,bell(83,.22,.6),1,.1)],.2,.8),.34),
 '09-words-pop':(seqn(.8,[(0,pop(480,800,.1),1,.1)],.15,.6),.19),
 '10-garden-opens':(seqn(4.2,[(0,norm(whoosh(2,200,1700,.5,13)),.45,0)]+shimmer(1.7,[67,69,71,74,76]),.45,2.4),.42),
 '11-flower-bloom':(seqn(1.8,[(0,bell(79,.6,1.2),1,0),(.06,bell(86,.35,1.2),1,.1)],.35,1.6),.26),
 '12-midnight':(seqn(5.2,[(0,sum(g*np.sin(2*np.pi*hz(67)*r*T(4.2))*np.exp(-T(4.2)/d) for r,g,d in [(.5,.5,1.6),(1,.8,1.3),(1.5,.28,.9),(2,.3,.7),(3,.12,.35)])*env(len(T(4.2)),.004,.5),.6,0),(0,norm(whoosh(1.3,500,2600,.25,15)),.28,0)]+[(a+.12,b,g*.5,p) for a,b,g,p in shimmer(1.3,[79,81,83,86],8)],.45,2.6),.55),
}
def bloom_note(i): # climbs a five-note scale that fits all three pieces
    m=[67,69,71,74,76,79,81,83,86,88][i];return seqn(1.8,[(0,bell(m,.6,1.3),1,0),(.06,bell(m+7 if m in(67,69,74,76,79,81) else m+5,.22,1.1),1,.1)],.35,1.6)
def when(s): # the moment the plane passes point s of the garland (same curve as the page)
    lo,hi=0,1
    for _ in range(40):
        k=(lo+hi)/2;v=1.2*k*k*k*(k*(k*6-15)+10);lo,hi=(k,hi) if v<s else (lo,k)
    return FIN+1.4+4.6*lo

if __name__=='__main__':
    for n,(y,pk) in SFX.items(): save('fx-'+n,y,.8)       # louder copies, for listening one by one
    F=Mix(LEN);put=lambda t,n,g=1:F.add(t,norm(SFX[n][0])*SFX[n][1]*g)
    put(0.02,'01-open-chime');put(2.3,'02-phone-arrives');put(TYPE,'03-typing');put(8.75,'04-message-sent');put(10.6,'05-typing-reply');put(12.45,'06-dive-into-chat')
    for i in range(10): put(D0+i*G+.02,'07-paper-plane');put(D0+i*G+.34,'08-photo-pop');put(D0+i*G+1.2,'09-words-pop')
    put(FIN,'10-garden-opens')
    for i in range(1,10): F.add(when(i/10),norm(bloom_note(i))*.24,1,[.4,.7,.7,.3,0,-.3,-.7,-.7,-.4][i-1]*.6)
    put(MID-.02,'12-midnight');put(MID+2.35,'09-words-pop',.8)
    save('effects-all',F.b)
    for n,fn in (('1-first-message',first_message),('2-quiet-evening',quiet_evening),('3-little-garden',little_garden)):
        y=fn();y[-int(1.5*SR):]*=np.linspace(1,0,int(1.5*SR))[:,None];save('music-'+n,y,.7);print(n,'done')
