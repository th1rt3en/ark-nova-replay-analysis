"""Build both Park Nova koala sprites with Pillow."""

import argparse
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[3] / 'web' / 'assets' / 'playground'
MOTHER_SOURCE = HERE / 'koala-mother-hug-source.webp'
SIZES = {
    'koala-perch-one': (124, 131),
    # The mother is displayed at 77 x 71 in the grown gum.
    'koala-mother-hug': (154, 142),
}


def rebuild_mother_source():
    art = HERE / 'mother-art'
    with Image.open(art / 'original-pose.jpg') as original, Image.open(art / 'pose-donor.png') as redraw:
        # Invert the approved mock's affine registration for Pillow's output-to-input transform.
        a, b, c, d, e, f = .504579, .000480, .00007981, .505797, .248, -.621
        determinant = a * d - b * c
        inverse = (d, -c, c * f - d * e, -b, a, b * e - a * f)
        registered = redraw.convert('RGB').transform(
            original.size, Image.Transform.AFFINE,
            tuple(value / determinant for value in inverse), Image.Resampling.BICUBIC,
        )
        # The edit matte protects the face, joey and resting foot.
        with Image.open(art / 'repaint-mask.png') as mask:
            merged = Image.composite(registered, original, mask.getchannel('A')).convert('RGBA')
    with Image.open(art / 'cutout-mask.png') as mask:
        merged.putalpha(mask.getchannel('A'))

    # Translate the approved zoom crop back to the 77 x 71 landing.js slot.
    scale_x, scale_y = .25681993, .25682183
    offset_x, offset_y = 704.130859 - 750, 431.990369 - 467
    crop = (-offset_x / scale_x, -offset_y / scale_y,
            (77 - offset_x) / scale_x, (71 - offset_y) / scale_y)
    source = merged.transform((308, 284), Image.Transform.EXTENT, crop, Image.Resampling.BICUBIC)
    source.save(MOTHER_SOURCE, lossless=True, method=6)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rebuild-mother-source', action='store_true',
                        help='recreate the mother cutout from the archived artwork and masks')
    parser.add_argument('--output-dir', type=Path, default=OUT,
                        help='write the sprites to this directory')
    args = parser.parse_args()
    if args.rebuild_mother_source:
        rebuild_mother_source()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for name, size in SIZES.items():
        with Image.open(HERE / f'{name}-source.webp') as source:
            sprite = source.convert('RGBA').resize(size, Image.Resampling.LANCZOS)
        sprite.save(args.output_dir / f'{name}.webp', quality=90, method=6, alpha_quality=100)
        print(name, size)


if __name__ == '__main__':
    main()
