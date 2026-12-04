#!/usr/bin/env python3
"""letreiro: legendas animadas estilo reel a partir de SRT ou JSON do WhisperX.

Usa apenas a biblioteca padrao do Python. O ffmpeg so e necessario para
gravar a legenda no video (--video).
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

__version__ = "0.1.0"

SRT_TIME = re.compile(
    r"(\d+):(\d{2}):(\d{2})[,.](\d{1,3})\s*-->\s*(\d+):(\d{2}):(\d{2})[,.](\d{1,3})"
)
TAG = re.compile(r"<[^>]+>")


@dataclass
class Word:
    text: str
    start: float
    end: float


def _seconds(h, m, s, ms):
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms.ljust(3, "0")) / 1000


def spread_words(text, start, end):
    """Divide o intervalo entre as palavras, proporcional ao tamanho de cada uma."""
    tokens = text.split()
    if not tokens or end <= start:
        return []
    weights = [len(t) + 1 for t in tokens]
    total = sum(weights)
    words, elapsed = [], 0
    for token, weight in zip(tokens, weights):
        begin = start + (end - start) * elapsed / total
        elapsed += weight
        words.append(Word(token, begin, start + (end - start) * elapsed / total))
    return words


def parse_srt(content):
    """Retorna uma lista de frases; cada frase e uma lista de Word."""
    phrases = []
    for block in re.split(r"\n\s*\n", content.replace("\r\n", "\n").strip()):
        lines = block.split("\n")
        for index, line in enumerate(lines):
            match = SRT_TIME.search(line)
            if match:
                groups = match.groups()
                text = TAG.sub("", " ".join(lines[index + 1:]))
                words = spread_words(text, _seconds(*groups[:4]), _seconds(*groups[4:]))
                if words:
                    phrases.append(words)
                break
    return phrases


def parse_whisperx(content):
    """Le o JSON do WhisperX. Sem tempos por palavra, distribui pelo segmento."""
    phrases = []
    for segment in json.loads(content).get("segments", []):
        timed = segment.get("words") or []
        if timed and all("start" in w and "end" in w for w in timed):
            words = [Word(w["word"].strip(), float(w["start"]), float(w["end"]))
                     for w in timed if w["word"].strip()]
        else:
            words = spread_words(segment.get("text", ""),
                                 float(segment["start"]), float(segment["end"]))
        if words:
            phrases.append(words)
    return phrases


def group_words(phrases, max_words):
    """Quebra cada frase em blocos curtos, sem misturar frases diferentes."""
    return [phrase[i:i + max_words]
            for phrase in phrases
            for i in range(0, len(phrase), max_words)]


def ass_time(seconds):
    total = max(0, round(seconds * 100))
    hours, total = divmod(total, 360000)
    minutes, total = divmod(total, 6000)
    secs, centis = divmod(total, 100)
    return f"{hours}:{minutes:02d}:{secs:02d}.{centis:02d}"


def ass_color(hex_color):
    """#RRGGBB para o formato &HBBGGRR& do ASS."""
    match = re.fullmatch(r"#?([0-9a-fA-F]{2})([0-9a-fA-F]{2})([0-9a-fA-F]{2})", hex_color)
    if not match:
        raise ValueError(f"cor invalida: {hex_color!r} (use #RRGGBB)")
    red, green, blue = match.groups()
    return f"&H{blue}{green}{red}&".upper()


def escape(text):
    # Chaves e barra invertida sao comandos no ASS.
    return text.replace("\\", "/").replace("{", "(").replace("}", ")")


