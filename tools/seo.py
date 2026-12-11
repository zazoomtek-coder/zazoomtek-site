"""Source-grounded ZazoomTek SEO for the complete static site."""
from collections import Counter
from datetime import datetime,timezone,timedelta
from html import escape as esc,unescape
from pathlib import Path
from xml.etree.ElementTree import Element,SubElement,ElementTree,register_namespace
from math import ceil
import json,re
from article_routes import build_article_url, CATEGORY_PREFIX, is_v2, normalize_public_path

DOMAIN="https://zazoomtek.it"
DESC="Notizie, recensioni, guide e approfondimenti originali su tecnologia, videogiochi, hardware e innovazione."
SECTIONS={"news-tech":"News Tech","news-gaming":"News Gaming","recensioni-tech":"Recensioni Tech","recensioni-gaming":"Recensioni Gaming","guide":"Guide","speciali":"Speciali","extra":"Extra"}
STOP=set(("di a da in con tra fra per su al alla allo alle del della delle degli dei il la le lo gli i e ed è che chi come ma non sono un uno una anche più nei nel nello nella sul sulla alla quando cosa quale si ha hanno hanno essere dal alle oppure dopo ancora the and with for from this that which have has are you your into about more their video review news tech gaming recensione recensioni guida guide extra speciale speciali zazoomtek oggi").split())
def plain(value):
 s=unescape(str(value or ""))
 s=re.sub(r"<[^>]*>"," ",s)
 s=re.sub(r"!?\[([^\]]+)\]\([^)]+\)",r"\1",s)
 s=re.sub(r"(?m)^\s*#{1,6}\s*","",s)
 return re.sub(r"\s+"," ",s.replace("**","").replace("__","")).strip()

def prose(row):
 raw=row.get("body") or []
 if isinstance(raw,str):raw=[raw]
 return [plain(x if isinstance(x,str) else x.get("text") or x.get("content"))
         for x in raw if isinstance(x,(str,dict)) and plain(x if isinstance(x,str) else x.get("text") or x.get("content"))]
def terms(s):
 return [x.lower() for x in re.findall(r"[a-zA-ZÀ-ÿ0-9]+(?:[-'][a-zA-ZÀ-ÿ0-9]+)?",plain(s)) if len(x)>2 and x.lower() not in STOP and not x.isdigit()]
def keywords(row):
 locked=row.get("seo_lock")
 if isinstance(locked,dict) and isinstance(locked.get("keywords"),list) and locked["keywords"]:
  return [plain(x) for x in locked["keywords"] if plain(x)][:8]
 seo=row.get("seo") if row.get("source")=="youtube-community" else None
 if isinstance(seo,dict):
  values=[seo.get("primary_keyword")]+(seo.get("related_keywords") if isinstance(seo.get("related_keywords"),list) else [])
  values=[plain(x) for x in values if plain(x)]
  if len(values)>=3:return values[:5]
 title=terms(row.get("title"))
 corpus=terms(" ".join(prose(row))) # entire article, never only the teaser
 freq=Counter(corpus)
 freq.update({x:5 for x in title})
 found=[]
 for word in title+[x for x,n in freq.most_common(30)]:
  if word not in found:found.append(word)
 return found[:8]
def title_tag(row):
 """Use validated AI SERP metadata without changing the visible editorial H1."""
 seo=row.get("seo") if row.get("source")=="youtube-community" else None
 if isinstance(seo,dict):
  candidate=plain(seo.get("seo_title"))
  if 15<=len(candidate)<=60:return candidate
 locked=row.get("seo_lock")
 if isinstance(locked,dict) and plain(locked.get("title")):
  return plain(locked["title"])[:115]
 name=plain(row.get("title"))
 if not name:return "ZazoomTek | Tecnologia e Gaming"
 # Full original H1 takes priority over cosmetic brand suffix.
 if len(name)<=72:
  return name if "zazoomtek" in name.casefold() else name+" | ZazoomTek"
 if len(name)<=115:return name
 # An exceptionally long title should end at a natural phrase boundary,
 # not with dangling Italian conjunctions or prepositions.
 parts=re.split(r"\s+[|–—]\s+",name)
 chosen=parts[0]
 for part in parts[1:]:
  proposal=chosen+" | "+part
  if len(proposal)>110:break
  chosen=proposal
 if len(chosen)>110:
  chosen=chosen[:110].rsplit(" ",1)[0]
 chosen=re.sub(r"\s+(?:e|ed|di|del|della|dei|per|con|tra|fra|in|su|a|da|il|la|le|lo|gli|i|un|una)$","",chosen,flags=re.I)
 return chosen.strip(" ,;:-–—") or name[:110]
