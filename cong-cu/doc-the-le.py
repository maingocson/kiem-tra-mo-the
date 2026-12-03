#!/usr/bin/env python3
"""Đọc thể lệ thẻ (link web, PDF, ảnh) ngay trên máy, không dùng AI, rồi lập BẢN NHÁP số liệu.

  python3 cong-cu/doc-the-le.py <link hoặc file> [<link/file> ...] [-o thư-mục-ra] [--nhanh]

Nhiều link/file của CÙNG một thẻ (vd trang web + PDF biểu phí) thì đưa chung một lần.
Ra 2 file trong thư mục nhap-the-le/ (hoặc -o):
  nhap-<tên>_<ngày giờ>.xlsx  bản nháp dễ xem: mỗi số liệu kèm câu gốc để đối chiếu
  nhap-<tên>_<ngày giờ>.json  nháp đúng mẫu của cong-cu/tao-file-the.py (để Claude chốt và tạo file thêm thẻ)
PDF tới 8 trang được nhận dạng chữ như ảnh (bảng nhiều cột đọc đúng hàng hơn, ~10 giây/trang).
--nhanh: chỉ lấy chữ có sẵn trong PDF, không nhận dạng (nhanh, nhưng bảng dễ lệch hàng).

Chỉ là bản nháp: công cụ chỉ nhặt số (%, MCC, số tiền, ngày) và câu chứa nó, không hiểu
điều kiện phức tạp. Gửi file .xlsx (hoặc .json) cho Claude để kiểm tra và chốt.
"""
import html.parser, json, os, re, subprocess, sys, tempfile, unicodedata
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"

# Loại chi tiêu của app (CP_CATS_DEF trong index.html) + từ khoá (không dấu)
CATS = [
    ("Shopee, ShopeeFood", ["shopee"]),
    ("Ăn uống, nhà hàng", ["an uong", "am thuc", "nha hang", "do an", "thuc an nhanh", "food", "dining", "ca phe", "coffee"]),
    ("Siêu thị, tiện lợi", ["sieu thi", "tien loi", "thuc pham", "bach hoa", "grocery", "supermarket"]),
    ("Mua sắm online khác", ["online", "truc tuyen", "thuong mai dien tu", "tiktok", "lazada", "tiki", "e-commerce", "ecommerce"]),
    ("Điện máy, công nghệ", ["cong nghe", "dien may", "dien tu", "dien thoai"]),
    ("Thời trang, mua sắm", ["thoi trang", "mua sam", "hang hieu", "trung tam thuong mai", "tttm"]),
    ("Giáo dục, học phí", ["giao duc", "hoc phi", "truong hoc", "nha sach", "hieu sach"]),
    ("Làm đẹp, spa, gym", ["lam dep", "spa", "gym", "fitness", "my pham", "massage", "tham my"]),
    ("Y tế, sức khỏe", ["y te", "suc khoe", "benh vien", "nha thuoc", "duoc", "cham soc"]),
    ("Bảo hiểm", ["bao hiem"]),
    ("Giải trí, xem phim", ["giai tri", "xem phim", "rap phim", "cinema", "nghe thuat", "golf", "streaming", "netflix"]),
    ("Du lịch, khách sạn, vé máy bay", ["du lich", "khach san", "hang khong", "ve may bay", "luu tru", "travel", "airline"]),
    ("Gọi xe, di chuyển", ["di chuyen", "goi xe", "grab", "xanh sm", "be ", "taxi", "van tai"]),
    ("Chi tiêu ở nước ngoài", ["nuoc ngoai", "quoc te", "ngoai te", "overseas"]),
    ("Chi tiêu khác", ["xang", "dau", "nhien lieu", "hoa don", "tien ich", "dien nuoc", "vien thong"]),
]
# MCC tiêu biểu → loại chi tiêu (dùng khi chữ không có từ khoá)
MCC_CAT = {"5812": 1, "5813": 1, "5814": 1, "5411": 2, "5499": 2, "5422": 2, "5462": 2, "8211": 6, "8220": 6, "8241": 6,
           "8244": 6, "8249": 6, "8299": 6, "5942": 6, "8062": 7, "8011": 7, "8021": 7, "8099": 7, "5912": 7, "6300": 8,
           "5977": 9, "7230": 9, "7298": 9, "7997": 9, "7832": 10, "7922": 10, "7996": 10, "4722": 11, "4511": 11, "7011": 11,
           "4121": 12, "4111": 12, "4131": 12, "5732": 4, "5722": 4, "5045": 4, "5946": 4, "5651": 5, "5691": 5, "5311": 5,
           "5699": 5, "5661": 5, "5541": 14, "5542": 14, "4900": 14, "4814": 14}
