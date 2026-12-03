"""Bounded triage of the PAMF movies (USRDIR/movie/*.pam); nothing is re-encoded, nothing written to the game.

usage: python movies.py probe [--sheets]   one pass per file -> work/movies/movies_probe.tsv (+ work/movies/sheets/
                                           <name>.png: 12 evenly spaced frames, 4x3, for review; work files only)

PAMF = a 2048-byte header (magic PAMF0041, stream table from 0x88, 0x30 bytes per stream: type, ..., stream id,
private sub-id) followed by an MPEG-2 program stream. Here every movie has MPEG-2 video (type 0x02, stream e0)
and AC3 audio (type 0x81, private stream 1 sub-id 0x30; each payload starts with a 4-byte PAMF sub-header, then
the AC3 sync word 0x0B77). ffmpeg probes the body with `-f mpeg -skip_initial_bytes 2048`, but labels sub-id 0x30
dvd_subtitle, so the audio is demuxed here and probed as raw AC3.
Per file: size, SHA-256, PAMF stream table, duration and video format (ffprobe), audio format and silence
(ffmpeg silencedetect -45 dB / 1 s), and SHA-256 of the demuxed audio and video payloads (finds shared tracks).
"""
import hashlib, json, re, subprocess, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import paths  # noqa: E402

MOVIES = paths.USRDIR / "movie"
OUT = paths.WORK / "movies"
TYPES = {0x1b: "AVC", 0x02: "MPEG-2", 0xdc: "ATRAC3plus", 0x80: "LPCM", 0x81: "AC3", 0xdd: "user data"}


def pamf_streams(h):
    assert h[:8] == b"PAMF0041", "not a PAMF file"
    out, i = [], 0x88
    while i + 8 <= 0x800 and h[i] in TYPES:
        out.append(f"{TYPES[h[i]]}@{h[i + 4]:02x}{h[i + 5]:02x}")
        i += 0x30
    return out


def demux(body, audio_path):
    """Walk the program stream once; write the audio payloads (minus the 4-byte sub-header) to audio_path and
    return (audio packets, audio sha256, video sha256)."""
    ha, hv, n, i = hashlib.sha256(), hashlib.sha256(), 0, 0
    with open(audio_path, "wb") as o:
        while True:
            i = body.find(b"\x00\x00\x01", i)
            if i < 0 or i + 6 > len(body): break
            sid = body[i + 3]
            if sid == 0xba: i += 14 + (body[i + 13] & 7); continue
            if sid < 0xbb: i += 1; continue
            ln = int.from_bytes(body[i + 4:i + 6], "big")
            if sid in (0xbd, 0xe0):
                p = i + 9 + body[i + 8]
                if sid == 0xbd:
                    o.write(body[p + 4:i + 6 + ln]); ha.update(body[p + 4:i + 6 + ln]); n += 1
                else:
                    hv.update(body[p:i + 6 + ln])
            i += 6 + ln
    return n, ha.hexdigest(), hv.hexdigest()


def run(cmd): return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")


def probe(sheets):
    OUT.mkdir(parents=True, exist_ok=True); (OUT / "sheets").mkdir(exist_ok=True)
    rows = [["file", "bytes", "sha256", "pamf_streams", "duration_s", "video", "audio", "audio_packets", "silence_s",
             "audio_sha256", "video_sha256"]]
    for p in sorted(MOVIES.glob("*.pam")):
        data = p.read_bytes()  # at most ~400 MB, one file at a time
        streams = pamf_streams(data[:0x800])
        j = json.loads(run(["ffprobe", "-v", "error", "-f", "mpeg", "-skip_initial_bytes", "2048", "-show_streams",
                            "-show_format", "-of", "json", str(p)]).stdout or "{}")
        v = next((s for s in j.get("streams", []) if s.get("codec_type") == "video"), {})
        dur = float(j.get("format", {}).get("duration", 0) or 0)
        ac3 = OUT / "tmp_audio.ac3"
        npk, sha_a, sha_v = demux(data[0x800:], ac3)
        a = json.loads(run(["ffprobe", "-v", "error", "-f", "ac3", "-show_streams", "-of", "json", str(ac3)]).stdout or "{}")
        s = (a.get("streams") or [{}])[0]
        sd = run(["ffmpeg", "-hide_banner", "-f", "ac3", "-i", str(ac3), "-af", "silencedetect=n=-45dB:d=1", "-f", "null", "-"])
        sil = sum(float(x) for x in re.findall(r"silence_duration: ([0-9.]+)", sd.stderr))
        ac3.unlink(missing_ok=True)
        if sheets:
            run(["ffmpeg", "-v", "error", "-y", "-f", "mpeg", "-skip_initial_bytes", "2048", "-i", str(p), "-an", "-sn",
                 "-vf", f"fps={12 / dur:.6f},scale=320:180,tile=4x3", "-frames:v", "1", str(OUT / "sheets" / f"{p.stem}.png")])
        rows.append([p.name, str(len(data)), hashlib.sha256(data).hexdigest(), " ".join(streams), f"{dur:.2f}",
                     f"{v.get('codec_name')} {v.get('width')}x{v.get('height')} {v.get('avg_frame_rate')}",
                     f"{s.get('codec_name')} {s.get('channels')}ch {s.get('sample_rate')}Hz", str(npk), f"{sil:.1f}",
                     sha_a, sha_v])
        print("\t".join(rows[-1][:9]), flush=True)
    (OUT / "movies_probe.tsv").write_text("".join("\t".join(r) + "\n" for r in rows), encoding="utf-8")


if __name__ == "__main__":
    if sys.argv[1:2] == ["probe"]: probe("--sheets" in sys.argv)
    else: print(__doc__)
