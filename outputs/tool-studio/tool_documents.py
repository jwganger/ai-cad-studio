"""Render an explicitly selected document page for reference analysis."""
def pages(raw,page=1):
 import pypdfium2 as pdf
 from tool_visual import jpeg
 doc=pdf.PdfDocument(raw)
 try:
  page=int(page)
  if page<1 or page>len(doc):raise ValueError('Choose an existing PDF page')
  p=doc[page-1]
  try:
   scale=min(1.5,1024/max(p.get_size()));bitmap=p.render(scale=scale)
   try:return [jpeg(bitmap.to_pil())]
   finally:bitmap.close()
  finally:p.close()
 finally:doc.close()
