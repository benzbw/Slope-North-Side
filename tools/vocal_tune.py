# ออโต้จูนเฉพาะเสียงร้อง: ถอดรหัสงาน → แยกเสียงร้อง (demucs) → จูนเข้าคีย์ของบีต (pyin + PSOLA) → ใส่กลับ: ต้นฉบับ − เสียงร้องเดิม + เสียงร้องจูน (บีตไม่ถูกแตะ)
import os,sys,glob,json,struct,base64,subprocess,tempfile
import numpy as np,soundfile as sf,librosa,psola,pyloudnorm as pyln
from pedalboard import Pedalboard,HighpassFilter,LowpassFilter,Compressor,PeakFilter,HighShelfFilter,Reverb,Delay,Limiter,Gain
from cryptography.hazmat.primitives import serialization,hashes
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
priv=serialization.load_pem_private_key(os.environ['SNS_SYNC_KEY'].encode(),None)
MAJ=np.array([6.35,2.23,3.48,2.33,4.38,4.09,2.52,5.19,2.39,3.66,2.29,2.88]);MIN=np.array([6.33,2.68,3.52,5.38,2.60,3.53,2.54,4.75,3.98,2.69,3.34,3.17])
NAMES=['C','C#','D','D#','E','F','F#','G','G#','A','A#','B']
def key_of(y,sr):
    c=librosa.feature.chroma_cqt(y=y,sr=sr).mean(1);best=None
    for k in range(12):
        for prof,mode,sc in ((MAJ,'major',[0,2,4,5,7,9,11]),(MIN,'minor',[0,2,3,5,7,8,10])):
            r=np.corrcoef(c,np.roll(prof,k))[0,1]
            if best is None or r>best[0]:best=(r,k,mode,sc)
    return best[1],best[2],[(best[1]+s)%12 for s in best[3]]
def tune(v,sr,pcs,strength,speed_ms):
    hop=256;f0,vf,_=librosa.pyin(v,fmin=65,fmax=900,sr=sr,frame_length=2048,hop_length=hop)
    midi=librosa.hz_to_midi(f0);tgt=np.full_like(midi,np.nan)
    for i,m in enumerate(midi):
        if np.isnan(m):continue
        cands=np.array([o*12+p for o in range(1,10) for p in pcs]);tgt[i]=cands[np.argmin(np.abs(cands-m))]
    d=np.where(np.isnan(midi),0,tgt-midi)
    a=np.exp(-hop/sr/(speed_ms/1000));sm=np.zeros_like(d);acc=0
    for i,x in enumerate(d):acc=a*acc+(1-a)*x if not np.isnan(midi[i]) else 0;sm[i]=acc
    newm=midi+strength*sm;nf=librosa.midi_to_hz(newm)
    return psola.vocode(v,sample_rate=sr,target_pitch=nf,fmin=65,fmax=900)

def lilbaby(tv,voc,beat,sr,vg=2.5,wet=1.0):
    """แนวมิกซ์ Lil Baby: เสียงร้องหน้า สว่าง บีบแน่น ดับเบิลกว้าง ดีเลย์ 1/8 รีเวิร์บสั้น · มาสเตอร์ดัง"""
    tempo,_=librosa.beat.beat_track(y=beat.mean(1),sr=sr);tempo=float(np.atleast_1d(tempo)[0]) or 140.0
    while tempo<110:tempo*=2
    while tempo>180:tempo/=2
    e8=60/tempo/2
    v=tv.astype(np.float32)
    pre=Pedalboard([HighpassFilter(100),PeakFilter(300,-3,1.0),Compressor(-24,4,3,60),PeakFilter(3500,3,0.8),HighShelfFilter(10000,4,0.7)])
    v=pre(v,sr);v=np.tanh(v*1.8)/1.8
    v=Pedalboard([Compressor(-16,3,1,40),Gain(3)])(v,sr)
    d=lambda ms:np.concatenate([np.zeros(int(sr*ms/1000),np.float32),v])[:len(v)]
    L=v+.32*wet*d(17);R=v+.32*wet*d(26)
    st=np.stack([L,R]).astype(np.float32)
    dly=Pedalboard([Delay(e8,0.25,1.0),HighpassFilter(300),LowpassFilter(5000)])(st,sr)
    rev=Pedalboard([Reverb(room_size=.25,damping=.6,wet_level=1.0,dry_level=0.0,width=1.0),HighpassFilter(250)])(st,sr)
    out=st+.14*wet*dly+.09*wet*rev
    # match: vocal sits ~2.5 dB above original vocal level
    rv=np.sqrt((voc**2).mean())+1e-9;ro=np.sqrt((out**2).mean())+1e-9;out*=rv/ro*10**(vg/20)
    mix=(beat.T+out).astype(np.float32)
    mix=Pedalboard([Compressor(-12,2,10,120)])(mix,sr)
    m=pyln.Meter(sr);lu=m.integrated_loudness(mix.T);mix*=10**((-9.5-lu)/20)
    mix=Pedalboard([Limiter(-1.0,80)])(mix.astype(np.float32),sr)
    return mix.T,tempo