def description(row):
 seo=row.get("seo") if row.get("source")=="youtube-community" else None
 if isinstance(seo,dict):
  candidate=plain(seo.get("meta_description"))
  if 70<=len(candidate)<=155:return candidate
 locked=row.get("seo_lock")
 if isinstance(locked,dict) and plain(locked.get("description")):
  return plain(locked["description"])[:165]
 parts=prose(row)
 if not parts:return DESC
 title_words=set(terms(row.get("title")))
 candidates=[]
 for i,part in enumerate(parts):
  if len(part)<60 or part.startswith("#"):continue
  sentences=re.split(r"(?<=[.!?])\s+(?=[A-ZÀ-ÖØ-Ý0-9])",part)
  text=" ".join(sentences[:2])
  if len(text)<70:text=part
  score=len(title_words.intersection(terms(text)))*5-min(8,i)
  candidates.append((score,text))
 text=max(candidates,key=lambda x:x[0])[1] if candidates else " ".join(parts)
 text=plain(text)
 if len(text)>165:text=text[:160].rsplit(" ",1)[0].rstrip(" ,;:-–—")+"…"
 return text or DESC
def canonical(path):
 path=str(path or "/")
 if not path.startswith("/"):path="/"+path
 if path!="/" and path.endswith(".html"):path=path[:-5]
 return DOMAIN+path

def community_word_count(row):
 body=row.get("body") or []
 if isinstance(body,str):body=[body]
 fragments=[]
 for block in body:
  if isinstance(block,str):
   fragments.append(block)
  elif isinstance(block,dict):
   fragments.append(str(block.get("text") or block.get("content") or ""))
 text="\n".join(fragments)
 lines=[line.strip() for line in text.splitlines()]
 while lines:
  tail=lines[-1]
  if not tail:
   lines.pop();continue
  if (re.fullmatch(r"(?:#\w+(?:[.-]\w+)*)(?:\s+#\w+(?:[.-]\w+)*)*",tail) or
      (tail.casefold().startswith(("subscribe","iscriviti")) and
       "zazoomtek.it" in tail.casefold())):
   lines.pop();continue
  break
 text=plain("\n".join(lines))
 text=re.sub(r"https?://\S+"," ",text)
 return len(re.findall(r"[A-Za-zÀ-ÖØ-öø-ÿ0-9]+(?:['’_-][A-Za-zÀ-ÖØ-öø-ÿ0-9]+)*",text))
def is_community_row(row):
 return (str(row.get("source") or "") in
         ("youtube-community","community-archive-full","archived-community-excerpt") or
         str(row.get("slug") or "").startswith("community-"))

def is_short_community(row):
 return bool(row and is_community_row(row) and community_word_count(row)<250)


def article_path(row):
 return build_article_url(row)
def full_image(value):
 url=str(value or "")
 if url.startswith("/") and not url.startswith("//"):return DOMAIN+url
 if url.startswith("https://") and not any(x in url for x in '"<>'):return url
 return ""
def datetime_iso(value):
 try:
  if not value:return ""
  d=datetime.fromisoformat(str(value).replace("Z","+00:00"))
  return d.replace(tzinfo=timezone.utc).isoformat(timespec="seconds") if d.tzinfo is None else d.isoformat(timespec="seconds")
 except (TypeError,ValueError):return ""
