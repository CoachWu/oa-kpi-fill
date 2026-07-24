#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
OA 绩效填写工具 - 浏览器自动化辅助脚本(不含业务逻辑)

设计理念:脚本是"手"(浏览器操作),AI 是"脑"(理解+决策)。
脚本只负责:打开浏览器、导航、dump 页面文本、按指令填入文本、点按钮、保存。
所有"理解 wiki 内容 / 匹配分数 / 生成描述文本"的逻辑由 AI(AI 会话)完成。

子命令:
  dump     打开指定 URL,dump 页面文本+HTML+截图到文件(AI 读取后分析)
  fill     按指令文件填写表单(指令文件由 AI 生成,含每个字段要填的文本)
  recon    打开 myKpi + dump 列表(调试用)

用法:
  python3 fill_kpi.py dump --url "<wikiURL>" --out <文件前缀>
  python3 fill_kpi.py fill --instructions <json文件> --mode goals|selfassess --period 2026Q1
  python3 fill_kpi.py recon
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
import pathlib

HERE = pathlib.Path(__file__).parent
# profile 放在主目录固定位置,不随 skill 目录走(避免沙箱/临时目录运行时会话丢失)
PROFILE_DIR = str(pathlib.Path.home() / ".oa-kpi-fill" / "chrome-profile")
OA_URL = "https://oa.imgo.tv/Hr/Kpi/myKpi"


def _ensure_deps():
    """自举:若 playwright/bs4 不可导入,且 uv 可用,则用 uv run python3 重跑自身。"""
    try:
        import playwright  # noqa: F401
        import bs4  # noqa: F401
        return
    except ImportError:
        pass
    uv = shutil.which("uv")
    if uv is None:
        sys.exit(
            "缺少依赖(playwright/bs4),且未找到 uv。请在 uv 项目下运行,或: pip install playwright beautifulsoup4"
        )
    print(f">>> 依赖不可用,自动用 uv run python3 重跑: {sys.argv}")
    result = subprocess.run(["uv", "run", "python3", __file__, *sys.argv[1:]])
    sys.exit(result.returncode)


def launch_browser():
    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    context = pw.chromium.launch_persistent_context(
        PROFILE_DIR, channel="chrome", headless=False,
        args=["--start-maximized", "--disable-popup-blocking"])
    page = context.pages[0] if context.pages else context.new_page()
    return pw, context, page


def ensure_logged_in(page, timeout=300):
    page.goto(OA_URL)
    try:
        body = page.inner_text("body", timeout=3000)
        if "绩效" in body or "新增" in body:
            print(">>> 已登录(复用会话)")
            return True
    except Exception:
        pass
    print(">>> 未登录,请在浏览器登录 OA 并停在 myKpi 页...(最长等5分钟)")
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            url = page.url or ""
            body = page.inner_text("body", timeout=2000)
            if "myKpi" in url and ("绩效" in body or "新增" in body):
                print(">>> 登录成功")
                return True
        except Exception:
            pass
        time.sleep(2)
    return False


def dump_page_text(page, out_prefix):
    txt_path = HERE / (out_prefix + ".txt")
    html_path = HERE / (out_prefix + ".html")
    png_path = HERE / (out_prefix + ".png")
    try:
        text = page.inner_text("body", timeout=10000)
        txt_path.write_text(text, encoding="utf-8")
        print(f"[dump] 文本 -> {txt_path}")
    except Exception as e:
        print(f"[dump] 文本失败: {e}")
    try:
        html_path.write_text(page.content(), encoding="utf-8")
        print(f"[dump] HTML -> {html_path}")
    except Exception as e:
        print(f"[dump] HTML 失败: {e}")
    try:
        page.screenshot(path=str(png_path), full_page=True)
        print(f"[dump] 截图 -> {png_path}")
    except Exception as e:
        print(f"[dump] 截图失败: {e}")


