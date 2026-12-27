"""Browser-level read-only inspection regression using synthetic CI data."""
import argparse
import os
from playwright.sync_api import sync_playwright, expect

BASE=os.environ.get("KB_SMOKE_URL","http://127.0.0.1:8765/mcp").removesuffix("/mcp")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--browser', choices=['chromium','firefox'], default='chromium')
    args = parser.parse_args()
    with sync_playwright() as p:
        browser=getattr(p,args.browser).launch(headless=True)
        page=browser.new_page()
        errors=[]
        page.on("pageerror",lambda error:errors.append(str(error)))
        page.goto(BASE+"/ui")
        expect(page.locator("#login")).to_be_visible()
        page.locator("#token").fill(os.environ["KB_UI_TOKEN"])
        page.get_by_role("button",name="Unlock").click()
        expect(page.locator("#dashboard")).to_be_visible()
        expect(page.locator("#domain")).to_contain_text("engineering")
        page.get_by_role("button",name="Knowledge",exact=True).click()
        page.locator("#query").fill("ledger")
        page.get_by_role("button",name="Search",exact=True).click()
        page.get_by_role("button",name="repo:ci/synthetic/ledger",exact=True).click()
        expect(page.locator("#record-detail")).to_be_visible()
        expect(page.locator("#field-text")).to_contain_text("CI persistence fixture")
        expect(page.locator("#history")).to_contain_text("2")
        expect(page.locator("#relations")).to_contain_text("related_to")
        page.get_by_role("button",name="Metrics",exact=True).click()
        expect(page.locator("#tool-metrics")).to_contain_text("kb_commit")
        assert page.evaluate("localStorage.length===0 && sessionStorage.length===0")
        assert not page.context.cookies()
        page.get_by_role("button",name="Lock",exact=True).click()
        expect(page.locator("#dashboard")).to_be_hidden()
        expect(page.locator("#field-text")).to_be_empty()
        page.reload()
        expect(page.locator("#login")).to_be_visible()
        expect(page.locator("#dashboard")).to_be_hidden()
        assert not errors,errors
        browser.close()
    print("Browser inspection: unlock, search, history, relations, metrics, lock and reload passed.")

if __name__=="__main__":
    main()
