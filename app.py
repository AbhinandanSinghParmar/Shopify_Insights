from flask import Flask, request, jsonify
import requests,re
from bs4 import BeautifulSoup
from urllib.parse import urljoin
app = Flask(_name_)
app.secret_key = "secure_key"
def get_social_profiles(page_html):
    social_patterns = {
        "instagram": r"(https?:\/\/(?:www\.)?instagram\.com\/[A-Za-z0-9_.-]+)",
        "facebook": r"(https?:\/\/(?:www\.)?facebook\.com\/[A-Za-z0-9_.-]+)",
        "tiktok": r"(https?:\/\/(?:www\.)?tiktok\.com\/@[A-Za-z0-9_.-]+)",
        "twitter": r"(https?:\/\/(?:www\.)?twitter\.com\/[A-Za-z0-9_.-]+)",
        "linkedin": r"(https?:\/\/(?:www\.)?linkedin\.com\/company\/[A-Za-z0-9_.-]+)"
    }
    results = {}
    for platform, pattern in social_patterns.items():
        match = re.search(pattern, page_html)
        if match:
            results[platform] = match.group(1)
    return results

def get_contacts(page_html):
    emails = list(set(re.findall(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-z]{2,}", page_html)))
    phones = list(set(re.findall(r"\+?\d[\d\-\s]{7,}\d", page_html)))
    return {"emails": emails, "phones": phones}

def load_product_list(base_url):
    try:
        resp = requests.get(base_url.rstrip("/") + "/products.json", timeout=8)
        if resp.ok:
            return [p.get("title", "") for p in resp.json().get("products", [])]
    except:
        return []
    return []

def scrape_faqs(page_html):
    soup = BeautifulSoup(page_html, "html.parser")
    faq_list = []
    for q in soup.find_all(string=lambda txt: txt and txt.strip().endswith("?")):
        ans = q.find_parent().find_next_sibling(["p", "div"]) if q.find_parent() else None
        faq_list.append({"question": q.strip(), "answer": ans.get_text(" ", strip=True) if ans else ""})
    for sec in soup.find_all(lambda tag: tag.name in ["div", "section"] and ("faq" in (tag.get("id") or "").lower() or any("faq" in c.lower() for c in (tag.get("class") or [])))):
        for q in sec.find_all(["h2", "h3", "h4", "button", "strong", "summary"]):
            answer_tag = q.find_next_sibling(["p", "div"])
            if answer_tag:
                faq_list.append({"question": q.get_text(" ", strip=True), "answer": answer_tag.get_text(" ", strip=True)})
    for block in soup.find_all("details"):
        if block.find("summary"):
            faq_list.append({
                "question": block.find("summary").get_text(" ", strip=True),
                "answer": (block.find("p") or block.find("div")).get_text(" ", strip=True) if (block.find("p") or block.find("div")) else ""
            })
    return faq_list

@app.route("/site_insights", methods=["GET"])
def site_insights():
    target_url = request.args.get("website")
    if not target_url:
        return jsonify({"error": "website parameter is missing"}), 400
    try:
        page = requests.get(target_url, timeout=10)
        if not page.ok:
            return jsonify({"error": "Unable to reach website"}), 403
        html = page.text
        soup = BeautifulSoup(html, "html.parser")
        catalog = load_product_list(target_url)
        highlight_products = [a.get_text(strip=True) for a in soup.select("a[href*='/products/']")[:5]]
        site_policies = {}
        for a in soup.find_all("a", href=True):
            href = a["href"].lower()
            if "privacy" in href:
                site_policies["Privacy Policy"] = urljoin(target_url, a["href"])
            elif "return" in href or "refund" in href:
                site_policies["Return/Refund Policy"] = urljoin(target_url, a["href"])
            elif "policy" in href:
                site_policies[a.get_text(strip=True) or "Policy"] = urljoin(target_url, a["href"])
        about_text = ""
        about_anchor = soup.find("a", href=True, string=re.compile("About", re.I))
        if about_anchor:
            try:
                about_page = requests.get(urljoin(target_url, about_anchor["href"]), timeout=8)
                about_text = BeautifulSoup(about_page.text, "html.parser").get_text(" ", strip=True)[:500]
            except:
                pass
        contacts = get_contacts(html)
        socials = get_social_profiles(html)
        footer_links = [urljoin(target_url, a["href"]) for a in soup.select("footer a[href]")]
        faqs = scrape_faqs(html)
        insights = {
            "brand_url": target_url,
            "total_products": len(catalog),
            "product_titles": catalog,
            "featured_products": highlight_products,
            "policies": site_policies,
            "faqs": faqs,
            "about_summary": about_text,
            "social_profiles": socials,
            "footer_links": footer_links,
            "contacts": contacts
        }
        return jsonify(insights), 200
    except Exception as err:
        return jsonify({"error": str(err)}), 500
if _name_ == "_main_":
    app.run(debug=True, port=5001)