def jsonld(value):
 return '<script type="application/ld+json">'+json.dumps(value,ensure_ascii=False,separators=(",",":")).replace("<","\\u003c")+'</script>'
def breadcrumb(path,title,row):
 items=[{"@type":"ListItem","position":1,"name":"Home","item":DOMAIN+"/"}]
 if row and row.get("category") in SECTIONS:
  cat=row["category"]
  parent=CATEGORY_PREFIX.get(cat,cat)
  parent_name={"recensioni":"Recensioni","news":"News","speciali":"Speciali","guide":"Guide","extra":"Extra"}.get(parent,SECTIONS[cat])
  items.append({"@type":"ListItem","position":2,"name":parent_name,"item":canonical("/"+parent)})
 if path!="/":
  items.append({"@type":"ListItem","position":len(items)+1,"name":plain(title),"item":canonical(path)})
 return {"@context":"https://schema.org","@type":"BreadcrumbList","itemListElement":items}
def article_schema(row,url,desc,image):
 cat=row.get("category","")
 author=plain(row.get("author")) or "Redazione ZazoomTek"
 data={"@context":"https://schema.org","@type":"NewsArticle" if cat.startswith("news-") else "Article",
  "@id":url+"#article","mainEntityOfPage":{"@type":"WebPage","@id":url},
  "headline":plain(row.get("title"))[:300],"description":desc,"inLanguage":"it-IT",
  "articleSection":SECTIONS.get(cat,"Articoli"),
  "author":{"@type":"Organization","name":"ZazoomTek"} if author.lower()=="redazione zazoomtek" else {"@type":"Person","name":author},
  "publisher":{"@type":"Organization","name":"ZazoomTek","url":DOMAIN},
  "keywords":", ".join(keywords(row))}
 date=datetime_iso(row.get("published_at") or row.get("date"))
 update=datetime_iso(row.get("updated_at") or row.get("modified_at")) or date
 if date:data["datePublished"]=date
 if update:data["dateModified"]=update
 if image:data["image"]=[image]
 # Only mark up an actual rating; never manufacture a product review.
 score=row.get("score") or row.get("rating")
 # The editorial template may show a real vote extracted from original prose.
 # Reuse that SAME verified vote for structured data; never invent a rating.
 if cat.startswith("recensioni-") and score is None:
  from article_templates import score as visible_score,paragraphs
  score=visible_score(row,paragraphs(row))
 if cat.startswith("recensioni-") and score is not None:
  try:
   number=float(str(score).replace(",",".").split("/")[0])
   name=re.split(r"(?i)\brecensione\b",plain(row.get("title")))[0].split("|")[0].strip(" :-–—")
   if name and 0<number<=10:
    review={"@type":"Review","@id":url+"#review",
     "author":data["author"],
     "reviewRating":{"@type":"Rating","ratingValue":number,"bestRating":10,"worstRating":0}}
    if cat=="recensioni-tech":
     # Keep the Article node intact for the site's SEO audit and expose a
     # first-class Product with its real editorial review nested inside.
     product_id=url+"#product"
     review["itemReviewed"]={"@id":product_id}
     product={"@type":"Product","@id":product_id,"name":name,"review":review}
     return {"@context":"https://schema.org","@graph":[data,product]}
    data["@type"]="Review"
    data["@id"]=url+"#review"
    data["reviewRating"]=review["reviewRating"]
    data["itemReviewed"]={"@type":"VideoGame" if cat=="recensioni-gaming" else "Product","name":name}
  except (TypeError,ValueError):pass
 return data