def goto_with_login(page, url):
    try:
        page.goto(url, wait_until="commit", timeout=60000)
    except Exception as e:
        print(f"[nav] 异常({e}),继续...")
    time.sleep(2)
    try:
        page.wait_for_load_state("domcontentloaded", timeout=20000)
    except Exception:
        pass
    time.sleep(1)
    try:
        title = page.title()
        body = page.inner_text("body", timeout=2000)
        if "登录" in title or ("密码" in body and "登录" in body):
            print(">>> 需登录(大芒果仓库),请在浏览器登录后继续...(最长等5分钟)")
            deadline = time.time() + 300
            while time.time() < deadline:
                try:
                    b = page.inner_text("body", timeout=2000)
                    if "责任人" in b or "主要业务职责" in b or "考核" in b:
                        break
                except Exception:
                    pass
                time.sleep(2)
    except Exception:
        pass


def cmd_dump(args):
    pw, context, page = None, None, None
    try:
        pw, context, page = launch_browser()
        ensure_logged_in(page)
        goto_with_login(page, args.url)
        page.wait_for_timeout(2000)
        dump_page_text(page, args.out)
        print(f"\n>>> dump 完成。AI 读取 {HERE/(args.out+'.txt')} 分析内容。")
        print(">>> 按回车关闭浏览器...")
        try:
            input()
        except EOFError:
            pass
    finally:
        try:
            if context:
                context.close()
        except Exception:
            pass
        try:
            if pw:
                pw.stop()
        except Exception:
            pass


def fill_goals(page, instr, args):
    period = args.period or ""
    page.goto(OA_URL)
    try:
        page.wait_for_load_state("domcontentloaded", timeout=15000)
    except Exception:
        pass
    page.wait_for_timeout(1500)
    # 判断新建 or 编辑,提取目标 URL(不点击,避免覆盖当前列表页)
    target_url = None
    btn = page.locator("button.create_kpi[data-type='add']").first
    if btn.count() > 0:
        try:
            btn.wait_for(state="visible", timeout=3000)
            data = btn.evaluate(
                "e => ({ct:e.getAttribute('data-create_type'), y:e.getAttribute('data-kpi_year'), "
                "q:e.getAttribute('data-kpi_quarter'), s:e.getAttribute('data-kpi_set_id')})")
            target_url = ("https://oa.imgo.tv/Hr/Kpi/createKpi?create_type=" + str(data.get("ct", "")) +
                          "&is_year_target=&kpi_year=" + str(data.get("y", "")) +
                          "&kpi_quarter=" + str(data.get("q", "")) +
                          "&kpi_set_id=" + str(data.get("s", "")))
            print(f"[open] 新建: {target_url}", flush=True)
        except Exception as e:
            print(f"[open] 新增按钮读取失败: {e}", flush=True)
    else:
        print(f"[open] 找编辑按钮 {period}...", flush=True)
        # 拦截 window.open 提取编辑 URL(与自评逻辑一致)
        target_url = page.evaluate("""(period) => {
            let rows = document.querySelectorAll('tr');
            for (let r of rows) {
                if (r.innerText.includes(period)) {
                    let btn = r.querySelector('a[lay-event="edit"]');
                    if (btn) {
                        let orig = window.open;
                        let captured = null;
                        window.open = function(u) { captured = u; return null; };
                        btn.click();
                        window.open = orig;
                        return captured;
                    }
                }
            }
            return null;
        }""", period)
        if target_url and target_url.startswith("/"):
            target_url = "https://oa.imgo.tv" + target_url
    if not target_url:
        print("[open] 未能获取目标 URL,退出", flush=True)
        return
    print(f"[open] 新标签页打开: {target_url}", flush=True)
    # 新开标签页,不覆盖当前 OA 列表页
    fp = page.context.new_page()
    fp.goto(target_url)
    try:
        fp.wait_for_load_state("networkidle", timeout=20000)
    except Exception:
        fp.wait_for_load_state("domcontentloaded", timeout=20000)
    fp.wait_for_timeout(2000)
    try:
        fp.evaluate("window.close = function(){}")
    except Exception:
        pass
    ZHIZE = fp.locator("textarea.kpi_item_textarea.work")
    TARGET = fp.locator("textarea.kpi_target_textarea.target_item")
    WEIGHT = fp.locator("input.weight")
    ADD = fp.locator("button.add_kpi_item_row")
    n_pre = ZHIZE.count()
    print(f"[check] 已有 {n_pre} 个目标块,需填 {len(instr)} 条", flush=True)
    for i, g in enumerate(instr):
        if i >= n_pre:
            try:
                before = ZHIZE.count()
                ADD.first.click()
                fp.wait_for_function(
                    "(n) => document.querySelectorAll('textarea.kpi_item_textarea.work').length > n",
                    arg=before, timeout=10000)
            except Exception as e:
                print(f"[fill] 第{i+1}条:点+失败({e})", flush=True)
                return
        try:
            ZHIZE.nth(i).fill(g.get("zhize", ""))
            WEIGHT.nth(i).fill(str(g.get("weight", "")).replace("%", ""))
            parts = g.get("biaozhun", [])
            while len(parts) < 5:
                parts.append(parts[-1] if parts else "")
            for j in range(5):
                TARGET.nth(i * 5 + j).fill(parts[j] if j < len(parts) else "")
            print(f"[fill] 第{i+1}/{len(instr)} 条 OK", flush=True)
        except Exception as e:
            print(f"[fill] 第{i+1}条填写失败({e})", flush=True)
            return
    try:
        fp.wait_for_timeout(500)
        n = ZHIZE.count()
        weights = [WEIGHT.nth(k).input_value() for k in range(n)]
        wsum = sum(float(re.search(r"(\d+(?:\.\d+)?)", w).group(1)) for w in weights if w)
        print(f"[check] 行数={n} 权重={weights} 合计={wsum}", flush=True)
    except Exception as e:
        print(f"[check] 失败({e})", flush=True)
    save_btn = fp.locator("button:has-text('保存')").first
    try:
        save_btn.click(timeout=10000)
        fp.wait_for_timeout(2500)
        print("[save] 已保存", flush=True)
    except Exception as e:
        print(f"[save] 保存按钮点击失败: {e}", flush=True)
        print("[save] 请手动点保存", flush=True)
    print(">>> 目标填写完成。请核对后手动保存/提交。", flush=True)


