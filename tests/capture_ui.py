"""Optional end-to-end smoke + screenshot. pip install playwright; playwright install chromium."""
import argparse
import csv
import os
from pathlib import Path

from playwright.sync_api import sync_playwright

def verify(url, output):
    with sync_playwright() as pw:
        chromium = pw.chromium.launch(executable_path=os.environ.get("GRIDCAST_CHROME") or None,
                                      headless=True)
        page = chromium.new_page(viewport={"width":1440,"height":880},device_scale_factor=1)
        exceptions=[]
        page.on("pageerror",lambda e:exceptions.append(str(e)))
        page.goto(url)
        page.wait_for_selector("#load .scatterlayer .trace")
        assert page.locator("#date option").count()==28
        assert page.locator("#load .scatterlayer .trace").count()==3
        assert page.locator("#horizon .scatterlayer .trace").count()==2
        assert page.locator("#rows tr").count()==24
        page.locator("#date").select_option(index=1)
        date=page.locator("#date").input_value()
        assert date in page.locator("#count").inner_text()
        with page.expect_download() as info: page.locator("#csv").click()
        csvpath=info.value.path()
        with open(csvpath) as f: rows=list(csv.DictReader(f))
        assert len(rows)==24 and all(r["date"]==date for r in rows)
        assert rows[0]["hour"]=="00:00" and rows[-1]["hour"]=="23:00"
        page.locator("#date").select_option(index=0)
        page.locator("h1").click()
        page.screenshot(path=str(output),animations="disabled")
        page.set_viewport_size({"width":390,"height":844})
        page.wait_for_timeout(250)
        assert page.evaluate("document.documentElement.scrollWidth <= 390")
        assert not exceptions,exceptions
        chromium.close()
        print("Passed: both plotted views, date switching, 24 CSV rows, mobile width, no uncaught JS errors.")

if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("url")
    p.add_argument("output",type=Path)
    a=p.parse_args();verify(a.url,a.output)