for p in sorted(glob.glob('jobs/tune/*.bin')):
    jid=os.path.basename(p)[:-4];raw=open(p,'rb').read()
    try:
        n=struct.unpack('>H',raw[4:6])[0];wk=raw[6:6+n];iv=raw[6+n:18+n];ct=raw[18+n:]
        key=priv.decrypt(wk,padding.OAEP(mgf=padding.MGF1(hashes.SHA256()),algorithm=hashes.SHA256(),label=None))
        pt=AESGCM(key).decrypt(iv,ct,None);ml=struct.unpack('>I',pt[:4])[0];meta=json.loads(pt[4:4+ml]);audio=pt[4+ml:]
        td=tempfile.mkdtemp();src=td+'/in.bin';open(src,'wb').write(audio)
        subprocess.run(['ffmpeg','-loglevel','error','-y','-i',src,'-vn','-ac','2','-ar','44100',td+'/mix.wav'],check=True)
        subprocess.run([sys.executable,'-m','demucs','-n','htdemucs','--two-stems','vocals','-o',td+'/sep',td+'/mix.wav'],check=True)
        mix,sr=sf.read(td+'/mix.wav');voc,_=sf.read(td+'/sep/htdemucs/mix/vocals.wav');beat,_=sf.read(td+'/sep/htdemucs/mix/no_vocals.wav')
        L=min(len(mix),len(voc));mix,voc,beat=mix[:L],voc[:L],beat[:L]
        k,mode,pcs=key_of(beat.mean(1),sr);out={}
        for vv in meta.get('variants',[['medium',.85,25]]):
            name,stg,spd=vv[:3];vg=vv[3] if len(vv)>3 else 2.5;wet=vv[4] if len(vv)>4 else 1.0
            vm=voc.mean(1);tv=tune(vm,sr,pcs,stg,spd)[:L];tv=np.pad(tv,(0,L-len(tv)))
            side=(voc[:,0]-voc[:,1])/2   # keep original stereo width of vocal
            tun=np.stack([tv+side,tv-side],1)
            if meta.get('chain')=='lilbaby' and name!='medium':
                res,bpm=lilbaby(tv,voc,mix-voc,sr,vg,wet);out[name]=None
            else:res=mix-voc+tun
            pk=np.abs(res).max()
            if pk>0.999:res*=0.999/pk
            sf.write(td+f'/{name}.flac',res,sr,subtype='PCM_24');out[name]=open(td+f'/{name}.flac','rb').read()
        hdr=json.dumps({'ok':True,'key':NAMES[k]+' '+mode,'variants':list(out)}).encode()
        body=struct.pack('>I',len(hdr))+hdr+b''.join(struct.pack('>I',len(v))+v for v in out.values())
    except Exception as e:
        hdr=json.dumps({'ok':False,'err':str(e)[:300]}).encode();body=struct.pack('>I',len(hdr))+hdr;key=key if 'key' in dir() else os.urandom(32)
    iv2=os.urandom(12);os.makedirs('jobs/results',exist_ok=True)
    open(f'jobs/results/tune-{jid}.bin','wb').write(b'TUN1'+iv2+AESGCM(key).encrypt(iv2,body,None));os.remove(p);print('done',jid)
