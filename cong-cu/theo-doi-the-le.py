#!/usr/bin/env python3
"""Theo dõi thể lệ thẻ: tải các link thể lệ, so với bản đã lưu, ghi kết quả cho app.

  python3 cong-cu/theo-doi-the-le.py nap      # lập/cập nhật danh sách link từ du-lieu-hoan-tien (cột Nguồn)
  python3 cong-cu/theo-doi-the-le.py          # kiểm tra tất cả link, ghi theo-doi-the-le/ket-qua.json

Chạy tự động mỗi sáng bằng GitHub Actions (.github/workflows/theo-doi-the-le.yml).
Chỉ phát hiện thay đổi – không sửa danh mục thẻ.
"""
import csv, difflib, glob, hashlib, html.parser, io, json, os, re, ssl, sys, time, urllib.parse, urllib.request
from datetime import datetime, timezone, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR = os.path.join(ROOT, "theo-doi-the-le")
DS = os.path.join(DIR, "danh-sach.json")
KQ = os.path.join(DIR, "ket-qua.json")
BL = os.path.join(DIR, "ban-luu")
VN = timezone(timedelta(hours=7))
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"


def now():
    return datetime.now(VN).isoformat(timespec="seconds")


def rd(p, d):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return d


def wr(p, o):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(o, f, ensure_ascii=False, indent=1)
        f.write("\n")


# ---------------------------------------------------------------- lập danh sách link
def urls_of(s):
    return [u.strip() for u in re.split(r"[;\s]+", s or "") if u.strip().startswith("http")]


