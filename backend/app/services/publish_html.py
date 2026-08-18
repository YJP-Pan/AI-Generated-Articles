"""把文章轉成可直接發布的 HTML。

輸出兩種形式：
  fragment  只有文章本體，貼進既有 CMS 用
  page      完整獨立頁面，含 <head>、meta、JSON-LD、內嵌 CSS，可直接上架

GEO 的關鍵在這裡落地：FAQ 會同時輸出成可讀內容與 FAQPage 結構化資料，
生成式搜尋引擎才抓得到問答對。只寫在 Markdown 裡它們讀不到。
"""

from __future__ import annotations

import html
import json
import re

import markdown as md

from ..models import Article, BrandProfile

# Writer 會在內文標 [EVIDENCE:key]，轉成可辨識的行內標記
EVIDENCE_RE = re.compile(r"\[EVIDENCE:([^\]]+)\]")

PAGE_CSS = """
/* 樣式取自 lionic.com 的文章頁（zh-tw/news/…），數值直接來自他們的 main.css：
   內文 line-height 2.5em、letter-spacing .03em、連結 #2563eb、
   表格 #f9fafb 表頭配 #f8f8ff 斑馬紋、程式碼 #f5f6f8 底。
   刻意不做深色模式 —— 這份 HTML 是要上架到 lionic.com，那邊只有淺色。 */
:root {
  color-scheme: light;
  --navy: #072b73;        /* 品牌深藍 */
  --blue: #0071f9;        /* 品牌亮藍 */
  --blue-soft: #d5e8f5;   /* 淺藍底 */
  --yellow: #ffdd02;      /* 品牌黃 */
  --ink: #1a1a1a;
  --body: #374151;
  --muted: #6b7280;
  --line: #e5e7eb;
  --surface: #f9fafb;
  --code-bg: #f5f6f8;
}

* { box-sizing: border-box; }

body {
  margin: 0;
  background: #fff;
  color: var(--body);
  font-family: "Open Sans", -apple-system, BlinkMacSystemFont, "Segoe UI",
               "Noto Sans TC", "PingFang TC", "Microsoft JhengHei", sans-serif;
  -webkit-font-smoothing: antialiased;
}

.wrap {
  max-width: 860px;
  margin: 0 auto;
  padding: 56px 20px 96px;
}

/* ---- 標題與日期列 ---- */

.hero-title {
  margin: 0 0 16px;
  color: var(--ink);
  font-size: 2rem;
  font-weight: 600;
  line-height: 1.35;
  letter-spacing: .01em;
}
@media (min-width: 768px) { .hero-title { font-size: 2.5rem; } }

.post-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 24px;
  margin: 0 0 40px;
  padding-bottom: 24px;
  border-bottom: 1px solid var(--line);
  color: var(--muted);
  font-size: .875rem;
}
.post-meta span { display: inline-flex; align-items: center; gap: 6px; }

/* ---- 內文 ---- */

.markdown {
  letter-spacing: .03em;
  color: var(--body);
  font-size: 1rem;
  line-height: 2.5em;   /* Lionic 的行高就是這麼鬆，是他們版面的識別特徵 */
}

.markdown h1, .markdown h2, .markdown h3, .markdown h4 {
  color: var(--ink);
  margin: 2rem 0 1rem;
  font-weight: 600;
  line-height: 1.5;
  letter-spacing: 0;
}
.markdown h2 { font-size: 1.5rem; }
.markdown h3 { font-size: 1.25rem; }
.markdown h4 { font-size: 1.125rem; }
@media (min-width: 768px) {
  .markdown h2 { font-size: 1.75rem; }
  .markdown h3 { font-size: 1.375rem; }
}

/* 第一個 h2 緊接在日期列下方，不需要再推開 */
.markdown > h2:first-child { margin-top: 0; }

.markdown p { margin: 0 0 1.5rem; }
.markdown strong { font-weight: 600; color: #111827; }
.markdown em { font-style: italic; }

.markdown a { color: #2563eb; text-decoration: none; }
.markdown a:hover { text-decoration: underline; }

.markdown ul, .markdown ol { margin: 1.5rem 0; padding-left: 1.75rem; }
.markdown ul { list-style: outside disc; }
.markdown ol { list-style: outside decimal; }
.markdown li { margin-bottom: 1rem; word-break: break-word; }

.markdown blockquote {
  margin: 1rem 0;
  padding-left: 1rem;
  border-left: 4px solid var(--line);
  color: var(--muted);
  font-style: italic;
}

.markdown code {
  background: #f3f4f6;
  border-radius: .25rem;
  padding: .125rem .25rem;
  font-family: Monaco, Menlo, "Ubuntu Mono", monospace;
  font-size: .875rem;
}
.markdown pre {
  background: var(--code-bg);
  border-radius: .5rem;
  margin: 0 0 1rem;
  padding: 1.5rem;
  max-width: 100%;
  overflow-x: auto;
  line-height: 1.7;
}
.markdown pre code { background: transparent; padding: 0; color: inherit; }

.markdown img { border-radius: .5rem; max-width: 100%; height: auto; margin: 1rem 0; }
.markdown hr { border: none; border-top: 1px solid var(--line); margin: 2rem 0; }

/* ---- 表格：外框圓角 + 斑馬紋，寬表格自己捲 ---- */

.table-wrapper {
  border: 1px solid var(--line);
  border-radius: .5rem;
  width: 100%;
  margin-bottom: 1rem;
  overflow: auto;
}
.table-wrapper table { border-collapse: collapse; border: none; min-width: 100%; margin: 0; }
.table-wrapper th, .table-wrapper td {
  border: 1px solid var(--line);
  padding: .75rem 1rem;
  text-align: left;
  vertical-align: top;
  line-height: 1.7;
}
.table-wrapper th { background: var(--surface); font-weight: 600; white-space: nowrap; }
.table-wrapper tr:nth-child(odd) { background: #fff; }
.table-wrapper tr:nth-child(2n) { background: #f8f8ff; }
.table-wrapper tr:hover { background: #f3f4f6; }

/* ---- 摘要 ---- */

.tldr {
  margin: 0 0 2rem;
  padding: 20px 24px;
  background: var(--blue-soft);
  border-left: 4px solid var(--navy);
  border-radius: .5rem;
  line-height: 2;
}
.tldr strong {
  display: block;
  margin-bottom: 6px;
  color: var(--navy);
  font-size: .8125rem;
  font-weight: 700;
  letter-spacing: .08em;
  text-transform: uppercase;
}
.tldr p { margin: 0; }

/* ---- 佐證標記 ---- */

.evidence {
  display: inline-block;
  margin-left: 4px;
  padding: 1px 6px;
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 4px;
  color: var(--muted);
  font-family: Monaco, Menlo, "Ubuntu Mono", monospace;
  font-size: .75rem;
  vertical-align: middle;
}

/* ---- FAQ ---- */

.faq { margin-top: 3rem; padding-top: 2rem; border-top: 1px solid var(--line); }
.faq h2 { margin-top: 0; }
.faq details {
  border: 1px solid var(--line);
  border-radius: .5rem;
  margin-bottom: 10px;
  padding: 14px 18px;
}
.faq summary { cursor: pointer; font-weight: 600; color: var(--ink); line-height: 1.7; }
.faq details[open] summary { margin-bottom: 10px; }
.faq p { margin: 0; }

/* ---- 資料來源 ---- */

.sources { margin-top: 3rem; padding-top: 2rem; border-top: 1px solid var(--line); }
.sources h2 { margin-top: 0; }
.sources ol { margin: 0; padding-left: 1.75rem; }
.sources li { margin-bottom: 1rem; line-height: 1.9; }

/* ---- 文末關於 Lionic ---- */

.post-about {
  margin-top: 3rem;
  padding: 24px 28px;
  background: var(--surface);
  border-radius: .5rem;
  border-top: 3px solid var(--yellow);
  line-height: 2;
}
.post-about p { margin: 0 0 .75rem; }
.post-about p:last-child { margin-bottom: 0; }
.post-about strong { color: var(--navy); }

@media print {
  .wrap { max-width: none; padding: 0; }
  .faq details { break-inside: avoid; }
}
"""