def metadata(title,path="/",row=None,preview=True,summary=None):
 url=canonical(path)
 head=title_tag(row) if row else ("ZazoomTek | Tecnologia e Gaming" if path=="/" else plain(title)+" | ZazoomTek")
 # SERP title only: never truncate the real editorial H1.
 # Web gateway / archival headlines can exceed Google's practical title length.
 if len(head)>115:
  head=head[:115].rsplit(" ",1)[0].rstrip(" ,;:-–—")
 desc=description(row) if row else (summary or DESC)
 image=full_image(row.get("image")) if row else ""
 robot=("noindex,nofollow" if preview or path=="/404" else
       "noindex,follow" if is_short_community(row) or path.startswith("/notizia-web-") else
       "index,follow,max-image-preview:large,max-snippet:-1,max-video-preview:-1")
 output=['<title>'+esc(head)+'</title>',
  '<meta name="description" content="'+esc(desc,quote=True)+'">',
  '<meta name="robots" content="'+robot+'">',
  '<meta name="googlebot" content="'+robot+'">',
  '<link rel="canonical" href="'+esc(url,quote=True)+'">',
  '<meta property="og:locale" content="it_IT"><meta property="og:site_name" content="ZazoomTek">',
  '<meta property="og:type" content="'+("article" if row else "website")+'">',
  '<meta property="og:url" content="'+esc(url,quote=True)+'">',
  '<meta property="og:title" content="'+esc(head,quote=True)+'">',
  '<meta property="og:description" content="'+esc(desc,quote=True)+'">',
  '<meta name="twitter:card" content="'+("summary_large_image" if image else "summary")+'">',
  '<meta name="twitter:title" content="'+esc(head,quote=True)+'">',
  '<meta name="twitter:description" content="'+esc(desc,quote=True)+'">']
 if image:
  output+=['<meta property="og:image" content="'+esc(image,quote=True)+'">',
    '<meta name="twitter:image" content="'+esc(image,quote=True)+'">']
 if row:
  date=datetime_iso(row.get("published_at") or row.get("date"))
  changed=datetime_iso(row.get("updated_at") or row.get("modified_at")) or date
  if date:output.append('<meta property="article:published_time" content="'+esc(date,quote=True)+'">')
  if changed:output.append('<meta property="article:modified_time" content="'+esc(changed,quote=True)+'">')
  output.append('<meta property="article:section" content="'+esc(SECTIONS.get(row.get("category"),"Articoli"),quote=True)+'">')
  for term in keywords(row)[:5]:
   output.append('<meta property="article:tag" content="'+esc(term,quote=True)+'">')
  output.append(jsonld(article_schema(row,url,desc,image)))
 elif path=="/":
  output.append(jsonld({"@context":"https://schema.org","@type":"WebSite","@id":DOMAIN+"/#website",
    "name":"ZazoomTek","url":DOMAIN+"/","inLanguage":"it-IT",
    "publisher":{"@type":"Organization","name":"ZazoomTek","url":DOMAIN}}))
 output.append(jsonld(breadcrumb(path,row.get("title") if row else title,row)))
 return "".join(output)

