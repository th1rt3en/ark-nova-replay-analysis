# The park's hedge at twice its resolution

`web/assets/park-plants/uncut-flowering-hedge.webp` (6759 x 630, 1.5 px per map unit) is the hedge as painted; it is the source.
`web/assets/hedge-hd/c0.webp` .. `c9.webp` (the hedge at twice that resolution, 13518 x 1260, cut into strips of 500 map units =
1500 px; the last strip is 18 px) are made from it by `hedge_2x.py`:

1. Real-ESRGAN x2plus upscales the colour and the alpha in overlapping tiles (transparent pixels are first filled with the
   nearest leaf colour, so the edge gets no halo).
2. Back-projection: the 2x picture is corrected (12 rounds) until scaling it down with Lanczos gives the 1x picture again
   (premultiplied colour, on average within 0.5 of 255). So at normal size it is the same hedge; only the detail between the
   old pixels is new.

    pip install onnxruntime onnx          # (no torch needed)
    python scripts/park_render/hedge/hedge_2x.py

The first run downloads the model (67 MB) into `vendor/realesrgan/` (git-ignored) and converts it to ONNX with
`esrgan_onnx.py`. A run takes about 5 minutes on 2 cores. To change the hedge, edit the 1x picture and run it again.

The page always shows the 1x picture. Only while zoomed in so far that the 1x picture is not sharp enough, the strips in view are
laid over it (decoded first; the 1x picture is masked out under them), and back at 1x they go again: like the lawn's tiles
(`HEDGE_HD` / `hedgeSharp()` in `web/js/landing.js`). So the 2x hedge costs memory only for the 2 to 4 strips in view (about 7.5
MB each unpacked) and only while zoomed. The phone copies in `web/assets/ground/hedge@*.webp` stay as they are.
