#!/usr/bin/env python3
"""장면표(scenes.csv)대로 이미지·클립·내레이션·배경음악·자막을 하나의 mp4로 합칩니다.

사용법 (Windows 명령 프롬프트 기준, ffmpeg가 PATH에 있어야 함):
    python scripts/build_video.py 작업폴더\\scenes.csv
    python scripts/build_video.py 작업폴더\\scenes.csv --bgm music\\bgm.mp3 --burn-subs

scenes.csv 의 열 (templates/scenes_template.csv 참고):
    id        장면 번호 (scene01 처럼 써도 됨)
    duration  장면 길이(초). 비우면 내레이션 길이 + pause
    source    이미지(png/jpg) 또는 영상(mp4/mov) 경로. 작업폴더 기준 상대경로
    narration 내레이션 음성 파일(mp3/wav). 비워도 됨
    subtitle  하단 자막. 한 장면에 여러 줄을 바꿔 띄우려면 | 로 구분
    pause     내레이션 끝난 뒤 쉬는 시간(초). 기본 1.5
    motion    이미지 움직임: zoomin(기본) / zoomout / left / right / none

결과물: 작업폴더/output/<csv이름>.mp4 와 같은 이름의 .srt
"""
import argparse
import csv
import os
import shutil
import subprocess
import sys
import tempfile

W, H, FPS = 1920, 1080, 30
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp"}
DEFAULT_PAUSE = 1.5


def run(cmd):
    result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        sys.stderr.write(result.stderr[-3000:])
        raise SystemExit(f"ffmpeg 실패: {' '.join(cmd[:6])} ...")
    return result.stdout


def media_duration(path):
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
               "-of", "default=nw=1:nk=1", path])
    return float(out.strip())


def motion_filter(motion, frames):
    """이미지에 천천히 움직이는 효과(켄 번즈)를 줍니다."""
    z = "min(1+0.08*on/{f},1.08)".format(f=frames)
    zo = "max(1.08-0.08*on/{f},1)".format(f=frames)
    center = "x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
    pan = {
        "zoomin": f"z='{z}':{center}",
        "zoomout": f"z='{zo}':{center}",
        "left": f"z=1.08:x='(iw-iw/zoom)*(1-on/{frames})':y='ih/2-(ih/zoom/2)'",
        "right": f"z=1.08:x='(iw-iw/zoom)*on/{frames}':y='ih/2-(ih/zoom/2)'",
        "none": "z=1",
    }.get(motion or "zoomin")
    if pan is None:
        raise SystemExit(f"motion 값을 알 수 없습니다: {motion}")
    # 먼저 2배 크기로 키워야 확대 움직임이 계단처럼 보이지 않습니다.
    return (f"scale={W*2}:{H*2}:force_original_aspect_ratio=increase,crop={W*2}:{H*2},"
            f"zoompan={pan}:d={frames}:s={W}x{H}:fps={FPS}")