def nap():
    found = {}  # url -> {id: name}

    def add(cid, name, src):
        for u in urls_of(src):
            found.setdefault(u, {})[cid] = name

    with open(os.path.join(ROOT, "du-lieu-hoan-tien", "1-the.csv"), encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            add(r["Mã thẻ"], f'{r["Ngân hàng"]} {r["Tên thẻ"]}'.strip(), r.get("Nguồn"))
    try:
        import openpyxl
        for x in sorted(glob.glob(os.path.join(ROOT, "du-lieu-hoan-tien", "*.xlsx"))):
            wb = openpyxl.load_workbook(x, read_only=True)
            if "Thẻ" not in wb.sheetnames:
                continue
            rows = list(wb["Thẻ"].iter_rows(values_only=True))
            if not rows or "Nguồn" not in rows[0]:
                continue
            h = list(rows[0])
            for r in rows[1:]:
                if not r or not r[0]:
                    continue
                g = lambda k: (r[h.index(k)] if k in h and r[h.index(k)] else "")
                add(str(r[0]), f'{g("Ngân hàng")} {g("Tên thẻ")}'.strip(), str(g("Nguồn")))
    except ImportError:
        print("Thiếu openpyxl – chỉ đọc 1-the.csv")
    old = rd(DS, {"links": []})
    by = {l["url"]: l for l in old["links"]}
    for u, cards in found.items():
        l = by.setdefault(u, {"url": u, "cards": []})
        have = {c["id"] for c in l["cards"]}
        l["cards"] += [{"id": i, "name": n} for i, n in cards.items() if i not in have]
    links = sorted(by.values(), key=lambda l: (l["cards"][0]["name"] if l["cards"] else "", l["url"]))
    wr(DS, {"ghi_chu": "Link thể lệ cần theo dõi. Thêm/sửa tay được; lệnh 'nap' chỉ thêm link mới từ cột Nguồn.", "links": links})
    print(f"{len(links)} link, {sum(len(l['cards']) for l in links)} thẻ")


# ---------------------------------------------------------------- tải & lấy chữ
SKIP = {"script", "style", "noscript", "svg", "head", "nav", "footer", "header", "iframe", "template", "form", "button", "select"}
BLOCK = {"p", "div", "li", "tr", "td", "th", "h1", "h2", "h3", "h4", "h5", "h6", "br", "section", "article", "table", "ul", "ol", "dt", "dd"}


class TextOf(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.skip = [""], 0

    def handle_starttag(self, t, a):
        if t in SKIP:
            self.skip += 1
        elif t in BLOCK:
            self.out.append("")

    def handle_endtag(self, t):
        if t in SKIP:
            self.skip = max(0, self.skip - 1)
        elif t in BLOCK:
            self.out.append("")

    def handle_startendtag(self, t, a):
        if t in BLOCK:
            self.out.append("")

    def handle_data(self, d):
        if not self.skip:
            self.out[-1] += d


def clean(lines):
    res, prev = [], None
    for s in lines:
        s = re.sub(r"\s+", " ", s.replace(" ", " ")).strip()
        if len(s) < 3 or s == prev:
            continue
        res.append(s)
        prev = s
    return res


def pdf_lines(b):
    from pypdf import PdfReader
    r = PdfReader(io.BytesIO(b))
    out = []
    for p in r.pages:
        out += (p.extract_text() or "").splitlines()
    return clean(out)


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*", "Accept-Language": "vi,en;q=0.8"})
    try:  # dùng kho chứng chỉ của hệ điều hành (vẫn kiểm chứng chỉ đầy đủ)
        import truststore
        ctx = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except ImportError:
        ctx = ssl.create_default_context()
    last = None
    for i in range(2):
        try:
            with urllib.request.urlopen(req, timeout=45, context=ctx) as r:
                return r.read(), (r.headers.get("Content-Type") or "").lower(), r.status
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (403, 404, 410):
                break
        except Exception as e:  # mạng chập chờn: thử lại một lần
            last = e
            if "nodename" in str(e) or "Name or service not known" in str(e):
                break  # tên miền không tồn tại
        time.sleep(3)
    raise last


# ---------------------------------------------------------------- mở bằng trình duyệt ẩn
# Trang chỉ hiện chữ sau khi chạy JavaScript (VIB…), hoặc chặn kiểu tải thường (403, quá giờ):
# mở bằng Chromium ẩn (Playwright) như người dùng mở trình duyệt. Không cài Playwright thì bỏ qua.
_PW = {}


def browser_text(url):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None
    if "b" not in _PW:
        _PW["p"] = sync_playwright().start()
        _PW["b"] = _PW["p"].chromium.launch()
    ctx = _PW["b"].new_context(user_agent=UA, locale="vi-VN", viewport={"width": 1280, "height": 900})
    try:
        pg = ctx.new_page()
        r = pg.goto(url, wait_until="domcontentloaded", timeout=60000)
        try:
            pg.wait_for_load_state("networkidle", timeout=20000)
        except Exception:
            pass
        pg.wait_for_timeout(2500)  # khối nội dung tải chậm
        ct = ((r and r.headers.get("content-type")) or "").lower()
        if "pdf" in ct:
            return None
        h = pg.content()
    finally:
        ctx.close()
    t = TextOf()
    t.feed(h)
    return clean(t.out)


def browser_close():
    if "b" in _PW:
        try:
            _PW["b"].close()
            _PW["p"].stop()
        except Exception:
            pass
        _PW.clear()


def text_of(url):
    try:
        b, ct, st = fetch(url)
    except Exception as e:
        # web chặn kiểu tải thường (403/401/429): thử mở bằng trình duyệt ẩn.
        # Quá giờ/không kết nối thì không thử (trình duyệt cũng không vào được, chỉ làm lượt chạy lâu thêm).
        if not (isinstance(e, urllib.error.HTTPError) and e.code in (401, 403, 429)):
            raise
        L = None
        try:
            L = browser_text(url)
        except Exception:
            pass
        if L:
            return "html", L
        raise e
    if b[:4] == b"%PDF" or "pdf" in ct:
        L = pdf_lines(b)
        # PDF scan (toàn ảnh, không có chữ): so bằng mã kiểm tra của cả file
        return "pdf", L or ["PDF dạng ảnh scan, mã kiểm tra " + hashlib.sha256(b).hexdigest()[:16]]
    if b[:3] == b"\xff\xd8\xff" or b[:8] == b"\x89PNG\r\n\x1a\n" or b[:4] == b"RIFF" or ct.startswith("image/"):
        return "img", ["Ảnh thể lệ, mã kiểm tra " + hashlib.sha256(b).hexdigest()[:16]]
    t = TextOf()
    t.feed(b.decode("utf-8", "replace"))
    L = clean(t.out)
    if len(L) < 5:  # trang dựng bằng JavaScript: tải thường chỉ được khung trống
        try:
            L2 = browser_text(url)
            if L2 and len(L2) > len(L):
                return "html", L2
        except Exception as e:
            print("   trình duyệt ẩn lỗi:", str(e)[:120])
    return "html", L


# ---------------------------------------------------------------- danh sách từ Google Drive
# Link cất trong GitHub Secrets (DANH_SACH_URL), không ghi vào code. Nhận:
#  - thư mục Drive công khai: lấy file "danh-sach-link-the-le*" mới nhất (tên có ngày giờ do app xuất)
#  - link 1 file Drive, link Google Sheet, hoặc link CSV bất kỳ
MON = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}


def mod_key(t):
    """Ngày sửa Drive hiện ("9:52 pm" = hôm nay, "Dec 3" = năm nay, "12/3/25" = năm trước) → khoá để so mới/cũ."""
    t = (t or "").strip().lower()
    m = re.match(r"(\d{1,2}):(\d{2})\s*([ap]m)?", t)
    if m:
        h = int(m.group(1)) if not m.group(3) else int(m.group(1)) % 12 + (12 if m.group(3) == "pm" else 0)
        return (3, 0, 0, h * 60 + int(m.group(2)))
    m = re.match(r"([a-z]{3})\w*\s+(\d{1,2})", t)
    if m and m.group(1) in MON:
        return (2, MON[m.group(1)], int(m.group(2)), 0)
    m = re.match(r"(\d{1,2})\s+([a-z]{3})", t)  # kiểu "3 Dec"
    if m and m.group(2) in MON:
        return (2, MON[m.group(2)], int(m.group(1)), 0)
    m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{2,4})", t)
    if m:
        return (1, int(m.group(3)) % 100 * 10000 + int(m.group(1)) * 100 + int(m.group(2)), 0, 0)
    return (0, 0, 0, 0)


