# Repairs that are not in yet

Three patches from the first round on a real Linux laptop. None of them is finished or merged.

1. `1-faster-colors.patch`, on 135fa33: HDR footage played at half speed. The same tone mapping, whole rows at a time. Brings `tests/test_curves.c`.
2. `2-hardware-decoding.patch`, on 135fa33: the player lets the graphics card decode, with a way back. Brings `tests/test_decoding.sh`.
3. `3-half-tile.patch`, on 135fa33, with a way to draw test pictures at any size: the editor in a half tile of 470 to 640 points. Not reviewed.

Delete this branch once they are in or replaced.
