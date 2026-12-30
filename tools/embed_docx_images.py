# -*- coding: utf-8 -*-
"""把 docx 里的外链图片改为内嵌（r:link -> r:embed），避免发给他人后图片丢失。"""
import os, re, sys, shutil, zipfile, urllib.parse

src = sys.argv[1]
bak = src + ".bak-link"
if not os.path.exists(bak):
    shutil.copy2(src, bak)

zin = zipfile.ZipFile(src)
parts = {n: zin.read(n) for n in zin.namelist()}
zin.close()

xml = parts["word/document.xml"].decode("utf-8")
rels = parts["word/_rels/document.xml.rels"].decode("utf-8")
ct = parts["[Content_Types].xml"].decode("utf-8")

links = re.findall(r'r:link="(rId\d+)"', xml)
print("外链图片:", links)
if not links:
    print("无需处理")
    sys.exit(0)

if 'Extension="png"' not in ct and 'Extension="PNG"' not in ct:
    ct = ct.replace("</Types>", '<Default Extension="png" ContentType="image/png"/></Types>')
    parts["[Content_Types].xml"] = ct.encode("utf-8")
    print("已补 png 内容类型")

n = 0
for rid in links:
    m = re.search(r'<Relationship Id="%s"[^>]*Target="([^"]+)"[^>]*/>' % rid, rels)
    if not m:
        print("关系缺失", rid); continue
    target = m.group(1)
    path = urllib.parse.unquote(target.replace("file:///", "").replace("/", os.sep))
    print(rid, "->", path, os.path.exists(path))
    if not os.path.exists(path):
        print("源图不存在，跳过"); continue
    n += 1
    name = "media/image%d.png" % n
    parts["word/" + name] = open(path, "rb").read()
    newrel = '<Relationship Id="%s" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="%s"/>' % (rid, name)
    rels = rels.replace(m.group(0), newrel)
    xml = xml.replace('r:link="%s"' % rid, 'r:embed="%s"' % rid)

parts["word/document.xml"] = xml.encode("utf-8")
parts["word/_rels/document.xml.rels"] = rels.encode("utf-8")

out = src
tmp = src + ".tmp"
zo = zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED)
for name in ["[Content_Types].xml"] + [x for x in parts if x != "[Content_Types].xml"]:
    zo.writestr(name, parts[name])
zo.close()
os.replace(tmp, out)
print("完成，内嵌图片数:", n)
