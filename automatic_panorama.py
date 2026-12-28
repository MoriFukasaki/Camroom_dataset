"""Automatic fixed-rig panorama; no recording-specific matrices or keyframes."""
import argparse,json,math,re,subprocess,time
from pathlib import Path
from contextlib import ExitStack
from tempfile import TemporaryDirectory, mkdtemp
import cv2
import numpy as np
import imageio_ffmpeg
from main import scan_readable_frames, ClockReader

def discover(folder):
    found={}
    for path in Path(folder).iterdir():
        m=re.fullmatch(r'cam[- _]?0*(\d+)(?:-[a-fA-F0-9]+)?\.(mp4|webm|mov|mkv)',path.name,re.I)
        if m:
            slot=int(m[1])
            if slot in found:raise ValueError(f'Duplicate camera slot {slot}: {found[slot].name}, {path.name}')
            found[slot]=path
    slots=sorted(found,reverse=True)
    if not 1<=len(slots)<=10:raise ValueError('Expected 1–10 uniquely named cam-N videos in inputs')
    return slots,found

def fit_pair(a,b):
    """Fit on spatially distributed inliers, with road/parking line evidence."""
    sift=cv2.SIFT_create(nfeatures=24000,contrastThreshold=.008)
    gray=[cv2.cvtColor(x,cv2.COLOR_BGR2GRAY) for x in (a,b)]
    key=[];desc=[]
    for g in gray:
        k,d=sift.detectAndCompute(g,None);key.append(k);desc.append(d)
    if any(d is None for d in desc):raise ValueError('No shared texture; cannot align neighboring cameras')
    good=[pair[0] for pair in cv2.BFMatcher().knnMatch(desc[0],desc[1],k=2) if len(pair)==2 and pair[0].distance<.75*pair[1].distance]
    reverse={pair[0].queryIdx:pair[0].trainIdx for pair in cv2.BFMatcher().knnMatch(desc[1],desc[0],k=2) if len(pair)==2 and pair[0].distance<.75*pair[1].distance}
    good=[m for m in good if reverse.get(m.trainIdx)==m.queryIdx]
    if len(good)<20:raise ValueError(f'Insufficient mutual features: {len(good)} (need 20)')
    src=np.float32([key[0][m.queryIdx].pt for m in good]);dst=np.float32([key[1][m.trainIdx].pt for m in good])
    H,mask=cv2.findHomography(src,dst,cv2.USAC_MAGSAC,3,maxIters=20000,confidence=.999)
    if H is None:raise ValueError('Automatic alignment failed')
    use=mask.ravel().astype(bool)
    if use.sum()<20 or use.mean()<.2:raise ValueError(f'Unreliable alignment: {use.sum()}/{len(src)} matches')
    target_coverage=cv2.contourArea(cv2.convexHull(dst[use]))/(b.shape[0]*b.shape[1])
    coverage=cv2.contourArea(cv2.convexHull(src[use]))/(a.shape[0]*a.shape[1])
    if min(coverage,target_coverage)<.015:raise ValueError('Matches concentrated on one line/object; unsafe panorama')
    # White marking support: boost already-consistent matches on bright neutral edges.
    def markings(f):
        hsv=cv2.cvtColor(f,cv2.COLOR_BGR2HSV);return (hsv[:,:,1]<65)&(hsv[:,:,2]>145)&(cv2.Canny(f,60,160)>0)
    ma,mb=[cv2.dilate(markings(f).astype(np.uint8),np.ones((7,7),np.uint8))>0 for f in (a,b)];xa=np.clip(src[:,0].astype(int),0,a.shape[1]-1);ya=np.clip(src[:,1].astype(int),0,a.shape[0]-1);xb=np.clip(dst[:,0].astype(int),0,b.shape[1]-1);yb=np.clip(dst[:,1].astype(int),0,b.shape[0]-1)
    line=use&ma[ya,xa]&mb[yb,xb]&(src[:,1]>a.shape[0]*.35)
    if line.sum()>=6:
        aa=np.r_[src[use],np.repeat(src[line],3,axis=0)];bb=np.r_[dst[use],np.repeat(dst[line],3,axis=0)];candidate,_=cv2.findHomography(aa,bb,0)
        if candidate is not None:H=candidate
    error=np.linalg.norm(cv2.perspectiveTransform(src[use,None],H)[:,0]-dst[use],axis=1)
    # Prefer a shape-preserving model when it explains the matches almost as well.
    M,inliers=cv2.estimateAffinePartial2D(src[use],dst[use],method=cv2.RANSAC,ransacReprojThreshold=4)
    model='homography'
    if M is not None:
        sim=np.vstack([M,[0,0,1]]);err=np.linalg.norm(cv2.perspectiveTransform(src[use,None],sim)[:,0]-dst[use],axis=1)
        if np.median(err)<=max(3.5,np.median(error)*1.5):H=sim;model='similarity'
    corners=cv2.perspectiveTransform(np.float32([[[0,0],[a.shape[1],0],[a.shape[1],a.shape[0]],[0,a.shape[0]]]]),H)[0]
    area=abs(cv2.contourArea(corners))
    if not np.isfinite(corners).all() or not .2<area/(a.shape[0]*a.shape[1])<5 or not cv2.isContourConvex(corners):raise ValueError('Degenerate or excessive perspective distortion; reposition cameras')
    final_error=np.linalg.norm(cv2.perspectiveTransform(src[use,None],H)[:,0]-dst[use],axis=1)
    if np.median(final_error)>3.5:raise ValueError('Alignment refinement has excessive reprojection error')
    # Reject projective poles inside the source and negligible actual overlap.
    denom=np.c_[np.float32([[0,0],[a.shape[1],0],[a.shape[1],a.shape[0]],[0,a.shape[0]]]),np.ones(4)]@H[2]
    if np.any(denom<=0):raise ValueError('Projective pole crosses source view')
    intersection,_=cv2.intersectConvexConvex(corners.astype(np.float32),np.float32([[0,0],[b.shape[1],0],[b.shape[1],b.shape[0]],[0,b.shape[0]]]))
    overlap=intersection/min(area,b.shape[0]*b.shape[1])
    if overlap<.08:raise ValueError('Insufficient geometric overlap after alignment')
    return H,{'targetCoverage':target_coverage,'overlapFraction':float(overlap),'matches':len(good),'inliers':int(use.sum()),'coverage':coverage,'medianError':float(np.median(final_error)),'whiteMarkingMatches':int(line.sum()),'model':model}

