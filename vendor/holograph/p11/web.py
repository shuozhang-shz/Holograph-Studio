"""P11: write the sheet definitions (p11.sheets) into the web sheet (glyphsheet/index.html, between
the /*SHEETS*/ markers). The page then offers every sheet (?sheet=long_en ...); without
?sheet it is short_zh, and ?sheet=p3 is the original P3 sheet (its own database collection).

  python3 -m p11.web
"""
import json
import re

from p11.sheets import SHEETS, TITLE

PAGE = "glyphsheet/index.html"


def main():
    s = open(PAGE, encoding="utf-8").read()
    js = json.dumps(SHEETS, ensure_ascii=False, separators=(",", ":"))
    names = json.dumps(TITLE, ensure_ascii=False)
    s = re.sub(r"/\*SHEETS\*/.*?/\*/SHEETS\*/", lambda m: f"/*SHEETS*/{js}/*/SHEETS*/", s, flags=re.S)
    s = re.sub(r"/\*NAMES\*/.*?/\*/NAMES\*/", lambda m: f"/*NAMES*/{names}/*/NAMES*/", s, flags=re.S)
    open(PAGE, "w", encoding="utf-8").write(s)
    print(PAGE, f"{len(SHEETS)} sheets")


if __name__ == "__main__":
    main()
