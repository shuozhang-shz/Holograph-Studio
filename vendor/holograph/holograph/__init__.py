"""holograph：把 Markdown / LaTeX 写的作业解答写成像手写的 PDF 或照片。

命令行入口是 `holograph`（或 `python -m holograph`），见 holograph.cli。
这个包只是一层外壳：真正干活的是仓库里的 p1、p2、p3、p6–p11 等模块，
它们用相对路径读 data/、runs/、third_party/，所以命令会先切到仓库根目录再运行。
"""
__version__ = "0.1.0"