def build_ass(phrases, width=1080, height=1920, max_words=3, highlight="#FFD400",
              font="Arial", size=None, position="bottom", uppercase=True):
    if max_words < 1:
        raise ValueError("max_words precisa ser 1 ou mais")
    size = size or round(min(width, height) * 0.08)
    alignment = {"top": 8, "center": 5, "bottom": 2}[position]
    margin_v = 0 if position == "center" else round(height * 0.18)
    margin_h = round(width * 0.06)
    outline = max(2, round(size * 0.09))
    accent = ass_color(highlight)

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Base,{font},{size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,{outline},2,{alignment},{margin_h},{margin_h},{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events = []
    groups = group_words(phrases, max_words)
    for number, group in enumerate(groups):
        next_start = groups[number + 1][0].start if number + 1 < len(groups) else None
        for active, word in enumerate(group):
            if active + 1 < len(group):
                end = group[active + 1].start
            else:
                end = word.end if next_start is None else min(word.end, next_start)
            if ass_time(end) == ass_time(word.start):
                continue
            parts = []
            for index, item in enumerate(group):
                text = escape(item.text.upper() if uppercase else item.text)
                if index == active:
                    text = (f"{{\\c{accent}\\fscx100\\fscy100"
                            f"\\t(0,90,\\fscx112\\fscy112)}}{text}{{\\r}}")
                parts.append(text)
            events.append(f"Dialogue: 0,{ass_time(word.start)},{ass_time(end)},"
                          f"Base,,0,0,0,,{' '.join(parts)}")
    return header + "\n".join(events) + "\n"


def video_size(video):
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=width,height:stream_side_data=rotation", "-of", "json", str(video)],
        capture_output=True, text=True, check=True)
    stream = json.loads(result.stdout)["streams"][0]
    width, height = stream["width"], stream["height"]
    rotation = next((d["rotation"] for d in stream.get("side_data_list", [])
                     if "rotation" in d), 0)
    if abs(int(rotation)) % 180 == 90:
        width, height = height, width
    return width, height


def burn(video, ass_text, output):
    with tempfile.TemporaryDirectory() as folder:
        # Nome relativo evita o escape de "C:" no filtro do ffmpeg no Windows.
        (Path(folder) / "legenda.ass").write_text(ass_text, encoding="utf-8")
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-i", str(video.resolve()),
             "-vf", "ass=legenda.ass", "-c:a", "copy", str(output.resolve())],
            cwd=folder, check=True)


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="letreiro", description="Legendas animadas estilo reel.")
    parser.add_argument("legenda", type=Path, help="arquivo .srt ou .json do WhisperX")
    parser.add_argument("-v", "--video", type=Path, help="video onde gravar a legenda")
    parser.add_argument("-o", "--output", type=Path, help="saida (.ass, ou video com --video)")
    parser.add_argument("--max-words", type=int, default=3, help="palavras por bloco (3)")
    parser.add_argument("--highlight", default="#FFD400", help="cor da palavra ativa")
    parser.add_argument("--font", default="Arial")
    parser.add_argument("--size", type=int, help="tamanho da fonte")
    parser.add_argument("--position", choices=["top", "center", "bottom"], default="bottom")
    parser.add_argument("--keep-case", action="store_true", help="nao converter para maiusculas")
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args(argv)

    try:
        content = args.legenda.read_text(encoding="utf-8-sig")
        parse = parse_whisperx if args.legenda.suffix.lower() == ".json" else parse_srt
        phrases = parse(content)
        if not phrases:
            raise ValueError("nenhuma fala encontrada na legenda")
        width, height = 1080, 1920
        if args.video:
            if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
                raise ValueError("ffmpeg e ffprobe precisam estar no PATH")
            if not args.video.is_file():
                raise ValueError(f"video nao encontrado: {args.video}")
            width, height = video_size(args.video)
        ass_text = build_ass(
            phrases, width, height, args.max_words, args.highlight, args.font,
            args.size, args.position, not args.keep_case)
        if args.video:
            output = args.output or args.video.with_name(args.video.stem + "_legendado.mp4")
            if output.resolve() == args.video.resolve():
                raise ValueError("a saida nao pode ser o proprio video de entrada")
            burn(args.video, ass_text, output)
        else:
            output = args.output or args.legenda.with_suffix(".ass")
            if output.resolve() == args.legenda.resolve():
                raise ValueError("a saida nao pode ser o proprio arquivo de entrada")
            output.write_text(ass_text, encoding="utf-8")
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        print(f"letreiro: erro: {error}", file=sys.stderr)
        return 1
    print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
