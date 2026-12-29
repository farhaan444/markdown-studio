"""The page, driven in a real browser against a real server."""
import os
import re
import socket
import threading
import time
import zipfile
from pathlib import Path

import pytest
import uvicorn
from playwright.sync_api import expect, sync_playwright

from app import store
from app.server import create_app
from tests import samples

PREINSTALLED = "/opt/pw-browsers/chromium"


class Running:
    def __init__(self, workdir: Path):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        self.url = f"http://127.0.0.1:{port}/"
        self.workdir = workdir
        self.server = uvicorn.Server(uvicorn.Config(create_app(workdir), host="127.0.0.1", port=port, log_level="error"))
        self.thread = threading.Thread(target=self.server.run, daemon=True)
        self.thread.start()
        while not self.server.started:
            time.sleep(0.02)

    def stop(self):
        self.server.should_exit = True
        self.thread.join(timeout=10)


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        path = os.environ.get("CHROMIUM_PATH") or (PREINSTALLED if Path(PREINSTALLED).exists() else None)
        chromium = playwright.chromium.launch(executable_path=path)
        yield chromium
        chromium.close()


@pytest.fixture
def running(tmp_path):
    server = Running(tmp_path / "work")
    yield server
    server.stop()


@pytest.fixture
def page(browser, running):
    context = browser.new_context(accept_downloads=True, viewport={"width": 1280, "height": 840})
    tab = context.new_page()
    tab.set_default_timeout(6000)
    tab.problems = []
    tab.requests = []
    tab.on("pageerror", lambda error: tab.problems.append(str(error)))
    tab.on("console", lambda m: tab.problems.append(m.text) if "Content Security Policy" in m.text else None)
    tab.on("request", lambda request: tab.requests.append(request.url))
    tab.goto(running.url)
    yield tab
    context.close()
    assert tab.problems == []


def file(tmp_path, name, make=None):
    make = make or samples.ALL[name][0]
    return str(make(tmp_path / name))


def choose(page, *paths):
    page.locator("#picker").set_input_files(list(paths))


def rows(page):
    return page.locator("#files li")


def test_lists_name_kind_and_size(page, tmp_path):
    expect(page.locator("#convert")).to_be_hidden()
    choose(page, file(tmp_path, "people.csv"))
    expect(rows(page)).to_have_count(1)
    expect(rows(page).first).to_contain_text("people.csv")
    expect(rows(page).first).to_contain_text(re.compile(r"CSV, \d+ B"))
    expect(page.locator("#convert")).to_have_text("Convert 1 file")


def test_dropping_a_file_adds_it(page):
    data = page.evaluate_handle("""() => { const d = new DataTransfer();
        d.items.add(new File(['a,b\\n1,2\\n'], 'dropped.csv')); return d; }""")
    page.dispatch_event("body", "drop", {"dataTransfer": data})
    expect(rows(page).first).to_contain_text("dropped.csv")


def test_refused_file_shows_reason_and_is_not_counted(page, tmp_path):
    choose(page, file(tmp_path, "photo.png", samples.png), file(tmp_path, "people.csv"))
    expect(rows(page).nth(0)).to_contain_text("need online services")
    expect(page.locator("#convert")).to_have_text("Convert 1 file")


def test_remove(page, tmp_path, running):
    choose(page, file(tmp_path, "people.csv"))
    page.get_by_role("button", name="Remove people.csv").click()
    expect(rows(page)).to_have_count(0)
    expect(page.locator("#convert")).to_be_hidden()
    page.wait_for_timeout(200)
    assert list(running.workdir.iterdir()) == []


def test_file_names_are_shown_as_text(page):
    page.locator("#picker").set_input_files({"name": "<img src=x onerror=alert(1)>.csv", "mimeType": "text/csv", "buffer": b"a\n"})
    expect(rows(page).first).to_contain_text("<img src=x onerror=alert(1)>.csv")
    expect(page.locator("#files img")).to_have_count(0)


