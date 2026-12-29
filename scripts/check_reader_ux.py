#!/usr/bin/env python3
"""从本地 HTTP 预览验证文章与搜索交互。需要 Python Playwright 和 Chromium。

先构建 Hugo 与 Pagefind，再运行 python3 -m http.server 8080 --directory public
以及 python3 scripts/check_reader_ux.py http://127.0.0.1:8080/ 。
"""
import argparse
from urllib.parse import quote

from playwright.sync_api import expect, sync_playwright


def check_articles(page, base):
    page.add_init_script("""
        Object.defineProperty(navigator, 'clipboard', {value: {
            writeText: async text => { window.copied = text; }
        }});
    """)
    languages = set()
    count = 0
    for slug in ('jetbrains-go-modern-guidelines', 'obsidian-skills-agent-skills-for-obsidian-guide',
                 'langgraph-stateful-agents-framework'):
        page.goto(base + 'posts/tech/' + slug + '/')
        blocks = page.locator('.code-block')
        expect(blocks.first.locator('.copy')).to_be_visible()
        for block in blocks.all():
            languages.update(block.locator('.code-header').get_attribute('class').split())
            expected = block.locator('code').first.text_content()
            page.evaluate('window.copied = null')
            block.locator('.copy').press('Enter')
            assert page.evaluate('window.copied') == expected, (slug, count)
            count += 1
    assert {'language-text', 'language-python', 'language-bash', 'language-yaml'} <= languages
    toggle = blocks.first.locator('.code-title')
    initial = toggle.get_attribute('aria-expanded')
    toggle.press('Space')
    expect(toggle).not_to_have_attribute('aria-expanded', initial)
    toggle.press('Enter')
    expect(toggle).to_have_attribute('aria-expanded', initial)
    print(f'{count} 个代码块复制与原文节点一致，键盘展开正常')

    diagram = page.locator('.article-diagram').first
    for width, theme in [(320, 'light'), (390, 'dark'), (1280, 'light')]:
        page.set_viewport_size({'width': width, 'height': 844})
        page.evaluate("mode => document.body.setAttribute('theme', mode)", theme)
        diagram.scroll_into_view_if_needed()
        page.wait_for_function("""() => {
            const fig = document.querySelector('.article-diagram');
            return fig.querySelector('svg')?.id === 'diagram-' + fig.dataset.render;
        }""")
        expand = diagram.locator('.diagram-expand')
        if width < 600:
            expect(expand).to_be_visible()
        if expand.is_visible():
            expand.press('Enter')
            svg = page.locator('.diagram-viewer[open] svg')
            expect(svg).to_be_visible()
            assert svg.evaluate('e => e.getScreenCTM().a') >= 0.99
            page.keyboard.press('/')
            expect(svg).to_be_visible()
            page.keyboard.press('Escape')
            expect(expand).to_be_focused()
            expect(diagram.locator('svg')).to_be_visible()
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    print('图表预览、放大、关闭和焦点恢复正常')


def check_recommendations(page, base):
    def recommendation(slug):
        response = page.goto(base + 'posts/tech/' + slug + '/')
        assert response.ok, slug
        link = page.locator('.post-recommendation-link')
        return link.get_attribute('href') if link.count() else ''

    # 相同平台或算法名称不足以证明读者的任务相同。
    for source, unrelated in [
        ('facebook-astryx-design-system-guide', 'facebook-docusaurus'),
        ('karpathy-llm-wiki-agent-skill-guide', 'karpathy-nn-zero'),
        ('fxembed-fix-x-twitter-bluesky-embeds-cloudflare-worker', 'cfnew-'),
        ('ds2api-deepseek-api-proxy-guide', 'deepseek-v3'),
        ('lark-cli-feishu-command-line-tool-guide', 'autocli-'),
        ('google-research-timesfm-time-series-foundation-model-guide', 'lingbot-map'),
        ('cloudflare-temp-email-complete-guide', 'cfnew-'),
        ('mtplx-native-mtp-speculative-decoding-apple-silicon', 'vphone-cli'),
        ('t2i-l2p-tencent-pixel-space-diffusion-generation', 'dflash-'),
    ]:
        assert unrelated not in recommendation(source), source
    assert 'easy-langent-' in recommendation('langgraph-stateful-agents-framework')
    print('推荐样本通过，保留 LangGraph 学习路径')


def check_search(page, base):
    page.set_viewport_size({'width': 390, 'height': 844})
    links = page.locator('.pagefind-ui__result-title a')
    for term, keyword in [('Claude Code', 'claude code'), ('Git', 'git'), ('网页抓取', '爬虫')]:
        page.goto(base + 'search/?q=' + quote(term))
        expect(links).to_have_count(8, timeout=15000)
        top = links.all_inner_texts()[:3]
        assert all(keyword in title.lower() for title in top), top
        if term == 'Claude Code':
            assert all(title.lower().startswith(keyword) for title in top), top
    page.goto(base + 'search/?q=' + quote('数据可视化'))
    expect(links.first).to_contain_text('数据可视化', timeout=15000)
    groups = set()
    for term in ['C#', 'C++', 'C', 'LangGraph']:
        page.goto(base + 'search/?q=' + quote(term))
        expect(links).to_have_count(8, timeout=10000)
        if term != 'LangGraph':
            expect(page.locator('[data-exact]:visible')).to_be_visible()
            groups.add(tuple(links.evaluate_all('links => links.map(a => a.href)')))
    assert len(groups) == 3
    assert links.nth(1).evaluate('a => a.getBoundingClientRect().bottom <= innerHeight')
    page.locator('.pagefind-ui__button').click()
    expect(links).to_have_count(16)
    chapters = page.locator('.pagefind-ui__result details').first
    chapters.locator('summary').click()
    expect(chapters).to_have_attribute('open', '')
    item = links.nth(14)
    before = item.get_attribute('href')
    item.click()
    page.wait_for_url(before)
    page.go_back()
    expect(links).to_have_count(16)
    expect(item).to_have_attribute('href', before)
    expect(item).to_be_in_viewport()
    expect(chapters).to_have_attribute('open', '')
    print('符号检索、首屏密度和第 15 条返回位置正常')


