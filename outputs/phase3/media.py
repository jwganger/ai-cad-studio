"""Bounded local decoding; no guessed real-world scale from pixels."""
import subprocess,re,wave,math
from pathlib import Path
import imageio_ffmpeg
FFMPEG=imageio_ffmpeg.get_ffmpeg_exe()
def run(args):
    p=subprocess.run([FFMPEG,'-nostdin','-hide_banner','-threads','2',*args],capture_output=True,timeout=60,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if p.returncode:raise ValueError('Recording could not be decoded. Try a shorter MP4 video or audio recording.')
    return p
def extract(source,directory):
    source=Path(source);directory=Path(directory);directory.mkdir(parents=True,exist_ok=True)
    p=subprocess.run([FFMPEG,'-nostdin','-hide_banner','-i',str(source)],capture_output=True,timeout=20,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    info=p.stderr.decode(errors='replace');match=re.search(r'Duration: (\d+):(\d+):(\d+(?:\.\d+)?)',info)
    if not match and 'Duration: N/A' in info and source.name!='normalized.mkv':
        # MediaRecorder WebM often omits duration. Remux with a bounded 181-second scan.
        normalized=directory/'normalized.mkv';run(['-y','-i',str(source),'-t','181','-map','0:v?','-map','0:a?','-c','copy',str(normalized)])
        return extract(normalized,directory/'normalized-output')
    if not match:raise ValueError('Recording duration is unavailable. Save as a standard MP4 or audio file.')
    h,m,s=map(float,match.groups());duration=h*3600+m*60+s
    if not 0<duration<=180:raise ValueError('Keep each recording under three minutes')
    audio=None;frames=[]
    if 'Audio:' in info:
        audio=directory/'audio.wav';run(['-y','-i',str(source),'-t','180','-vn','-ac','1','-ar','16000','-c:a','pcm_s16le',str(audio)])
        with wave.open(str(audio)) as f:
            if f.getnframes()/f.getframerate()>180.1:raise ValueError('Audio duration exceeds limit')
    if 'Video:' in info:
        for i in range(min(6,max(1,math.ceil(duration/10)))):
            count=min(6,max(1,math.ceil(duration/10)));t=min(duration-.05,(i+.5)*duration/count);dest=directory/f'frame-{i}.jpg'
            run(['-y','-ss',str(max(0,t)),'-i',str(source),'-frames:v','1','-vf','scale=640:640:force_original_aspect_ratio=decrease','-q:v','4',str(dest)])
            if dest.exists():frames.append({'seconds':round(t,3),'path':dest})
    if not frames and not audio:raise ValueError('Recording has no supported audio or video')
    return {'duration':duration,'audio':audio,'frames':frames}
def align(segments,frames):
    result=[]
    for s in segments:
        start=float(s['start']);end=float(s['end'])
        if not math.isfinite(start) or not math.isfinite(end) or not 0<=start<=end<=181:raise ValueError('Invalid transcript timestamp')
        nearby=min(frames,key=lambda f:abs(f['seconds']-(start+end)/2)) if frames else None
        result.append({'start':start,'end':end,'text':str(s['text'])[:4000],'frame':nearby,'association':'nearest in time only; confirm which physical region is meant'})
    return result

def measurement_frames(source,directory,segments,duration):
    """Two views per spoken observation, bounded to six full-detail images."""
    candidates=[]
    for s in segments:
        if not re.search(r'\d',s['text']):continue
        start=max(0,float(s['start']));end=min(duration,float(s['end']))
        if not 0<=start<=end<=duration:raise ValueError('Invalid speech interval')
        candidates.append([start+(end-start)*fraction for fraction in (.35,.90)])
    if not candidates:return []
    times=sorted(set(round(t,3) for pair in candidates for t in pair))
    if len(times)>6:times=[times[round(i*(len(times)-1)/5)] for i in range(6)]
    frames=[]
    for i,t in enumerate(times):
        dest=Path(directory)/f'measurement-frame-{i}.jpg'
        run(['-y','-ss',str(min(t,duration-.05)),'-i',str(source),'-frames:v','1','-vf','scale=1024:1024:force_original_aspect_ratio=decrease','-q:v','4',str(dest)])
        if dest.exists():frames.append({'seconds':t,'path':dest})
    return frames