def test_converts_in_order_names_failures_and_zips_the_rest(page, tmp_path):
    scan = file(tmp_path, "scan.pdf", lambda p: samples.pdf(p, text=None))
    choose(page, file(tmp_path, "people.csv"), scan, file(tmp_path, "letter.docx"))
    expect(page.locator("#convert")).to_have_text("Convert 3 files")
    page.locator("#convert").click()
    expect(page.locator("#progress")).to_have_text("File 1 of 3")
    expect(page.locator("#progress")).to_have_text("File 2 of 3")
    expect(page.locator("#result")).to_have_text("2 files are ready", timeout=20000)
    expect(page.locator("#failures")).to_contain_text("scan.pdf")
    expect(page.locator("#failures")).to_contain_text("It looks like a scan")
    with page.expect_download() as info:
        page.get_by_role("link", name="Download ZIP").click()
    assert info.value.suggested_filename == "markdown-files.zip"
    assert sorted(zipfile.ZipFile(info.value.path()).namelist()) == ["letter.md", "people.md"]
    with page.expect_download() as one:
        page.get_by_role("link", name="Download letter.md").click()
    assert one.value.suggested_filename == "letter.md"


def test_one_file_downloads_as_markdown_then_starts_over(page, tmp_path, running):
    choose(page, file(tmp_path, "people.csv"))
    page.locator("#convert").click()
    expect(page.locator("#result")).to_have_text("1 file is ready", timeout=10000)
    with page.expect_download() as info:
        page.locator("#download").click()
    assert info.value.suggested_filename == "people.md"
    assert "4821" in Path(info.value.path()).read_text(encoding="utf-8")
    page.get_by_role("button", name="Convert more files").click()
    expect(rows(page)).to_have_count(0)
    expect(page.locator("#picker")).to_be_attached()
    page.wait_for_timeout(200)
    assert list(running.workdir.iterdir()) == []


def test_says_when_the_converter_has_stopped(page, tmp_path, running):
    choose(page, file(tmp_path, "people.csv"))
    expect(page.locator("#convert")).to_be_visible()
    running.stop()
    page.locator("#convert").click()
    expect(page.locator("#notice")).to_have_text("The converter has stopped. Start it again, then reload this page.")


def test_scan_shows_while_converting(page, tmp_path):
    choose(page, file(tmp_path, "people.csv"))
    page.locator("#convert").click()
    expect(page.locator("#scan")).to_be_visible()


def test_reduced_motion_runs_no_animation_loop(browser, running, tmp_path):
    context = browser.new_context(reduced_motion="reduce")
    context.add_init_script("window.frames_ = 0; const raf = window.requestAnimationFrame.bind(window);"
                            "window.requestAnimationFrame = (f) => { window.frames_++; return raf(f); };")
    tab = context.new_page()
    tab.goto(running.url)
    choose(tab, file(tmp_path, "people.csv"))
    tab.locator("#convert").click()
    expect(tab.locator("#result")).to_have_text("1 file is ready", timeout=10000)
    assert tab.evaluate("window.frames_") == 0
    context.close()


def test_narrow_window_has_no_sideways_scroll(page, tmp_path):
    page.set_viewport_size({"width": 390, "height": 800})
    choose(page, file(tmp_path, "people.csv"))
    expect(rows(page)).to_have_count(1)
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


def test_nothing_leaves_the_computer(page, tmp_path, running):
    choose(page, file(tmp_path, "page.html"))
    page.locator("#convert").click()
    expect(page.locator("#result")).to_be_visible(timeout=10000)
    assert all(url.startswith((running.url, "data:", "blob:")) for url in page.requests)


def test_busy_controls_leave_with_the_busy_view(page, tmp_path):
    choose(page, file(tmp_path, "people.csv"))
    page.locator("#convert").click()
    expect(page.locator("#result")).to_be_visible(timeout=10000)
    expect(page.locator("#segments")).to_have_count(0)
    expect(page.locator("#progress")).to_be_hidden()


def test_headline_fits_on_two_lines(page):
    heading = page.locator(".intro h1")
    assert heading.evaluate("h => h.offsetHeight <= parseFloat(getComputedStyle(h).lineHeight) * 2 + 2")


def test_download_button_uses_the_button_type(page, tmp_path):
    choose(page, file(tmp_path, "people.csv"))
    page.locator("#convert").click()
    expect(page.locator("#download")).to_have_css("font-size", "21px", timeout=10000)
    expect(page.locator("#download")).to_have_css("font-weight", "700")


def test_unreadable_drop_does_not_claim_the_converter_stopped(page, tmp_path):
    page.route("**/api/files", lambda route: route.abort())
    choose(page, file(tmp_path, "people.csv"))
    expect(rows(page).first).to_contain_text("could not be read")
    expect(page.locator("#notice")).to_have_text("")


