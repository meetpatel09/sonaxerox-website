#!/usr/bin/env python3
"""/ayushman-card/ - one wide PDF (front left, back right) -> two PVC-size pictures (stretched to fill, as the owner chose)."""
import sys
from common import *
import make_fixtures

make_fixtures.ensure()
rep, errors = Report("Ayushman card tool"), []

with browser() as b:
    ctx = new_context(b, accept_downloads=True)
    p = open_page(ctx, "ayushman-card/index.html", errors)
    p.set_input_files("#file", fx("ayushman.pdf"))
    p.wait_for_selector("#editor", state="visible", timeout=60000); p.wait_for_timeout(400)
    dims = lambda: p.evaluate("[work().width, work().height]")
    rep.check("front is exactly PVC card size 1011 x 638", dims() == [1011, 638], dims())
    # front must be the coloured card: orange header at the top, green footer, nothing white at the edges
    px = lambda x, y: p.evaluate("(a)=>Array.from(wctx().getImageData(a[0],a[1],1,1).data)", [x, y])
    top, bot = px(500, 8), px(500, 630)
    rep.check("front: orange header at the top and green footer at the bottom (edges cropped right, no white margin)", top[0] > 200 and top[2] < 80 and bot[1] > bot[0] and bot[0] < 80, (top, bot))
    p.click('.tab[data-side="back"]'); p.wait_for_timeout(200)
    rep.check("back is exactly PVC card size 1011 x 638", dims() == [1011, 638], dims())
    ink = p.evaluate("""()=>{const d=wctx().getImageData(0,0,work().width,work().height);let n=0;for(let i=0;i<d.data.length;i+=4)if(d.data[i]<100&&d.data[i+1]<100&&d.data[i+2]<100)n++;return n}""")
    rep.check("back: has the text and is not the front (no orange)", ink > 200 and px(500, 8)[2] > 150, (ink, px(500, 8)))
    with p.expect_download() as dl:
        p.click("#dlSide")
    rep.check("download side gives a PNG named after the file", dl.value.suggested_filename.endswith("_back.png"), dl.value.suggested_filename)
    p.click("#newBtn")
    p.set_input_files("#file", fx("p2.pdf")); p.wait_for_timeout(1500)
    rep.check("a wrong PDF does not crash the page", not errors, errors)
    ctx.close()
sys.exit(rep.finish(errors))