def drive_files(folder_id):
    b, ct, st = fetch(f"https://drive.google.com/embeddedfolderview?id={folder_id}&hl=en")
    t = b.decode("utf-8", "replace")
    out = []
    for e in re.split(r'<div class="flip-entry"', t)[1:]:
        fid = re.search(r"/file/d/([\w-]+)", e)
        nm = re.search(r'class="flip-entry-title">([^<]+)<', e)
        md = re.search(r'class="flip-entry-last-modified"><div>([^<]*)<', e)
        if fid and nm:
            out.append((html.unescape(nm.group(1)).strip(), fid.group(1), md.group(1) if md else ""))
    return out


def nguon_url(u):
    m = re.search(r"/folders/([\w-]+)", u) or (re.search(r"[?&]id=([\w-]+)", u) if "folder" in u else None)
    if m:
        fs = drive_files(m.group(1))
        if not fs:
            raise ValueError("thư mục Drive trống hoặc chưa chia sẻ công khai (Bất kỳ ai có đường liên kết → Người xem)")
        ok = [f for f in fs if re.search(r"danh.?s[aá]ch.?link", f[0], re.I)] or [f for f in fs if f[0].lower().endswith((".csv", ".xlsx"))]
        if not ok:
            raise ValueError("thư mục không có file danh-sach-link-the-le…csv")
        # file sửa gần nhất (kể cả khi trùng tên); cùng lúc thì lấy tên lớn nhất (tên app xuất có ngày giờ)
        name, fid, md = max(ok, key=lambda f: (mod_key(f[2]), f[0]))
        print("Dùng file trên Drive:", name, "· sửa", md)
        return f"https://drive.google.com/uc?export=download&id={fid}", name
    m = re.search(r"/file/d/([\w-]+)", u)
    if m:
        return f"https://drive.google.com/uc?export=download&id={m.group(1)}", ""
    m = re.search(r"/spreadsheets/d/(e/)?([\w-]+)", u)
    if m:
        return (f"https://docs.google.com/spreadsheets/d/e/{m.group(2)}/pub?output=csv" if m.group(1)
                else f"https://docs.google.com/spreadsheets/d/{m.group(2)}/export?format=csv"), ""
    return u, ""


def bang_of(b):
    if b[:2] == b"PK":  # file Excel
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(b), read_only=True)
        ws = wb["Link thể lệ"] if "Link thể lệ" in wb.sheetnames else wb.worksheets[0]
        return [["" if x is None else str(x) for x in r] for r in ws.iter_rows(values_only=True)]
    t = b.decode("utf-8-sig", "replace")
    if t.lstrip()[:1] == "<":
        raise ValueError("file chưa chia sẻ công khai hoặc không phải CSV/Excel")
    return list(csv.reader(io.StringIO(t)))


def tu_drive():
    """Trả về None nếu chưa cài link, "" nếu đọc được, chuỗi lỗi nếu hỏng (khi đó giữ danh sách cũ)."""
    u = (os.environ.get("DANH_SACH_URL") or os.environ.get("SHEET_URL") or "").strip()
    if not u:
        return None
    try:
        url, name = nguon_url(u)
        b, ct, st = fetch(url)
        rows = bang_of(b)
        h = [x.strip().lower() for x in rows[0]] if rows else []
        ci = lambda *ks: next((i for i, x in enumerate(h) if any(k in x for k in ks)), -1)
        im, it, il = ci("mã thẻ", "ma the"), ci("tên thẻ", "ten the"), ci("link")
        if im < 0 or il < 0:
            return "file thiếu cột 'Mã thẻ' hoặc 'Link thể lệ' ở dòng 1"
        by = {}
        for r in rows[1:]:
            g = lambda i: (r[i].strip() if 0 <= i < len(r) else "")
            if not g(im):
                continue
            for link in urls_of(g(il)):
                by.setdefault(link, {"url": link, "cards": []})["cards"].append({"id": g(im), "name": g(it) or g(im)})
        if not by:
            return "file không có dòng nào có link"
        links = sorted(by.values(), key=lambda l: (l["cards"][0]["name"], l["url"]))
        wr(DS, {"ghi_chu": "Lấy từ file danh sách trên Google Drive" + (f" ({name})" if name else "") + " – thay file trên Drive, không sửa file này.", "links": links})
        print(f"Danh sách từ Drive: {len(links)} link, {sum(len(l['cards']) for l in links)} thẻ")
        return ""
    except Exception as e:
        return "không đọc được: " + (f"HTTP {e.code}" if isinstance(e, urllib.error.HTTPError) else str(e)[:150])