def test_oversize_file_is_not_uploaded(page):
    page.evaluate("""() => { const big = new File(['a'], 'big.csv');
        Object.defineProperty(big, 'size', { value: 200 * 1024 * 1024 });
        const drop = new Event('drop', { bubbles: true, cancelable: true });
        Object.defineProperty(drop, 'dataTransfer', { value: { types: ['Files'], files: [big] } });
        document.body.dispatchEvent(drop); }""")
    expect(rows(page).first).to_contain_text("This file is over 100 MB.")
    assert not any("api/files" in url for url in page.requests)


def test_each_file_type_has_its_own_coloured_icon(page, tmp_path):
    choose(page, file(tmp_path, "report.pdf"), file(tmp_path, "budget.xlsx"), file(tmp_path, "letter.docx"),
           file(tmp_path, "photo.png", samples.png))
    badges = page.locator("#files .badge")
    expect(badges).to_have_text(["PDF", "XLS", "DOC", "PNG"])
    expect(page.locator("#convert")).to_have_text("Convert 3 files")
    colours = [badges.nth(n).locator("path").first.evaluate("p => getComputedStyle(p).fill") for n in range(4)]
    assert len(set(colours)) == 4


@pytest.fixture
def slow(monkeypatch):
    """Makes each conversion take a while, as a large file does."""
    real = store.convert

    def wait(path, name):
        time.sleep(2.5)
        return real(path, name)

    monkeypatch.setattr(store, "convert", wait)


def percent(page):
    return int(page.locator("#percent").get_attribute("aria-valuenow"))


def test_percentage_climbs_and_waits_for_the_converter(page, tmp_path, slow):
    choose(page, file(tmp_path, "people.csv"))
    page.locator("#convert").click()
    seen = []
    for _ in range(4):
        page.wait_for_timeout(500)
        seen.append(percent(page))
    assert seen == sorted(seen) and 0 < seen[0] < seen[-1] < 100, seen
    expect(page.locator("#percent")).to_have_attribute("aria-valuenow", "100", timeout=5000)
    expect(page.locator("#result")).to_be_visible(timeout=10000)


def test_percentage_climbs_with_reduced_motion_too(browser, running, tmp_path, slow):
    context = browser.new_context(reduced_motion="reduce")
    tab = context.new_page()
    tab.goto(running.url)
    choose(tab, file(tmp_path, "people.csv"))
    tab.locator("#convert").click()
    tab.wait_for_timeout(1200)
    assert 0 < percent(tab) < 100
    context.close()


def test_results_show_a_completed_tick(page, tmp_path):
    choose(page, file(tmp_path, "people.csv"))
    page.locator("#convert").click()
    expect(page.locator("#done-title")).to_have_text("Completed", timeout=10000)
    expect(page.locator("#tick")).to_be_visible()
    expect(page.locator("#result")).to_have_text("1 file is ready")


def test_no_tick_when_nothing_converted(page, tmp_path):
    choose(page, file(tmp_path, "scan.pdf", lambda p: samples.pdf(p, text=None)))
    page.locator("#convert").click()
    expect(page.locator("#done-title")).to_have_text("Not completed", timeout=10000)
    expect(page.locator("#tick")).to_be_hidden()


def test_empty_page_is_centred_and_any_file_moves_to_the_side(page, tmp_path):
    def centre(selector):
        box = page.locator(selector).bounding_box()
        return box["x"] + box["width"] / 2

    assert abs(centre(".stage") - 640) < 2
    choose(page, file(tmp_path, "people.csv"))
    expect(rows(page)).to_have_count(1)
    assert centre(".stage") < 500 < 900 < centre("#files")
    page.locator("#convert").click()
    expect(page.locator("#result")).to_be_visible(timeout=10000)
    assert centre(".stage") < 500 < 900 < centre("#files")
    page.get_by_role("button", name="Convert more files").click()
    assert abs(centre(".stage") - 640) < 2


