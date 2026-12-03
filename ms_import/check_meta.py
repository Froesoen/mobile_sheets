# Zeigt die Metadaten einer PDF (Info-Dictionary und XMP). Aufruf: python check_meta.py datei.pdf
import sys
from pypdf import PdfReader

r = PdfReader(sys.argv[1])
print("Info-Dictionary:")
for k, v in (r.metadata or {}).items():
    print("  ", k, "=", v)
root = r.trailer["/Root"]
if "/Metadata" in root:
    print("XMP:")
    print(root["/Metadata"].get_object().get_data().decode("utf-8", "replace"))
else:
    print("XMP: nicht vorhanden")
