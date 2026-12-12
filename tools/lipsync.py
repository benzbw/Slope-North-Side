# ลิปซิงก์คลิปเดิมให้ปากตรงเสียงร้องจริง (Wav2Lip GAN บน CPU ฟรี) · เข้ารหัสทั้งขาไปขากลับ
import os,sys,glob,json,struct,subprocess,tempfile,tarfile,io,urllib.request
from cryptography.hazmat.primitives import serialization,hashes
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
priv=serialization.load_pem_private_key(os.environ['SNS_SYNC_KEY'].encode(),None)
W2L=os.path.abspath('Wav2Lip')
def weights():
    from huggingface_hub import list_repo_files,hf_hub_download
    ck=os.path.join(W2L,'checkpoints','wav2lip_gan.pth')
    if not os.path.exists(ck):
        for repo in ['Nekochu/Wav2Lip','camenduru/Wav2Lip','numz/wav2lip_studio','rippertnt/wav2lip','tensorbanana/wav2lip','Kedreamix/Linly-Talker','fudan-generative-ai/hallo']:
            try:
                fs=[f for f in list_repo_files(repo) if f.endswith('wav2lip_gan.pth')]
                if fs:
                    p=hf_hub_download(repo,fs[0]);os.makedirs(os.path.dirname(ck),exist_ok=True);os.symlink(p,ck);print('weights from',repo,fs[0]);break
            except Exception as e:print('skip',repo,str(e)[:80])
    sf=os.path.join(W2L,'face_detection','detection','sfd','s3fd.pth')
    if not os.path.exists(sf):
        try:urllib.request.urlretrieve('https://www.adrianbulat.com/downloads/python-fan/s3fd-619a316812.pth',sf)
        except Exception as e:
            from huggingface_hub import list_repo_files,hf_hub_download
            for repo in ['Nekochu/Wav2Lip','camenduru/Wav2Lip','numz/wav2lip_studio']:
                try:
                    fs=[f for f in list_repo_files(repo) if 's3fd' in f and f.endswith('.pth')]
                    if fs:os.symlink(hf_hub_download(repo,fs[0]),sf);break
                except Exception as e2:print('skip',repo)
    return ck
ck=weights()
for p in sorted(glob.glob('jobs/lsjob/*.bin')):
    jid=os.path.basename(p)[:-4];raw=open(p,'rb').read()
    n=struct.unpack('>H',raw[4:6])[0];wk=raw[6:6+n];iv=raw[6+n:18+n];ct=raw[18+n:]
    key=priv.decrypt(wk,padding.OAEP(mgf=padding.MGF1(hashes.SHA256()),algorithm=hashes.SHA256(),label=None))
    out={}
    try:
        pt=AESGCM(key).decrypt(iv,ct,None);ml=struct.unpack('>I',pt[:4])[0];meta=json.loads(pt[4:4+ml]);blob=pt[4+ml:]
        td=tempfile.mkdtemp();tarfile.open(fileobj=io.BytesIO(blob)).extractall(td)
        for job in meta['jobs']:
            o=td+'/out_'+job['name']+'.mp4'
            r=subprocess.run([sys.executable,'inference.py','--checkpoint_path',ck,'--face',td+'/'+job['video'],'--audio',td+'/'+job['audio'],'--outfile',o,'--pads']+[str(x) for x in job.get('pads',[0,15,0,0])]+['--resize_factor',str(job.get('rf',1))],cwd=W2L,capture_output=True,text=True)
            print(r.stdout[-1500:],r.stderr[-3000:])
            if os.path.exists(o):out[job['name']]=open(o,'rb').read()
            else:out[job['name']+'.err']=(r.stderr[-1500:]).encode()
        hdr=json.dumps({'ok':True,'files':list(out)}).encode()
    except Exception as e:
        import traceback;hdr=json.dumps({'ok':False,'err':traceback.format_exc()[-800:]}).encode()
    body=struct.pack('>I',len(hdr))+hdr+b''.join(struct.pack('>I',len(v))+v for v in out.values())
    iv2=os.urandom(12);os.makedirs('jobs/results',exist_ok=True)
    open(f'jobs/results/ls-{jid}.bin','wb').write(b'LSY1'+iv2+AESGCM(key).encrypt(iv2,body,None));os.remove(p);print('done',jid)