def check_resume(page, base):
    path = 'posts/tech/langgraph-stateful-agents-framework/'
    page.set_viewport_size({'width': 320, 'height': 720})
    page.goto(base + path)
    bar = page.locator('.reading-resume')
    page.evaluate("""() => {
        window.dispatchEvent(new Event('touchmove'));
        const rect = document.querySelector('#content').getBoundingClientRect();
        window.scrollBy(0, rect.top + rect.height * .43);
    }""")
    page.wait_for_function("""() => document.querySelector('.chapter-jump')?.textContent.includes('%')""")
    page.goto(base)
    expect(bar).to_be_visible()
    page.set_viewport_size({'width': 390, 'height': 844})
    bar.locator('a').click()
    page.wait_for_function("() => scrollY > innerHeight && document.activeElement.matches('#content *')")
    page.wait_for_selector('#fixed-buttons #view-comments', state='attached')
    page.evaluate('scrollBy(0, 120)')
    jump = page.locator('.chapter-jump')
    expect(jump).to_be_in_viewport()
    jump.click()
    picker = page.locator('.chapter-picker')
    expect(picker.locator('[aria-current]')).to_be_focused()
    expect(picker.locator('a[href="#discussion-title"]')).to_be_visible()
    assert picker.evaluate('dialog => dialog.scrollHeight <= dialog.clientHeight + 1')
    expect(page.locator('#fixed-buttons')).to_be_hidden()
    page.keyboard.press('Escape')
    expect(jump).to_be_focused()
    jump.click()
    picker.locator('nav a').nth(2).click()
    page.wait_for_function("""() => {
        const target = document.getElementById(decodeURIComponent(location.hash.slice(1)));
        const top = target?.getBoundingClientRect().top;
        return target === document.activeElement && top >= 40 && top < 140;
    }""")
    page.goto(base + path)
    expect(bar).to_be_visible()
    bar.locator('button').click()
    expect(bar).to_be_hidden()
    page.goto(base)
    # Clearing one article leaves any other saved positions intact.
    assert path not in (bar.locator('a').get_attribute('href') or '')
    print('跨页续读、移动目录、键盘操作和进度清除正常')


def check_recovery(page, base):
    def unavailable(route):
        route.abort()

    page.route('**/pagefind/catalog.json', unavailable)
    page.goto(base + 'search/?q=LangGraph')
    expect(page.locator('.pagefind-ui__result-title a')).to_have_count(8, timeout=15000)
    page.unroute('**/pagefind/catalog.json', unavailable)
    page.route('**/mermaid.min*.js', unavailable)
    page.goto(base + 'posts/tech/langgraph-stateful-agents-framework/')
    diagram = page.locator('.article-diagram').first
    diagram.scroll_into_view_if_needed()
    expect(diagram.locator('details[open]')).to_be_visible()
    page.unroute('**/mermaid.min*.js', unavailable)
    diagram.get_by_role('button', name='重试加载图表').click()
    expect(diagram.locator('svg')).to_be_visible(timeout=16000)
    expect(diagram.locator('details')).to_be_hidden()
    print('排序索引不可用时仍有全文结果，图表失败后可重试')


def check_preferences(page, base):
    page.add_init_script("""
        Object.defineProperty(window, 'localStorage', {
            get() { throw new DOMException('storage disabled', 'SecurityError'); }
        });
    """)
    page.emulate_media(color_scheme='dark')
    page.goto(base + 'categories/' + quote('技术笔记') + '/page/2/')
    expect(page.locator('.timeline-position')).to_contain_text('第 2 /')
    canonical = page.locator('link[rel=canonical]').get_attribute('href')
    assert canonical.endswith('/page/2/')
    assert page.locator('meta[property="og:url"]').get_attribute('content') == canonical
    expect(page.locator('body')).to_have_attribute('theme', 'dark')
    page.locator('#menu-toggle-mobile').click()
    picker = page.locator('#header-mobile select[aria-label="显示主题"]')
    picker.select_option('light')
    expect(page.locator('body')).to_have_attribute('theme', 'light')
    page.emulate_media(color_scheme='light')
    page.emulate_media(color_scheme='dark')
    expect(page.locator('body')).to_have_attribute('theme', 'light')
    picker.select_option('auto')
    expect(page.locator('body')).to_have_attribute('theme', 'dark')
    print('分页身份、禁用存储后的主题切换正常')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('url')
    base = parser.parse_args().url.rstrip('/') + '/'
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(reduced_motion='reduce')
        page.set_default_timeout(10000)
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.route('**/*', lambda route: route.continue_() if route.request.url.startswith(base) else route.abort())
        check_articles(page, base)
        check_recommendations(page, base)
        check_search(page, base)
        check_resume(page, base)
        check_recovery(page, base)
        check_preferences(page, base)
        assert not errors, errors
        browser.close()