def write_indexing(output,rows,groups,page_size,preview):
 root=Path(output)
 found={}
 def add(path,stamp=""):
  name="index.html" if path=="/" else path.lstrip("/")+".html"
  if not (root/name).is_file():raise AssertionError("Sitemap target missing: "+path)
  if path in found:raise AssertionError("Duplicate sitemap path: "+path)
  found[path]=stamp
 add("/")
 # Keep the sitemap synchronized with the three-month category split.
 from datetime import date
 import calendar
 today=datetime.now(timezone.utc).date()
 year=today.year;month=today.month-3
 while month<=0:year-=1;month+=12
 cutoff=date(year,month,min(today.day,calendar.monthrange(year,month)[1]))
 def old_enough(row):
  try:return date.fromisoformat(str(row.get("published_at") or row.get("date") or "")[:10])<cutoff
  except ValueError:return False
 # Keep the main section landing pages, but leave paginated and historical
 # archive listings out of the editorial sitemap.
 for key in groups:
  add("/"+key)
 for page in ("notizie-web","privacy-policy","cookie-policy","disclaimer","note-legali","chi-siamo","contatti"):add("/"+page)
 # Only immutable v2 article routes belong in the public sitemap. Historical
 # root-level and Community permalinks remain reachable but are not indexed here.
 canonical_article_paths=set()
 for row in rows:
  if not is_v2(row) or row.get("legacy_path") or row.get("is_excerpt"):
   continue
  # Short YouTube Community posts remain reachable, but are not sitemap
  # candidates until they contain at least 250 words of editorial text.
  if is_short_community(row):
   continue
  path=normalize_public_path(article_path(row))
  if row.get("public_path") != path:
   raise AssertionError("V2 article public_path is not its canonical route: "+str(row.get("title") or path))
  if path in canonical_article_paths:
   raise AssertionError("Duplicate canonical article URL: "+path)
  canonical_article_paths.add(path)
  date=datetime_iso(row.get("updated_at") or row.get("modified_at") or row.get("published_at") or row.get("date"))
  add(path,date[:10] if date else "")
 register_namespace("","http://www.sitemaps.org/schemas/sitemap/0.9")
 ns="{http://www.sitemaps.org/schemas/sitemap/0.9}"
 pages=sorted(found.items())
 def write_part(rows,name):
  top=Element(ns+"urlset")
  for path,day in rows:
   item=SubElement(top,ns+"url")
   SubElement(item,ns+"loc").text=canonical(path)
   if day:SubElement(item,ns+"lastmod").text=day
  ElementTree(top).write(root/name,encoding="utf-8",xml_declaration=True)
 if len(pages)<=45000:write_part(pages,"sitemap.xml")
 else:
  top=Element(ns+"sitemapindex")
  for i in range(0,len(pages),45000):
   name="sitemap-"+str(i//45000+1)+".xml"
   write_part(pages[i:i+45000],name)
   SubElement(SubElement(top,ns+"sitemap"),ns+"loc").text=DOMAIN+"/"+name
  ElementTree(top).write(root/"sitemap.xml",encoding="utf-8",xml_declaration=True)
 # Google News: ONLY real, generated editorial news published within the last 48 hours.
 # Other indexable site URLs remain in the complete sitemap.xml above.
 news_ns="{http://www.google.com/schemas/sitemap-news/0.9}"
 register_namespace("news","http://www.google.com/schemas/sitemap-news/0.9")
 news_root=Element(ns+"urlset")
 now=datetime.now(timezone.utc)
 earliest=now-timedelta(days=2)
 news_count=0
 seen_news=set()
 for row in sorted(rows,key=lambda r:str(r.get("published_at") or r.get("date") or ""),reverse=True):
  if (not is_v2(row) or row.get("legacy_path")
      or row.get("category") not in ("news-tech","news-gaming")
      or row.get("is_excerpt") or is_short_community(row)):continue
  path=normalize_public_path(article_path(row))
  if path not in found:raise AssertionError("News sitemap URL missing from main sitemap: "+path)
  if path in seen_news:raise AssertionError("Duplicate canonical news URL: "+path)
  published=datetime_iso(row.get("published_at") or row.get("date"))
  if not published:continue
  when=datetime.fromisoformat(published)
  if not (earliest<=when<=now):continue
  seen_news.add(path)
  entry=SubElement(news_root,ns+"url")
  SubElement(entry,ns+"loc").text=canonical(path)
  news=SubElement(entry,news_ns+"news")
  publication=SubElement(news,news_ns+"publication")
  SubElement(publication,news_ns+"name").text="ZazoomTek"
  SubElement(publication,news_ns+"language").text="it"
  SubElement(news,news_ns+"publication_date").text=published
  SubElement(news,news_ns+"title").text=plain(row.get("title"))
  news_count+=1
 ElementTree(news_root).write(root/"news-sitemap.xml",encoding="utf-8",xml_declaration=True)
 if preview:robots="User-agent: *\nDisallow: /\n"
 else:robots="User-agent: *\nAllow: /\nSitemap: "+DOMAIN+"/sitemap.xml\nSitemap: "+DOMAIN+"/news-sitemap.xml\n"
 (root/"robots.txt").write_text(robots,encoding="utf-8")
 print("SEO: "+str(len(pages))+" sitemap URLs, "+str(news_count)+" Google News URLs, preview noindex: "+str(preview),flush=True)
