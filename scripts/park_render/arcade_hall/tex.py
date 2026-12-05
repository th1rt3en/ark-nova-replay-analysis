from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b = pw.chromium.launch(); pg = b.new_page(viewport={'width': 1200, 'height': 600}, device_scale_factor=4)
    errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto('http://127.0.0.1:8822/hall/textures.html'); pg.wait_for_timeout(800)
    keys = pg.evaluate('Object.keys(TEX)')
    for k in keys:
        pg.evaluate(f'showTex("{k}")'); pg.wait_for_timeout(350)
        pg.locator('#t').screenshot(path=f'tex/{k}.png', omit_background=True)
    print(len(keys), errs); b.close()