def largest_rectangle(mask):
    # Downsample conservatively; a true pixel must have full-resolution coverage.
    sh=max(1,mask.shape[0]//4);sw=max(1,mask.shape[1]//4);small=cv2.resize(mask.astype(np.float32),(sw,sh),interpolation=cv2.INTER_AREA)>.999
    heights=np.zeros(sw,int);best=(0,None)
    for y,row in enumerate(small):
        heights=np.where(row,heights+1,0);stack=[]
        for x in range(sw+1):
            h=int(heights[x]) if x<sw else 0;start=x
            while stack and stack[-1][1]>h:
                left,tall=stack.pop();area=(x-left)*tall
                if area>best[0]:best=(area,(left,y-tall+1,x,y+1))
                start=left
            if not stack or stack[-1][1]<h:stack.append((start,h))
    if best[1] is None:raise ValueError('No valid common output rectangle')
    x0,y0,x1,y1=best[1];sx=mask.shape[1]/sw;sy=mask.shape[0]/sh
    rect=[math.ceil(x0*sx/2)*2+4,math.ceil(y0*sy/2)*2+4,math.floor(x1*sx/2)*2-4,math.floor(y1*sy/2)*2-4]
    if rect[2]-rect[0]<128 or rect[3]-rect[1]<128:raise ValueError('Valid crop too small; unsafe camera geometry')
    return rect

def analyze(path, max_dimension=800):
    cap=cv2.VideoCapture(str(path))
    try:
        count,end=scan_readable_frames(cap);fps=cap.get(cv2.CAP_PROP_FPS);width=int(cap.get(3));height=int(cap.get(4));scale=min(1,max_dimension/max(width,height));size=(round(width*scale),round(height*scale));samples=[];sample_times=[];sharp=[];matching_scale=min(1,max(1280,max_dimension)/max(width,height))
        for t in np.linspace(0,end/1000,7):
            cap.set(cv2.CAP_PROP_POS_MSEC,t*1000);ok,f=cap.read()
            if ok:
                samples.append(cv2.resize(f,size));sample_times.append(cap.get(cv2.CAP_PROP_POS_MSEC)/1000);sharp.append(cv2.resize(f,None,fx=matching_scale,fy=matching_scale))
        if not samples:raise ValueError('Cannot sample source')
        ref=samples[len(samples)//2].copy();gray=cv2.cvtColor(ref,cv2.COLOR_BGR2GRAY);pts=cv2.goodFeaturesToTrack(gray,maxCorners=400,qualityLevel=.02,minDistance=8);records=[];cap.set(cv2.CAP_PROP_POS_FRAMES,0);n=0;last=np.array([1.,0.,0.,0.]);accepted=0
        while True:
            ok=cap.grab()
            if not ok:break
            if n%max(1,round(fps/6))==0:
                ok,f=cap.retrieve()
                if not ok:break
                g=cv2.cvtColor(cv2.resize(f,size),cv2.COLOR_BGR2GRAY)
                if pts is not None:
                    q,status,e=cv2.calcOpticalFlowPyrLK(gray,g,pts,None,winSize=(25,25),maxLevel=4);back,bs,_=cv2.calcOpticalFlowPyrLK(g,gray,q,None,winSize=(25,25),maxLevel=4);valid=(status[:,0]>0)&(bs[:,0]>0)&(e[:,0]<30)&(np.linalg.norm(back[:,0]-pts[:,0],axis=1)<1)
                    if valid.sum()>=20:
                        M,ins=cv2.estimateAffinePartial2D(q[valid,0],pts[valid,0],method=cv2.RANSAC,ransacReprojThreshold=1.5)
                        if M is not None and ins.sum()>=20 and .9<np.linalg.det(M[:,:2])<1.1 and np.linalg.norm(M[:,2])<max(size)*.12:last=np.array([M[0,0],M[1,0],*M[:,2]]);accepted+=1
                records.append((cap.get(cv2.CAP_PROP_POS_MSEC)/1000,last.copy()))
            n+=1
        if not records or accepted<max(2,len(records)*.4):raise ValueError('Cannot reliably stabilize source; camera movement/texture unsuitable')
        times=np.array([r[0] for r in records]);values=np.array([r[1] for r in records]);kernel=np.array([1,2,3,2,1])/9
        values=np.stack([np.convolve(np.pad(values[:,k],(2,2),mode='edge'),kernel,'valid') for k in range(4)],1)
        return {'ref':ref,'sharpSamples':sharp,'sampleTimes':sample_times,'matchingScale':matching_scale,'times':times,'motion':values,'scale':scale,'size':size,'sourceSize':(width,height),'reportedCount':int(cap.get(cv2.CAP_PROP_FRAME_COUNT)),'fps':fps,'end':end/1000,'count':count,'accepted':accepted,'samples':len(records)}
    finally:cap.release()

def stabilization(record,t):
    a,b,tx,ty=[np.interp(t,record['times'],record['motion'][:,k]) for k in range(4)];return np.array([[a,-b,tx],[b,a,ty],[0,0,1.]])


def align_records(source, target):
    """Match sharp frames in a common stabilized coordinate system; require temporal agreement."""
    candidates=[];failures=[]
    for k in sorted(set([0,len(source['sharpSamples'])//2,min(len(source['sharpSamples']),len(target['sharpSamples']))-1])):
        if k>=min(len(source['sharpSamples']),len(target['sharpSamples'])):continue
        images=[];scales=[]
        for r in (source,target):
            ratio=r['matchingScale']/r['scale'];D=np.diag([ratio,ratio,1.]);M=D@stabilization(r,r['sampleTimes'][k])@np.linalg.inv(D);frame=r['sharpSamples'][k];images.append(cv2.warpPerspective(frame,M,(frame.shape[1],frame.shape[0])));scales.append(D)
        try:
            H,metrics=fit_pair(*images);H=np.linalg.inv(scales[1])@H@scales[0];metrics['sampleIndex']=k;metrics['matchingMaxDimension']=max(images[0].shape[:2]);candidates.append((H,metrics))
        except ValueError as error:failures.append({'sampleIndex':k,'error':str(error)})
    if len(candidates)<2:raise ValueError(f'No temporally verified alignment: {len(candidates)} valid samples; {failures}')
    w,h=source['size'];grid=np.float32([[[x,y] for y in np.linspace(h*.15,h*.85,5) for x in np.linspace(w*.15,w*.85,5)]])
    tw,th=target['size'];best=None
    for H,metrics in candidates:
        q=cv2.perspectiveTransform(grid,H)[0];support=1;deltas=[]
        for other,_ in candidates:
            if other is H:continue
            r=cv2.perspectiveTransform(grid,other)[0];use=(q[:,0]>=0)&(q[:,0]<tw)&(q[:,1]>=0)&(q[:,1]<th)&(r[:,0]>=0)&(r[:,0]<tw)&(r[:,1]>=0)&(r[:,1]<th)
            if use.sum()>=3:
                error=float(np.median(np.linalg.norm(q[use]-r[use],axis=1)));deltas.append(error)
                if error<8:support+=1
        score=(support,metrics['inliers'])
        if support>=2 and (best is None or score>best[0]):best=(score,H,{**metrics,'temporalSupport':support,'temporalErrorsAnalysisPixels':deltas,'failedSamples':failures})
    if best is None:raise ValueError('Candidate alignments disagree across time; refusing unstable geometry')
    return best[1],best[2]


def seam(a,b,shared,objects):
    cost=cv2.absdiff(cv2.cvtColor(a,cv2.COLOR_BGR2LAB),cv2.cvtColor(b,cv2.COLOR_BGR2LAB)).mean(2).astype(np.float32);cost+=objects.astype(np.float32)*400;cost[~shared]=1e7
    ys,xs=np.where(shared)
    if not len(xs):raise ValueError('No overlap at seam')
    x0,x1=xs.min(),xs.max()+1;cost=cost[:,x0:x1];parents=np.zeros(cost.shape,np.int8);dp=cost[0].copy()
    for y in range(1,len(cost)):
        candidates=np.stack([np.r_[np.inf,dp[:-1]],dp,np.r_[dp[1:],np.inf]]);k=candidates.argmin(0);parents[y]=k-1;dp=cost[y]+candidates.min(0)
    path=np.zeros(len(cost),int);path[-1]=dp.argmin()
    for y in range(len(path)-1,0,-1):path[y-1]=path[y]+parents[y,path[y]]
    return path+x0

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--input-dir',type=Path,default=Path(__file__).resolve().parent/'inputs');parser.add_argument('--output',type=Path);parser.add_argument('--preview',type=Path);parser.add_argument('--seconds',type=float);parser.add_argument('--fps',type=int,default=30);parser.add_argument('--analysis-size',type=int,default=800);args=parser.parse_args()
    if args.output is None:
        folder=Path(__file__).resolve().parent/'outputs'/'automatic';folder.mkdir(parents=True,exist_ok=True);args.output=Path(mkdtemp(prefix='run-',dir=folder))/'panorama.mp4'
    if args.preview is None:args.preview=args.output.with_suffix('.jpg')
    if args.output.exists() or args.preview.exists():raise FileExistsError('Choose a new output folder')
    if args.seconds is not None and (not np.isfinite(args.seconds) or args.seconds<=0):raise ValueError('Invalid duration')
    if not 1<=args.fps<=60:raise ValueError('Invalid FPS')
    if not 320<=args.analysis_size<=1920:raise ValueError('Analysis size must be 320–1920')
    cv2.setNumThreads(2);slots,paths=discover(args.input_dir);records={}
    for i in slots:print(f'Analyzing CAM {i}',flush=True);records[i]=analyze(paths[i],args.analysis_size)
    anchor=slots[len(slots)//2];matrices={anchor:np.eye(3)};metrics={};idx=slots.index(anchor)
    for indices in [range(idx-1,-1,-1),range(idx+1,len(slots))]:
        for k in indices:
            neighbor=slots[k+1] if k<idx else slots[k-1];i=slots[k];
            try:H,m=align_records(records[i],records[neighbor])
            except ValueError as error:raise ValueError(f'Cannot validate CAM {i} -> CAM {neighbor}. Check adjacent view overlap, filename order, texture and sharpness. No fallback alignment was used. Details: {error}') from error
            matrices[i]=matrices[neighbor]@H;metrics[str(i)]=m;print(f'CAM {i} alignment: {m}',flush=True)
    corners=np.concatenate([cv2.perspectiveTransform(np.float32([[[0,0],[r['size'][0],0],[r['size'][0],r['size'][1]],[0,r['size'][1]]]]),matrices[i])[0] for i,r in records.items()]);lo=np.floor(corners.min(0));hi=np.ceil(corners.max(0));size=tuple((hi-lo).astype(int))
    if min(size)<128 or max(size)>8000 or size[0]*size[1]>24000000:raise ValueError('Unreasonable panorama dimensions; alignment rejected')
    T=np.array([[1,0,-lo[0]],[0,1,-lo[1]],[0,0,1.] ]);matrices={i:T@H for i,H in matrices.items()};warps={i:cv2.warpPerspective(r['ref'],matrices[i],size) for i,r in records.items()};masks={};gains={anchor:(np.ones(3),np.zeros(3))}
    # Conservative coverage across all measured camera motions prevents black edges.
    for i,r in records.items():
        mask=np.ones(size[::-1],bool)
        for t in r['times']:
            M=matrices[i]@stabilization(r,t);mask &= cv2.warpPerspective(np.full(r['ref'].shape[:2],255,np.uint8),M,size,flags=cv2.INTER_NEAREST)>0
        masks[i]=cv2.erode(mask.astype(np.uint8),np.ones((7,7),np.uint8))>0
    union=np.logical_or.reduce(list(masks.values()));crop=largest_rectangle(union);x0,y0,x1,y1=crop
    centers=[cv2.perspectiveTransform(np.float32([[[records[i]['size'][0]/2,records[i]['size'][1]/2]]]),matrices[i])[0,0,0] for i in slots]
    if any(b<=a for a,b in zip(centers,centers[1:])):raise ValueError('Camera order is inconsistent; place largest slot on the left')
    weights={i:masks[i].astype(np.float32) for i in slots};xx=np.arange(size[0])[None,:];color_pairs={}
    for left,right in zip(slots,slots[1:]):
        shared=masks[left]&masks[right]
        if shared.sum()<min(masks[left].sum(),masks[right].sum())*.08:raise ValueError('Too little usable overlap')
        a=cv2.cvtColor(warps[left],cv2.COLOR_BGR2LAB);b=cv2.cvtColor(warps[right],cv2.COLOR_BGR2LAB);valid=shared&(a[:,:,0]>25)&(b[:,:,0]>25)&(a[:,:,0]<240)&(b[:,:,0]<240)
        # Adjacent matching with bounded shifts; no per-frame flicker.
        qa=np.percentile(a[valid],[10,50,90],axis=0);qb=np.percentile(b[valid],[10,50,90],axis=0);gain=np.array([np.clip((qb[2,0]-qb[0,0])/max(1,qa[2,0]-qa[0,0]),.85,1.18),1,1]);bias=np.clip(qb[1]-qa[1]*gain,[-18,-6,-6],[18,6,6]);color_pairs[(left,right)]=(gain,bias)
        # Gradient differences penalize seams through structural edges/markings.
        edges=(cv2.Canny(warps[left],80,180)>0)|(cv2.Canny(warps[right],80,180)>0);path=seam(warps[left],warps[right],shared,cv2.dilate(edges.astype(np.uint8),np.ones((9,9),np.uint8)))
        feather=np.clip((path[:,None]-xx)/4+.5,0,1);weights[left]*=np.where(shared,feather,1);weights[right]*=np.where(shared,1-feather,1)
    total=np.maximum(sum(weights.values()),1e-6);weights={i:(w/total)[y0:y1,x0:x1,None] for i,w in weights.items()};outsize=(x1-x0,y1-y0)
    # Propagate adjacent color relations outward from the anchor in both directions.
    gains={anchor:(np.ones(3),np.zeros(3))}
    while len(gains)<len(slots):
        for (left,right),(g,b) in color_pairs.items():
            if right in gains and left not in gains:
                rg,rb=gains[right];gains[left]=(rg*g,rg*b+rb)
            elif left in gains and right not in gains:
                lg,lb=gains[left];rg=lg/g;gains[right]=(rg,lb-rg*b)
    tables={}
    for i,(gain,bias) in gains.items():
        tables[i]=np.clip(np.arange(256)[:,None]*gain+bias,0,255).astype(np.uint8).reshape(256,1,3)
    # A modest output resolution avoids artificial enlargement of the automatic canvas.
    duration=min(r['end'] for r in records.values());duration=min(duration,args.seconds) if args.seconds else duration;count=int(np.floor(duration*args.fps))+1
    if args.seconds:count=min(count,math.ceil(args.seconds*args.fps))
    args.output.parent.mkdir(parents=True,exist_ok=True);args.preview.parent.mkdir(parents=True,exist_ok=True);shift=np.array([[1,0,-x0],[0,1,-y0],[0,0,1.] ]);started=time.monotonic()
    report={'cameraOrder':slots,'referenceCamera':anchor,'alignment':metrics,'colorCorrections':{str(i):{'gain':g.tolist(),'bias':b.tolist()} for i,(g,b) in gains.items()},'crop':crop,'width':outsize[0],'height':outsize[1],'fps':args.fps,'frames':count,'seconds':count/args.fps,'sourceTiming':{str(i):{'reportedFrames':r['reportedCount'],'readableFrames':r['count'],'lastReadableSeconds':r['end'],'sourceFPS':r['fps']} for i,r in records.items()},'sourceFiles':{str(i):str(p) for i,p in paths.items()},'stabilization':{str(i):{'accepted':r['accepted'],'samples':r['samples']} for i,r in records.items()},'limitations':['assumes synchronized starts; no audio or hardware synchronization','parallax and occlusions can leave visible seams or duplicate/missing moving objects','road markings contribute feature evidence but exact continuity is not guaranteed','fixed camera views only; large motion is rejected','detection is not tracking or unique-object counting']}
    with ExitStack() as stack:
        caps={i:cv2.VideoCapture(str(paths[i])) for i in slots}
        for cap in caps.values():stack.callback(cap.release)
        readers={i:ClockReader(cap) for i,cap in caps.items()};temp=stack.enter_context(TemporaryDirectory(dir=args.output.parent));partial=Path(temp)/'panorama.mp4';log=stack.enter_context(open(Path(temp)/'encoder.log','wb'))
        cmd=[imageio_ffmpeg.get_ffmpeg_exe(),'-y','-hide_banner','-loglevel','error','-f','rawvideo','-pix_fmt','bgr24','-s',f'{outsize[0]}x{outsize[1]}','-r',str(args.fps),'-i','-','-an','-c:v','libx264','-preset','veryfast','-crf','18','-pix_fmt','yuv420p','-movflags','+faststart',str(partial)];proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stderr=log)
        try:
            for n in range(count):
                result=np.zeros((outsize[1],outsize[0],3),np.float32)
                for i,r in records.items():
                    f=cv2.resize(readers[i].at(n*1000/args.fps),r['size'],interpolation=cv2.INTER_AREA);lab=cv2.LUT(cv2.cvtColor(f,cv2.COLOR_BGR2LAB),tables[i]);f=cv2.cvtColor(lab,cv2.COLOR_LAB2BGR);M=shift@matrices[i]@stabilization(r,n/args.fps);warp=cv2.warpPerspective(f,M,outsize,flags=cv2.INTER_LINEAR);result+=warp.astype(np.float32)*weights[i]
                output=np.clip(result,0,255).astype(np.uint8)
                if n==0 and not cv2.imwrite(str(args.preview),output):raise OSError('Preview write failed')
                proc.stdin.write(memoryview(output))
                if n%150==0:print(f'Automatic panorama {n}/{count} frames',flush=True)
            proc.stdin.close()
            if proc.wait()!=0:raise RuntimeError('Panorama encoder failed')
            partial.replace(args.output)
        finally:
            if proc.poll() is None:proc.kill();proc.wait()
    report['elapsedSeconds']=round(time.monotonic()-started,2);args.output.with_suffix('.report.json').write_text(json.dumps(report,indent=2));print(f'Saved automatic panorama: {args.output}',flush=True)

if __name__=='__main__':main()
