"""Where things that are not in the repository live.

SDT data packages (content images, style samples) unpack, from their authors' archives, with a long
inner path (home/mdisk/daigang/StyleWriting/data/CASIA_...). Put them under data/sdt/CASIA_CHINESE and
data/sdt/CASIA_ENGLISH (or set HOLOGRAPH_SDT_DATA); the archives' own layout under data/casia_zh_full and
data/casia_en is found too.
"""
import glob
import os
import shutil

SDT_DATA = os.environ.get("HOLOGRAPH_SDT_DATA", "data/sdt")
_ARCHIVE = {"CASIA_CHINESE": "data/casia_zh_full", "CASIA_ENGLISH": "data/casia_en"}


def sdt_data(name):
    """name: CASIA_CHINESE or CASIA_ENGLISH -> its directory"""
    short = os.path.join(SDT_DATA, name)
    if os.path.exists(short):
        return short
    return os.path.join(_ARCHIVE[name], "home/mdisk/daigang/StyleWriting/data", name)


def texbin():
    """the directory with xelatex: FN_TEXBIN, PATH, then the usual TeX Live / MacTeX places (also a
    texlive/ installed next to the repository)"""
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    cands = [os.environ.get("FN_TEXBIN")]
    w = shutil.which("xelatex")
    cands.append(os.path.dirname(w) if w else None)
    cands += ["/Library/TeX/texbin"]
    for pat in ("/usr/local/texlive/*/bin/*", "/opt/texlive/*/bin/*", os.path.expanduser("~/texlive/*/bin/*"),
                os.path.join(os.path.dirname(here), "texlive/bin/*")):
        cands += sorted(glob.glob(pat), reverse=True)
    executable = "xelatex.exe" if os.name == "nt" else "xelatex"
    for d in cands:
        if d and os.path.isfile(os.path.join(d, executable)):
            return d
    return None
