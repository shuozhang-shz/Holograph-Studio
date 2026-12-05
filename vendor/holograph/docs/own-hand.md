# Your own hand · 用自己的字迹

A profile is built from handwriting you give it: homework PDFs you wrote on an iPad, a filled glyph sheet, or both. It is then used like a preset: `holograph render hw.md --hand <name>`.

建档用你自己给的手写：iPad 上写的作业 PDF、填好的收集单，或两者都给。建好后像预设一样用：`holograph render hw.md --hand <名字>`。

## 1. What you need · 需要什么

- An **NVIDIA GPU** with a CUDA build of PyTorch: `pip install -e .[gpu]` (install the CUDA wheel from [pytorch.org](https://pytorch.org) first).
- The **SDT code and checkpoints** from [github.com/dailenson/SDT](https://github.com/dailenson/SDT) (MIT): put the code in `third_party/sdt/` (or set `FN_SDT`), with
  - `third_party/sdt/model_zoo/Chinese/checkpoint-iter199999.pth` (Chinese model),
  - `data/sdt_en/checkpoint-iter91999.pth` (English model),
  - SDT's content files: `data/sdt/CASIA_CHINESE/Chinese_content.pkl` and `data/sdt/CASIA_ENGLISH/English_content.pkl` (or set `HOLOGRAPH_SDT_DATA`).
- **Our recognisers** (non-commercial research use, see [DATA_LICENSE.md](../DATA_LICENSE.md)): download `holograph-models-v1.tar.gz` from the [`data-v1` release](https://github.com/Feynman724/holograph/releases/tag/data-v1) and unpack it in the repository (`tar xzf holograph-models-v1.tar.gz`), which gives `runs/b2/recog.pt`, `runs/b2/recog_eval.pt` and `data/p3/casia_char_freq.json`.

`holograph profile` checks all of this first and says what is missing and where it goes.

## 2. From homework PDFs · 交作业 PDF

```bash
holograph profile --pdfs my_homework/ --name alice                  # fast: minutes, no fine-tuning
holograph profile --pdfs my_homework/ --name alice --mode quality --force   # fine-tunes on your strokes, < 30 min
```

- Exports from Notes / PencilKit, GoodNotes, Notability and most Android apps are read: one filled outline per stroke, stroked paths, several strokes in one path, or a whole page as an image. Highlighter is ignored.
- Chinese needs **a few hundred of your characters** before the result looks like you; more homework, better. Homework with no Chinese works too: Chinese then comes from the preset closest to your digits.

## 3. From the glyph sheet · 填收集单

The sheet fills in what homework rarely has: letters, digits, Greek letters and symbols.

```bash
holograph sheet --out sheets/          # blank sheets: PDFs and a web page; you may send them to others
```

| Sheet · 表 | Contents · 内容 | Time · 用时 |
|---|---|---|
| short (zh / en) | 15 Chinese characters (zh only), digits twice, 15 lower-case letters, 14 symbols, two lines of free writing | ~5 min |
| long (zh / en) | 30 Chinese characters (zh only), digits, all letters, 25 Greek letters, 45 symbols, 3 formulas, free writing, 2 check lines | ~15 min |

Three ways to fill it · 三种填法:

1. **On an iPad** (best): open the PDF in GoodNotes / Notability, write, export a PDF.
2. **On paper**: print, write, photograph or scan each page flat; the small square on each page is its page number, so order does not matter.
3. **In a browser** on a tablet: open the web page (`?sheet=short_zh`, `long_zh`, `short_en`, `long_en`), write, then "Download my writing" for a JSON file.

```bash
holograph profile --sheet filled.pdf --name alice
holograph profile --sheet 1.jpg 2.jpg 3.jpg --name alice
holograph profile --sheet holograph_short_zh.json --name alice
```

## Privacy · 隐私

Your homework, sheets and profile stay on your machine: `data/p3/<name>` and `data/p11/export/<name>`, both ignored by git. To remove a profile, delete those two folders. A sheet someone else fills is used only to build **their** hand: never for training or evaluation.

你的作业、收集单和字迹档案只留在自己的机器上（`data/p3/<名字>`、`data/p11/export/<名字>`，git 已忽略），删掉这两个目录即可删除。别人填的收集单只用来做他自己的字迹，不用于训练或评测。