def render_scene(row, base, tmp, index):
    source = os.path.join(base, row["source"].strip())
    if not os.path.exists(source):
        raise SystemExit(f"장면 {row['id']}: 화면 파일이 없습니다 → {source}")
    narration = row.get("narration", "").strip()
    narration = os.path.join(base, narration) if narration else ""
    if narration and not os.path.exists(narration):
        raise SystemExit(f"장면 {row['id']}: 내레이션 파일이 없습니다 → {narration}")

    pause = float(row.get("pause") or DEFAULT_PAUSE)
    if row.get("duration", "").strip():
        duration = float(row["duration"])
    elif narration:
        duration = media_duration(narration) + pause
    else:
        raise SystemExit(f"장면 {row['id']}: duration 또는 narration 중 하나는 있어야 합니다")

    frames = int(round(duration * FPS))
    out = os.path.join(tmp, f"seg{index:03d}.mp4")
    cmd = ["ffmpeg", "-y", "-v", "error"]
    if os.path.splitext(source)[1].lower() in IMAGE_EXT:
        cmd += ["-loop", "1", "-framerate", str(FPS), "-t", f"{duration:.3f}", "-i", source]
        vf = motion_filter(row.get("motion", "").strip(), frames)
    else:
        # 영상이 장면보다 짧으면 반복 재생합니다.
        cmd += ["-stream_loop", "-1", "-t", f"{duration:.3f}", "-i", source]
        vf = (f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
              f"fps={FPS}")
    if narration:
        cmd += ["-i", narration]
        af = f"[1:a]aresample=48000,apad,atrim=0:{duration:.3f}[a]"
    else:
        cmd += ["-f", "lavfi", "-t", f"{duration:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
        af = "[1:a]anull[a]"
    cmd += ["-filter_complex", f"[0:v]{vf},format=yuv420p[v];{af}",
            "-map", "[v]", "-map", "[a]", "-t", f"{duration:.3f}",
            "-c:v", "libx264", "-preset", "medium", "-crf", "18",
            "-c:a", "aac", "-b:a", "192k", "-ac", "2", out]
    run(cmd)
    return out, duration


def srt_time(t):
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_srt(rows, durations, path):
    """장면 자막을 SRT로 씁니다. | 로 나눈 줄은 장면 길이를 나눠 차례로 띄웁니다."""
    n, start, lines = 1, 0.0, []
    for row, dur in zip(rows, durations):
        parts = [p.strip() for p in row.get("subtitle", "").split("|") if p.strip()]
        for k, text in enumerate(parts):
            a = start + dur * k / len(parts)
            b = start + dur * (k + 1) / len(parts) - 0.1
            lines.append(f"{n}\n{srt_time(a)} --> {srt_time(b)}\n{text}\n")
            n += 1
        start += dur
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def main():
    p = argparse.ArgumentParser(description="장면표로 mp4 만들기")
    p.add_argument("scenes", help="scenes.csv 경로")
    p.add_argument("--bgm", help="배경음악 파일 (작업폴더 기준)")
    p.add_argument("--bgm-volume", type=float, default=0.12, help="배경음악 볼륨 (기본 0.12)")
    p.add_argument("--burn-subs", action="store_true", help="자막을 영상에 입힘 (기본은 .srt만 따로 만듦)")
    p.add_argument("--font", default="Malgun Gothic", help="입힐 자막 글꼴 (기본 맑은 고딕)")
    p.add_argument("--only", help="일부 장면만 미리보기: 예) 1-5")
    args = p.parse_args()

    if not shutil.which("ffmpeg"):
        raise SystemExit("ffmpeg를 찾을 수 없습니다. https://ffmpeg.org 에서 설치 후 PATH에 추가하세요.")

    scenes_path = os.path.abspath(args.scenes)
    base = os.path.dirname(scenes_path)
    with open(scenes_path, encoding="utf-8-sig", newline="") as f:
        rows = [r for r in csv.DictReader(f) if (r.get("source") or "").strip()]
    if args.only:
        a, _, b = args.only.partition("-")
        rows = rows[int(a) - 1:int(b or a)]
    if not rows:
        raise SystemExit("장면이 없습니다. scenes.csv의 source 열을 확인하세요.")

    out_dir = os.path.join(base, "output")
    os.makedirs(out_dir, exist_ok=True)
    name = os.path.splitext(os.path.basename(scenes_path))[0]
    final = os.path.join(out_dir, f"{name}.mp4")
    srt = os.path.join(out_dir, f"{name}.srt")

    with tempfile.TemporaryDirectory() as tmp:
        segs, durations = [], []
        for i, row in enumerate(rows, 1):
            print(f"[{i}/{len(rows)}] 장면 {row['id']} 만드는 중...")
            seg, dur = render_scene(row, base, tmp, i)
            segs.append(seg)
            durations.append(dur)

        write_srt(rows, durations, srt)
        concat_list = os.path.join(tmp, "list.txt")
        with open(concat_list, "w", encoding="utf-8") as f:
            f.writelines(f"file '{s}'\n" for s in segs)
        joined = os.path.join(tmp, "joined.mp4")
        run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
             "-i", concat_list, "-c", "copy", joined])

        total = sum(durations)
        cmd = ["ffmpeg", "-y", "-v", "error", "-i", joined]
        vf = "null"
        if args.burn_subs:
            # 경로 이스케이프 문제를 피하려고 자막을 임시 폴더에 복사해 상대경로로 씁니다.
            shutil.copy(srt, os.path.join(tmp, "subs.srt"))
            style = (f"FontName={args.font},FontSize=16,PrimaryColour=&H00FFFFFF,"
                     "BorderStyle=3,OutlineColour=&H80000000,Outline=1,Shadow=0,MarginV=40")
            vf = f"subtitles=subs.srt:force_style='{style}'"
        if args.bgm:
            cmd += ["-stream_loop", "-1", "-i", os.path.join(base, args.bgm)]
            af = (f"[1:a]volume={args.bgm_volume},afade=t=out:st={max(total-3,0):.2f}:d=3[m];"
                  "[0:a][m]amix=inputs=2:duration=first:normalize=0[a]")
        else:
            af = "[0:a]anull[a]"
        cmd += ["-filter_complex", f"[0:v]{vf}[v];{af}", "-map", "[v]", "-map", "[a]",
                "-t", f"{total:.3f}", "-c:v", "libx264", "-preset", "medium", "-crf", "18",
                "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", final]
        subprocess_cwd = tmp
        result = subprocess.run(cmd, cwd=subprocess_cwd, capture_output=True, text=True,
                                encoding="utf-8", errors="replace")
        if result.returncode != 0:
            sys.stderr.write(result.stderr[-3000:])
            raise SystemExit("최종 합치기 실패")

    m, s = divmod(int(total), 60)
    print(f"완성: {final}  ({m}분 {s}초, 장면 {len(rows)}개)")
    print(f"자막: {srt}")


if __name__ == "__main__":
    main()