def fill_selfassess(page, instr, args):
    period = args.period or ""
    page.goto(OA_URL)
    try:
        page.wait_for_load_state("domcontentloaded", timeout=15000)
    except Exception:
        pass
    page.wait_for_timeout(1500)
    row = page.locator("tr").filter(has_text=period).first
    zp = row.get_by_text("自评", exact=True)
    if zp.count() == 0:
        print(f"[self] 未找到 {period} 自评按钮")
        return
    print(f"[self] 打开 {period} 自评...", flush=True)
    # 自评按钮通过 window.open 打开新标签,但 Playwright 无法可靠检测程序化点击的新标签
    # 方案:拦截 window.open 提取 URL,然后新开标签页打开(不覆盖当前列表页)
    edit_url = page.evaluate("""(period) => {
        let rows = document.querySelectorAll('tr');
        for (let r of rows) {
            if (r.innerText.includes(period)) {
                let btn = r.querySelector('a[lay-event="edit"]');
                if (btn) {
                    let orig = window.open;
                    let captured = null;
                    window.open = function(u) { captured = u; return null; };
                    btn.click();
                    window.open = orig;
                    return captured;
                }
            }
        }
        return null;
    }""", period)
    if not edit_url:
        print("[self] 未能提取自评 URL")
        return
    if edit_url.startswith("/"):
        edit_url = "https://oa.imgo.tv" + edit_url
    print(f"[self] 新标签页打开: {edit_url}", flush=True)
    # 新开标签页,不覆盖当前 OA 列表页
    fp = page.context.new_page()
    fp.goto(edit_url)
    try:
        fp.wait_for_load_state("networkidle", timeout=20000)
    except Exception:
        fp.wait_for_load_state("domcontentloaded", timeout=20000)
    fp.wait_for_timeout(2000)
    # 等表单字段出现
    try:
        fp.wait_for_selector("textarea.my_mark_desc", timeout=20000)
    except Exception:
        fp.wait_for_timeout(3000)
    try:
        fp.evaluate("window.close = function(){}")
    except Exception:
        pass
    textareas = fp.locator("textarea.my_mark_desc")
    n_ta = textareas.count()
    print(f"[self] 找到 {n_ta} 个评估框")
    for item in instr:
        idx = item.get("index", 0)
        text = item.get("text", "")
        if idx < n_ta and text:
            try:
                textareas.nth(idx).fill(text)
                print(f"[self] 第{idx+1}/{n_ta} 条已填: {text[:50].replace(chr(10), ' / ')}")
            except Exception as e:
                print(f"[self] 第{idx+1} 条失败: {e}")
        else:
            print(f"[self] 第{idx+1} 条跳过(空或越界)")
    save_btn = fp.locator("button:has-text('保存')").first
    try:
        save_btn.click(timeout=10000)
        time.sleep(2)
        print("[self] 已保存自评", flush=True)
    except Exception as e:
        print(f"[self] 保存按钮点击失败: {e}", flush=True)
        print("[self] 请手动点保存", flush=True)
    print(">>> 自评填写完成。请核对后手动保存/关闭。", flush=True)