BANKS = ["SeABank", "VIB", "OCB", "TPBank", "VPBank", "Techcombank", "MB", "ACB", "HDBank", "Sacombank", "VietinBank",
         "Vietcombank", "BIDV", "Agribank", "MSB", "Shinhan", "HSBC", "UOB", "Standard Chartered", "Citibank",
         "Kienlongbank", "LPBank", "SHB", "Eximbank", "Nam A Bank", "Bac A Bank", "PVcomBank", "CIMB", "Cake", "Timo",
         "KBank", "Woori", "Public Bank", "Lotte Finance", "Home Credit", "FE Credit", "HD Saison", "VietCredit", "Vikki",
         "NCB", "ABBank", "BVBank", "GPBank", "VietABank", "Viet Capital", "OCB", "SCB", "Mcredit", "Hana", "VRB"]


def khong_dau(s):
    s = s.replace("đ", "d").replace("Đ", "D")
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn").lower()


# ---------------------------------------------------------------- lấy chữ
class _Html(html.parser.HTMLParser):
    SKIP, BLOCK = {"script", "style", "noscript", "svg", "head"}, {"p", "div", "li", "tr", "br", "h1", "h2", "h3", "h4", "h5", "h6", "table", "section", "article", "ul", "ol", "td", "th"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.skip = [""], 0

    def handle_starttag(self, t, a):
        if t in self.SKIP:
            self.skip += 1
        elif t in ("td", "th"):
            self.out[-1] += " | "
        elif t in self.BLOCK:
            self.out.append("")

    def handle_endtag(self, t):
        if t in self.SKIP:
            self.skip = max(0, self.skip - 1)
        elif t in self.BLOCK and t not in ("td", "th"):
            self.out.append("")

    def handle_data(self, d):
        if not self.skip:
            self.out[-1] += d


def tai(url, thu_muc):
    """Tải bằng curl của macOS (dùng kho chứng chỉ hệ thống)."""
    f = os.path.join(thu_muc, "tai-%d" % len(os.listdir(thu_muc)))
    r = subprocess.run(["curl", "-sSL", "--max-time", "90", "-A", UA, "-H", "Accept-Language: vi,en;q=0.8",
                        "-o", f, "-w", "%{http_code} %{content_type}", url], capture_output=True, text=True)
    code, _, ct = r.stdout.partition(" ")
    if r.returncode or not code.startswith("2"):
        raise RuntimeError(f"không tải được ({r.stderr.strip() or 'HTTP ' + code})")
    return f, ct.lower()


def doc_file(f, ocr=False):
    b = open(f, "rb").read(8)
    if b[:4] == b"%PDF" or b[:3] == b"\xff\xd8\xff" or b[:8] == b"\x89PNG\r\n\x1a\n" or b[:4] in (b"RIFF", b"GIF8") or f.lower().endswith((".heic", ".webp", ".tif", ".tiff")):
        src = f
        env = dict(os.environ, DOC_CHU_OCR="1" if ocr else "0")
        r = subprocess.run(["swift", os.path.join(HERE, "doc-chu.swift"), src], capture_output=True, text=True, env=env)
        if r.returncode:
            raise RuntimeError(r.stderr.strip()[-300:] or "không đọc được file")
        return r.stdout.splitlines(), ("pdf" if b[:4] == b"%PDF" else "ảnh")
    t = open(f, "rb").read().decode("utf-8", "replace")
    if "<html" in t[:3000].lower() or "<body" in t.lower():
        p = _Html()
        p.feed(t)
        return p.out, "web"
    return t.splitlines(), "chữ"


def don(lines):
    out, prev = [], None
    for s in lines:
        s = re.sub(r"\s+", " ", s.replace(" ", " ")).strip(" |")
        s = re.sub(r"(\s*\|\s*)+", " | ", s)
        if len(s) < 2 or s == prev:
            continue
        out.append(s)
        prev = s
    return out


# ---------------------------------------------------------------- nhặt số liệu
TIEN = re.compile(r"(?<![\d.,])(\d{1,3}(?:[.,]\d{3})+|\d+(?:[.,]\d+)?)\s*(trieu dong|trieu|tr\b|ty|ty dong|nghin|ngan|k\b|dong|vnd|d\b|diem)?", re.I)
PCT = re.compile(r"(\d+(?:[.,]\d+)?)\s*%")
MCC = re.compile(r"(?<![\d/])(?<!\d[.,])((?:0742|0763|0780|[3-9]\d{3})(?:\s*[-–]\s*[3-9]\d{3})?)(?![\d%/]|[.,]\d|\s*%)")
NGAY = re.compile(r"\b(\d{1,2})[/.-](\d{1,2})[/.-](20\d{2})\b")


def so_tien(nd):
    """Các số tiền (đồng) trong câu không dấu. Chỉ nhận số có đơn vị hoặc có dấu phân cách nghìn."""
    res = []
    for m in TIEN.finditer(nd):
        n, u = m.group(1), (m.group(2) or "").lower()
        grouped = re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", n)
        if grouped and (u in ("", "dong", "vnd", "d", "diem")):
            v = int(re.sub(r"[.,]", "", n))
        elif u.startswith("trieu") or u == "tr":
            v = float(n.replace(",", ".")) * 1e6 if not grouped else int(re.sub(r"[.,]", "", n)) * 1e6
        elif u.startswith("ty"):
            v = float(n.replace(",", ".")) * 1e9
        elif u in ("nghin", "ngan", "k"):
            v = float(n.replace(",", ".")) * 1e3
        elif u in ("dong", "vnd", "diem") and float(n.replace(",", ".")) >= 1000:
            v = float(n.replace(",", "."))
        else:
            continue
        if v >= 1000:
            res.append(int(v))
    return res


def mcc_cua(s):
    s = re.sub(r"(?<![A-Za-zÀ-ỹ])[Ss](\d{3})(?!\d)", r"5\1", s)  # OCR hay đọc 5 thành S
    out = []
    for m in MCC.finditer(s):
        x = re.sub(r"\s*[-–]\s*", "-", m.group(1))
        y = int(x[:4])
        if 1900 <= y <= 2100 and not re.search(r"mcc", khong_dau(s)):
            continue  # có thể là năm
        out.append(x)
    return out


def loai_chi(nd, mccs):
    for name, kws in CATS:
        if any(k in nd for k in kws):
            return name
    for m in mccs:
        if m[:4] in MCC_CAT:
            return CATS[MCC_CAT[m[:4]]][0]
    if any(m[:1] == "3" for m in mccs):
        return "Du lịch, khách sạn, vé máy bay"
    return ""


def tien_dep(v):
    if v >= 1_000_000 and v % 100_000 == 0:
        return f"{v / 1e6:g}tr"
    if v >= 1000 and v % 1000 == 0:
        return f"{v // 1000}k"
    return f"{v:,}".replace(",", ".")


def phan_tich(L):
    N = [khong_dau(s) for s in L]
    full = "\n".join(N)
    tom, nhom, tran, dk, lt = [], [], [], [], []

    def them(muc, dx, i, can_xem=""):
        tom.append({"Mục": muc, "Đề xuất": dx, "Câu gốc": L[i] if i is not None else "", "Cần xem": can_xem})

    # tên thẻ, ngân hàng, tổ chức thẻ
    ten = next((i for i, n in enumerate(N[:40]) if not n.startswith("=====") and re.search(r"\bthe\b", n) and re.search(r"visa|master|jcb|napas|amex|platinum|signature|cashback|hoan tien", n)), None)
    if ten is not None:
        tt = re.sub(r"^.*?\bTHẺ\b\s*(TÍN DỤNG\s*)?(QUỐC TẾ\s*)?", "", L[ten], flags=re.I)
        tt = re.split(r"\s(được|do|là|dành cho|cho|của|áp dụng|với)\s", tt, flags=re.I)[0].strip(" :-–.,")
        them("Tên thẻ", tt or L[ten], ten)
    dem = {b: len(re.findall(r"\b" + re.escape(khong_dau(b)) + r"\b", full)) for b in BANKS}
    bank = max(dem, key=dem.get)
    if dem[bank]:
        them("Ngân hàng", bank, None, f"xuất hiện {dem[bank]} lần")
    for tc in ["Visa", "Mastercard", "JCB", "Napas", "American Express"]:
        if re.search(r"\b" + khong_dau(tc) + r"\b", full):
            them("Tổ chức thẻ", tc, None)
            break
    # kiểu nhận
    nd_diem, nd_tien = len(re.findall(r"\bdiem\b", full)), len(re.findall(r"hoan tien", full))
    them("Kiểu nhận", "Điểm thưởng" if nd_diem > nd_tien else "Tiền", None, f"'điểm' {nd_diem} lần, 'hoàn tiền' {nd_tien} lần")
    qd = next((i for i, n in enumerate(N) if re.search(r"1\s*diem\s*=\s*\d", n)), None)
    if qd is not None:
        them("Quy đổi điểm", re.search(r"1\s*điểm\s*=\s*[^,;.]*", L[qd], re.I).group(0) if re.search(r"1\s*điểm\s*=", L[qd], re.I) else L[qd], qd)

    # danh mục hoàn: mỗi dòng có % là một hàng; gom thêm các dòng chữ lân cận của hàng đó
    VD = re.compile(r"\bvi du\b|\d\s*x\s*[\d,.]+\s*%|%\s*x\s*\d|cho giao dich nay|= ?[\d.]+ ?\(?diem|dang ky tra gop")
    DAU = re.compile(r"ty le|ma mcc|danh muc tich luy|\bstt\b|^gioi han|linh vuc\s*(\||$)|quy dinh cua|:\s*$|^(i|ii|iii|iv|v|vi)\.|^\d+\.\s")

    def la_hang(k):
        n = N[k]
        if not PCT.search(n) or VD.search(n):
            return False
        if re.search(r"lai suat|phi (chuyen doi|xu ly|giao dich|rut|ngoai te|tra cham|cham)|/nam|thue|vat\b|\blai\b", n) and not re.search(r"hoan|tich luy|diem thuong|cashback", n):
            if re.search(r"ngoai te|chuyen doi|quoc te|nuoc ngoai", n) and "phi" in n:
                them("Phí ngoại tệ (%)", PCT.findall(n)[0], k)
            return False
        return True

    LT = re.compile(r"khong ap dung|loai tru|khong bao gom|khong duoc (hoan|tich|tinh|ghi nhan|ap dung)|khong tinh|ngoai tru|khong hop le|khong thuoc")
    vung_lt = {}
    for k, n in enumerate(N):
        if LT.search(n) and k not in vung_lt:
            e = k
            while e < len(N) - 1 and e - k < 6 and not re.search(r"[.;]\s*$", L[e]) and not re.match(r"\s*([•\-–+*]|\d+[.)]|[a-z][.)])\s", L[e + 1]):
                e += 1
            for x in range(k, e + 1):
                vung_lt.setdefault(x, k)
    hang = [k for k in range(len(N)) if la_hang(k)]
    da_dung = set()
    for x, i in enumerate(hang):
        n = N[i]
        ps = PCT.findall(n)
        truoc_gh = hang[x - 1] if x else -1
        sau_gh = hang[x + 1] if x + 1 < len(hang) else len(N)
        nhan0 = re.split(r"\s\|\s|\d", L[i])[0].strip(" :-–|*+()•")
        tl_truoc = re.match(r"\s*[\d.,]+\s*%", L[i]) is not None  # bảng ghi tỷ lệ ở cột đầu
        if tl_truoc:
            # dòng giữa hai hàng: nửa trên thuộc hàng trên, nửa dưới thuộc hàng dưới
            g_tren = (i - truoc_gh - 1) // 2 if truoc_gh >= 0 else 3
            g_duoi = (sau_gh - i) // 2 if sau_gh < len(N) else 3
            top, bot = i, i
            while top - 1 > truoc_gh and i - (top - 1) <= min(g_tren, 6) and not DAU.search(N[top - 1]):
                top -= 1
            while bot + 1 < sau_gh and (bot + 1) - i <= min(g_duoi, 6) and not DAU.search(N[bot + 1]):
                bot += 1
        else:
            top, bot = i, i
            co_nhan = len(nhan0) >= 3 and nhan0[:1].isupper() and not re.match(r"(cho|doi voi|ap dung|voi|ty le|ti le)\b", khong_dau(nhan0))
            while not co_nhan and top - 1 > truoc_gh and i - (top - 1) <= 3 and len(N[top - 1]) < 110 and not DAU.search(N[top - 1]):
                top -= 1
                if L[top][:1].isupper():
                    break
            while bot + 1 < sau_gh and (L[bot + 1][:1].islower() or re.fullmatch(r"[\dSs\s,;\-–.|]+", L[bot + 1])) and len(N[bot + 1]) < 80 and not DAU.search(N[bot + 1]):
                bot += 1
            if top == i and not co_nhan and i - 1 > truoc_gh and N[i - 1].endswith(":"):
                top = i - 1  # "Tỷ lệ ... tại POS bằng ngoại tệ:" / "Tỷ lệ tích lũy = 3%"
        khoi = " ".join(L[top:bot + 1])
        nd = khong_dau(khoi)
        loai_tru_mcc = []
        m_lt = re.search(r"(loai tru|tru mcc|khong ap dung|ngoai tru)(.*)", nd)
        if m_lt:
            loai_tru_mcc = mcc_cua(m_lt.group(2))
        mccs = [m for m in mcc_cua(re.sub(r"\(\*+\)", "", khoi)) if m not in loai_tru_mcc]
        m_range = re.search(r"tu\s+(\d{4})\s+den\s+(\d{4})", nd)
        if m_range:
            mccs = [m for m in mccs if m not in m_range.groups()] + [f"{m_range.group(1)}-{m_range.group(2)}"]
        chu = [re.sub(r"[\d.,]+\s*%|\b\d{4}\b|\(\*+\)|tối đa.*|Tối đa.*|VND/.*", "", s, flags=re.I).strip(" :-–|*+•") for s in L[top:bot + 1]]
        nhan = re.sub(r"\s*\|\s*", " · ", " ".join(c for c in chu if c))
        nhan = re.sub(r"(\s*[,·\-–(]\s*)+(?=[,·\-–]|$)", "", re.sub(r"(\s*[,·\-–]){2,}", ",", nhan)).strip(" ·,")[:90]
        tr = so_tien(re.search(r"toi da.*", nd).group(0)) if re.search(r"toi da", nd) else []
        nhom.append({"Nhóm": nhan, "Loại chi tiêu (đoán)": loai_chi(khong_dau(L[i]) + " " + nd, mccs), "MCC": ";".join(dict.fromkeys(mccs)),
                     "MCC loại trừ": ";".join(loai_tru_mcc), "Tỷ lệ (%)": " / ".join(p.replace(",", ".") for p in ps),
                     "Trần nhóm": tien_dep(tr[0]) if tr else "", "Câu gốc": khoi[:400]})
        da_dung.update(range(top, bot + 1))

    # bảng danh sách MCC không ghi % từng dòng (tỷ lệ nêu chung ở trên)
    tl_chung = {g["Tỷ lệ (%)"] for g in nhom}
    tl_chung = tl_chung.pop() if len(tl_chung) == 1 else ""
    for i, n in enumerate(N):
        if i in da_dung or i in vung_lt or PCT.search(n):
            continue
        mccs = mcc_cua(L[i])
        nhan = re.sub(r"\s*\|\s*", " · ", re.sub(r"\b\d{4}\b|\(\*+\)|MCC:?", "", L[i])).strip(" ·,;:-–")
        nhan = re.sub(r"(\s*[,·\-–]){2,}", ",", nhan).strip(" ·,")
        if mccs and len(re.sub(r"[^A-Za-zÀ-ỹ]", "", nhan)) >= 3 and len(n) < 160:
            nhom.append({"Nhóm": nhan[:90], "Loại chi tiêu (đoán)": loai_chi(n, mccs), "MCC": ";".join(dict.fromkeys(mccs)), "MCC loại trừ": "",
                         "Tỷ lệ (%)": tl_chung, "Trần nhóm": "", "Câu gốc": L[i] + ("  (dòng danh sách MCC, tỷ lệ lấy theo mức chung – cần xem)" if tl_chung else "  (dòng danh sách MCC, chưa thấy tỷ lệ)")})

    # trần, điều kiện chi tối thiểu, số giao dịch, số danh mục được chọn, phí thường niên, hiệu lực
    for i, n in enumerate(N):
        v = so_tien(n)
        if re.search(r"toi da|tran\b|gioi han|khong vuot qua|max", n) and v and not re.search(r"boi so", n):
            ky = "tháng" if re.search(r"thang", n) else "kỳ sao kê" if "ky sao ke" in n else "năm" if re.search(r"\bnam\b", n) else "giao dịch" if re.search(r"/ ?giao dich|moi giao dich", n) else ""
            muc = re.search(r"(duoi|tu|tren|den)\s+[\d.,]+\s*(trieu|tr)", n)
            tran.append({"Loại": "Trần hoàn" + (f"/{ky}" if ky else ""), "Số tiền": tien_dep(max(v) if muc else v[-1]) if not muc else tien_dep(v[-1]),
                         "Theo mức chi": L[i][:120] if muc else "", "Câu gốc": L[i]})
        if re.search(r"toi thieu|tu\s+[\d.,]+\s*(trieu|tr)\b.*tro len|dat tu", n) and v and not re.search(r"thanh toan toi thieu|so tien thanh toan", n):
            nxt = so_tien(N[i + 1]) if i + 1 < len(N) else []
            dk.append({"Loại": "Chi tối thiểu", "Số tiền": tien_dep(v[0]), "Câu gốc": L[i]})
        elif re.search(r"toi thieu\s*$", n) and i + 1 < len(N) and so_tien(N[i + 1]):
            dk.append({"Loại": "Chi tối thiểu", "Số tiền": tien_dep(so_tien(N[i + 1])[0]), "Câu gốc": L[i] + " " + L[i + 1]})
        m = re.search(r"(toi thieu|it nhat)\s*(\d{1,2})\s*giao dich", n)
        if m:
            dk.append({"Loại": "Số GD tối thiểu", "Số tiền": m.group(2), "Câu gốc": L[i]})
        m = re.search(r"toi da\s*0?(\d{1,2})\s*(\([a-z ]+\)\s*)?(danh muc|linh vuc|nhom|nganh hang)", n)
        if m:
            them("Số nhóm được chọn", m.group(1), i)
        if "phi thuong nien" in n and v:
            them("Phí thường niên", tien_dep(v[0]), i, "kiểm tra hạng thẻ chính/phụ")
        if "mien lai" in n:
            m = re.search(r"(\d{2,3})\s*ngay", n)
            if m:
                them("Miễn lãi (ngày)", m.group(1), i)
        if re.search(r"ngay sao ke", n):
            m = re.search(r"ngay sao ke[^0-9]{0,25}(\d{1,2})\b", n)
            if m:
                them("Ngày sao kê", m.group(1), i)
        if re.search(r"hieu luc|ap dung tu|thoi gian (ap dung|chuong trinh|trien khai)|tu ngay|den ngay", n):
            ds = NGAY.findall(n)
            if ds:
                them("Hiệu lực", " → ".join(f"{int(d):02d}/{int(m_):02d}/{y}" for d, m_, y in ds), i)
        if vung_lt.get(i) == i:
            cau = " ".join(L[x] for x in sorted(k for k, v in vung_lt.items() if v == i))
            lt.append({"Câu": cau[:600], "MCC": ";".join(dict.fromkeys(mcc_cua(cau)))})
    if re.search(r"ky sao ke", full):
        them("Chu kỳ", "Kỳ sao kê", None, "có nhắc 'kỳ sao kê' – kiểm tra lại")
    elif re.search(r"thang (duong lich|lich)", full):
        them("Chu kỳ", "Tháng dương lịch", None)
    # trùng lặp
    seen = set()
    tran = [t for t in tran if not (t["Câu gốc"] in seen or seen.add(t["Câu gốc"]))]
    seen = set()
    dk = [t for t in dk if not ((t["Loại"], t["Câu gốc"]) in seen or seen.add((t["Loại"], t["Câu gốc"])))]
    seen = set()
    lt = [t for t in lt if not (t["Câu"] in seen or seen.add(t["Câu"]))]
    return {"tom": tom, "nhom": nhom, "tran": tran, "dk": dk, "lt": lt}


# ---------------------------------------------------------------- ghi kết quả
def gia_tri(tom, muc):
    return next((t["Đề xuất"] for t in tom if t["Mục"] == muc), "")


def so(s):
    try:
        return float(str(s).replace(",", "."))
    except ValueError:
        return s


def tien_so(s):
    s = str(s)
    m = re.fullmatch(r"([\d.]+)tr", s)
    if m:
        return int(float(m.group(1)) * 1e6)
    m = re.fullmatch(r"(\d+)k", s)
    if m:
        return int(m.group(1)) * 1000
    return int(s.replace(".", "")) if s.replace(".", "").isdigit() else s


def nhap_json(kq, nguon):
    tom = kq["tom"]
    bank, ten = gia_tri(tom, "Ngân hàng"), gia_tri(tom, "Tên thẻ")
    ma = re.sub(r"[^a-z0-9]+", "-", khong_dau(f"{bank} {ten}")).strip("-")[:30] or "the-moi"
    the = {"Mã thẻ": ma, "Ngân hàng": bank, "Tên thẻ": ten, "Tổ chức thẻ": gia_tri(tom, "Tổ chức thẻ"),
           "Trạng thái": "Đang phát hành", "Mức tin cậy": "B", "Kiểu nhận": gia_tri(tom, "Kiểu nhận"),
           "Chu kỳ": gia_tri(tom, "Chu kỳ"), "Nguồn": " ".join(nguon)}
    for muc, cot, f in [("Phí thường niên", "Phí thường niên", tien_so), ("Phí ngoại tệ (%)", "Phí ngoại tệ (%)", so),
                        ("Số nhóm được chọn", "Số nhóm được chọn", so), ("Ngày sao kê", "Ngày sao kê", so)]:
        v = gia_tri(tom, muc)
        if v != "":
            the[cot] = f(v)
    hl = gia_tri(tom, "Hiệu lực").split(" → ")
    if hl[0]:
        the["Hiệu lực từ"] = hl[0]
        if len(hl) > 1:
            the["Hiệu lực đến"] = hl[-1]
    trans = [tien_so(t["Số tiền"]) for t in kq["tran"] if not t["Theo mức chi"]]
    if trans:
        the["Trần thẻ M1"] = trans[0]
    gd = next((t["Số tiền"] for t in kq["dk"] if t["Loại"] == "Số GD tối thiểu"), "")
    if gd:
        the["Số GD tối thiểu"] = int(gd)
    the["Ghi chú"] = "BẢN NHÁP từ công cụ đọc thể lệ – cần kiểm tra"
    nhom = []
    for g in kq["nhom"]:
        r = {"Nhóm": g["Nhóm"], "Loại chi tiêu": g["Loại chi tiêu (đoán)"] or "Chi tiêu khác", "Tỷ lệ M1 (%)": so(g["Tỷ lệ (%)"].split(" / ")[0]),
             "Ghi chú": g["Câu gốc"][:200]}
        if g["MCC"]:
            r["MCC"] = g["MCC"]
        if g.get("Trần nhóm"):
            r["Trần M1"] = tien_so(g["Trần nhóm"])
        if g["MCC loại trừ"]:
            r["MCC loại trừ"] = g["MCC loại trừ"]
        nhom.append(r)
    seg = {"Miễn lãi (ngày)": so(gia_tri(tom, "Miễn lãi (ngày)"))} if gia_tri(tom, "Miễn lãi (ngày)") else None
    card = {"the": the, "nhom": nhom}
    if seg:
        card["seg"] = seg
    lt_mcc = sorted({m for t in kq["lt"] for m in t["MCC"].split(";") if m})
    return {"cards": [card], "lt": [{"Ngân hàng": bank, "MCC loại trừ": ";".join(lt_mcc),
                                      "Loại giao dịch loại trừ": "", "Nguồn": " ".join(nguon)}] if lt_mcc else []}


def ghi_xlsx(path, kq, nguon, toan_van):
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill
    wb = openpyxl.Workbook()
    wb.remove(wb.active)

    def sheet(name, cols, rows, widths):
        ws = wb.create_sheet(name)
        ws.append(cols)
        for c in ws[1]:
            c.font = Font(bold=True)
            c.fill = PatternFill("solid", fgColor="E8EEF7")
        for r in rows:
            ws.append([r.get(c, "") for c in cols])
        for i, w in enumerate(widths):
            ws.column_dimensions[chr(65 + i)].width = w
        for row in ws.iter_rows(min_row=2):
            for c in row:
                c.alignment = Alignment(wrap_text=True, vertical="top")
        ws.freeze_panes = "A2"

    tom = kq["tom"] + [{"Mục": "Nguồn", "Đề xuất": "\n".join(nguon)},
                       {"Mục": "Lưu ý", "Đề xuất": "Bản nháp tự động: chỉ nhặt số và câu chứa nó. Gửi file này cho Claude để kiểm tra và chốt."}]
    sheet("Tóm tắt", ["Mục", "Đề xuất", "Cần xem", "Câu gốc"], tom, [20, 40, 28, 90])
    sheet("Danh mục hoàn", ["Nhóm", "Loại chi tiêu (đoán)", "MCC", "MCC loại trừ", "Tỷ lệ (%)", "Trần nhóm", "Câu gốc"], kq["nhom"], [34, 26, 22, 14, 10, 10, 90])
    sheet("Trần & điều kiện", ["Loại", "Số tiền", "Theo mức chi", "Câu gốc"], kq["tran"] + kq["dk"], [20, 12, 40, 90])
    sheet("Loại trừ", ["Câu", "MCC"], kq["lt"], [110, 30])
    sheet("Toàn văn", ["Dòng"], [{"Dòng": s} for s in toan_van], [140])
    wb.save(path)


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        sys.exit(__doc__)
    out_dir, ocr, src = os.path.join(ROOT, "nhap-the-le"), True, []
    it = iter(argv)
    for a in it:
        if a == "-o":
            out_dir = next(it)
        elif a == "--nhanh":
            ocr = False
        elif re.search(r"\s", a.strip()) and not os.path.exists(a.strip()):
            import shlex  # cả chuỗi dán/kéo thả (nhiều link/file, đường dẫn có dấu \ trước dấu cách)
            src += shlex.split(a.strip())
        else:
            src.append(a.strip())
    os.makedirs(out_dir, exist_ok=True)
    L, nguon = [], []
    with tempfile.TemporaryDirectory() as td:
        for s in src:
            try:
                if re.match(r"https?://", s):
                    f, ct = tai(s, td)
                else:
                    f = os.path.expanduser(s)
                lines, kind = doc_file(f, ocr)
                lines = don(lines)
                print(f"Đọc {kind}: {len(lines)} dòng ← {s[:90]}")
                L += [f"===== {s}"] + lines
                nguon.append(s if re.match(r"https?://", s) else os.path.basename(s))
            except Exception as e:
                print(f"LỖI {s[:90]}: {e}")
    if len(L) <= len(src):
        sys.exit("Không đọc được chữ nào.")
    kq = phan_tich(L)
    ten = gia_tri(kq["tom"], "Tên thẻ") or "the"
    base = os.path.join(out_dir, "nhap-" + (re.sub(r"[^a-z0-9]+", "-", khong_dau(ten)).strip("-")[:40] or "the") + "_" + datetime.now().strftime("%Y-%m-%d_%H%M"))
    ghi_xlsx(base + ".xlsx", kq, nguon, L)
    with open(base + ".json", "w", encoding="utf-8") as f:
        json.dump(nhap_json(kq, nguon), f, ensure_ascii=False, indent=1)
    print(f"Tìm thấy: {len(kq['nhom'])} dòng tỷ lệ hoàn, {len(kq['tran'])} trần, {len(kq['dk'])} điều kiện, {len(kq['lt'])} câu loại trừ")
    print("Bản nháp:", base + ".xlsx")
    return base


if __name__ == "__main__":
    main(sys.argv[1:])
