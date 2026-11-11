"""Optional developer generator: requires FFmpeg with the listed encoders.
Re-generating may change muxer metadata and hashes across FFmpeg versions.
CI uses the checked-in manifest and videos, without regenerating.
"""
from pathlib import Path
import subprocess,json,hashlib
out=Path(__file__).resolve().parent/'fixtures/video'
out.mkdir(parents=True,exist_ok=True)
cases=[
 ('avc.mp4','libx264','mp4',['-preset','ultrafast']),
 ('hevc.mp4','libx265','mp4',['-preset','ultrafast','-x265-params','pools=none:frame-threads=1:log-level=error']),
 ('av1.mp4','libaom-av1','mp4',['-cpu-used','8']),
 ('vp9.mp4','libvpx-vp9','mp4',['-deadline','realtime','-cpu-used','8']),
 ('avc.mov','libx264','mov',['-preset','ultrafast']),
 ('avc_fragmented.mp4','libx264','mp4',['-preset','ultrafast','-movflags','frag_keyframe+empty_moov']),
 ('avc.mkv','libx264','matroska',['-preset','ultrafast']),
 ('hevc.mkv','libx265','matroska',['-preset','ultrafast','-x265-params','pools=none:frame-threads=1:log-level=error']),
 ('av1.mkv','libaom-av1','matroska',['-cpu-used','8']),
 ('vp9.webm','libvpx-vp9','webm',['-deadline','realtime','-cpu-used','8']),
 ('vp8.webm','libvpx','webm',['-deadline','realtime','-cpu-used','8']),
 ('mjpeg.avi','mjpeg','avi',[]),
 ('mpeg4.avi','mpeg4','avi',[]),
 ('avc.ts','libx264','mpegts',['-preset','ultrafast']),
 ('hevc.ts','libx265','mpegts',['-preset','ultrafast','-x265-params','pools=none:frame-threads=1:log-level=error']),
 ('mpeg2.mpg','mpeg2video','mpeg',[]),
 ('avc.flv','libx264','flv',['-preset','ultrafast']),
 ('wmv2.asf','wmv2','asf',[]),
 ('vp9.ivf','libvpx-vp9','ivf',['-deadline','realtime','-cpu-used','8']),
 ('vp8.ivf','libvpx','ivf',['-deadline','realtime','-cpu-used','8']),
 ('av1.ivf','libaom-av1','ivf',['-cpu-used','8']),
 ('avc.h264','libx264','h264',['-preset','ultrafast']),
 ('hevc.hevc','libx265','hevc',['-preset','ultrafast','-x265-params','pools=none:frame-threads=1:log-level=error']),
 ('mpeg2.m2v','mpeg2video','mpeg2video',[]),
 ('mpeg4.m4v','mpeg4','m4v',[]),
]
rows=[]
for name,codec,fmt,opts in cases:
 file=out/name
 cmd=['ffmpeg','-v','error','-y','-f','lavfi','-i','testsrc2=size=64x48:rate=25','-frames:v','8','-an','-c:v',codec,'-threads','1','-g','4',*opts,'-f',fmt,str(file)]
 p=subprocess.run(cmd,capture_output=True,text=True,timeout=60)
 if p.returncode:raise RuntimeError((name,p.stderr))
 probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(file)]))
 decoded=subprocess.run(['ffmpeg','-v','error','-i',str(file),'-f','null','-'],capture_output=True,text=True,timeout=30)
 assert decoded.returncode==0,(name,decoded.stderr)
 rows.append(dict(name=name,sha256=hashlib.sha256(file.read_bytes()).hexdigest(),bytes=file.stat().st_size,
                  codec=probe['streams'][0]['codec_name'],width=64,height=48,decoded=True))
 print(name,file.stat().st_size,rows[-1]['codec'],flush=True)
(out/'manifest.json').write_text(json.dumps({'generator':'FFmpeg testsrc2, 64x48, eight frames; ffprobe and independent decoding passed','fixtures':rows},indent=2))