OVERLAPS = """() => {
    const boxes = [['stage', '.stage'], ['list', '#files'], ['buttons', '.actions'], ['title', '.brand']]
        .map(([name, q]) => [name, document.querySelector(q).getBoundingClientRect()]).filter(([, b]) => b.width && b.height);
    const found = [];
    boxes.forEach(([a, p], i) => boxes.slice(i + 1).forEach(([b, q]) => {
        if (p.left < q.right - 1 && q.left < p.right - 1 && p.top < q.bottom - 1 && q.top < p.bottom - 1) found.push(a + ' over ' + b);
    }));
    const stage = document.querySelector('.stage').getBoundingClientRect();
    for (const node of document.querySelectorAll('.stage h1, .stage button, .stage a, .stage .intro p, #tick, #download-name')) {
        const b = node.getBoundingClientRect();
        if (b.height && (b.top < stage.top - 1 || b.bottom > stage.bottom + 1)) found.push((node.id || node.tagName) + ' cut off');
    }
    if (document.documentElement.scrollWidth > innerWidth) found.push('sideways scroll');
    return found;
}"""


@pytest.mark.parametrize("width,height", [(1920, 950), (1536, 730), (1366, 650), (1280, 600), (1093, 500), (900, 560), (800, 600)])
def test_nothing_overlaps_at_common_window_sizes(page, tmp_path, width, height):
    page.set_viewport_size({"width": width, "height": height})
    assert page.evaluate(OVERLAPS) == [], "empty"
    choose(page, file(tmp_path, "people.csv"))
    expect(page.locator("#convert")).to_be_visible()
    assert page.evaluate(OVERLAPS) == [], "one file"
    page.locator("#convert").click()
    expect(page.locator("#download")).to_be_visible(timeout=10000)
    page.wait_for_timeout(400)
    assert page.evaluate(OVERLAPS) == [], "done"


def test_a_long_name_stays_off_the_download_button(page):
    name = "Quarterly report with a very long descriptive file name " * 3 + ".csv"
    page.locator("#picker").set_input_files({"name": name, "mimeType": "text/csv", "buffer": b"a,b\n1,2\n"})
    page.locator("#convert").click()
    link = page.locator("#download")
    expect(link).to_have_text("Download Markdown", timeout=10000)
    assert link.bounding_box()["height"] < 80
    expect(page.locator("#download-name")).to_contain_text("Quarterly report")
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


def test_main_buttons_are_pills_with_an_icon(page, tmp_path):
    choose(page, file(tmp_path, "people.csv"))
    expect(page.locator("#convert svg")).to_have_count(1)
    expect(page.locator("#convert")).to_have_css("border-radius", "999px")
    page.locator("#convert").click()
    expect(page.locator("#download svg")).to_have_count(1, timeout=10000)
    expect(page.locator("#download")).to_have_css("border-radius", "999px")


def test_a_long_list_scrolls_and_keeps_the_button_in_view(page):
    page.locator("#picker").set_input_files([{"name": f"file {n}.csv", "mimeType": "text/csv", "buffer": b"a\n"} for n in range(20)])
    expect(page.locator("#convert")).to_have_text("Convert 20 files", timeout=10000)
    assert page.evaluate("document.documentElement.scrollHeight <= window.innerHeight")
    assert page.locator("#files").evaluate("list => list.scrollHeight > list.clientHeight")
    button = page.locator("#convert").bounding_box()
    assert button["y"] + button["height"] <= 840


def test_the_results_list_starts_at_the_top(page):
    page.locator("#picker").set_input_files([{"name": f"f{n}.csv", "mimeType": "text/csv", "buffer": b"a,b\n1,2\n"} for n in range(12)])
    page.set_viewport_size({"width": 1280, "height": 700})
    page.locator("#convert").click()
    expect(page.locator("#done-title")).to_be_visible(timeout=60000)
    assert page.locator("#files").evaluate("list => list.scrollTop") == 0


@pytest.mark.parametrize("width,height", [(1536, 730), (1366, 650), (1280, 600)])
def test_a_laptop_window_needs_no_page_scroll(page, tmp_path, width, height):
    fits = "document.documentElement.scrollHeight <= window.innerHeight"
    page.set_viewport_size({"width": width, "height": height})
    assert page.evaluate(fits), "empty"
    page.locator("#picker").set_input_files([{"name": "a very long quarterly report name " * 4 + ".csv", "mimeType": "text/csv", "buffer": b"a,b\n1,2\n"}])
    expect(page.locator("#convert")).to_be_visible()
    assert page.evaluate(fits), "one file"
    page.locator("#convert").click()
    expect(page.locator("#download")).to_be_visible(timeout=10000)
    page.wait_for_timeout(400)
    assert page.evaluate(fits) and page.evaluate(OVERLAPS) == [], "done"
    assert page.locator("#download-name").bounding_box()["height"] >= 15, "the file name is squashed"
