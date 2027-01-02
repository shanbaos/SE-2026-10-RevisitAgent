import sys, os
sys.path.insert(0, os.path.abspath("tools"))
import md2docx
root = os.path.abspath(".")
src = os.path.join(root, "docs", "01-需求规格说明.md")
out = os.path.join(root, "转档试跑", "01-需求规格说明.docx")
pages, words = md2docx.convert(src, out, os.path.join(root, "转档试跑"))
print("pages=%s words=%s -> %s" % (pages, words, out))
