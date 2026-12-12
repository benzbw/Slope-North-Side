# จับคลิปลิปซิงก์ (ไม่มีเสียง) ให้ตรงเพลง: ความอ้าปากจาก mediapipe เทียบกับพลังเสียงร้อง (demucs) + ถอดเนื้อด้วย whisper
import os,sys,glob,json,struct,subprocess,tempfile,tarfile,io
import numpy as np,soundfile as sf,cv2,mediapipe as mp
from cryptography.hazmat.primitives import serialization,hashes
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
priv=serialization.load_pem_private_key(os.environ['SNS_SYNC_KEY'].encode(),None)
FPS=24
def mouth(path):
    fm=mp.solutions.face_mesh.FaceMesh(static_image_mode=False,max_num_faces=1,refine_landmarks=False,min_detection_confidence=.3,min_tracking_confidence=.3)
    cap=cv2.VideoCapture(path);fps=cap.get(cv2.CAP_PROP_FPS) or FPS;vals=[]
    while True:
        ok,f=cap.read()
        if not ok:break
        r=fm.process(cv2.cvtColor(f,cv2.COLOR_BGR2RGB))
        if r.multi_face_landmarks:
            l=r.multi_face_landmarks[0].landmark;fh=abs(l[152].y-l[10].y)+1e-6
            vals.append(abs(l[14].y-l[13].y)/fh)
        else:vals.append(np.nan)
    v=np.array(vals);idx=np.arange(len(v));ok=~np.isnan(v)
    if ok.sum()>2:v=np.interp(idx,idx[ok],v[ok])
    else:v=np.zeros(len(v))
    # resample to FPS
    t=np.arange(len(v))/fps;tt=np.arange(0,t[-1],1/FPS);return np.interp(tt,t,v),float(ok.mean())
def venv(y,sr):
    hop=int(sr/FPS);n=len(y)//hop;r=np.sqrt((y[:n*hop].reshape(n,hop)**2).mean(1));return r
def z(x):x=np.asarray(x,float);return (x-x.mean())/(x.std()+1e-9)
for p in sorted(glob.glob('jobs/mvjob/*.bin')):
    jid=os.path.basename(p)[:-4];raw=open(p,'rb').read()
    n=struct.unpack('>H',raw[4:6])[0];wk=raw[6:6+n];iv=raw[6+n:18+n];ct=raw[18+n:]
    key=priv.decrypt(wk,padding.OAEP(mgf=padding.MGF1(hashes.SHA256()),algorithm=hashes.SHA256(),label=None))
    try:
        pt=AESGCM(key).decrypt(iv,ct,None);ml=struct.unpack('>I',pt[:4])[0];meta=json.loads(pt[4:4+ml]);blob=pt[4+ml:]
        td=tempfile.mkdtemp();tarfile.open(fileobj=io.BytesIO(blob)).extractall(td)
        subprocess.run(['ffmpeg','-loglevel','error','-y','-i',td+'/song','-vn','-ac','2','-ar','44100',td+'/song.wav'],check=True)
        subprocess.run([sys.executable,'-m','demucs','-n','htdemucs','--two-stems','vocals','-o',td+'/sep',td+'/song.wav'],check=True)
        voc,sr=sf.read(td+'/sep/htdemucs/song/vocals.wav');ve=venv(voc.mean(1),sr)
        res={'ok':True,'clips':{}}
        for c in meta['clips']:
            m,cov=mouth(td+'/'+c);L=len(m)
            best=[];zm=z(np.diff(m,prepend=m[0])*0+m)
            for k in range(0,len(ve)-L+1):
                seg=ve[k:k+L];best.append(float(np.dot(zm,z(seg))/L))
            best=np.array(best);o=np.argsort(best)[::-1]
            tops=[];[tops.append(int(i)) for i in o if all(abs(i-j)>FPS for j in tops) and len(tops)<5]
            res['clips'][c]={'face':cov,'top':[[round(i/FPS,3),round(float(best[i]),3)] for i in tops],'mouth':[round(float(x),4) for x in m]}
        res['vocal_env']=[round(float(x),5) for x in ve]
        import whisper;mdl=whisper.load_model('large-v3');res['whisper']={}
        def tr(path):
            w=mdl.transcribe(path,language='th',fp16=False,temperature=0,condition_on_previous_text=False,no_speech_threshold=None,logprob_threshold=None,word_timestamps=True)
            return [[round(s_['start'],2),round(s_['end'],2),s_['text'],[[round(x['start'],2),round(x['end'],2),x['word']] for x in s_.get('words',[])]] for s_ in w['segments']]
        for nm,pth in [('vocals',td+'/sep/htdemucs/song/vocals.wav'),('mix',td+'/song.wav')]+[(c,td+'/'+c) for c in meta['clips']]:
            try:res['whisper'][nm]=tr(pth)
            except Exception as e:res['whisper'][nm]='ERR '+str(e)[:200]
        sf.write(td+'/v.flac',voc,sr);import base64 as b6;res['vocals_flac']=b6.b64encode(open(td+'/v.flac','rb').read()).decode()
        body=json.dumps(res,ensure_ascii=False).encode()
    except Exception as e:
        import traceback;body=json.dumps({'ok':False,'err':traceback.format_exc()[-800:]}).encode()
    iv2=os.urandom(12);os.makedirs('jobs/results',exist_ok=True)
    open(f'jobs/results/mv-{jid}.bin','wb').write(b'MVA1'+iv2+AESGCM(key).encrypt(iv2,body,None));os.remove(p);print('done',jid)