def strip_evidence_markers(body_md: str) -> str:
    """把 [EVIDENCE:key] 從內文移除。

    這些標記是 Writer 與查核之間的內部溝通，不是給讀者看的。
    任何要交出去的純文字版本（複製貼上、社群、電子報）都得先過這一關 ——
    HTML 版是把它們轉成行內標記，不是留著。
    """
    return re.sub(r"[ \t]*" + EVIDENCE_RE.pattern, "", body_md or "")


def _md_to_html(body_md: str) -> str:
    """Markdown → HTML。

    [EVIDENCE:key] 一律移除，不轉成可見標記 —— 這是 Writer 與查核之間的
    內部溝通，讀者看到只會以為是壞掉的模板變數。要追查主張對應哪份證據，
    在文章詳情頁的「證據」分頁看，那裡本來就有完整對照。
    """
    rendered = md.markdown(
        strip_evidence_markers(body_md),
        extensions=["extra", "sane_lists", "nl2br"],
        output_format="html",
    )
    # 表格外面包一層捲動容器（lionic.com 的做法）——
    # 欄位多的表在手機上會把整頁撐寬，讓表格自己捲比較好。
    return re.sub(
        r"<table>(.*?)</table>",
        r'<div class="table-wrapper"><table>\1</table></div>',
        rendered,
        flags=re.DOTALL,
    )


