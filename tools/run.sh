#!/usr/bin/env bash

# tools/relabel-labels datasets/test/check_collar/labels 0 0
# tools/relabel-labels datasets/test/check_cuff/labels 0 1
# tools/relabel-labels datasets/test/check_garment/labels 0 2
# tools/relabel-labels datasets/test/check_pocket/labels 0 3
# tools/relabel-labels datasets/test/check_sleeve/labels 0 4
# tools/relabel-labels datasets/test/check_tag/labels 0 5
# tools/relabel-labels datasets/test/fold/labels 0 6
# tools/relabel-labels datasets/test/lift_garment/labels 0 7
# tools/relabel-labels datasets/test/pack/labels 0 8
# tools/relabel-labels datasets/test/scan_tag/labels 0 9
# tools/relabel-labels datasets/test/smell/labels 0 10

 python ./tools/fix_image_path.py datasets/test/check_collar/images check_collar
 python ./tools/fix_image_path.py datasets/test/check_cuff/images check_cuff
 python ./tools/fix_image_path.py datasets/test/check_garment/images check_garment
 python ./tools/fix_image_path.py datasets/test/check_pocket/images check_pocket
 python ./tools/fix_image_path.py datasets/test/check_sleeve/images check_sleeve
 python ./tools/fix_image_path.py datasets/test/check_tag/images check_tag
 python ./tools/fix_image_path.py datasets/test/fold/images fold
 python ./tools/fix_image_path.py datasets/test/lift_garment/images lift_garment
 python ./tools/fix_image_path.py datasets/test/pack/images pack
 python ./tools/fix_image_path.py datasets/test/scan_tag/images scan_tag
 python ./tools/fix_image_path.py datasets/test/smell/images smell
