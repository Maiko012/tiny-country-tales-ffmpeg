#!/usr/bin/env python3
"""Tiny Country Tales FFmpeg assembler; cloud execution host required."""
import argparse, ipaddress, json, socket, subprocess, tempfile, urllib.parse, urllib.request
from pathlib import Path

def public_https(url):
    p=urllib.parse.urlsplit(url)
    if p.scheme!="https" or not p.hostname or p.port not in (None,443) or p.username or p.password:
        raise ValueError("HTTPS required")
    if p.hostname.lower().endswith((".internal",".local",".localhost")): raise ValueError("Private host blocked")
    hosts=socket.getaddrinfo(p.hostname,443,type=socket.SOCK_STREAM)
    if not hosts or any(not ipaddress.ip_address(a[4][0]).is_global for a in hosts):
        raise ValueError("Private IP blocked")

def download(url,dest):
    public_https(url)
    class SafeRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            public_https(newurl)
            return super().redirect_request(req, fp, code, msg, headers, newurl)
    with urllib.request.build_opener(SafeRedirect).open(urllib.request.Request(url,headers={"User-Agent":"TCT-FFmpeg"}),timeout=35) as src,open(dest,"wb") as out:
        total=0
        while chunk:=src.read(1048576):
            total+=len(chunk)
            if total>160_000_000: raise ValueError("Asset too large")
            out.write(chunk)
        if total<100: raise ValueError("Empty asset")

def ff(*args):
    subprocess.run(["ffmpeg","-nostdin","-hide_banner","-loglevel","error","-y",*map(str,args)],check=True,timeout=420)

def has_audio(path):
    r=subprocess.run(["ffprobe","-v","error","-select_streams","a:0","-show_entries","stream=codec_type","-of","csv=p=0",str(path)],capture_output=True,text=True,check=True,timeout=20)
    return "audio" in r.stdout

def validate(plan):
    clips=plan.get("clips")
    if plan.get("aspect") not in ("9:16","16:9") or plan.get("fps",25) not in (24,25,30): raise ValueError("Invalid output format")
    if not isinstance(clips,list) or not 1<=len(clips)<=18: raise ValueError("Invalid clip count")
    total=0
    for i,c in enumerate(clips,1):
        d=c.get("duration_seconds")
        if c.get("scene_number")!=i or type(d) not in (int,float) or not 0<d<=60 or type(c.get("keep_audio")) is not bool: raise ValueError("Invalid clip")
        public_https(c["src"]);total+=d
    if total>300: raise ValueError("Duration exceeds 300 s")
    voices=plan.get("voiceovers",[])
    if not isinstance(voices,list) or len(voices)>30: raise ValueError("Invalid voiceover count")
    for v in voices:
        public_https(v["src"])
        if type(v.get("start")) not in (float,int) or not 0<=v["start"]<total: raise ValueError("Invalid voiceover position")
        if type(v.get("gain",1)) not in (float,int) or not 0<=v.get("gain",1)<=2: raise ValueError("Invalid voiceover gain")
    return (720,1280) if plan["aspect"]=="9:16" else (1280,720)

def render(plan,output):
    w,h=validate(plan);fps=plan.get("fps",25);output=Path(output);output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="tct_") as tmp:
        wd=Path(tmp);parts=[]
        for i,c in enumerate(plan["clips"]):
            source=wd/f"source{i}.mp4";part=wd/f"part{i}.mp4";download(c["src"],source)
            d=c["duration_seconds"]
            vf=f"fps={fps},scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1,tpad=stop_mode=clone:stop_duration={d}"
            args=["-i",source]
            if c["keep_audio"] and has_audio(source):
                args+=["-filter_complex",f"[0:v:0]{vf}[v];[0:a:0]aresample=48000,apad[a]","-map","[v]","-map","[a]"]
            else:
                args+=["-f","lavfi","-i","anullsrc=r=48000:cl=stereo","-filter_complex",f"[0:v:0]{vf}[v]","-map","[v]","-map","1:a:0"]
            ff(*args,"-t",d,"-c:v","libx264","-preset","veryfast","-pix_fmt","yuv420p","-r",fps,"-c:a","aac","-ar",48000,"-ac",2,part)
            parts.append(part)
        listing=wd/"list.txt";listing.write_text("".join(f"file '{p.name}'\n" for p in parts),encoding="utf-8")
        base=wd/"base.mp4";ff("-f","concat","-safe",0,"-i",listing,"-c","copy",base)
        voices=plan.get("voiceovers",[])
        if voices:
            args=["-i",base];filters=["[0:a]aresample=48000,asetpts=PTS-STARTPTS[a0]"]
            for i,v in enumerate(voices,1):
                audio=wd/f"voice{i}.wav";download(v["src"],audio);args+=["-i",audio]
                delta=round(v["start"]*1000)
                filters.append(f"[{i}:a]aresample=48000,volume={v.get('gain',1)},adelay={delta}|{delta}[a{i}]")
            labels="".join(f"[a{i}]" for i in range(len(voices)+1))
            filters.append(f"{labels}amix=inputs={len(voices)+1}:duration=first:normalize=0[out]")
            ff(*args,"-filter_complex",";".join(filters),"-map","0:v","-map","[out]","-c:v","copy","-c:a","aac","-movflags","+faststart",output)
        else: ff("-i",base,"-c","copy","-movflags","+faststart",output)
    if not output.is_file() or output.stat().st_size<1024: raise RuntimeError("Output missing")

if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("plan");parser.add_argument("output");args=parser.parse_args()
    render(json.loads(Path(args.plan).read_text(encoding="utf-8")),args.output)
    print(json.dumps({"status":"completed","output":args.output}))
