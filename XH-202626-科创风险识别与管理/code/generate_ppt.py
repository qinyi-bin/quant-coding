# -*- coding: utf-8 -*-
"""汇报PPT（16:9 PDF）生成：HTML slides → WeasyPrint。"""
from common import BASE_DIR, FIG_DIR, REPORT_DIR

DOCS = BASE_DIR / "docs"

CSS = """
@page { size: 338mm 190mm; margin: 0; }
* { box-sizing: border-box; margin: 0; padding: 0; }
body { font-family: "WenQuanYi Micro Hei", "Droid Sans Fallback", sans-serif; color: #213047; }
.slide { width: 338mm; height: 190mm; padding: 14mm 18mm; page-break-after: always;
  background: #f7f9fc; position: relative; overflow: hidden; }
.slide h1 { font-size: 21pt; color: #0f2350; margin-bottom: 9mm;
  border-bottom: 3px solid #2a6bb5; padding-bottom: 3mm; }
.slide.cover { background: linear-gradient(150deg, #0f2350 0%, #1d4380 55%, #2a6bb5 100%);
  color: #fff; display: flex; flex-direction: column; justify-content: center;
  padding: 20mm 30mm; }
.cover .badge { font-size: 10.5pt; border: 1px solid rgba(255,255,255,.5);
  display: inline-block; padding: 3px 14px; border-radius: 14px; color: #d8e6f7;
  align-self: flex-start; margin-bottom: 16mm; }
.cover h1 { font-size: 34pt; border: none; color: #fff; line-height: 1.4; margin-bottom: 4mm; }
.cover h2 { font-size: 17pt; font-weight: normal; color: #cfe0f5; margin-bottom: 8mm; }
.cover .line { width: 60mm; height: 3px; background: #6fb1ff; margin: 6mm 0 10mm; }
.cover .sub { font-size: 12.5pt; color: #d8e6f7; line-height: 2; }
.cover .team { margin-top: 14mm; font-size: 12pt; color: #aac6e8; }
.cols { display: flex; gap: 8mm; }
.col { flex: 1; display: flex; flex-direction: column; gap: 6mm; }
.cols3 { display: flex; gap: 7mm; }
.cols3 .card { flex: 1; }
.card { border-radius: 4mm; padding: 7mm 8mm; font-size: 12.5pt; line-height: 1.75;
  background: #fff; border-top: 4mm solid #999; box-shadow: 0 1mm 3mm rgba(15,35,80,.10); }
.card.red { border-top-color: #E64B35; } .card.blue { border-top-color: #2a6bb5; }
.card.orange { border-top-color: #E67E22; } .card.green { border-top-color: #00A087; }
.card i { color: #555; font-size: 11pt; }
.foot { position: absolute; bottom: 9mm; left: 18mm; right: 18mm; font-size: 11.5pt;
  color: #1d4380; background: #e8f0fa; border-left: 4px solid #2a6bb5;
  padding: 3mm 5mm; border-radius: 1mm; }
.flow { display: flex; align-items: stretch; gap: 4mm; margin-top: 6mm; }
.fbox { flex: 1; border-radius: 4mm; color: #fff; padding: 7mm 6mm; text-align: center;
  font-size: 14.5pt; font-weight: bold; line-height: 1.5; display: flex;
  flex-direction: column; justify-content: center; }
.fbox span { font-size: 11pt; font-weight: normal; margin-top: 4mm; line-height: 1.8;
  color: rgba(255,255,255,.92); }
.fbox.a { background: #E64B35; } .fbox.b { background: #2a6bb5; }
.fbox.c { background: #00A087; } .fbox.d { background: #3C5488; }
.arrow { align-self: center; font-size: 22pt; color: #8aa5c8; font-weight: bold; }
.imgrow { display: flex; gap: 8mm; align-items: center; }
.imgrow img { border-radius: 2mm; background: #fff; box-shadow: 0 1mm 3mm rgba(15,35,80,.12); }
.imgcenter { text-align: center; }
.imgcenter img { border-radius: 2mm; background: #fff; box-shadow: 0 1mm 3mm rgba(15,35,80,.12); }
.sidebox { flex: 1; font-size: 12.5pt; line-height: 2.0; }
.sidebox p { margin-bottom: 3mm; }
.big { font-size: 17pt; color: #E64B35; }
table.t { width: 100%; border-collapse: collapse; font-size: 12pt; margin-top: 2mm; }
table.t th { background: #1d4380; color: #fff; padding: 4mm 5mm; text-align: left; }
table.t td { border: 1px solid #c9d6e8; padding: 3.6mm 5mm; background: #fff; }
td.c1 { border-left: 4mm solid #E64B35; font-weight: bold; }
td.c2 { border-left: 4mm solid #4DBBD5; font-weight: bold; }
td.c3 { border-left: 4mm solid #00A087; font-weight: bold; }
td.c4 { border-left: 4mm solid #3C5488; font-weight: bold; }
td.c5 { border-left: 4mm solid #F39B7F; font-weight: bold; }
td.c6 { border-left: 4mm solid #8491B4; font-weight: bold; }
"""


def main():
    slides = (DOCS / "ppt_slides.html").read_text(encoding="utf-8")
    slides = slides.replace("FIGDIR", FIG_DIR.as_uri())
    html = (f"<!DOCTYPE html><html lang='zh'><head><meta charset='utf-8'>"
            f"<title>XH-202626 汇报PPT</title></head><body>{slides}</body></html>")
    (REPORT_DIR / "汇报PPT.html").write_text(html, encoding="utf-8")

    from weasyprint import CSS as WCSS
    from weasyprint import HTML
    pdf_path = REPORT_DIR / "XH-202626-科创企业特有风险的识别与管理-汇报PPT.pdf"
    HTML(string=html, base_url=str(BASE_DIR)).write_pdf(
        str(pdf_path), stylesheets=[WCSS(string=CSS)])
    print(f"[ppt] 汇报PPT(PDF)已生成: {pdf_path}")
    print(f"[ppt] 大小: {pdf_path.stat().st_size / 1024 / 1024:.2f} MB")


if __name__ == "__main__":
    main()