def _faq_section(geo_pack: dict) -> str:
    faq = geo_pack.get("faq") or []
    if not faq:
        return ""
    items = "\n".join(
        f"    <details>\n"
        f"      <summary>{html.escape(str(f.get('question', '')))}</summary>\n"
        f"      <p>{html.escape(str(f.get('answer', '')))}</p>\n"
        f"    </details>"
        for f in faq
    )
    return f'  <section class="faq">\n    <h2>常見問題</h2>\n{items}\n  </section>'


def _sources_section(evidence_pack: dict) -> str:
    sources = (evidence_pack.get("technical_sources") or []) + (
        evidence_pack.get("research_sources") or []
    )
    seen, rows = set(), []
    for s in sources:
        url = s.get("url")
        if not url or url in seen:
            continue
        seen.add(url)
        name = html.escape(str(s.get("name") or url))
        rows.append(f'      <li><a href="{html.escape(url)}" rel="noopener">{name}</a></li>')
    if not rows:
        return ""
    return (
        '  <section class="sources">\n    <h2>資料來源</h2>\n    <ul>\n'
        + "\n".join(rows)
        + "\n    </ul>\n  </section>"
    )


def _faq_schema(geo_pack: dict) -> dict | None:
    """FAQPage 結構化資料。§17.4 的 FAQ 只寫在內文，生成式引擎讀不到。"""
    faq = geo_pack.get("faq") or []
    if not faq:
        return None
    return {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [
            {
                "@type": "Question",
                "name": f.get("question", ""),
                "acceptedAnswer": {"@type": "Answer", "text": f.get("answer", "")},
            }
            for f in faq
        ],
    }


def render_fragment(article: Article) -> str:
    """只有文章本體，貼進既有 CMS 用。"""
    parts = []
    if article.tldr:
        parts.append(
            f'<div class="tldr"><strong>TL;DR</strong><p>{html.escape(article.tldr)}</p></div>'
        )
    parts.append(f'<div class="markdown">\n{_md_to_html(article.body_md)}\n</div>')
    faq = _faq_section(article.geo_pack or {})
    if faq:
        parts.append(faq.strip())
    # Writer 的章節結構本來就含「資料來源」，再補一段會變成同一頁出現兩次
    if not re.search(r"^#{1,3}\s*(資料來源|參考資料|Sources?)\s*$", article.body_md or "", re.M):
        sources = _sources_section(article.evidence_pack or {})
        if sources:
            parts.append(sources.strip())
    return "\n\n".join(parts)