def cmd_fill(args):
    instr = json.loads(pathlib.Path(args.instructions).read_text(encoding="utf-8"))
    pw, context, page = None, None, None
    try:
        pw, context, page = launch_browser()
        ensure_logged_in(page)
        if args.mode == "goals":
            fill_goals(page, instr, args)
        elif args.mode == "selfassess":
            fill_selfassess(page, instr, args)
        print("\n>>> 填写完成。浏览器保持打开,请核对后手动操作。", flush=True)
        print(">>> 关闭浏览器窗口即可退出脚本。", flush=True)
        try:
            while not context.is_closed():
                time.sleep(2)
        except KeyboardInterrupt:
            pass
        except Exception:
            pass
    finally:
        try:
            if context:
                context.close()
        except Exception:
            pass
        try:
            if pw:
                pw.stop()
        except Exception:
            pass


def cmd_recon(args):
    pw, context, page = None, None, None
    try:
        pw, context, page = launch_browser()
        ensure_logged_in(page)
        page.goto(OA_URL)
        try:
            page.wait_for_load_state("domcontentloaded", timeout=15000)
        except Exception:
            pass
        page.wait_for_timeout(1500)
        dump_page_text(page, "mykpi_list")
        print("\n>>> recon 完成。按回车关闭...")
        try:
            input()
        except EOFError:
            pass
    finally:
        try:
            if context:
                context.close()
        except Exception:
            pass
        try:
            if pw:
                pw.stop()
        except Exception:
            pass


def main():
    _ensure_deps()
    ap = argparse.ArgumentParser(description="OA 绩效填写工具 - 浏览器自动化辅助")
    sub = ap.add_subparsers(dest="cmd")
    p_dump = sub.add_parser("dump", help="打开URL,dump页面文本+HTML+截图")
    p_dump.add_argument("--url", required=True, help="要打开的URL")
    p_dump.add_argument("--out", default="wiki_dump", help="输出文件前缀")
    p_fill = sub.add_parser("fill", help="按指令文件填写表单")
    p_fill.add_argument("--instructions", required=True, help="指令JSON文件路径")
    p_fill.add_argument("--mode", required=True, choices=["goals", "selfassess"])
    p_fill.add_argument("--period", default=None, help="季度(如2026Q1)")
    p_recon = sub.add_parser("recon", help="dump myKpi列表")
    args = ap.parse_args()
    if args.cmd == "dump":
        cmd_dump(args)
    elif args.cmd == "fill":
        cmd_fill(args)
    elif args.cmd == "recon":
        cmd_recon(args)
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