# ---------------------------------------------------------------- kiểm tra
def key(url):
    return hashlib.sha1(url.encode()).hexdigest()[:12]


def kiem_tra():
    se = tu_drive()
    if se:
        print(se)
    ds = rd(DS, {"links": []})["links"]
    old = {x["url"]: x for x in rd(KQ, {"items": []}).get("items", [])}
    os.makedirs(BL, exist_ok=True)
    items, n_chg, n_err = [], 0, 0
    for l in ds:
        u = l["url"]
        it = dict(old.get(u, {}))
        it.update(url=u, cards=l["cards"], checked=now())
        p = os.path.join(BL, key(u) + ".txt")
        try:
            kind, lines = text_of(u)
            if not lines:
                raise ValueError("trang không có chữ kể cả khi mở bằng trình duyệt ẩn – cần xem tay")
            it["kind"] = kind
            prev = open(p, encoding="utf-8").read().splitlines() if os.path.exists(p) else None
            if prev and len(prev) >= 6 and len(lines) < len(prev) * 0.5:
                # trang tải thiếu (web ngân hàng chập chờn) – không coi là đổi thể lệ, giữ bản cũ
                raise ValueError(f"trang tải thiếu nội dung ({len(lines)}/{len(prev)} dòng) – bỏ qua lần này")
            if prev is None:
                it.setdefault("since", now())
            elif prev != lines:
                # web ngân hàng hay tải lúc đủ lúc thiếu: tải lại 2 lần, có lần nào khớp bản cũ thì không coi là đổi
                for _ in range(2):
                    time.sleep(15)
                    try:
                        k2, l2 = text_of(u)
                    except Exception:
                        continue
                    if l2 == prev:
                        lines = prev
                        break
            if prev is not None and prev != lines and kind == "html":
                # trang web chỉ mất bớt chữ, không có chữ mới (phần hỏi đáp/khối phụ không tải) → coi là tải thiếu, giữ bản đầy đủ
                ps = set(prev)
                if all(x in ps or any(x in y for y in prev) for x in lines):
                    it["status"] = "ok"
                    it["lines"] = len(prev)
                    it["checked"] = now()
                    for k in ("err", "errSince", "errN"):
                        it.pop(k, None)
                    print(f'ok     (tải thiếu, bỏ qua) {u[:80]}')
                    items.append(it)
                    continue
            if prev is not None and prev != lines:
                d = [x for x in difflib.unified_diff(prev, lines, lineterm="", n=0) if not x.startswith(("---", "+++", "@@"))]
                it["changed"] = now()
                it["diff"] = {"del": [x[1:][:300] for x in d if x.startswith("-")][:40],
                              "add": [x[1:][:300] for x in d if x.startswith("+")][:40]}
                n_chg += 1
            with open(p, "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
            it["status"] = "ok"
            it["lines"] = len(lines)
            for k in ("err", "errSince", "errN"):
                it.pop(k, None)
        except Exception as e:
            msg = getattr(e, "reason", None) or str(e)
            if isinstance(e, urllib.error.HTTPError):
                msg = f"HTTP {e.code}" + (" – link không còn (ngân hàng đổi link?)" if e.code in (404, 410) else "")
            it["status"] = "error"
            it["err"] = str(msg)[:200]
            it.setdefault("errSince", now())
            it["errN"] = it.get("errN", 0) + 1
            n_err += 1
        print(f'{it["status"]:6} {"ĐỔI " if it.get("changed") == it["checked"] else "    "}{u[:90]}  {it.get("err", "")}')
        items.append(it)
    wr(KQ, {"v": 1, "checked": now(), "n": len(items), "sheet": None if se is None else (se or "ok"), "items": items})
    keep = {key(l["url"]) + ".txt" for l in ds}
    for f in os.listdir(BL):
        if f not in keep:
            os.remove(os.path.join(BL, f))
    browser_close()
    print(f"Xong: {len(items)} link, {n_chg} thay đổi, {n_err} lỗi")


if __name__ == "__main__":
    (nap if sys.argv[1:2] == ["nap"] else kiem_tra)()
