"""বাংলাদেশ প্রতিদিনের আজকের পাতাগুলো নামিয়ে PDF বানায়, docs/data/editions.json লেখে।
Playwright দিয়ে আসল ব্রাউজারের মতো পেজ খুলে ছবির লিংক ধরে, তাই টাইমস্ট্যাম্পওয়ালা লিংক নিজেই পেয়ে যায়।
"""
import asyncio, datetime, json, os, re, shutil
import img2pdf
from playwright.async_api import async_playwright

TODAY = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=6))).date()  # ঢাকার তারিখ
OUT, KEEP_DAYS, MAX_PAGES = "docs/data", 7, 40

# নতুন পত্রিকা যোগ করতে এখানে আরেকটা এন্ট্রি দিন (viewer_url ও img_prefix দরকার)
PAPERS = [{
    "id": "bd-pratidin", "name": "Bangladesh Pratidin", "name_bn": "বাংলাদেশ প্রতিদিন",
    "lang": "bn", "type": "national",
    "viewer_url": "https://www.bd-pratidin.com/epaper/{date}/{n}",
    "img_prefix": "cdn.bd-pratidin.com/public/paper/{yyyy}/{mm}/{dd}/",
}]

def fmt(s, n=1):
    return s.format(date=TODAY.isoformat(), n=n, yyyy=TODAY.year, mm=f"{TODAY.month:02}", dd=f"{TODAY.day:02}")

async def fetch_paper(ctx, p):
    pat = re.compile(re.escape(fmt(p["img_prefix"])) + r".*-(\d+)\.+jpe?g", re.I)
    found = {}
    page = await ctx.new_page()
    def on_resp(r):
        m = pat.search(r.url)
        if m and r.status == 200:
            found.setdefault(int(m.group(1)), set()).add(r.url)
    page.on("response", on_resp)
    for n in range(1, MAX_PAGES + 1):
        await page.goto(fmt(p["viewer_url"], n), wait_until="networkidle", timeout=60000)
        await page.wait_for_timeout(1500)
        if n not in found:
            break
    await page.close()
    print(p["id"], "পাতা পাওয়া গেছে:", sorted(found))
    day = TODAY.isoformat()
    folder = f"{OUT}/{p['id']}/{day}"
    os.makedirs(folder, exist_ok=True)
    files = []
    for n in sorted(found):
        urls = sorted(found[n], key=lambda u: "/thumb/" in u)  # বড় ছবি আগে, thumb শেষে
        if "/thumb/" in urls[0]:
            print("  সতর্কতা: পাতা", n, "শুধু thumb পাওয়া গেছে")
        resp = await ctx.request.get(urls[0], headers={"Referer": fmt(p["viewer_url"], n)})
        if not resp.ok:
            continue
        path = f"{folder}/{n}.jpg"
        open(path, "wb").write(await resp.body())
        files.append(path)
    if not files:
        return None
    pdf = f"{folder}/{p['id']}-{day}.pdf"
    open(pdf, "wb").write(img2pdf.convert(files))
    rel = lambda x: x.replace("docs/", "", 1)
    return {**{k: p[k] for k in ("id", "name", "name_bn", "lang", "type")},
            "pdf": rel(pdf), "pages": [rel(x) for x in files]}

def cleanup():
    limit = TODAY - datetime.timedelta(days=KEEP_DAYS)
    for pid in os.listdir(OUT):
        d = f"{OUT}/{pid}"
        if os.path.isdir(d):
            for day in os.listdir(d):
                try:
                    if datetime.date.fromisoformat(day) < limit: shutil.rmtree(f"{d}/{day}")
                except ValueError:
                    pass

async def main():
    os.makedirs(OUT, exist_ok=True)
    result = []
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        ctx = await browser.new_context(locale="bn-BD", timezone_id="Asia/Dhaka",
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36")
        for p in PAPERS:
            try:
                item = await fetch_paper(ctx, p)
                if item: result.append(item)
                else: print("ব্যর্থ:", p["id"], "- কোনো ছবি পাওয়া যায়নি (সাইট ব্লক করতে পারে)")
            except Exception as e:
                print("ব্যর্থ:", p["id"], e)
        await browser.close()
    json.dump({"date": TODAY.isoformat(), "papers": result}, open(f"{OUT}/editions.json", "w"), ensure_ascii=False)
    cleanup()

asyncio.run(main())