def render_page(article: Article, brand: BrandProfile | None = None) -> str:
    """完整獨立頁面，可直接上架。"""
    seo = article.seo_pack or {}
    title = seo.get("seo_title") or article.title
    description = seo.get("meta_description") or (article.tldr or "")[:155]
    site_name = (brand.name if brand and brand.name else "") or "Blog"
    website = brand.website if brand and brand.website else ""
    canonical = f"{website.rstrip('/')}/blog/{article.slug}" if website else ""

    published = article.published_at or article.created_at
    modified = article.updated_at

    # Article schema 用資料庫已存的，補上 canonical 與作者
    schema = dict(article.structured_data or {})
    schema.setdefault("@context", "https://schema.org")
    schema.setdefault("@type", "TechArticle")
    schema["headline"] = title
    schema["description"] = description
    if canonical:
        schema["mainEntityOfPage"] = {"@type": "WebPage", "@id": canonical}
    if site_name:
        schema["author"] = {"@type": "Organization", "name": site_name}
        schema["publisher"] = {"@type": "Organization", "name": site_name}

    schemas = [schema]
    faq_schema = _faq_schema(article.geo_pack or {})
    if faq_schema:
        schemas.append(faq_schema)

    schema_tags = "\n".join(
        f'  <script type="application/ld+json">\n{json.dumps(s, ensure_ascii=False, indent=2)}\n  </script>'
        for s in schemas
    )

    keywords = ", ".join(
        filter(None, [seo.get("primary_keyword", "")] + list(seo.get("secondary_keywords") or []))
    )

    head_extra = []
    if canonical:
        head_extra.append(f'  <link rel="canonical" href="{html.escape(canonical)}" />')
        head_extra.append(f'  <meta property="og:url" content="{html.escape(canonical)}" />')
    if keywords:
        head_extra.append(f'  <meta name="keywords" content="{html.escape(keywords)}" />')
    if site_name:
        head_extra.append(f'  <meta property="og:site_name" content="{html.escape(site_name)}" />')

    # lionic.com 的日期列是「日期 + 閱讀時間」兩項，各自帶一個小圖示。
    # 中文閱讀速度抓每分鐘 400 字。
    meta_items = []
    if published:
        meta_items.append(
            f'<span><svg width="14" height="14" viewBox="0 0 16 16" fill="none" '
            f'stroke="currentColor" stroke-width="1.4" aria-hidden="true">'
            f'<rect x="2" y="3" width="12" height="11" rx="1.5"/>'
            f'<path d="M2 6.5h12M5.5 1.8v2.4M10.5 1.8v2.4"/></svg>'
            f'<time datetime="{published.date().isoformat()}">'
            f'{published.strftime("%Y-%m-%d")}</time></span>'
        )
    if article.word_count:
        minutes = max(1, round(article.word_count / 400))
        meta_items.append(
            f'<span><svg width="14" height="14" viewBox="0 0 16 16" fill="none" '
            f'stroke="currentColor" stroke-width="1.4" aria-hidden="true">'
            f'<circle cx="8" cy="8" r="6.2"/><path d="M8 4.4V8l2.4 1.6"/></svg>'
            f'約 {minutes} 分鐘閱讀</span>'
        )
    meta_html = "".join(meta_items)

    # 文末的「關於 Lionic」—— 官網每篇文章結尾都有這一塊
    about = ""
    if brand and (brand.cta or brand.positioning):
        lines = []
        if site_name:
            lines.append(f"<p><strong>關於 {html.escape(site_name)}</strong></p>")
        body_text = brand.cta or brand.positioning
        for para in str(body_text).strip().split("\n\n"):
            if para.strip():
                lines.append(f"<p>{html.escape(para.strip())}</p>")
        about = '\n    <div class="post-about">\n' + "\n".join(f"      {l}" for l in lines) + "\n    </div>"

    return f"""<!doctype html>
<html lang="zh-Hant">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{html.escape(title)}</title>
  <meta name="description" content="{html.escape(description)}" />
  <meta property="og:type" content="article" />
  <meta property="og:title" content="{html.escape(title)}" />
  <meta property="og:description" content="{html.escape(description)}" />
  <meta name="twitter:card" content="summary_large_image" />
{chr(10).join(head_extra)}
  <meta property="article:published_time" content="{published.isoformat() if published else ''}" />
  <meta property="article:modified_time" content="{modified.isoformat() if modified else ''}" />
{schema_tags}
  <style>{PAGE_CSS}</style>
</head>
<body>
  <article class="wrap">
    <h1 class="hero-title">{html.escape(article.title)}</h1>
    <div class="post-meta">{meta_html}</div>
{render_fragment(article)}{about}
  </article>
</body>
</html>
"""
