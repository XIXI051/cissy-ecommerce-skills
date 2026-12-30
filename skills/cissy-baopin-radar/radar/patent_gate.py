from typing import Any, Dict, List

def build_patent_profile(items: List[Dict[str, Any]], country: str, tool: str) -> Dict[str, Any]:
    hits = []
    for item in items[:10]:
        hits.append({
            "title": item.get("title") or item.get("Title"),
            "publication_no": item.get("publication_no") or item.get("PublicationNo"),
            "applicant": item.get("applicant") or item.get("Applicant"),
            "application_date": item.get("application_date") or item.get("ApplicationDate"),
            "publication_date": item.get("publication_date") or item.get("PublicationDate"),
            "photo": item.get("photo") or item.get("Photo"),
        })
    return {
        "status": "keyword_hits_need_review" if hits else "keyword_no_hits",
        "hit_count": len(items),
        "country": country,
        "tool": tool,
        "hits": hits,
        "image_search_status": "not_run",
        "note": "关键词检索不是侵权结论；图片检索、重点专利 PDF 和人工外观/权利要求比对仍需完成。",
    }
