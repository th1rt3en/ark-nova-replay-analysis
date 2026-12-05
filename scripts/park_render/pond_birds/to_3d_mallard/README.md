# Input pictures for an image-to-3D mallard (23 November 2026)

The painted mallard (standing views, taken out of `../pond_motion.html` into `../mallard/mallard_RC.png`: R 0 swimming / 1 standing, C 0 front, 1 front three-quarter, 2 right profile, 3 rear three-quarter, 4 back) on a transparent 1024 x 1024 square, all at the same scale with the feet on the same line:

- `1_front.png` (`mallard_10.png`)
- `2_side_facing_right.png` (`mallard_12.png`)
- `3_back.png` (`mallard_14.png`)
- `4_side_facing_left.png` (the profile, mirrored)

Same tool and settings as the pelican (`../to_3d/README.md`): TRELLIS on Hugging Face, multi-image with multidiffusion, 25 + 25 steps, GLB with the default simplify and a 1024 texture. Save the chosen model as `../model/mallard.glb`.
