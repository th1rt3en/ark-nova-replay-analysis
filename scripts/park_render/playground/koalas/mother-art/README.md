# Right-fork koala artwork

`original-pose.jpg` and `current-pair.jpg` are the two images supplied with `imagegen-prompt.txt`. The pair was the fur reference. `pose-donor.png` is the actual raster returned by ImageGen.

`repaint-mask.png` blends the approved arm, shoulder and haunch repaint into the previous pose and protects the face, joey and resting foot. `cutout-mask.png` isolates the silhouette, far paw and narrow contact shading against the gum. Both masks use the coordinate space of `original-pose.jpg` and store their coverage in the alpha channel.

With Pillow installed, run `python make_koalas.py --rebuild-mother-source` from the parent directory to regenerate the lossless mother source from those inputs and render both park sprites. Run `python make_koalas.py` to render both sprites directly from their lossless sources.
